# Input Channels -- How They Work & Setup

## How It Works (All Channels)

Every input channel follows the same two-output flow:

```mermaid
sequenceDiagram
    actor User
    participant Platform as Messaging Platform<br>(WhatsApp / Telegram / Slack / iMessage)
    participant Server as Cloud Server<br>(FastAPI)
    participant Pipeline as Pipeline<br>(Scrape → LLM → Posts)
    participant DB as SQLite
    participant Proxy as Local Auth Proxy

    User->>Platform: Sends a URL
    Platform->>Server: Webhook POST
    Server->>Server: Verify signature
    Server->>Pipeline: generate_posts_from_url(url)
    Pipeline->>Pipeline: Scrape → LLM → generate posts
    Pipeline-->>DB: Save posts (status: draft)
    Pipeline-->>Server: Return posts + post IDs

    Server->>Platform: Send preview with Publish / Cancel buttons
    Platform->>User: Sees formatted posts with action buttons

    alt Output Opt1 — Manual Share
        Note over User: User copies the text and<br>pastes it on LinkedIn / X themselves
    else Output Opt2 — Approve & Publish
        User->>Platform: Taps "Publish to LinkedIn"
        Platform->>Server: Callback with post_id
        Server->>Proxy: send_publish_request(post)
        Proxy->>Proxy: Decrypt OAuth tokens
        Proxy-->>Server: Published! (with URL)
        Server->>DB: Update status → published
        Server->>Platform: "Published! <link>"
        Platform->>User: Sees confirmation + live link
    end
```

### Two Ways to Use the System

1. **From the chat** — Send a URL in WhatsApp / Telegram / Slack / iMessage. The bot replies with post previews and action buttons. Tap **Publish** to post directly, or copy the text to share manually.

2. **From the dashboard** — Visit `/dashboard/` in your browser. Paste a URL, review the generated posts, edit if needed, and click Approve. The dashboard also shows post history, analytics, and settings.

Both paths save everything to the same database, so the dashboard always reflects what happened in the chat and vice versa.

---

## What the User Sees in Each Platform

### Telegram

The bot sends each post as a message with two inline buttons below it:

```
*LINKEDIN POST*

The future of AI just got a lot more personal...
#AI #GPT4o #OpenAI

[Publish to LinkedIn] [Cancel]
```

Tapping **Publish to LinkedIn** triggers a callback. The bot publishes via the local proxy, removes the buttons, and confirms:

```
Published to LinkedIn!
https://linkedin.com/feed/update/urn:li:activity:123456
```

### WhatsApp

The bot sends an interactive message with native WhatsApp buttons:

```
*LINKEDIN POST*

The future of AI just got a lot more personal...

[Publish LinkedIn]  [Cancel]
```

WhatsApp supports up to 3 reply buttons per message. Tapping a button sends a reply back to the webhook, triggering the publish flow.

### Slack

The bot sends a Block Kit message with styled action buttons:

```
┌─────────────────────────────────────┐
│  *LINKEDIN POST*                    │
│                                     │
│  The future of AI just got a lot    │
│  more personal...                   │
│                                     │
│  [Publish to LinkedIn] [Cancel]     │
└─────────────────────────────────────┘
```

Button presses go to a separate Slack interactivity endpoint (`POST /webhook/slack/actions`). The original message is updated to show the result.

### iMessage

The Apple Shortcut receives a JSON response with the posts and an `approve_url` for each:

```json
{
  "article_title": "Hello GPT-4o",
  "posts": [
    {
      "platform": "linkedin",
      "text": "The future of AI...",
      "post_id": 42,
      "approve_url": "/webhook/imessage/approve/42"
    }
  ]
}
```

A second Shortcut step can hit the `approve_url` to publish. Or the user copies the text manually.

---

## Dashboard — The Companion View

The web dashboard at `/dashboard/` gives the same capabilities in a browser:

- **Generate** — paste a URL, pick platforms, generate posts
- **Preview & Edit** — see the formatted post, edit text inline
- **Approve & Publish** — one click to publish via the local proxy
- **History** — see all posts (from chat AND dashboard) with filters
- **Analytics** — charts for posts per day, platform breakdown, success rate

Posts generated from any input channel automatically appear in the dashboard. You can approve a post that was generated in WhatsApp from the dashboard, or vice versa.

### Who Uses What

| User | Primary interface | Dashboard? |
|---|---|---|
| End user on the go | WhatsApp / Telegram on phone | Optional |
| Content manager | Dashboard in browser | Primary |
| Team in Slack | Slack channel | Views history in dashboard |
| iPhone power user | iMessage Shortcut | Optional |

---

## 1. Telegram (Easiest -- Start Here)

### Why Telegram First

- Free, no business account needed
- Instant bot creation (takes 30 seconds)
- Native inline keyboard buttons for approve/cancel
- Best for testing

### Architecture

```mermaid
flowchart LR
    User["User sends URL"] --> TG["Telegram"]
    TG -->|"POST /webhook/telegram"| Server["Server"]
    Server -->|"sendMessage + inline keyboard"| TG
    TG -->|"User taps Publish"| Server
    Server -->|"callback_query"| Server
    Server -->|"Publish via proxy"| Proxy["Local Proxy"]
    Proxy -->|"OAuth post"| Social["LinkedIn / X"]
    Server -->|"answerCallbackQuery + confirmation"| TG
    TG --> User
```

### Setup Steps

**Step 1: Create a bot**

1. Open Telegram, search for `@BotFather`
2. Send `/newbot`
3. Follow the prompts -- pick a name and username
4. BotFather gives you a token like `123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`

**Step 2: Configure .env**

```bash
TELEGRAM_BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
TELEGRAM_WEBHOOK_SECRET=any-random-string-you-choose
```

**Step 3: Expose your server**

For local development, use ngrok or cloudflared to get a public URL:

```bash
# Option A: ngrok
ngrok http 8000

# Option B: cloudflared (free, no account needed)
brew install cloudflared
cloudflared tunnel --url http://localhost:8000
```

You'll get a URL like `https://abc-xyz-123.trycloudflare.com`

**Step 4: Register the webhook with Telegram**

```bash
curl -X POST "https://api.telegram.org/bot<YOUR_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://your-domain.com/webhook/telegram",
    "secret_token": "any-random-string-you-choose"
  }'
```

**Step 5: Test it**

1. Open your bot in Telegram
2. Send any public URL (e.g. `https://openai.com/index/hello-gpt-4o/`)
3. Bot replies with LinkedIn + X posts, each with **Publish** and **Cancel** buttons
4. Tap **Publish to LinkedIn** — bot publishes and confirms with the live URL
5. Or tap **Cancel** — post is discarded

### What Happens Under the Hood

1. You send a URL to your Telegram bot
2. Telegram forwards the message to `POST /webhook/telegram`
3. Server verifies the secret token, extracts the URL
4. Pipeline scrapes the article, runs the LLM, generates posts
5. Posts are saved to the database (status: draft)
6. Server sends each post as a message with inline keyboard buttons
7. You tap "Publish to LinkedIn"
8. Telegram sends a `callback_query` to the same webhook
9. Server reads the post from DB, sends it to the local auth proxy
10. Proxy publishes to LinkedIn using your stored OAuth tokens
11. Server updates DB status to "published" and sends you a confirmation

---

## 2. WhatsApp (Meta Business API)

### Architecture

```mermaid
flowchart LR
    User["User sends URL"] --> Meta["Meta Cloud API"]
    Meta -->|"POST /webhook/whatsapp"| Server["Server"]
    Server -->|"Interactive message + buttons"| Meta
    Meta -->|"User taps Publish"| Server
    Server -->|"Publish via proxy"| Proxy["Local Proxy"]
    Server -->|"Confirmation text"| Meta
    Meta --> User
```

### Prerequisites

- A Meta Business account (free)
- A Meta App created at [developers.facebook.com](https://developers.facebook.com)
- WhatsApp Business API enabled on the app

### Setup Steps

**Step 1: Create Meta App**

1. Go to [developers.facebook.com/apps](https://developers.facebook.com/apps)
2. Click "Create App" → "Business" type
3. Add the "WhatsApp" product to your app
4. Go to WhatsApp → Getting Started
5. Note your **Phone Number ID** and **Temporary Access Token**

**Step 2: Configure .env**

```bash
WHATSAPP_PHONE_NUMBER_ID=123456789012345
WHATSAPP_ACCESS_TOKEN=EAAG...your-access-token
WHATSAPP_VERIFY_TOKEN=any-string-you-choose-for-verification
WHATSAPP_APP_SECRET=your-app-secret-from-meta-dashboard
```

The `APP_SECRET` is found in App Settings → Basic → App Secret. This is used to verify webhook signatures.

**Step 3: Register webhook**

1. In the Meta dashboard, go to WhatsApp → Configuration → Webhook
2. Set the Callback URL to `https://your-domain.com/webhook/whatsapp`
3. Set the Verify Token to the same `WHATSAPP_VERIFY_TOKEN` from your .env
4. Click "Verify and Save"
5. Subscribe to the `messages` webhook field

**Step 4: Test**

Send a URL to the WhatsApp test number. The bot responds with interactive messages containing **Publish** and **Cancel** buttons.

### Security

Every incoming webhook includes an `X-Hub-Signature-256` header. The server computes `HMAC-SHA256(app_secret, request_body)` and compares it in constant time.

---

## 3. Slack (Events API)

### Architecture

```mermaid
flowchart LR
    User["User posts URL<br>in Slack channel"] --> Slack["Slack"]
    Slack -->|"POST /webhook/slack"| Server["Server"]
    Server -->|"Block Kit + action buttons"| Slack
    Slack -->|"User clicks Publish"| SlackAction["POST /webhook/slack/actions"]
    SlackAction -->|"Publish via proxy"| Proxy["Local Proxy"]
    SlackAction -->|"Update message"| Slack
    Slack --> User
```

### Setup Steps

**Step 1: Create Slack App**

1. Go to [api.slack.com/apps](https://api.slack.com/apps)
2. Click "Create New App" → "From scratch"
3. Name it (e.g. "AI Post Agent") and pick your workspace

**Step 2: Configure permissions**

1. Go to OAuth & Permissions → Scopes → Bot Token Scopes
2. Add: `chat:write`, `chat:write.public`
3. Install the app to your workspace
4. Copy the **Bot User OAuth Token** (`xoxb-...`)

**Step 3: Enable Events API**

1. Go to Event Subscriptions → Enable Events
2. Set Request URL to `https://your-domain.com/webhook/slack`
3. Subscribe to bot events: `message.channels`, `message.groups`, `message.im`
4. Save changes

**Step 4: Enable Interactivity**

1. Go to Interactivity & Shortcuts → Enable
2. Set Request URL to `https://your-domain.com/webhook/slack/actions`
3. Save changes

This is the endpoint that receives button clicks.

**Step 5: Get signing secret**

Go to Basic Information → App Credentials → **Signing Secret**

**Step 6: Configure .env**

```bash
SLACK_BOT_TOKEN=xoxb-123456-abcdef
SLACK_SIGNING_SECRET=your-signing-secret
```

**Step 7: Invite the bot**

In Slack, invite the bot to a channel: `/invite @AI Post Agent`

**Step 8: Test**

Post a URL in the channel. The bot responds with Block Kit cards containing post previews and **Publish** / **Cancel** buttons.

### Security

Slack signs every request with HMAC-SHA256 using your signing secret. The server also checks the timestamp to prevent replay attacks (rejects requests older than 5 minutes).

---

## 4. iMessage (via Apple Shortcuts)

### Architecture

```mermaid
flowchart LR
    User["User shares URL<br>from Safari"] --> Shortcut["Apple Shortcut"]
    Shortcut -->|"POST /webhook/imessage"| Server["Server"]
    Server -->|"JSON with posts + approve_url"| Shortcut
    Shortcut --> User["Shows posts as notification"]
    User -->|"Taps Approve in Shortcut"| Shortcut2["Second Shortcut step"]
    Shortcut2 -->|"POST /webhook/imessage/approve/{id}"| Server
    Server -->|"Publishes via proxy"| Proxy["Local Proxy"]
    Server -->|"JSON confirmation"| Shortcut2
```

### Setup Steps

**Step 1: Configure .env**

```bash
PROXY_AUTH_TOKEN=a-secret-passphrase-for-imessage
```

**Step 2: Create the Apple Shortcut**

On your iPhone:

1. Open the **Shortcuts** app
2. Create a new shortcut
3. Add these actions:

   a. **Receive** input from Share Sheet (URLs only)
   b. **Get URLs from** Shortcut Input
   c. **Get Contents of URL** (POST request):
      - URL: `https://your-domain.com/webhook/imessage`
      - Method: POST
      - Headers: `Content-Type: application/json`
      - Body:
        ```json
        {
          "text": "<URL from step b>",
          "chat_id": "my-iphone",
          "secret": "a-secret-passphrase-for-imessage"
        }
        ```
   d. **Get Dictionary from** response
   e. **Show Result** — displays the generated posts
   f. **Choose from Menu** — "Publish" or "Skip"
   g. If **Publish**: **Get Contents of URL** (POST to the `approve_url` from the response)
   h. **Show Result** — shows confirmation

4. Name it "Generate Social Posts"
5. Enable "Show in Share Sheet" in shortcut settings

**Step 3: Test**

1. Open Safari, navigate to any article
2. Tap the Share button → "Generate Social Posts"
3. See the generated posts, choose "Publish" or "Skip"

---

## Webhook URL Summary

| Platform  | Webhook URL                              | Purpose | Verification |
| --------- | ---------------------------------------- | ------- | ------------ |
| Telegram  | `POST /webhook/telegram`                 | Messages + button callbacks | `X-Telegram-Bot-Api-Secret-Token` |
| WhatsApp  | `POST /webhook/whatsapp`                 | Messages + button replies | `X-Hub-Signature-256` HMAC |
| WhatsApp  | `GET  /webhook/whatsapp`                 | Verification challenge | Verify token |
| Slack     | `POST /webhook/slack`                    | Messages | `X-Slack-Signature` HMAC |
| Slack     | `POST /webhook/slack/actions`            | Button clicks | Slack payload signature |
| iMessage  | `POST /webhook/imessage`                 | Generate posts | Shared secret |
| iMessage  | `POST /webhook/imessage/approve/{id}`    | Publish a post | Shared secret |

---

## Testing Locally Without Platform Accounts

### Use the Dashboard

The easiest way: go to `http://localhost:8000/dashboard/` and use the "Generate Post from URL" form. Preview, edit, and approve posts -- all in the browser.

### Use the API

```bash
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://openai.com/index/hello-gpt-4o/"}'
```

### Simulate Telegram

```bash
curl -X POST http://localhost:8000/webhook/telegram \
  -H "Content-Type: application/json" \
  -H "X-Telegram-Bot-Api-Secret-Token: your-webhook-secret" \
  -d '{
    "message": {
      "message_id": 1,
      "from": {"id": 12345, "first_name": "Test"},
      "chat": {"id": 12345, "type": "private"},
      "date": 1700000000,
      "text": "https://openai.com/index/hello-gpt-4o/"
    }
  }'
```

### Simulate iMessage

```bash
curl -X POST http://localhost:8000/webhook/imessage \
  -H "Content-Type: application/json" \
  -d '{
    "text": "https://openai.com/index/hello-gpt-4o/",
    "chat_id": "test-user",
    "secret": "your-proxy-auth-token"
  }'
```

### Simulate Channel from Dashboard

Go to Settings → Input Channels → "Test: Simulate a channel message". Pick a platform, paste a URL, and click Simulate.
