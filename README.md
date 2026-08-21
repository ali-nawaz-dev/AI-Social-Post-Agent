# AI Social Post Agent

Generate platform-specific social media posts (LinkedIn, X/Twitter) from any public URL — delivered through WhatsApp, Telegram, Slack, or iMessage. Includes a web dashboard for generation, preview, approval, and analytics.

## Features

- **Multi-channel input** — drop a URL in WhatsApp, Telegram, Slack, iMessage, or the web dashboard
- **Intelligent post generation** — LLM-powered content tailored per platform (professional for LinkedIn, punchy for X)
- **4 content formats** — Text Only, Text + Image, Text + Video, Carousel Slides
- **Smart model selection** — auto-picks the best LLM for each format, or choose manually from a catalog
- **Interactive publishing** — approve and publish directly from chat (inline buttons) or the dashboard
- **Web dashboard** — generate, preview, approve, track history, view analytics, and manage settings
- **Split trust boundary** — social media credentials never leave your machine
- **Slide generation** — Pillow-based carousel images with structured titles and bullet points
- **Video extraction** — detects og:video, `<video>` tags, and YouTube/Vimeo embeds

## Architecture

```
┌─────────────────────┐     ┌──────────────────────────────┐     ┌──────────────────┐
│  Input Channels      │────▶│  Cloud Service (FastAPI)      │────▶│  Local Auth Proxy │
│  WhatsApp / Telegram │     │  - URL Scraper                │     │  - Encrypted      │
│  Slack / iMessage    │◀────│  - LLM Engine (OpenAI/Claude) │◀────│    Token Store    │
│  Web Dashboard       │     │  - Media Engine (Images/Slides)│     │  - OAuth Flows    │
└─────────────────────┘     │  - Model Selector             │     │  - Social Posting  │
                            │  - Dashboard (Tailwind/HTMX)  │     └──────────────────┘
                            └──────────────────────────────┘
                                    │  Cloudflare Tunnel  │
                                    └─────────────────────┘
```

**Cloud service** handles message routing, URL scraping, LLM content generation, media processing, and the dashboard.

**Local auth proxy** runs on your machine and holds OAuth tokens for LinkedIn/X in a Fernet-encrypted SQLite database, connected via Cloudflare Tunnel.

## Quick Start

### Prerequisites

- Python 3.11+
- An API key for OpenAI and/or Anthropic

### 1. Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your API keys
```

### 3. Run the Server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 4. Open the Dashboard

Create an admin user, then log in:

```bash
python -m app.dashboard.auth
```

Open [http://localhost:8000/dashboard/](http://localhost:8000/dashboard/) in your browser.

### 5. CLI Usage

No server or messaging platform needed:

```bash
# Basic — generates for both LinkedIn and X
generate-post "https://example.com/article"

# Specific platform, specific format
generate-post "https://example.com/article" --platforms linkedin --format slides

# Override the auto-selected model
generate-post "https://example.com/article" --format text_only --model gpt-4o-mini
```

### 6. Test via API

```bash
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/article", "content_format": "text_image"}'
```

With a manual model override:

```bash
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/article", "content_format": "slides", "model_override": "gpt-4o"}'
```

## Content Formats

| Format | Description | Auto Model (OpenAI) | Auto Model (Anthropic) |
|--------|-------------|---------------------|------------------------|
| `text_only` | Plain text post, no media | gpt-4o-mini | claude-haiku-3 |
| `text_image` | Text + article or AI-generated image | gpt-4o | claude-sonnet-4 |
| `text_video` | Text + extracted video (falls back to image if none found) | gpt-4o | claude-sonnet-4 |
| `slides` | Carousel — structured slides with titles and bullets, rendered as images | gpt-4o | claude-sonnet-4 |

The system auto-selects the best model for each format to balance cost and quality. You can override this from the dashboard (model picker) or CLI (`--model` flag).

## Dashboard

The web dashboard at `/dashboard/` provides:

- **Home** — stats overview, quick-generate form with format and model selectors
- **History** — searchable post history with format badges and status
- **Preview** — full post preview with approve/publish actions
- **Analytics** — generation trends and platform breakdown
- **Settings** — input channel setup guides, webhook simulator
- **Audit Log** — every action recorded with timestamps

### Model Selection in Dashboard

When generating a post, you can:

1. **Auto (recommended)** — the system picks the optimal model based on your content format, showing the model name and reason
2. **Choose manually** — browse available models by tier (economy / fast / standard / premium), each with a description

## Messaging Platforms

### Webhook URLs

| Platform | Webhook URL |
|----------|------------|
| Telegram | `https://your-domain/webhook/telegram` |
| WhatsApp | `https://your-domain/webhook/whatsapp` |
| Slack | `https://your-domain/webhook/slack` |
| iMessage | `https://your-domain/webhook/imessage` |

### Interactive Flow

1. User sends a URL in chat
2. Bot scrapes and generates posts
3. Bot sends back a preview with **Approve / Edit / Cancel** buttons
4. On approval, the post is published via the local auth proxy

Supported interactive features: Telegram inline keyboards, WhatsApp interactive buttons, Slack Block Kit actions.

See [docs/INPUT_CHANNELS.md](docs/INPUT_CHANNELS.md) for detailed setup per platform.

## Local Auth Proxy (for Auto-Publishing)

```bash
cp proxy/.env.proxy.example proxy/.env.proxy
# Edit proxy/.env.proxy with your OAuth credentials

cd proxy
python main.py
```

Start a Cloudflare Tunnel:

```bash
cloudflared tunnel --url http://localhost:9999
```

Authenticate with social platforms:

- LinkedIn: `http://localhost:9999/oauth/linkedin`
- X/Twitter: `http://localhost:9999/oauth/twitter`

## Project Structure

```
├── app/                        # Cloud service
│   ├── main.py                 # FastAPI entrypoint + /test endpoint
│   ├── config.py               # Environment settings (Pydantic)
│   ├── pipeline.py             # URL → Posts orchestration
│   ├── cli.py                  # CLI entrypoint
│   ├── db.py                   # SQLite persistence (aiosqlite)
│   ├── middleware.py            # Rate limiting, request logging
│   ├── gateway/                # Messaging platform integrations
│   │   ├── base.py             # Abstract messenger interface
│   │   ├── router.py           # Webhook routing
│   │   ├── telegram.py         # Telegram Bot API
│   │   ├── whatsapp.py         # Meta Cloud API
│   │   ├── slack.py            # Slack Events API
│   │   └── imessage.py         # Apple Shortcuts bridge
│   ├── processor/              # URL content extraction
│   │   ├── scraper.py          # trafilatura + httpx + fallback
│   │   └── media_extractor.py  # OG image / best image picker
│   ├── llm/                    # LLM providers + prompt templates
│   │   ├── base.py             # Abstract provider + prompt rendering
│   │   ├── openai_provider.py  # OpenAI (GPT-4o family)
│   │   ├── anthropic_provider.py # Anthropic (Claude family)
│   │   ├── factory.py          # Provider instantiation
│   │   ├── model_selector.py   # Intelligent model selection + catalog
│   │   └── prompts/            # Jinja2 templates per platform+format
│   ├── media/                  # Media generation
│   │   ├── generator.py        # DALL-E 3 / Stability AI images
│   │   ├── optimizer.py        # Platform-specific resizing
│   │   └── slides.py           # Pillow-based carousel image renderer
│   ├── dashboard/              # Web dashboard
│   │   ├── routes.py           # Page routes (Jinja2 + HTMX)
│   │   ├── auth.py             # Login, bcrypt, signed cookies
│   │   └── templates/          # 10 Tailwind CSS + Alpine.js templates
│   ├── publisher/
│   │   └── proxy_client.py     # Cloud → local proxy communication
│   └── models/                 # Pydantic data models
│       ├── post.py             # GeneratedPost, PostResult, ContentFormat
│       ├── message.py          # IncomingMessage, ArticleContent
│       └── publish.py          # PublishRequest, PublishResult
├── proxy/                      # Local auth proxy (your machine)
│   ├── main.py                 # FastAPI proxy server
│   ├── config.py
│   ├── store.py                # Fernet-encrypted SQLite token store
│   ├── tunnel.py               # Cloudflare Tunnel helper
│   ├── oauth/                  # OAuth2 flows
│   │   ├── linkedin.py         # LinkedIn OAuth2
│   │   └── twitter.py          # X/Twitter OAuth2 PKCE
│   └── publisher/              # Social platform posting APIs
│       ├── linkedin.py
│       └── twitter.py
├── docs/                       # Documentation
│   ├── INPUT_CHANNELS.md       # Platform setup + interactive flow
│   ├── LOCAL_TESTING.md        # End-to-end testing guide
│   ├── SECURITY.md             # Security architecture
│   └── DEPLOY_AWS_LAMBDA.md    # AWS Lambda deployment + diagrams
└── tests/
```

## Security

- **OAuth tokens** stored only on your machine in a Fernet-encrypted (AES-128-CBC + HMAC) SQLite database
- **Webhook signatures** validated per platform — HMAC-SHA256 (WhatsApp), secret token (Telegram), v0 signing (Slack)
- **Rate limiting** — 30 requests/min per IP
- **Cloudflare Tunnel** — zero-trust, outbound-only connection between cloud and local proxy
- **Bearer token auth** between cloud service and proxy
- **No credentials in the cloud** — social platform keys never leave your machine

See [docs/SECURITY.md](docs/SECURITY.md) for the full security architecture.

## Deployment

The cloud service is designed for AWS Lambda with API Gateway:

- Container image deployed to Amazon ECR
- API Gateway (HTTP API) as the public endpoint
- AWS Secrets Manager for API keys (KMS-encrypted)
- S3 for media cache
- CloudWatch for monitoring + SNS alarms
- GitHub Actions CI/CD

See [docs/DEPLOY_AWS_LAMBDA.md](docs/DEPLOY_AWS_LAMBDA.md) for step-by-step instructions and architecture diagrams.

## Testing

```bash
# Unit tests
pytest tests/ -v

# CLI quick test
generate-post "https://example.com/article" --format text_only

# API test
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/article"}'

# Dashboard test
python -m app.dashboard.auth   # create admin
# Open http://localhost:8000/dashboard/
```

See [docs/LOCAL_TESTING.md](docs/LOCAL_TESTING.md) for full end-to-end testing scenarios.

## Environment Variables

See [`.env.example`](.env.example) for the cloud service and [`proxy/.env.proxy.example`](proxy/.env.proxy.example) for the local proxy.

| Variable | Description |
|----------|-------------|
| `LLM_PROVIDER` | `openai` or `anthropic` |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `OPENAI_MODEL` | Default OpenAI model (default: `gpt-4o`) |
| `ANTHROPIC_MODEL` | Default Anthropic model (default: `claude-sonnet-4-20250514`) |
| `OPENAI_MODEL_TEXT_ONLY` | Override model for text-only format |
| `OPENAI_MODEL_SLIDES` | Override model for slides format |
| `IMAGE_PROVIDER` | `openai` (DALL-E) or `stability` |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token from @BotFather |
| `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp Cloud API phone number ID |
| `SLACK_BOT_TOKEN` | Slack bot token |
| `PROXY_BASE_URL` | Cloudflare Tunnel URL for the local proxy |
| `PROXY_AUTH_TOKEN` | Shared secret between cloud and proxy |
| `DASHBOARD_SECRET_KEY` | Secret key for dashboard session cookies |

## Documentation

| Document | Description |
|----------|-------------|
| [INPUT_CHANNELS.md](docs/INPUT_CHANNELS.md) | Platform setup, interactive flow, webhook configuration |
| [LOCAL_TESTING.md](docs/LOCAL_TESTING.md) | End-to-end local testing guide |
| [SECURITY.md](docs/SECURITY.md) | Security architecture and threat model |
| [DEPLOY_AWS_LAMBDA.md](docs/DEPLOY_AWS_LAMBDA.md) | AWS Lambda deployment with architecture diagrams |
