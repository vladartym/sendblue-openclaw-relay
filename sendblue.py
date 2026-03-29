import logging
import os

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://api.sendblue.com/api"

SENDBLUE_API_KEY = os.environ.get("SENDBLUE_API_KEY", "")
SENDBLUE_API_SECRET = os.environ.get("SENDBLUE_API_SECRET", "")
SENDBLUE_FROM_NUMBER = os.environ.get("SENDBLUE_FROM_NUMBER", "")


def _get_headers():
    return {
        "sb-api-key-id": SENDBLUE_API_KEY,
        "sb-api-secret-key": SENDBLUE_API_SECRET,
        "Content-Type": "application/json",
    }


def is_configured():
    return bool(SENDBLUE_API_KEY and SENDBLUE_API_SECRET)


def send_typing_indicator(to_number, from_number=None):
    payload = {"number": to_number}
    if from_number:
        payload["from_number"] = from_number
    resp = requests.post(
        f"{BASE_URL}/send-typing-indicator",
        json=payload,
        headers=_get_headers(),
        timeout=10,
    )
    return resp.status_code in (200, 201)


def send_message(to_number, content, media_url=None, from_number=None):
    payload = {
        "number": to_number,
        "content": content,
    }
    if media_url:
        payload["media_url"] = media_url
    if from_number:
        payload["from_number"] = from_number

    resp = requests.post(
        f"{BASE_URL}/send-message",
        json=payload,
        headers=_get_headers(),
        timeout=30,
    )

    if resp.status_code not in (200, 201, 202):
        logger.error(f"Sendblue send failed ({resp.status_code}): {resp.text}")
        resp.raise_for_status()

    data = resp.json()
    logger.info(f"Sent SMS to {to_number}: {data.get('message_id', 'unknown')}")
    return {
        "sendblue_message_id": data.get("message_id", ""),
        "status": data.get("status", "queued"),
    }


def mark_read(to_number, from_number=None):
    payload = {"number": to_number}
    if from_number:
        payload["from_number"] = from_number
    resp = requests.post(
        f"{BASE_URL}/mark-read",
        json=payload,
        headers=_get_headers(),
        timeout=10,
    )
    return resp.status_code in (200, 201)


def send_voice_note(to_number, media_url, from_number=None):
    return send_message(
        to_number=to_number,
        content="",
        media_url=media_url,
        from_number=from_number,
    )


def send_reaction(from_number, message_handle, reaction):
    resp = requests.post(
        f"{BASE_URL}/send-reaction",
        json={
            "from_number": from_number,
            "message_handle": message_handle,
            "reaction": reaction,
        },
        headers=_get_headers(),
        timeout=10,
    )
    return resp.status_code in (200, 201)
