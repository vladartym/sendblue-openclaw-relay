# SendBlue OpenClaw Relay

Give your [OpenClaw](https://github.com/openclaw/openclaw) agent an iMessage number via [SendBlue](https://sendblue.com).

This relay sits between SendBlue and your OpenClaw instance, forwarding iMessages to your agent and sending replies back. Your OpenClaw instance connects to the relay via WebSocket (outbound), so it never needs to be exposed to the public internet. The relay handles message sending, typing indicators, tapback reactions, read receipts, and voice note conversion.

**Note:** The relay itself needs a public URL so SendBlue can deliver webhooks to it. You can host it on a server (the same one running OpenClaw works great), or use a tunnel like ngrok for local development. See [Deployment options](#deployment-options) below. Or skip self-hosting entirely with [textclaw.now](https://textclaw.now) — a managed relay where you just install the extension and get an API key.

## Features

- **Messages** — Send and receive iMessages and SMS, including media attachments
- **Typing indicators** — Show "typing..." to the user while your agent thinks
- **Tapback reactions** — React to messages with heart, thumbsup, thumbsdown, laugh, emphasize, or question
- **Read receipts** — Automatically mark conversations as read
- **Voice notes** — Send and receive iMessage voice notes (automatic CAF/OGG conversion)
- **File uploads** — Upload files through the relay for media delivery
- **WebSocket** — Real-time message delivery with auto-reconnect and keepalive

## How it works

```
User texts  -->  SendBlue  -->  Relay (webhook)  -->  WebSocket  -->  OpenClaw Extension  -->  Agent
Agent replies  -->  OpenClaw Extension  -->  Relay (HTTP)  -->  SendBlue API  -->  iMessage  -->  User
```

The relay receives SendBlue webhooks and pushes messages to the OpenClaw extension via WebSocket. The extension sends outbound messages back through the relay to SendBlue's API.

## What's in this repo

```
main.py          # The relay server (FastAPI)
sendblue.py      # SendBlue API client
audio.py         # Voice note conversion (CAF/OGG via ffmpeg)
docker-compose.yml
Dockerfile
```

## Prerequisites

- A [SendBlue](https://sendblue.com) account with API key, secret, and phone number
- An [OpenClaw](https://github.com/openclaw/openclaw) instance
- Docker and Docker Compose
- A server with a public IP for SendBlue webhooks (see [Deployment options](#deployment-options) below)

**Tip:** You can use the [SendBlue CLI](https://www.npmjs.com/package/@sendblue/cli) to quickly set up your account and get a phone number:

```bash
npm install -g @sendblue/cli
sendblue setup
```

Or get your API key and secret from the [SendBlue dashboard](https://sendblue.com) under API Settings.

## Quick start

**1. Clone this repo:**

```bash
git clone https://github.com/vladartym/sendblue-openclaw-relay.git
cd sendblue-openclaw-relay
```

**2. Configure environment:**

```bash
cp .env.example .env
```

Edit `.env` with your SendBlue credentials and generate a relay API key:

```bash
# Generate a secure RELAY_API_KEY
python -c "import secrets; print(secrets.token_hex(32))"
```

**3. Start the relay:**

```bash
docker compose up -d
```

**4. Configure SendBlue webhook:**

In the [SendBlue dashboard](https://sendblue.com), set your webhook URL to:

```
https://your-server:8000/api/v1/webhooks/sendblue/
```

**5. Install the OpenClaw extension ([npm](https://www.npmjs.com/package/@textopenclaw/textclaw) | [source](https://github.com/vladartym/openclaw-textclaw)):**

```bash
openclaw plugins install @textopenclaw/textclaw
```

**6. Configure the extension in your OpenClaw config:**

```yaml
plugins:
  entries:
    textclaw:
      enabled: true
      textclawUrl: "https://your-server:8000"
      apiKey: "same-as-RELAY_API_KEY-in-your-env-file"
```

### Extension settings

| Setting | Required | Description |
|---------|----------|-------------|
| `textclawUrl` | Yes | URL of your relay server (e.g. `https://your-server:8000`) |
| `apiKey` | Yes | Must match `RELAY_API_KEY` in your relay's `.env` |
| `dmPolicy` | No | `"open"` (default) — accept messages from anyone. `"allowlist"` — only from numbers in `allowFrom`. `"disabled"` — ignore all inbound. |
| `allowFrom` | No | Phone numbers to accept when using `"allowlist"` (e.g. `["+15551234567"]`) |

See the [extension repo](https://github.com/vladartym/openclaw-textclaw) for full details on DM policies and agent tools.

**7. Text the phone number — your agent will respond.**

## Deployment options

The relay needs a public URL so SendBlue can deliver webhooks to it.

### Same machine as OpenClaw (simplest)

If your OpenClaw already runs on a server with a public IP, run the relay there too. No extra infrastructure needed — just `docker compose up -d` alongside OpenClaw.

### Separate server

Run the relay on its own VPS. The OpenClaw extension connects to it via WebSocket, so your OpenClaw instance doesn't need to be publicly accessible.

### Local development

Use [ngrok](https://ngrok.com) or [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) to expose the relay for testing:

```bash
docker compose up -d
ngrok http 8000
```

Use the ngrok URL as your SendBlue webhook and `textclawUrl`.

## HTTPS

The relay runs on port 8000 over HTTP. For production, put it behind a reverse proxy (nginx, Caddy, Traefik, etc.) that terminates SSL. Example with Caddy:

```
relay.example.com {
    reverse_proxy localhost:8000
}
```

## Configuration

| Variable | Description |
|---|---|
| `SENDBLUE_API_KEY` | Your SendBlue API key |
| `SENDBLUE_API_SECRET` | Your SendBlue API secret |
| `SENDBLUE_FROM_NUMBER` | Your SendBlue phone number (E.164 format, e.g. `+1234567890`) |
| `RELAY_API_KEY` | Shared secret between relay and extension |
| `RELAY_BASE_URL` | Public URL of the relay (used for media/voice note URLs) |

## Managed alternative

Don't want to self-host? [textclaw.now](https://textclaw.now) offers a managed version — just install the extension, get an API key, and you're done. No server setup required.

## License

MIT
