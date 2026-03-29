import asyncio
import logging
import os
import uuid

import requests as http_requests
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import sendblue
import audio

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

RELAY_API_KEY = os.environ.get("RELAY_API_KEY", "")
MEDIA_DIR = os.environ.get("MEDIA_DIR", os.path.join(os.path.dirname(__file__), "media"))

PING_INTERVAL = 30

app = FastAPI(title="SendBlue OpenClaw Relay")

# Serve media files
os.makedirs(MEDIA_DIR, exist_ok=True)
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")

# ---------------------------------------------------------------------------
# State: single WebSocket connection
# ---------------------------------------------------------------------------

_ws_connection: WebSocket | None = None
_ws_lock = asyncio.Lock()


def _check_api_key(request: Request) -> bool:
    key = request.headers.get("x-api-key", "")
    return bool(key and key == RELAY_API_KEY)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@app.get("/health/")
async def health_check():
    return {
        "status": "ok",
        "sendblue_configured": sendblue.is_configured(),
        "ws_connected": _ws_connection is not None,
    }


# ---------------------------------------------------------------------------
# SendBlue webhook (inbound messages)
# ---------------------------------------------------------------------------


@app.post("/api/v1/webhooks/sendblue/")
async def sendblue_webhook(request: Request):
    payload = await request.json()
    logger.info(f"[WEBHOOK] {payload.get('from_number', '?')} -> {payload.get('to_number', '?')}: {str(payload.get('content', ''))[:50]}")

    # Only handle actual inbound messages
    if not payload.get("content") and not payload.get("media_url"):
        return JSONResponse({"ok": True})

    # Convert inbound .caf voice notes to OGG for OpenClaw
    media_url = payload.get("media_url", "")
    if media_url and ".caf" in media_url.lower():
        try:
            resp = http_requests.get(media_url, timeout=30)
            resp.raise_for_status()
            ogg_path = audio.convert_bytes_to_ogg(resp.content, ".caf")
            if ogg_path:
                payload = {**payload, "media_url": audio.media_url(ogg_path)}
                logger.info(f"[WEBHOOK] converted voice note to OGG")
        except Exception as e:
            logger.warning(f"[WEBHOOK] voice note conversion failed, forwarding original: {e}")

    # Push to connected WebSocket
    global _ws_connection
    if _ws_connection:
        try:
            await _ws_connection.send_json({
                "type": "inbound_message",
                "payload": payload,
            })
        except Exception as e:
            logger.error(f"[WEBHOOK] WebSocket send failed: {e}")
            _ws_connection = None
    else:
        logger.warning("[WEBHOOK] No WebSocket connected, message dropped")

    return JSONResponse({"ok": True})


# ---------------------------------------------------------------------------
# WebSocket (extension connects here)
# ---------------------------------------------------------------------------


@app.websocket("/ws/byoc/inbound/")
async def ws_inbound(ws: WebSocket):
    global _ws_connection

    # Auth via query param
    api_key = ws.query_params.get("api_key", "")
    if not api_key or api_key != RELAY_API_KEY:
        await ws.close(code=4003)
        return

    await ws.accept()

    # Replace any existing connection
    async with _ws_lock:
        if _ws_connection:
            try:
                await _ws_connection.send_json({"type": "replaced"})
                await _ws_connection.close(code=4010)
            except Exception:
                pass
        _ws_connection = ws

    await ws.send_json({"type": "connection_ack", "account_id": "relay"})
    logger.info("[WS] Extension connected")

    # Ping loop
    async def ping_loop():
        try:
            while True:
                await asyncio.sleep(PING_INTERVAL)
                await ws.send_json({"type": "ping"})
        except Exception:
            pass

    ping_task = asyncio.create_task(ping_loop())

    try:
        while True:
            await ws.receive_json()
    except WebSocketDisconnect:
        pass
    finally:
        ping_task.cancel()
        async with _ws_lock:
            if _ws_connection is ws:
                _ws_connection = None
        logger.info("[WS] Extension disconnected")


# ---------------------------------------------------------------------------
# Relay API (called by the OpenClaw extension)
# ---------------------------------------------------------------------------


@app.post("/api/v1/byoc/relay/send/")
async def relay_send(request: Request):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Invalid API key")

    body = await request.json()
    to_number = body.get("to_number", "").strip()
    content = body.get("content", "").strip()
    media_url_val = body.get("media_url")
    convert_voice = str(body.get("convert_to_voice_note", "")).lower() in ("true", "1")

    if not to_number or (not content and not media_url_val):
        raise HTTPException(status_code=400, detail="to_number and content (or media_url) required")

    # Convert audio to .caf voice note if requested
    if convert_voice and media_url_val:
        try:
            resp = http_requests.get(media_url_val, timeout=30)
            resp.raise_for_status()
            ext = os.path.splitext(media_url_val.split("?")[0])[1] or ".mp3"
            caf_path = audio.convert_bytes_to_caf(resp.content, original_extension=ext)
            if caf_path:
                media_url_val = audio.media_url(caf_path)
            else:
                raise HTTPException(status_code=500, detail="Voice note conversion failed")
        except http_requests.RequestException as e:
            logger.error(f"[RELAY] voice note download failed: {e}")
            raise HTTPException(status_code=400, detail="Failed to download audio for conversion")

    try:
        result = sendblue.send_message(
            to_number=to_number,
            content=content,
            media_url=media_url_val,
            from_number=sendblue.SENDBLUE_FROM_NUMBER,
        )
        return result
    except Exception as e:
        logger.error(f"[RELAY] send failed: {e}")
        raise HTTPException(status_code=502, detail="Failed to send message")


@app.post("/api/v1/byoc/relay/upload/")
async def relay_upload(request: Request, file: UploadFile = File(...)):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Invalid API key")

    ext = os.path.splitext(file.filename or "")[1] or ".bin"
    dest_dir = os.path.join(MEDIA_DIR, "uploads")
    os.makedirs(dest_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    dest_path = os.path.join(dest_dir, filename)

    content = await file.read()
    with open(dest_path, "wb") as f:
        f.write(content)

    base = os.environ.get("RELAY_BASE_URL", "http://localhost:8000").rstrip("/")
    return {"url": f"{base}/media/uploads/{filename}"}


@app.post("/api/v1/byoc/relay/typing/")
async def relay_typing(request: Request):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Invalid API key")

    body = await request.json()
    to_number = body.get("to_number", "").strip()
    if not to_number:
        raise HTTPException(status_code=400, detail="to_number is required")

    sendblue.send_typing_indicator(to_number, from_number=sendblue.SENDBLUE_FROM_NUMBER)
    return {"ok": True}


@app.post("/api/v1/byoc/relay/reaction/")
async def relay_reaction(request: Request):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Invalid API key")

    body = await request.json()
    message_handle = body.get("message_handle", "").strip()
    reaction = body.get("reaction", "").strip()

    if not message_handle or not reaction:
        raise HTTPException(status_code=400, detail="message_handle and reaction are required")

    reaction_map = {
        "heart": "love", "love": "love",
        "thumbsup": "like", "like": "like",
        "thumbsdown": "dislike", "dislike": "dislike",
        "laugh": "laugh",
        "emphasize": "emphasize",
        "question": "question",
    }
    sendblue_reaction = reaction_map.get(reaction)
    if not sendblue_reaction:
        raise HTTPException(status_code=400, detail=f"Invalid reaction. Must be one of: {', '.join(sorted(reaction_map.keys()))}")

    success = sendblue.send_reaction(
        from_number=sendblue.SENDBLUE_FROM_NUMBER,
        message_handle=message_handle,
        reaction=sendblue_reaction,
    )
    return {"ok": success}


@app.post("/api/v1/byoc/relay/mark-read/")
async def relay_mark_read(request: Request):
    if not _check_api_key(request):
        raise HTTPException(status_code=401, detail="Invalid API key")

    body = await request.json()
    to_number = body.get("to_number", "").strip()
    if not to_number:
        raise HTTPException(status_code=400, detail="to_number is required")

    success = sendblue.mark_read(to_number, from_number=sendblue.SENDBLUE_FROM_NUMBER)
    return {"ok": success}
