# Security Architecture -- AI Social Post Agent

This document explains how every secret, credential, and user identity is protected across the system. The architecture was designed around one constraint: **your social media credentials never leave your physical machine**.

---

## Table of Contents

1. [Core Principle: Split Trust Boundaries](#core-principle-split-trust-boundaries)
2. [Trust Zone Map](#trust-zone-map)
3. [Threat Model](#threat-model)
4. [Layer-by-Layer Protections](#layer-by-layer-protections)
   - [A. Webhook Signature Verification](#a-webhook-signature-verification)
   - [B. Secrets at Rest in AWS](#b-secrets-at-rest-in-aws)
   - [C. OAuth Tokens on Your Machine](#c-oauth-tokens-on-your-machine)
   - [D. Cloud-to-Proxy Tunnel](#d-cloud-to-proxy-tunnel)
   - [E. Rate Limiting and Abuse Prevention](#e-rate-limiting-and-abuse-prevention)
   - [F. Audit Trail](#f-audit-trail)
5. [Data Flow: What Travels Where](#data-flow-what-travels-where)
6. [Breach Impact Analysis](#breach-impact-analysis)
7. [Secret Inventory](#secret-inventory)
8. [Hardening Checklist](#hardening-checklist)

---

## Core Principle: Split Trust Boundaries

The system separates into two isolated trust zones with a single, authenticated, encrypted channel between them. The cloud handles computation (scraping, LLM calls, formatting). Your machine handles identity (OAuth tokens for LinkedIn and X).

```mermaid
flowchart TB
    subgraph zoneA ["Trust Zone A -- AWS Cloud"]
        direction TB
        APIGW["API Gateway\nTLS 1.3 termination"]
        Lambda["Lambda Function\nEphemeral container"]
        SM["Secrets Manager\nAES-256 via KMS"]
        CW["CloudWatch\nEncrypted logs"]
        S3["S3\nSSE-S3 encryption"]

        APIGW -->|"Proxy event"| Lambda
        SM -.->|"IAM-scoped read"| Lambda
        Lambda -->|"Structured logs"| CW
        Lambda -->|"Generated images"| S3
    end

    subgraph transit ["Encrypted Transit"]
        CF["Cloudflare Tunnel\nZero-trust\nOutbound-only\nNo open ports"]
    end

    subgraph zoneB ["Trust Zone B -- Your Machine"]
        direction TB
        Proxy["Auth Proxy :9999\nBearer token gate"]
        DB["tokens.db\nFernet-encrypted SQLite"]
        Audit["Local audit log\nEvery publish recorded"]

        DB -.->|"Decrypt at call time"| Proxy
        Proxy --> Audit
    end

    Lambda -->|"PublishRequest\n(text + image only,\nnever tokens)"| CF
    CF -->|"Encrypted pipe"| Proxy
```

**What this means in practice:** if an attacker fully compromises the AWS account, they get LLM API keys and messaging bot tokens -- but they **cannot** post to your LinkedIn or X because those OAuth tokens exist only on your machine, encrypted with a passphrase only you know.

---

## Trust Zone Map

```mermaid
flowchart LR
    subgraph zoneASecrets ["Zone A Secrets (AWS Secrets Manager)"]
        K1["OpenAI API key"]
        K2["Anthropic API key"]
        K3["Telegram bot token"]
        K4["WhatsApp access token"]
        K5["WhatsApp app secret"]
        K6["Slack bot token"]
        K7["Slack signing secret"]
        K8["Proxy shared auth token"]
    end

    subgraph zoneBSecrets ["Zone B Secrets (Your Machine -- Encrypted SQLite)"]
        K9["LinkedIn access token"]
        K10["LinkedIn refresh token"]
        K11["X/Twitter access token"]
        K12["X/Twitter refresh token"]
        K13["Encryption passphrase\n(in your head / password manager)"]
    end

    subgraph neverStored ["Never Stored Anywhere"]
        K14["LinkedIn password"]
        K15["X/Twitter password"]
        K16["User message content\n(processed in memory, discarded)"]
    end
```

The hard rule: nothing from Zone B ever appears in Zone A. The cloud sends structured publish requests (post text and image URL) through the tunnel. It never asks for, receives, or logs OAuth tokens.

---

## Threat Model

```mermaid
flowchart TB
    subgraph threats ["Threat Vectors"]
        T1["Fake webhook\n(spoofed message)"]
        T2["AWS account breach"]
        T3["Tunnel interception"]
        T4["Machine theft\n(disk access)"]
        T5["Brute-force proxy"]
        T6["Leaked .env file"]
        T7["Replay attack\n(reuse old webhook)"]
        T8["Insider / supply chain"]
    end

    subgraph mitigations ["Mitigations"]
        M1["HMAC signature verification\n(constant-time compare)"]
        M2["OAuth tokens not in AWS\nKMS-encrypted secrets"]
        M3["TLS + tunnel encryption\nNo tokens in transit"]
        M4["Fernet encryption\nPassphrase required"]
        M5["Bearer token auth\n401 without token"]
        M6[".gitignore excludes .env\nOnly .env.example committed"]
        M7["Slack: 5-min timestamp check\nAll: signature validation"]
        M8["Minimal dependencies\nPinned versions"]
    end

    T1 --> M1
    T2 --> M2
    T3 --> M3
    T4 --> M4
    T5 --> M5
    T6 --> M6
    T7 --> M7
    T8 --> M8
```

---

## Layer-by-Layer Protections

### A. Webhook Signature Verification

Every incoming webhook is cryptographically verified before the system processes a single byte of the message. If verification fails, the request is rejected with HTTP 401.

```mermaid
sequenceDiagram
    participant Platform as WhatsApp / Telegram / Slack
    participant APIGW as API Gateway
    participant Lambda as Lambda Function
    participant Pipeline as Processing Pipeline

    Platform->>APIGW: POST /webhook/{platform}
    APIGW->>Lambda: Forward request + headers
    Lambda->>Lambda: Extract signature from headers
    Lambda->>Lambda: Compute HMAC over raw body
    alt Signature matches
        Lambda->>Pipeline: Parse message, extract URL, process
    else Signature mismatch
        Lambda-->>Platform: 401 Unauthorized (request dropped)
    end
```

**Per-platform verification:**

| Platform | Method | Header | Protection |
|----------|--------|--------|------------|
| WhatsApp | HMAC-SHA256 of raw body with app secret | `X-Hub-Signature-256` | Spoofed messages rejected |
| Telegram | Constant-time string compare | `X-Telegram-Bot-Api-Secret-Token` | Only Telegram servers know the secret |
| Slack | HMAC-SHA256 of `v0:{timestamp}:{body}` + 5-minute window | `X-Slack-Signature` + `X-Slack-Request-Timestamp` | Spoofed messages AND replay attacks rejected |
| iMessage | Shared secret in JSON body | (payload field) | Only your Apple Shortcut knows the secret |

All comparisons use `hmac.compare_digest()` -- a constant-time function that prevents timing side-channel attacks (an attacker cannot guess the secret byte-by-byte by measuring response times).

**Implementation reference:**

- WhatsApp: [`app/gateway/whatsapp.py`](../app/gateway/whatsapp.py) -- `verify_webhook()` method
- Telegram: [`app/gateway/telegram.py`](../app/gateway/telegram.py) -- `verify_webhook()` method
- Slack: [`app/gateway/slack.py`](../app/gateway/slack.py) -- `verify_webhook()` method with timestamp replay check
- iMessage: [`app/gateway/imessage.py`](../app/gateway/imessage.py) -- `verify_webhook()` method

---

### B. Secrets at Rest in AWS

LLM keys and messaging platform tokens are stored in AWS Secrets Manager, encrypted with AES-256 via AWS KMS (Key Management Service).

```mermaid
sequenceDiagram
    participant Lambda as Lambda (Cold Start)
    participant SM as Secrets Manager
    participant KMS as AWS KMS
    participant Env as os.environ (In-Memory)

    Lambda->>SM: GetSecretValue("ai-social-post-agent/prod")
    SM->>KMS: Decrypt with KMS key
    KMS-->>SM: Plaintext JSON
    SM-->>Lambda: Secret string
    Lambda->>Env: Inject as environment variables
    Note over Env: Cached in-memory for container lifetime
    Note over Lambda: Container recycled → secrets gone from memory
```

**Key properties:**

- Secrets are fetched **once per cold start**, not per request -- no repeated network calls.
- They live in `os.environ` (process memory) only for the lifetime of the Lambda container.
- When Lambda recycles the container, the secrets are erased from memory.
- The IAM role is scoped to read **only** the agent's secret -- nothing else:

```json
{
  "Effect": "Allow",
  "Action": ["secretsmanager:GetSecretValue"],
  "Resource": "arn:aws:secretsmanager:us-east-1:*:secret:ai-social-post-agent/*"
}
```

- No other Lambda function, service, or IAM user can access this secret without explicit permission.

**Implementation reference:** [`lambda_handler.py`](../lambda_handler.py) -- `_load_secrets_into_env()`

---

### C. OAuth Tokens on Your Machine

This is the most security-critical component. Your LinkedIn and X/Twitter OAuth tokens are:

```mermaid
flowchart TB
    subgraph oauthFlow ["One-Time Setup (in your browser)"]
        Browser["Browser on your machine"]
        LI_Auth["LinkedIn OAuth consent screen"]
        X_Auth["X/Twitter OAuth PKCE consent screen"]

        Browser -->|"Authorize"| LI_Auth
        Browser -->|"Authorize"| X_Auth
        LI_Auth -->|"Auth code"| Proxy
        X_Auth -->|"Auth code + PKCE verifier"| Proxy
    end

    subgraph storage ["Encrypted Storage"]
        Proxy["Local Auth Proxy"]
        Fernet["Fernet Encryption\nAES-128-CBC + HMAC-SHA256"]
        DB["tokens.db (SQLite)\nOn your disk only"]
        Passphrase["Your passphrase\n(in your head)"]

        Proxy -->|"Encrypt tokens"| Fernet
        Passphrase -.->|"Derives encryption key"| Fernet
        Fernet -->|"Store ciphertext"| DB
    end

    subgraph runtime ["At Publish Time"]
        Request["Publish request from cloud\n(text + image, no tokens)"]
        Decrypt["Decrypt token in memory"]
        Call["API call to LinkedIn / X"]
        Discard["Token leaves scope\n(garbage collected)"]

        Request --> Decrypt
        Decrypt --> Call
        Call --> Discard
    end
```

**Encryption details:**

1. A Fernet key is derived from your passphrase using SHA-256:
   ```
   passphrase → SHA-256 → base64-encode → Fernet key
   ```
2. Each token record is encrypted as a JSON blob using `cryptography.fernet.Fernet.encrypt()`, which provides:
   - **AES-128-CBC** encryption for confidentiality
   - **HMAC-SHA256** authentication to detect tampering
   - **Timestamp** embedded in the ciphertext (Fernet supports TTL-based expiry)
3. The encrypted blob is stored in a local SQLite database (`tokens.db`)
4. The database file is in `.gitignore` -- it cannot be accidentally committed

**What an attacker needs to read your tokens:**
- Physical access to your machine (or remote access to your filesystem)
- AND your encryption passphrase

Without the passphrase, the `tokens.db` file is an opaque blob of ciphertext.

**Implementation reference:** [`proxy/store.py`](../proxy/store.py) -- `TokenStore` class

---

### D. Cloud-to-Proxy Tunnel

The channel between AWS Lambda and your local auth proxy is secured by three layers:

```mermaid
flowchart LR
    subgraph awsSide ["AWS Lambda"]
        Client["httpx client"]
        AuthHeader["Authorization:\nBearer {shared_secret}"]
    end

    subgraph tunnel ["Cloudflare Tunnel"]
        Edge["Cloudflare Edge\n(TLS termination)"]
        Pipe["Encrypted pipe\n(outbound-only from your machine)"]
    end

    subgraph localSide ["Your Machine"]
        Cloudflared["cloudflared agent\n(no open inbound ports)"]
        Verify["verify_auth()\nCheck Bearer token"]
        Proxy["Publish handler"]
    end

    Client -->|"HTTPS"| Edge
    AuthHeader -.-> Client
    Edge -->|"Encrypted"| Pipe
    Pipe -->|"Encrypted"| Cloudflared
    Cloudflared --> Verify
    Verify -->|"Token valid"| Proxy
    Verify -->|"Token invalid"| Reject["401 Rejected"]
```

**Three protections in series:**

1. **TLS encryption** -- the HTTPS connection from Lambda to the Cloudflare edge is TLS 1.3 encrypted.
2. **Cloudflare Tunnel** -- the `cloudflared` agent on your machine initiates an outbound-only connection. Your machine has **zero open ports**. An attacker cannot port-scan or directly connect to your proxy.
3. **Bearer token authentication** -- even through the tunnel, every request must include the correct shared secret in the `Authorization` header. Without it, the proxy returns 401.

**What travels through the tunnel (and what does NOT):**

| Travels through tunnel | Never travels through tunnel |
|----------------------|----------------------------|
| Post text content | LinkedIn OAuth tokens |
| Hashtags | X/Twitter OAuth tokens |
| Image URL | Your encryption passphrase |
| Target platform name | Refresh tokens |
| Request ID | Any passwords |

**Implementation reference:** [`app/publisher/proxy_client.py`](../app/publisher/proxy_client.py) and [`proxy/main.py`](../proxy/main.py) -- `verify_auth()`

---

### E. Rate Limiting and Abuse Prevention

The cloud service has a sliding-window rate limiter that blocks excessive requests per IP:

```mermaid
flowchart LR
    Request["Incoming request"] --> Check{"Requests from this IP\nin last 60 seconds?"}
    Check -->|"< 30"| Allow["Process request"]
    Check -->|">= 30"| Block["429 Too Many Requests"]
```

**Properties:**
- 30 requests per minute per IP address
- Sliding window (not fixed buckets), so it smooths out burst patterns
- Prevents webhook storms from misbehaving messaging platforms
- Prevents denial-of-service from a single source

**Implementation reference:** [`app/middleware.py`](../app/middleware.py) -- `RateLimitMiddleware`

---

### F. Audit Trail

Every publish action on the local proxy is logged with full context:

```mermaid
flowchart LR
    Publish["POST /publish"] --> Action["Post to LinkedIn / X"]
    Action --> Log["Audit log entry"]

    Log --> Fields["timestamp (UTC ISO-8601)\nrequest_id (UUID)\nplatform (linkedin / x)\nsuccess (true / false)\npost_url (if successful)\nerror (if failed)"]

    Fields --> Query["GET /audit\n(last 100 entries)"]
```

The audit log answers: "What was posted on my behalf, when, and did it succeed?" You can query it at any time from your browser at `http://localhost:9999/audit`.

**Implementation reference:** [`proxy/main.py`](../proxy/main.py) -- `_log_audit()` and `GET /audit`

---

## Data Flow: What Travels Where

A complete map of every piece of data and which trust zone it touches:

```mermaid
flowchart TB
    subgraph userData ["User Data"]
        URL["Article URL"]
        ArticleText["Scraped article text"]
        PostText["Generated post text"]
        Image["Article / generated image"]
    end

    subgraph zoneAData ["Zone A: AWS (processes, does NOT store)"]
        Process["Scrape → LLM → Format"]
    end

    subgraph transitData ["Transit (encrypted)"]
        TunnelPayload["PublishRequest:\ntext + image_url + platform"]
    end

    subgraph zoneBData ["Zone B: Your Machine (authenticates, posts)"]
        Merge["Combine post + OAuth token"]
        APICall["LinkedIn / X API call"]
    end

    URL --> zoneAData
    zoneAData --> ArticleText
    ArticleText --> Process
    Process --> PostText
    Process --> Image

    PostText -->|"Output Opt1"| Reply["Reply to user\n(via messaging platform)"]
    PostText -->|"Output Opt2"| TunnelPayload
    Image -->|"Output Opt2"| TunnelPayload

    TunnelPayload --> zoneBData
    zoneBData --> Merge
    Merge --> APICall
    APICall --> Confirmation["Post URL returned to user"]
```

Key observation: **user message content is never persisted**. The Lambda function processes URLs in memory and discards the article text after generating posts. There is no database on the cloud side.

---

## Breach Impact Analysis

| Scenario | What attacker gets | What attacker CANNOT get | Blast radius |
|----------|-------------------|------------------------|-------------|
| **AWS account compromised** | LLM API keys, messaging bot tokens, CloudWatch logs | LinkedIn/X OAuth tokens, encryption passphrase | Can generate LLM costs, read message logs. Cannot post as you. |
| **Secrets Manager key leaked** | All operational API keys | OAuth tokens (not stored in AWS) | Same as above. Rotate keys in Secrets Manager. |
| **Cloudflare Tunnel intercepted** | Post text in transit (encrypted, but theoretically) | OAuth tokens (never in the payload) | Can see what you're about to post. Cannot post as you. |
| **Machine stolen -- disk only** | Encrypted `tokens.db` ciphertext | Plaintext tokens (need passphrase to decrypt) | No access without passphrase. |
| **Machine stolen + passphrase guessed** | LinkedIn/X OAuth tokens | Nothing -- full compromise of Zone B | Revoke tokens on LinkedIn/X developer portals immediately. |
| **Fake webhook sent** | Nothing | Any processing at all (dropped at signature check) | Zero impact. |
| **Proxy brute-forced over tunnel** | Nothing | Publish endpoint (401 without correct Bearer token) | Zero impact. |
| **`.env` file leaked from git** | Nothing | Real secrets (`.env` is gitignored, only `.env.example` exists) | Zero impact. |
| **Replay attack on Slack webhook** | Nothing | Processing (Slack 5-minute timestamp window rejects stale requests) | Zero impact. |

---

## Secret Inventory

Every secret in the system, where it is stored, how it is encrypted, and how to rotate it.

| Secret | Storage Location | Encryption | Rotation |
|--------|-----------------|------------|----------|
| OpenAI API key | AWS Secrets Manager | AES-256 (KMS) | Regenerate in OpenAI dashboard, update Secrets Manager |
| Anthropic API key | AWS Secrets Manager | AES-256 (KMS) | Regenerate in Anthropic console, update Secrets Manager |
| Telegram bot token | AWS Secrets Manager | AES-256 (KMS) | Revoke via @BotFather, create new token |
| WhatsApp access token | AWS Secrets Manager | AES-256 (KMS) | Rotate in Meta Developer Portal |
| WhatsApp app secret | AWS Secrets Manager | AES-256 (KMS) | Rotate in Meta Developer Portal |
| Slack bot token | AWS Secrets Manager | AES-256 (KMS) | Regenerate in Slack API portal |
| Slack signing secret | AWS Secrets Manager | AES-256 (KMS) | Regenerate in Slack API portal |
| Proxy shared auth token | AWS Secrets Manager + local `.env.proxy` | AES-256 (AWS) / plaintext (local) | Generate new random token, update both sides |
| LinkedIn OAuth tokens | Local `tokens.db` | Fernet (AES-128-CBC + HMAC) | Re-run OAuth flow at `localhost:9999/oauth/linkedin` |
| X/Twitter OAuth tokens | Local `tokens.db` | Fernet (AES-128-CBC + HMAC) | Re-run OAuth flow at `localhost:9999/oauth/twitter` |
| Encryption passphrase | Your memory / password manager | N/A (this IS the key) | Change in `.env.proxy`, re-authenticate both platforms |

---

## Hardening Checklist

Recommended steps before going to production:

- [ ] **Change the default encryption passphrase** -- `proxy/config.py` defaults to `"change-me-in-production"`. Set a strong passphrase in `.env.proxy`.
- [ ] **Use a named Cloudflare Tunnel** -- quick tunnels get random URLs that change on restart. A named tunnel (`cloudflared tunnel create`) gives a permanent URL with Cloudflare Access policies.
- [ ] **Enable Cloudflare Access** -- add an additional authentication layer on the tunnel so only your AWS Lambda's IP range can reach the proxy.
- [ ] **Enable AWS WAF on API Gateway** -- block malicious payloads, SQL injection attempts, and geographic regions you don't operate in.
- [ ] **Enable Secrets Manager automatic rotation** -- configure a Lambda rotation function for bot tokens that support programmatic rotation.
- [ ] **Set up CloudWatch alarms** -- alert on error rate > 5%, p99 latency > 30s, and any 401 responses (potential attacks).
- [ ] **Pin all dependency versions** -- in `pyproject.toml`, pin exact versions (e.g. `fastapi==0.115.0`) to prevent supply chain attacks via compromised package updates.
- [ ] **Run `pip audit`** -- scan for known vulnerabilities in installed packages.
- [ ] **Restrict Lambda concurrency** -- set a reserved concurrency limit (e.g. 10) to cap costs if the webhook is flooded.
- [ ] **Enable S3 bucket versioning** -- for the media cache bucket, so accidentally overwritten images can be recovered.
- [ ] **Audit log persistence** -- the current audit log is in-memory. For production, write entries to a local JSON file or SQLite database so they survive proxy restarts.
