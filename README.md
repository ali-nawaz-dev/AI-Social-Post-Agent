# AI Social Post Agent

Generate platform-specific social media posts (LinkedIn, X/Twitter) from any public URL — delivered through WhatsApp, Telegram, Slack, or iMessage.

## Architecture

The system uses a **split trust boundary** design for security:

- **Cloud service** (FastAPI) handles message routing, URL scraping, LLM content generation, and image processing
- **Local auth proxy** (runs on your machine) holds OAuth tokens for LinkedIn/X in an encrypted SQLite database, connected via Cloudflare Tunnel

Your social media credentials never leave your machine.

```
┌─────────────────────┐     ┌─────────────────────────────┐     ┌──────────────────┐
│  Messaging Platform │────▶│  Cloud Service (FastAPI)     │────▶│  Local Auth Proxy │
│  WhatsApp/Telegram/ │     │  - URL Scraper               │     │  - Encrypted      │
│  Slack/iMessage     │◀────│  - LLM Engine (OpenAI/Claude)│◀────│    Token Store    │
│                     │     │  - Image Gen (DALL-E/Stable)  │     │  - OAuth Flows    │
└─────────────────────┘     │  - Rate Limiting             │     │  - Social Posting  │
                            └─────────────────────────────┘     └──────────────────┘
                                    │  Cloudflare Tunnel  │
                                    └─────────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.11+
- API keys for OpenAI and/or Anthropic
- Bot tokens for your messaging platforms

### 1. Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your API keys and bot tokens
```

### 3. CLI Usage (no messaging platform needed)

```bash
generate-post "https://example.com/some-article"
generate-post "https://example.com/article" --platforms linkedin x -v
```

### 4. Run the Cloud Service

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Or with Docker:

```bash
docker compose up --build
```

### 5. Set Up Messaging Webhooks

Point your messaging platform's webhook to your server:

| Platform  | Webhook URL                    |
|-----------|-------------------------------|
| Telegram  | `https://your-domain/webhook/telegram`  |
| WhatsApp  | `https://your-domain/webhook/whatsapp`  |
| Slack     | `https://your-domain/webhook/slack`     |
| iMessage  | `https://your-domain/webhook/imessage`  |

### 6. Run the Local Auth Proxy (for auto-publishing)

```bash
cp proxy/.env.proxy.example proxy/.env.proxy
# Edit proxy/.env.proxy with your OAuth credentials

cd proxy
python main.py
```

Then start a Cloudflare Tunnel:

```bash
cloudflared tunnel --url http://localhost:9999
```

### 7. Authenticate with Social Platforms

Open in your browser:
- LinkedIn: `http://localhost:9999/oauth/linkedin`
- X/Twitter: `http://localhost:9999/oauth/twitter`

## How It Works

1. **Send a URL** to the bot via any supported messaging platform
2. **The agent scrapes the article** — extracts title, content, images, metadata
3. **LLM generates posts** — tailored for LinkedIn (professional tone, ~1300 chars) and X (punchy, 280 chars or thread)
4. **Images are extracted** from the article (OG image) or optionally **generated with AI** (DALL-E 3 or Stability AI)
5. **Output Option 1**: Posts are sent back to you in the chat for manual sharing
6. **Output Option 2**: If authenticated, posts are sent to the local proxy which publishes on your behalf after approval

## Project Structure

```
├── app/                    # Cloud service
│   ├── main.py             # FastAPI entrypoint
│   ├── config.py           # Environment settings
│   ├── pipeline.py         # URL → Posts orchestration
│   ├── cli.py              # CLI entrypoint
│   ├── middleware.py        # Rate limiting, request logging
│   ├── gateway/            # Messaging platform integrations
│   │   ├── base.py         # Abstract messenger interface
│   │   ├── telegram.py
│   │   ├── whatsapp.py
│   │   ├── slack.py
│   │   └── imessage.py
│   ├── processor/          # URL content extraction
│   │   ├── scraper.py      # trafilatura + BeautifulSoup
│   │   └── media_extractor.py
│   ├── llm/                # LLM providers + prompt templates
│   │   ├── base.py
│   │   ├── openai_provider.py
│   │   ├── anthropic_provider.py
│   │   ├── factory.py
│   │   └── prompts/        # Jinja2 templates
│   ├── media/              # Image generation + optimization
│   │   ├── generator.py    # DALL-E 3 / Stability AI
│   │   └── optimizer.py    # Platform-specific resizing
│   ├── publisher/
│   │   └── proxy_client.py # Cloud → proxy communication
│   └── models/             # Pydantic data models
├── proxy/                  # Local auth proxy (runs on your machine)
│   ├── main.py             # FastAPI proxy server
│   ├── config.py
│   ├── store.py            # Fernet-encrypted SQLite token store
│   ├── tunnel.py           # Cloudflare Tunnel helper
│   ├── oauth/              # OAuth2 flows
│   │   ├── linkedin.py
│   │   └── twitter.py
│   └── publisher/          # Social platform posting APIs
│       ├── linkedin.py
│       └── twitter.py
└── tests/                  # 23 tests covering all components
```

## Security

- **OAuth tokens** for LinkedIn and X are stored only on your machine in a Fernet-encrypted SQLite database
- **Webhook signatures** are validated for WhatsApp (HMAC-SHA256), Telegram (secret token), and Slack (v0 signing)
- **Rate limiting** (30 requests/min per IP) protects the cloud service
- **Cloudflare Tunnel** provides zero-trust connectivity between cloud and local proxy
- **Audit logging** records every publish action on the proxy

## Testing

```bash
pytest tests/ -v
```

## Environment Variables

See [`.env.example`](.env.example) for the cloud service and [`proxy/.env.proxy.example`](proxy/.env.proxy.example) for the local proxy.

Key variables:

| Variable | Description |
|----------|-------------|
| `LLM_PROVIDER` | `openai` or `anthropic` |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `IMAGE_PROVIDER` | `openai` (DALL-E) or `stability` |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token from @BotFather |
| `PROXY_BASE_URL` | Cloudflare Tunnel URL for the local proxy |
| `PROXY_AUTH_TOKEN` | Shared secret between cloud and proxy |
