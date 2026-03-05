# Local Testing Guide

Six ways to test the agent locally, ordered from simplest to most complete, plus the web dashboard.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Test 1: Unit Tests (no API keys needed)](#test-1-unit-tests-no-api-keys-needed)
3. [Test 2: CLI -- Single URL (needs LLM key)](#test-2-cli--single-url-needs-llm-key)
4. [Test 3: FastAPI Server + curl (no messaging platform needed)](#test-3-fastapi-server--curl-no-messaging-platform-needed)
5. [Test 4: Dashboard -- Browser-Based Workflow](#test-4-dashboard--browser-based-workflow)
6. [Test 5: Simulate Webhook Payloads](#test-5-simulate-webhook-payloads)
7. [Test 6: Full End-to-End with Telegram (including Approve/Publish)](#test-6-full-end-to-end-with-telegram-including-approvepublish)
8. [Test 7: Local Auth Proxy + Publishing](#test-7-local-auth-proxy--publishing)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

```bash
# 1. Clone and enter the project
cd "Whatsapp ai consultant"

# 2. Create virtual environment and install
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 3. Copy the env template
cp .env.example .env
```

---

## Test 1: Unit Tests (no API keys needed)

This runs all 23 tests. No API keys, no network calls, no configuration required.

```bash
source .venv/bin/activate
pytest tests/ -v
```

Expected output:

```
tests/test_gateway/test_slack.py::test_parse_slack_message PASSED
tests/test_gateway/test_slack.py::test_ignore_bot_messages PASSED
tests/test_gateway/test_slack.py::test_ignore_subtypes PASSED
tests/test_gateway/test_telegram.py::test_parse_message PASSED
tests/test_gateway/test_telegram.py::test_parse_message_no_text PASSED
tests/test_gateway/test_telegram.py::test_extract_url_from_message PASSED
tests/test_gateway/test_whatsapp.py::test_parse_whatsapp_message PASSED
tests/test_gateway/test_whatsapp.py::test_parse_whatsapp_non_text PASSED
tests/test_gateway/test_whatsapp.py::test_extract_url PASSED
tests/test_llm/test_base.py::test_render_linkedin_prompt PASSED
tests/test_llm/test_base.py::test_render_x_prompt PASSED
tests/test_llm/test_base.py::test_parse_simple_response PASSED
tests/test_llm/test_base.py::test_parse_thread_response PASSED
tests/test_processor/test_media_extractor.py::test_pick_best_image_prefers_og PASSED
tests/test_processor/test_media_extractor.py::test_pick_best_image_falls_back_to_first PASSED
tests/test_processor/test_media_extractor.py::test_pick_best_image_returns_none PASSED
tests/test_processor/test_media_extractor.py::test_get_all_images_deduplicates PASSED
tests/test_processor/test_scraper.py::test_extract_title PASSED
tests/test_processor/test_scraper.py::test_extract_title_fallback PASSED
tests/test_processor/test_scraper.py::test_extract_og_image PASSED
tests/test_processor/test_scraper.py::test_extract_images PASSED
tests/test_processor/test_scraper.py::test_scrape_url PASSED
tests/test_publisher/test_proxy_client.py::test_publish_no_proxy_url PASSED

23 passed
```

**What this validates:** message parsing for all 4 platforms, URL extraction, LLM prompt rendering, response parsing, media selection logic, and error handling.

---

## Test 2: CLI -- Single URL (needs LLM key)

The fastest way to see the full pipeline produce real output.

**Setup:** edit `.env` and add one LLM key:

```bash
# .env (minimum for CLI testing)
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-your-real-key-here
```

Or for Anthropic:

```bash
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-your-real-key-here
```

**Run:**

```bash
# Generate posts for both LinkedIn and X
generate-post "https://openai.com/index/hello-gpt-4o/"

# Only LinkedIn
generate-post "https://openai.com/index/hello-gpt-4o/" --platforms linkedin

# Only X
generate-post "https://openai.com/index/hello-gpt-4o/" --platforms x

# Verbose mode (shows scraping + LLM timing)
generate-post "https://openai.com/index/hello-gpt-4o/" -v
```

Expected output:

```
============================================================
Article: Hello GPT-4o
Source:  https://openai.com/index/hello-gpt-4o/
Image:   https://images.openai.com/blob/...
============================================================

--- LINKEDIN POST ---
The future of AI just got a lot more personal.

OpenAI's GPT-4o brings real-time voice, vision, and text ...
...

Hashtags: #AI #GPT4o #OpenAI

--- X POST ---
GPT-4o can see, hear, and talk -- in real time. ...

Hashtags: #GPT4o #AI
```

**What this validates:** the full pipeline end-to-end -- URL scraping, content extraction, LLM generation, prompt templates, and output formatting. No server, no webhook, no messaging platform.

---

## Test 3: FastAPI Server + curl (no messaging platform needed)

Start the server and hit it directly with curl. This tests the HTTP layer without needing Telegram/WhatsApp/Slack.

**Start the server:**

```bash
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Test health check (no keys needed):**

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

**Test the /test endpoint (needs LLM key in .env):**

```bash
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://openai.com/index/hello-gpt-4o/"}'
```

**Test with specific platforms:**

```bash
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://openai.com/index/hello-gpt-4o/", "platforms": ["linkedin"]}'
```

**View interactive API docs:**

Open [http://localhost:8000/docs](http://localhost:8000/docs) in your browser. FastAPI auto-generates a Swagger UI where you can try every endpoint interactively.

---

## Test 4: Dashboard -- Browser-Based Workflow

The dashboard gives you a full UI for generating, previewing, editing, approving, and tracking posts -- all in the browser.

### Step 1: Create an admin user

```bash
source .venv/bin/activate
python -m app.dashboard.auth
```

Follow the prompts to set email and password.

### Step 2: Start the server (if not already running)

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 3: Open the dashboard

Go to [http://localhost:8000/dashboard/](http://localhost:8000/dashboard/) and log in.

### What You Can Do

```mermaid
flowchart TD
    Login["Login at /dashboard/"] --> Home["Home — Stats + Generate Form"]
    Home -->|"Paste URL + pick platforms"| Generate["Generate posts"]
    Generate --> Preview["Preview page — see formatted post"]
    Preview -->|"Edit text inline"| Preview
    Preview -->|"Click Approve"| Publish["Published via local proxy"]
    Preview -->|"Click Cancel"| Cancel["Post discarded"]

    Home --> History["History — all posts with filters"]
    Home --> Analytics["Analytics — charts & breakdowns"]
    Home --> Settings["Settings — channels + LLM config"]
    Home --> Audit["Audit Log — all system actions"]
```

**Generate a post:**
1. On the Home page, paste a URL in the input field
2. Check the platforms you want (LinkedIn, X, or both)
3. Click "Generate"
4. The result appears below with a preview of each post

**Preview and approve:**
1. Click on any post in History (or from the generate result)
2. The Preview page shows the post formatted for its platform
3. Edit the text inline if needed
4. Click **Approve** to publish or **Cancel** to discard

**Monitor activity:**
- **History** — searchable, filterable table of all posts from all input channels
- **Analytics** — posts per day, platform breakdown, status distribution, top domains
- **Audit Log** — every action (generate, approve, cancel, publish) with timestamps

**Settings page:**
- Shows LLM provider status (which model is active, whether the key is set)
- Lists all input channels with setup status (configured / not configured)
- Displays webhook URLs for each platform
- Channel simulator for testing without real platform accounts

### Dashboard + Chat Working Together

Posts generated from **any** input channel (WhatsApp, Telegram, Slack, iMessage, or the dashboard itself) all flow into the same database. This means:

- A post generated via Telegram shows up in the dashboard History
- You can approve a WhatsApp-generated post from the dashboard
- Analytics reflect activity across all channels
- The audit log tracks everything regardless of source

---

## Test 5: Simulate Webhook Payloads

Send fake Telegram/WhatsApp/Slack payloads directly to the webhook endpoints using curl. This tests the full gateway parsing, pipeline, and interactive button flow.

**Simulate a Telegram message:**

```bash
curl -X POST http://localhost:8000/webhook/telegram \
  -H "Content-Type: application/json" \
  -d '{
    "update_id": 123456,
    "message": {
      "message_id": 1,
      "from": {"id": 111, "first_name": "Test"},
      "chat": {"id": 222, "type": "private"},
      "date": 1700000000,
      "text": "https://openai.com/index/hello-gpt-4o/"
    }
  }'
```

Note: with no `TELEGRAM_WEBHOOK_SECRET` set in `.env`, signature verification is skipped -- so this works locally. The bot will try to reply via the Telegram API (which will fail if `TELEGRAM_BOT_TOKEN` is not set), but the pipeline still runs, posts are saved to the DB, and you can see them in the dashboard.

**Simulate a Telegram button press (approve):**

```bash
curl -X POST http://localhost:8000/webhook/telegram \
  -H "Content-Type: application/json" \
  -d '{
    "callback_query": {
      "id": "cb-123",
      "from": {"id": 111, "first_name": "Test"},
      "message": {
        "message_id": 5,
        "chat": {"id": 222, "type": "private"}
      },
      "data": "publish:1"
    }
  }'
```

This simulates a user tapping "Publish" for post ID 1.

**Simulate a WhatsApp message:**

```bash
curl -X POST http://localhost:8000/webhook/whatsapp \
  -H "Content-Type: application/json" \
  -d '{
    "entry": [{
      "changes": [{
        "value": {
          "messages": [{
            "from": "1234567890",
            "type": "text",
            "text": {"body": "https://openai.com/index/hello-gpt-4o/"},
            "timestamp": "1700000000"
          }]
        }
      }]
    }]
  }'
```

**Simulate a Slack message:**

```bash
curl -X POST http://localhost:8000/webhook/slack \
  -H "Content-Type: application/json" \
  -d '{
    "event": {
      "type": "message",
      "user": "U123",
      "text": "https://openai.com/index/hello-gpt-4o/",
      "channel": "C456",
      "ts": "1700000000.000000"
    }
  }'
```

**Simulate from Dashboard:** Go to Settings → "Test: Simulate a channel message".

**What to look for:** watch the terminal running `uvicorn` -- you'll see the scraping, LLM generation, and reply attempt logs in real time. Check the dashboard History page to see the posts appear.

---

## Test 6: Full End-to-End with Telegram (including Approve/Publish)

The cheapest way to test the complete flow with a real messaging platform, including the interactive approve/publish buttons.

### Step 1: Create a Telegram bot

1. Open Telegram, search for **@BotFather**
2. Send `/newbot`
3. Choose a name and username
4. Copy the bot token (looks like `123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`)

### Step 2: Configure .env

```bash
# .env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-your-key
TELEGRAM_BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
```

### Step 3: Start the server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 4: Expose with a tunnel

You need a public URL for Telegram to send webhooks to. Pick one:

**Option A -- Cloudflare (recommended, free):**

```bash
# Install: brew install cloudflare/cloudflare/cloudflared
cloudflared tunnel --url http://localhost:8000
# Outputs something like: https://random-words.trycloudflare.com
```

**Option B -- ngrok (free tier):**

```bash
# Install: brew install ngrok
ngrok http 8000
# Outputs something like: https://abc123.ngrok-free.app
```

### Step 5: Register the webhook

```bash
BOT_TOKEN="your-bot-token"
TUNNEL_URL="https://random-words.trycloudflare.com"

curl -X POST "https://api.telegram.org/bot$BOT_TOKEN/setWebhook" \
  -H "Content-Type: application/json" \
  -d "{\"url\": \"$TUNNEL_URL/webhook/telegram\"}"
```

Expected response: `{"ok":true,"result":true,"description":"Webhook was set"}`

### Step 6: Test generation

Open Telegram, find your bot, and send it a URL:

```
https://openai.com/index/hello-gpt-4o/
```

The bot replies with formatted LinkedIn and X posts. Each post has **Publish to LinkedIn** / **Publish to X** and **Cancel** buttons below it.

### Step 7: Test approve/publish

If the local auth proxy is running and you have LinkedIn/X tokens configured (see Test 7 below), tap **Publish to LinkedIn**. The bot will:

1. Send the post to the local proxy
2. Proxy publishes to LinkedIn using your OAuth tokens
3. Bot confirms with the live URL
4. Buttons are removed from the message

If the proxy is not running, you'll get an error message telling you the proxy is unreachable.

### Step 8: Check the dashboard

Open `http://localhost:8000/dashboard/` and verify:

- The posts appear in History
- Status shows "published" or "cancelled"
- Analytics charts reflect the activity

### Cleanup

Remove the webhook when done:

```bash
curl "https://api.telegram.org/bot$BOT_TOKEN/deleteWebhook"
```

---

## Test 7: Local Auth Proxy + Publishing

Test the full Output Opt2 flow (auto-publish to LinkedIn/X) from both chat and dashboard.

### Step 1: Configure the proxy

```bash
cp proxy/.env.proxy.example proxy/.env.proxy
```

Edit `proxy/.env.proxy`:

```bash
AUTH_TOKEN=test-secret-123
ENCRYPTION_PASSPHRASE=my-strong-local-passphrase
PROXY_PORT=9999
```

### Step 2: Start the proxy

```bash
cd proxy
python main.py
# -> INFO: Uvicorn running on http://0.0.0.0:9999
```

### Step 3: Test the proxy health

```bash
curl http://localhost:9999/health
# {"status":"ok","authenticated_platforms":[]}
```

### Step 4: Test the publish endpoint (will fail without OAuth -- that's expected)

```bash
curl -X POST http://localhost:9999/publish \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer test-secret-123" \
  -d '{
    "request_id": "test-001",
    "platform": "linkedin",
    "text": "Test post from the AI Social Post Agent!",
    "hashtags": ["#test", "#ai"],
    "is_thread": false,
    "thread_parts": []
  }'
```

Expected: a response with `"success": false` and an error about no OAuth tokens (because you haven't authenticated yet). This confirms the proxy is running, auth works, and the publish flow is wired up.

### Step 5: Test auth rejection

```bash
curl -X POST http://localhost:9999/publish \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer wrong-token" \
  -d '{"platform": "linkedin", "text": "test"}'
# -> 401 Unauthorized
```

### Step 6: Authenticate with LinkedIn/X (when ready)

Open in your browser:

- `http://localhost:9999/oauth/linkedin` -- click to authenticate
- `http://localhost:9999/oauth/twitter` -- click to authenticate

After authenticating, check:

```bash
curl http://localhost:9999/health
# {"status":"ok","authenticated_platforms":["linkedin","twitter"]}
```

### Step 7: Publish from chat or dashboard

Now you can test the full publish flow:

- **From Telegram:** Send a URL, get previews with buttons, tap **Publish**
- **From WhatsApp:** Same flow with native WhatsApp buttons
- **From Slack:** Same flow with Block Kit action buttons
- **From Dashboard:** Generate a post, click Preview, click **Approve**

All paths go through the same proxy.

### Step 8: View audit log

```bash
curl http://localhost:9999/audit
# Returns last 100 publish actions
```

Or check the dashboard Audit Log page at `/dashboard/audit`.

---

## Troubleshooting

### "Module not found" errors

Make sure you're in the virtual environment and installed in editable mode:

```bash
source .venv/bin/activate
pip install -e ".[dev]"
```

### CLI says "Pipeline failed"

Check that your `.env` has a valid LLM key:

```bash
# Quick check -- does the key load?
source .venv/bin/activate
python -c "from app.config import settings; print('Provider:', settings.llm_provider); print('Key set:', bool(settings.openai_api_key or settings.anthropic_api_key))"
```

### Scraping fails for a URL

Some sites block automated requests. Try a different URL, or test with verbose mode to see the exact error:

```bash
generate-post "https://en.wikipedia.org/wiki/Artificial_intelligence" -v
```

### Telegram bot doesn't reply

1. Check the uvicorn terminal for errors
2. Verify the webhook is set: `curl "https://api.telegram.org/bot$BOT_TOKEN/getWebhookInfo"`
3. Make sure the tunnel is still running
4. Check that `TELEGRAM_BOT_TOKEN` is in `.env`

### Publish button says "proxy unreachable"

1. Make sure the local proxy is running on port 9999
2. Check that `PROXY_URL=http://localhost:9999` is in your `.env`
3. Check that `PROXY_AUTH_TOKEN` in `.env` matches `AUTH_TOKEN` in `proxy/.env.proxy`

### Dashboard shows "Login required"

Create an admin user first:

```bash
python -m app.dashboard.auth
```

Then log in at `/dashboard/login`.

### Proxy returns 401

The `Authorization` header must be exactly `Bearer {your-token}`. Check that `AUTH_TOKEN` in `proxy/.env.proxy` matches what you send.

### Rate limited (429)

The server allows 30 requests per minute per IP. Wait 60 seconds or restart the server (resets the in-memory counter).
