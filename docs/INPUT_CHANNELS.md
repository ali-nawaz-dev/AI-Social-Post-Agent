# Input Channels -- How They Work & Setup

## How It Works (All Channels)

Every input channel follows the same flow:

```mermaid
sequenceDiagram
    actor User
    participant Platform as Messaging Platform<br>(WhatsApp / Telegram / Slack / iMessage)
    participant Server as Your Cloud Server<br>(FastAPI)
    participant Pipeline as Pipeline<br>(Scrape → LLM → Posts)
    participant DB as SQLite

    User->>Platform: Sends a message containing a URL
    Platform->>Server: Webhook POST to /webhook/{platform}
    Server->>Server: Verify webhook signature
    Server->>Server: Parse message → extract URL
    Server->>Pipeline: generate_posts_from_url(url)
    Pipeline->>Pipeline: Scrape article → run LLM → generate posts
    Pipeline-->>DB: Save posts to post_history
    Pipeline-->>Server: Return PostResult
    Server->>Platform: Send reply with generated posts
    Platform->>User: Receives formatted LinkedIn + X posts
```

The key piece: each platform sends incoming messages to a **webhook URL** on your server. You register that URL with the platform, and every time a user sends your bot a message, the platform forwards it to your server.

---

## 1. Telegram (Easiest -- Start Here)

### Why Telegram First

- Free, no business account needed
- Instant bot creation (takes 30 seconds)
- Easy webhook setup
- Best for testing

### Architecture

```mermaid
flowchart LR
    User["User sends URL<br>in Telegram chat"] --> TG["Telegram Servers"]
    TG -->|"POST /webhook/telegram<br>with message JSON"| Server["Your Server"]
    Server -->|"POST /sendMessage<br>with generated posts"| TG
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

Open your bot in Telegram, send any public URL (e.g. `https://openai.com/index/hello-gpt-4o/`), and you should get back LinkedIn and X posts within 10-15 seconds.

### What Happens Under the Hood

1. You send `https://openai.com/index/hello-gpt-4o/` to your Telegram bot
2. Telegram forwards the message as JSON to `POST /webhook/telegram`
3. Server verifies `X-Telegram-Bot-Api-Secret-Token` matches your secret
4. Server extracts the URL from the message text using regex
5. Pipeline scrapes the URL, runs the LLM, generates posts
6. Server calls Telegram's `sendMessage` API to send back the results
7. You see the LinkedIn + X posts in the chat

---

## 2. WhatsApp (Meta Business API)

### Architecture

```mermaid
flowchart LR
    User["User sends URL<br>on WhatsApp"] --> Meta["Meta Cloud API"]
    Meta -->|"POST /webhook/whatsapp<br>X-Hub-Signature-256 verified"| Server["Your Server"]
    Server -->|"POST /{phone_id}/messages<br>via Graph API"| Meta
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
4. Click "Verify and Save" -- Meta sends a GET request with a challenge, and your server responds
5. Subscribe to the `messages` webhook field

**Step 4: Test**

Send a URL to the WhatsApp test number from the Meta dashboard. The bot responds with generated posts.

### Security

Every incoming webhook includes an `X-Hub-Signature-256` header. The server computes `HMAC-SHA256(app_secret, request_body)` and compares it in constant time. Requests with invalid or missing signatures are rejected with 401.

---

## 3. Slack (Events API)

### Architecture

```mermaid
flowchart LR
    User["User sends URL<br>in Slack channel"] --> Slack["Slack Servers"]
    Slack -->|"POST /webhook/slack<br>X-Slack-Signature verified"| Server["Your Server"]
    Server -->|"POST chat.postMessage<br>with Block Kit cards"| Slack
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
3. Slack sends a challenge request -- your server handles this automatically
4. Subscribe to bot events: `message.channels`, `message.groups`, `message.im`
5. Save changes

**Step 4: Get signing secret**

Go to Basic Information → App Credentials → **Signing Secret**

**Step 5: Configure .env**

```bash
SLACK_BOT_TOKEN=xoxb-123456-abcdef
SLACK_SIGNING_SECRET=your-signing-secret
```

**Step 6: Invite the bot**

In Slack, invite the bot to a channel: `/invite @AI Post Agent`

**Step 7: Test**

Post a URL in the channel where the bot is invited. It responds with formatted Block Kit cards containing the generated posts.

### Security

Slack signs every request with HMAC-SHA256 using your signing secret. The server also checks the timestamp to prevent replay attacks (rejects requests older than 5 minutes).

---

## 4. iMessage (via Apple Shortcuts)

### Architecture

```mermaid
flowchart LR
    User["User copies a URL<br>on iPhone"] --> Shortcut["Apple Shortcut<br>on iPhone"]
    Shortcut -->|"POST /webhook/imessage<br>with JSON body"| Server["Your Server"]
    Server -->|"JSON response<br>with generated posts"| Shortcut
    Shortcut --> User["Shows result<br>as notification"]
```

Unlike the other platforms, Apple has **no official bot API** for iMessage. Instead, we use an Apple Shortcut that the user creates on their iPhone. When activated (via Share Sheet or manually), it sends the URL to your server and shows the response.

### Setup Steps

**Step 1: Configure .env**

```bash
PROXY_AUTH_TOKEN=a-secret-passphrase-for-imessage
```

This acts as the shared secret between your iPhone and the server.

**Step 2: Create the Apple Shortcut**

On your iPhone:

1. Open the **Shortcuts** app
2. Create a new shortcut
3. Add these actions in order:

   a. **Receive** input from Share Sheet (URLs only)
   b. **Get URLs from** Shortcut Input
   c. **Get Contents of URL** (POST request):
      - URL: `https://your-domain.com/webhook/imessage`
      - Method: POST
      - Headers: `Content-Type: application/json`
      - Body (JSON):
        ```json
        {
          "text": "<URL from step b>",
          "chat_id": "my-iphone",
          "secret": "a-secret-passphrase-for-imessage"
        }
        ```
   d. **Get Dictionary from** response
   e. **Show Result** (or **Show Notification**)

4. Name it "Generate Social Posts"
5. Enable "Show in Share Sheet" in shortcut settings

**Step 3: Test**

1. Open Safari, navigate to any article
2. Tap the Share button → "Generate Social Posts"
3. The shortcut sends the URL to your server, waits for the response, and displays the generated posts

### Security

The shortcut includes a `secret` field in the JSON body. The server compares it to `PROXY_AUTH_TOKEN`. Without the correct secret, the request is rejected.

---

## Webhook URL Summary

| Platform  | Webhook URL                              | Verification Method           |
| --------- | ---------------------------------------- | ----------------------------- |
| Telegram  | `POST /webhook/telegram`                 | `X-Telegram-Bot-Api-Secret-Token` header |
| WhatsApp  | `POST /webhook/whatsapp`                 | `X-Hub-Signature-256` HMAC-SHA256 |
| WhatsApp  | `GET  /webhook/whatsapp` (verification)  | Challenge-response with verify token |
| Slack     | `POST /webhook/slack`                    | `X-Slack-Signature` HMAC-SHA256 + timestamp |
| iMessage  | `POST /webhook/imessage`                 | Shared secret in JSON body    |

---

## Testing Locally Without Platform Accounts

You can simulate any webhook by sending a curl request:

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

### Use the Dashboard

The easiest way: go to `http://localhost:8000/dashboard/` and use the "Generate Post from URL" form. This bypasses messaging platforms entirely.

### Use the API

```bash
curl -X POST http://localhost:8000/test \
  -H "Content-Type: application/json" \
  -d '{"url": "https://openai.com/index/hello-gpt-4o/"}'
```
