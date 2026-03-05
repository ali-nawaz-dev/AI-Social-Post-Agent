# Deploying AI Social Post Agent on AWS Lambda

This guide covers deploying the cloud service on AWS Lambda with API Gateway, while the local auth proxy remains on your machine connected via Cloudflare Tunnel.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [AWS Services Map](#aws-services-map)
3. [Request Flow](#request-flow)
4. [Security Architecture](#security-architecture)
5. [Prerequisites](#prerequisites)
6. [Step 1 -- Prepare the Lambda Handler](#step-1--prepare-the-lambda-handler)
7. [Step 2 -- Store Secrets in AWS Secrets Manager](#step-2--store-secrets-in-aws-secrets-manager)
8. [Step 3 -- Build the Container Image](#step-3--build-the-container-image)
9. [Step 4 -- Push to Amazon ECR](#step-4--push-to-amazon-ecr)
10. [Step 5 -- Create the Lambda Function](#step-5--create-the-lambda-function)
11. [Step 6 -- Set Up API Gateway](#step-6--set-up-api-gateway)
12. [Step 7 -- Configure Webhook URLs](#step-7--configure-webhook-urls)
13. [Step 8 -- Set Up the Local Auth Proxy](#step-8--set-up-the-local-auth-proxy)
14. [Step 9 -- Infrastructure as Code (CloudFormation)](#step-9--infrastructure-as-code-cloudformation)
15. [Monitoring and Observability](#monitoring-and-observability)
16. [Cost Estimate](#cost-estimate)
17. [Troubleshooting](#troubleshooting)

---

## Architecture Overview

The deployment splits into two trust zones: **AWS** handles message ingestion, URL scraping, and LLM generation; **your machine** handles social media OAuth tokens and posting.

```mermaid
flowchart TB
    subgraph userDevices ["User Devices"]
        Phone["Phone / Desktop"]
    end

    subgraph messagingPlatforms ["Messaging Platforms"]
        WA["WhatsApp Cloud API"]
        TG["Telegram Bot API"]
        SL["Slack Events API"]
        iM["iMessage Shortcuts"]
    end

    subgraph aws ["AWS Cloud"]
        APIGW["API Gateway (HTTP API)"]
        Lambda["Lambda Function (Container)"]
        SM["Secrets Manager"]
        ECR["ECR (Container Registry)"]
        CW["CloudWatch Logs"]
        S3["S3 (Media Cache)"]

        APIGW --> Lambda
        SM -.->|"Runtime secret fetch"| Lambda
        ECR -.->|"Image source"| Lambda
        Lambda -->|"Logs + metrics"| CW
        Lambda -->|"Generated images"| S3
    end

    subgraph localMachine ["Your Machine (Auth Proxy)"]
        Proxy["Local Auth Proxy :9999"]
        TokenDB["Encrypted SQLite"]
        CF["Cloudflare Tunnel"]

        CF --> Proxy
        TokenDB -.-> Proxy
    end

    subgraph socialPlatforms ["Social Platforms"]
        LI["LinkedIn API"]
        XP["X / Twitter API"]
    end

    Phone --> messagingPlatforms
    WA -->|"Webhook POST"| APIGW
    TG -->|"Webhook POST"| APIGW
    SL -->|"Events POST"| APIGW
    iM -->|"HTTP POST"| APIGW

    Lambda -->|"Output Opt1: reply"| messagingPlatforms
    Lambda -->|"Output Opt2: publish request"| CF

    Proxy --> LI
    Proxy --> XP

    messagingPlatforms -->|"Reply to user"| Phone
```

---

## AWS Services Map

Every AWS service used, why it is needed, and the pricing model at a glance.

```mermaid
flowchart LR
    subgraph compute ["Compute"]
        Lambda["Lambda\n128-512 MB\nContainer Image\nPay-per-invocation"]
    end

    subgraph networking ["Networking"]
        APIGW["API Gateway\nHTTP API v2\nCustom domain + TLS\nPay-per-request"]
    end

    subgraph storage ["Storage"]
        ECR["ECR\nDocker images\n500 MB free tier"]
        S3["S3\nGenerated images\nMedia cache"]
    end

    subgraph security ["Security"]
        SM["Secrets Manager\nAPI keys + tokens\nAutomatic rotation"]
        IAM["IAM\nLeast-privilege roles\nLambda execution role"]
    end

    subgraph observability ["Observability"]
        CW["CloudWatch\nLogs + Metrics\nAlarms"]
    end

    APIGW --> Lambda
    Lambda --> ECR
    Lambda --> S3
    Lambda --> SM
    IAM -.-> Lambda
    Lambda --> CW
```

---

## Request Flow

End-to-end sequence from a user dropping a URL to getting a social post back.

```mermaid
sequenceDiagram
    actor User
    participant WA as WhatsApp/Telegram/Slack
    participant APIGW as API Gateway
    participant Lambda as Lambda Function
    participant SM as Secrets Manager
    participant LLM as OpenAI / Anthropic
    participant S3 as S3 Bucket
    participant CF as Cloudflare Tunnel
    participant Proxy as Local Auth Proxy
    participant Social as LinkedIn / X

    User->>WA: Send URL
    WA->>APIGW: Webhook POST /webhook/{platform}
    APIGW->>Lambda: Proxy request (cold start ~2s)

    Lambda->>Lambda: Verify webhook signature
    Lambda->>SM: Fetch API keys (cached in memory)
    Lambda->>Lambda: Scrape URL (trafilatura)
    Lambda->>LLM: Generate LinkedIn + X posts
    LLM-->>Lambda: Structured post content

    alt Article has OG image
        Lambda->>Lambda: Extract OG image URL
    else Generate image
        Lambda->>LLM: DALL-E 3 image generation
        LLM-->>Lambda: Image URL
        Lambda->>S3: Cache generated image
    end

    alt Output Opt1 -- Manual Share
        Lambda->>WA: Reply with formatted posts + image
        WA->>User: Display posts for copy/paste
    else Output Opt2 -- Auto Publish
        Lambda->>CF: POST /publish (via tunnel URL)
        CF->>Proxy: Forward request
        Proxy->>Proxy: Decrypt OAuth tokens
        Proxy->>Social: Publish post + image
        Social-->>Proxy: Post URL confirmation
        Proxy-->>CF: Success response
        CF-->>Lambda: Publish result
        Lambda->>WA: "Posted! linkedin.com/post/..."
        WA->>User: Confirmation with link
    end
```

---

## Security Architecture

How secrets and credentials flow through the system. Note the hard boundary: OAuth tokens **never** leave your machine.

```mermaid
flowchart TB
    subgraph awsTrust ["AWS Trust Zone"]
        APIGW["API Gateway\n+ WAF (optional)"]
        Lambda["Lambda"]
        SM["Secrets Manager"]

        APIGW -->|"TLS 1.3"| Lambda
        SM -->|"IAM-scoped access"| Lambda
    end

    subgraph transit ["Encrypted Transit"]
        CF["Cloudflare Tunnel\nZero-trust\nNo open ports"]
    end

    subgraph localTrust ["Local Trust Zone (Your Machine)"]
        Proxy["Auth Proxy"]
        DB["Fernet-encrypted SQLite\nPassphrase: only you know"]
        Audit["Local audit log"]

        DB -.->|"Decrypt at runtime"| Proxy
        Proxy -->|"Log every action"| Audit
    end

    subgraph external ["External APIs"]
        LI["LinkedIn API"]
        XP["X / Twitter API"]
        OAI["OpenAI API"]
        ANT["Anthropic API"]
    end

    Lambda -->|"LLM requests\n(API key from SM)"| OAI
    Lambda -->|"LLM requests\n(API key from SM)"| ANT
    Lambda -->|"Publish request only\n(no OAuth tokens)"| CF
    CF -->|"Encrypted tunnel"| Proxy
    Proxy -->|"OAuth2 Bearer token"| LI
    Proxy -->|"OAuth2 Bearer token"| XP
```

**What lives where:**

| Secret | Location | Encryption |
|--------|----------|------------|
| OpenAI / Anthropic API keys | AWS Secrets Manager | AES-256 (AWS KMS) |
| Telegram bot token | AWS Secrets Manager | AES-256 (AWS KMS) |
| WhatsApp access token | AWS Secrets Manager | AES-256 (AWS KMS) |
| Slack signing secret | AWS Secrets Manager | AES-256 (AWS KMS) |
| Proxy shared auth token | AWS Secrets Manager + local `.env.proxy` | AES-256 / plaintext local |
| LinkedIn OAuth tokens | Local encrypted SQLite | Fernet (AES-128-CBC) |
| X/Twitter OAuth tokens | Local encrypted SQLite | Fernet (AES-128-CBC) |

---

## Prerequisites

- AWS CLI v2 configured with an IAM user that has admin access (or scoped permissions for Lambda, ECR, API Gateway, Secrets Manager, S3, CloudWatch, IAM)
- Docker installed locally
- Python 3.11+
- `cloudflared` installed on your machine (for the auth proxy tunnel)
- Bot tokens for at least one messaging platform (Telegram is easiest to start)

---

## Step 1 -- Prepare the Lambda Handler

AWS Lambda with a container image needs [Mangum](https://github.com/jordanahaines/mangum) to bridge API Gateway events to FastAPI's ASGI interface.

Install the adapter:

```bash
pip install mangum
```

Create the Lambda entrypoint file:

**`lambda_handler.py`** (project root):

```python
from mangum import Mangum
from app.main import app

# Mangum wraps the FastAPI ASGI app for Lambda
handler = Mangum(app, lifespan="off")
```

Update `pyproject.toml` to include `mangum`:

```toml
dependencies = [
    ...
    "mangum>=0.19.0",
]
```

---

## Step 2 -- Store Secrets in AWS Secrets Manager

Create one secret bundle for all operational keys:

```bash
aws secretsmanager create-secret \
  --name ai-social-post-agent/prod \
  --secret-string '{
    "LLM_PROVIDER": "openai",
    "OPENAI_API_KEY": "sk-...",
    "ANTHROPIC_API_KEY": "sk-ant-...",
    "TELEGRAM_BOT_TOKEN": "123456:ABC...",
    "TELEGRAM_WEBHOOK_SECRET": "your-secret",
    "WHATSAPP_PHONE_NUMBER_ID": "...",
    "WHATSAPP_ACCESS_TOKEN": "EAAG...",
    "WHATSAPP_VERIFY_TOKEN": "...",
    "WHATSAPP_APP_SECRET": "...",
    "SLACK_BOT_TOKEN": "xoxb-...",
    "SLACK_SIGNING_SECRET": "...",
    "PROXY_BASE_URL": "https://your-tunnel.trycloudflare.com",
    "PROXY_AUTH_TOKEN": "your-shared-secret"
  }'
```

The Lambda function fetches this at cold start and caches the values in memory for the lifetime of the execution environment.

---

## Step 3 -- Build the Container Image

Create a Lambda-optimized Dockerfile:

**`Dockerfile.lambda`**:

```dockerfile
FROM public.ecr.aws/lambda/python:3.13

# System deps for lxml (used by trafilatura)
RUN dnf install -y gcc libxml2-devel libxslt-devel && dnf clean all

COPY pyproject.toml ${LAMBDA_TASK_ROOT}/
COPY app/ ${LAMBDA_TASK_ROOT}/app/
COPY proxy/ ${LAMBDA_TASK_ROOT}/proxy/
COPY lambda_handler.py ${LAMBDA_TASK_ROOT}/

RUN pip install --no-cache-dir .

CMD ["lambda_handler.handler"]
```

Build locally:

```bash
docker build -t ai-social-post-agent:latest -f Dockerfile.lambda .
```

---

## Step 4 -- Push to Amazon ECR

```bash
# Create the repository
aws ecr create-repository --repository-name ai-social-post-agent

# Authenticate Docker with ECR
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=us-east-1
ECR_URI=$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com

aws ecr get-login-password --region $REGION | \
  docker login --username AWS --password-stdin $ECR_URI

# Tag and push
docker tag ai-social-post-agent:latest $ECR_URI/ai-social-post-agent:latest
docker push $ECR_URI/ai-social-post-agent:latest
```

---

## Step 5 -- Create the Lambda Function

### IAM Execution Role

```bash
# Create the role
aws iam create-role \
  --role-name ai-social-post-agent-lambda-role \
  --assume-role-policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Principal": {"Service": "lambda.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }]
  }'

# Attach basic Lambda execution policy (CloudWatch Logs)
aws iam attach-role-policy \
  --role-name ai-social-post-agent-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

# Inline policy for Secrets Manager + S3
aws iam put-role-policy \
  --role-name ai-social-post-agent-lambda-role \
  --policy-name secrets-and-s3 \
  --policy-document '{
    "Version": "2012-10-17",
    "Statement": [
      {
        "Effect": "Allow",
        "Action": ["secretsmanager:GetSecretValue"],
        "Resource": "arn:aws:secretsmanager:us-east-1:*:secret:ai-social-post-agent/*"
      },
      {
        "Effect": "Allow",
        "Action": ["s3:PutObject", "s3:GetObject"],
        "Resource": "arn:aws:s3:::ai-social-post-agent-media/*"
      }
    ]
  }'
```

### Create the Function

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

aws lambda create-function \
  --function-name ai-social-post-agent \
  --package-type Image \
  --code ImageUri=$ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/ai-social-post-agent:latest \
  --role arn:aws:iam::$ACCOUNT_ID:role/ai-social-post-agent-lambda-role \
  --timeout 120 \
  --memory-size 512 \
  --environment 'Variables={AWS_SECRETS_NAME=ai-social-post-agent/prod}' \
  --architectures x86_64
```

**Why 512 MB and 120s timeout?**
- URL scraping + LLM calls can take 10-30 seconds
- `trafilatura` and `lxml` need ~300 MB at peak
- Lambda allocates CPU proportional to memory -- 512 MB gives 1/3 vCPU

---

## Step 6 -- Set Up API Gateway

```bash
# Create HTTP API
API_ID=$(aws apigatewayv2 create-api \
  --name ai-social-post-agent-api \
  --protocol-type HTTP \
  --query ApiId --output text)

# Create Lambda integration
INTEGRATION_ID=$(aws apigatewayv2 create-integration \
  --api-id $API_ID \
  --integration-type AWS_PROXY \
  --integration-uri arn:aws:lambda:us-east-1:$ACCOUNT_ID:function:ai-social-post-agent \
  --payload-format-version 2.0 \
  --query IntegrationId --output text)

# Route all requests to Lambda (catch-all)
aws apigatewayv2 create-route \
  --api-id $API_ID \
  --route-key '$default' \
  --target integrations/$INTEGRATION_ID

# Create auto-deploy stage
aws apigatewayv2 create-stage \
  --api-id $API_ID \
  --stage-name prod \
  --auto-deploy

# Grant API Gateway permission to invoke Lambda
aws lambda add-permission \
  --function-name ai-social-post-agent \
  --statement-id apigateway-invoke \
  --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com \
  --source-arn "arn:aws:execute-api:us-east-1:$ACCOUNT_ID:$API_ID/*"

echo "API URL: https://$API_ID.execute-api.us-east-1.amazonaws.com/prod"
```

The API URL becomes your webhook base:
- `https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/webhook/telegram`
- `https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/webhook/whatsapp`
- `https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/webhook/slack`

---

## Step 7 -- Configure Webhook URLs

### Telegram

```bash
BOT_TOKEN="your-bot-token"
WEBHOOK_URL="https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/webhook/telegram"
SECRET="your-webhook-secret"

curl -X POST "https://api.telegram.org/bot$BOT_TOKEN/setWebhook" \
  -H "Content-Type: application/json" \
  -d "{\"url\": \"$WEBHOOK_URL\", \"secret_token\": \"$SECRET\"}"
```

### WhatsApp

1. Go to [Meta Developer Portal](https://developers.facebook.com/) > Your App > WhatsApp > Configuration
2. Set Callback URL: `https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/webhook/whatsapp`
3. Set Verify Token: the value you stored in Secrets Manager

### Slack

1. Go to [Slack API Portal](https://api.slack.com/apps) > Your App > Event Subscriptions
2. Set Request URL: `https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/webhook/slack`
3. Subscribe to `message.im` and `message.channels` events

---

## Step 8 -- Set Up the Local Auth Proxy

This runs on your machine. It **never** goes to AWS.

```bash
# 1. Configure the proxy
cp proxy/.env.proxy.example proxy/.env.proxy
# Edit proxy/.env.proxy with your LinkedIn/X OAuth credentials

# 2. Start the proxy
cd proxy
python main.py
# -> Listening on http://localhost:9999

# 3. Start Cloudflare Tunnel (in another terminal)
cloudflared tunnel --url http://localhost:9999
# -> Your tunnel URL: https://random-words.trycloudflare.com

# 4. Update PROXY_BASE_URL in Secrets Manager
aws secretsmanager update-secret \
  --secret-id ai-social-post-agent/prod \
  --secret-string '{ ... "PROXY_BASE_URL": "https://random-words.trycloudflare.com" ... }'

# 5. Authenticate with social platforms (one-time)
open http://localhost:9999/oauth/linkedin
open http://localhost:9999/oauth/twitter
```

For a **persistent tunnel URL** (not random), set up a named Cloudflare Tunnel:

```bash
cloudflared tunnel create social-agent
cloudflared tunnel route dns social-agent proxy.yourdomain.com
cloudflared tunnel run social-agent
```

---

## Step 9 -- Infrastructure as Code (CloudFormation)

For reproducible deployments, use the CloudFormation template below.

```mermaid
flowchart TB
    subgraph cfnStack ["CloudFormation Stack"]
        ECRRepo["ECR Repository"]
        LambdaRole["IAM Role"]
        LambdaFn["Lambda Function"]
        HttpApi["API Gateway HTTP API"]
        ApiStage["API Stage (prod)"]
        Integration["Lambda Integration"]
        Route["Default Route"]
        MediaBucket["S3 Bucket"]
        LambdaPerm["Lambda Permission"]
    end

    ECRRepo -->|"Image source"| LambdaFn
    LambdaRole -->|"Execution role"| LambdaFn
    HttpApi --> Integration
    Integration -->|"$default route"| Route
    Route --> ApiStage
    LambdaPerm -->|"Allow invoke"| LambdaFn
    MediaBucket -.->|"Media storage"| LambdaFn
```

Save this as **`cloudformation.yml`**:

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Description: AI Social Post Agent - Lambda + API Gateway

Parameters:
  ImageUri:
    Type: String
    Description: ECR image URI for the Lambda function
  SecretsArn:
    Type: String
    Description: ARN of the Secrets Manager secret

Resources:

  MediaBucket:
    Type: AWS::S3::Bucket
    Properties:
      BucketName: !Sub ai-social-post-agent-media-${AWS::AccountId}
      LifecycleConfiguration:
        Rules:
          - Id: expire-temp-media
            Status: Enabled
            ExpirationInDays: 7

  LambdaRole:
    Type: AWS::IAM::Role
    Properties:
      RoleName: ai-social-post-agent-lambda-role
      AssumeRolePolicyDocument:
        Version: '2012-10-17'
        Statement:
          - Effect: Allow
            Principal:
              Service: lambda.amazonaws.com
            Action: sts:AssumeRole
      ManagedPolicyArns:
        - arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
      Policies:
        - PolicyName: secrets-and-s3
          PolicyDocument:
            Version: '2012-10-17'
            Statement:
              - Effect: Allow
                Action: secretsmanager:GetSecretValue
                Resource: !Ref SecretsArn
              - Effect: Allow
                Action:
                  - s3:PutObject
                  - s3:GetObject
                Resource: !Sub ${MediaBucket.Arn}/*

  LambdaFunction:
    Type: AWS::Lambda::Function
    Properties:
      FunctionName: ai-social-post-agent
      PackageType: Image
      Code:
        ImageUri: !Ref ImageUri
      Role: !GetAtt LambdaRole.Arn
      Timeout: 120
      MemorySize: 512
      Environment:
        Variables:
          AWS_SECRETS_NAME: ai-social-post-agent/prod
          MEDIA_BUCKET: !Ref MediaBucket

  HttpApi:
    Type: AWS::ApiGatewayV2::Api
    Properties:
      Name: ai-social-post-agent-api
      ProtocolType: HTTP

  LambdaIntegration:
    Type: AWS::ApiGatewayV2::Integration
    Properties:
      ApiId: !Ref HttpApi
      IntegrationType: AWS_PROXY
      IntegrationUri: !GetAtt LambdaFunction.Arn
      PayloadFormatVersion: '2.0'

  DefaultRoute:
    Type: AWS::ApiGatewayV2::Route
    Properties:
      ApiId: !Ref HttpApi
      RouteKey: $default
      Target: !Sub integrations/${LambdaIntegration}

  ProdStage:
    Type: AWS::ApiGatewayV2::Stage
    Properties:
      ApiId: !Ref HttpApi
      StageName: prod
      AutoDeploy: true

  LambdaPermission:
    Type: AWS::Lambda::Permission
    Properties:
      FunctionName: !Ref LambdaFunction
      Action: lambda:InvokeFunction
      Principal: apigateway.amazonaws.com
      SourceArn: !Sub arn:aws:execute-api:${AWS::Region}:${AWS::AccountId}:${HttpApi}/*

Outputs:
  ApiUrl:
    Description: Base URL for webhook endpoints
    Value: !Sub https://${HttpApi}.execute-api.${AWS::Region}.amazonaws.com/prod
  WebhookTelegram:
    Value: !Sub https://${HttpApi}.execute-api.${AWS::Region}.amazonaws.com/prod/webhook/telegram
  WebhookWhatsApp:
    Value: !Sub https://${HttpApi}.execute-api.${AWS::Region}.amazonaws.com/prod/webhook/whatsapp
  WebhookSlack:
    Value: !Sub https://${HttpApi}.execute-api.${AWS::Region}.amazonaws.com/prod/webhook/slack
```

Deploy:

```bash
aws cloudformation deploy \
  --template-file cloudformation.yml \
  --stack-name ai-social-post-agent \
  --parameter-overrides \
    ImageUri=$ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/ai-social-post-agent:latest \
    SecretsArn=arn:aws:secretsmanager:us-east-1:$ACCOUNT_ID:secret:ai-social-post-agent/prod-XXXXXX \
  --capabilities CAPABILITY_NAMED_IAM
```

---

## Monitoring and Observability

```mermaid
flowchart LR
    Lambda["Lambda Function"] -->|"Structured logs"| CWLogs["CloudWatch Logs"]
    Lambda -->|"Duration, errors, throttles"| CWMetrics["CloudWatch Metrics"]
    CWMetrics -->|"p99 latency > 30s"| Alarm1["Alarm: High Latency"]
    CWMetrics -->|"Error rate > 5%"| Alarm2["Alarm: Error Spike"]
    Alarm1 --> SNS["SNS Topic"]
    Alarm2 --> SNS
    SNS -->|"Email / Slack"| You["You"]
```

### Recommended Alarms

```bash
# High error rate alarm
aws cloudwatch put-metric-alarm \
  --alarm-name ai-agent-error-rate \
  --metric-name Errors \
  --namespace AWS/Lambda \
  --dimensions Name=FunctionName,Value=ai-social-post-agent \
  --statistic Sum \
  --period 300 \
  --threshold 5 \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 1 \
  --alarm-actions arn:aws:sns:us-east-1:$ACCOUNT_ID:your-alerts-topic

# Cold start / high duration alarm
aws cloudwatch put-metric-alarm \
  --alarm-name ai-agent-high-latency \
  --metric-name Duration \
  --namespace AWS/Lambda \
  --dimensions Name=FunctionName,Value=ai-social-post-agent \
  --statistic p99 \
  --period 300 \
  --threshold 60000 \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 2 \
  --alarm-actions arn:aws:sns:us-east-1:$ACCOUNT_ID:your-alerts-topic
```

### Key Metrics to Watch

| Metric | Healthy | Investigate |
|--------|---------|-------------|
| Cold start duration | < 3s | > 5s (increase memory) |
| Invocation duration (p50) | < 15s | > 30s (check LLM latency) |
| Error rate | < 1% | > 5% (check logs) |
| Throttles | 0 | > 0 (request concurrency increase) |
| Concurrent executions | < 10 | > 50 (check for webhook storms) |

---

## Cost Estimate

Based on moderate usage (100 URLs processed per day):

| Service | Usage | Monthly Cost |
|---------|-------|-------------|
| Lambda | 3,000 invocations x 512 MB x 20s avg | ~$0.50 |
| API Gateway | 3,000 requests | ~$0.01 |
| Secrets Manager | 1 secret, ~3,000 API calls | ~$0.40 + $0.01 |
| ECR | ~500 MB image | Free tier |
| S3 | ~1 GB media cache | ~$0.02 |
| CloudWatch | Logs + 2 alarms | ~$1.00 |
| **Total** | | **~$2/month** |

The dominant cost will be the **LLM API calls** (OpenAI/Anthropic), not AWS infrastructure. At 100 URLs/day with GPT-4o, expect ~$3-10/day in LLM costs depending on article length.

---

## Troubleshooting

### Lambda times out (120s)

The most likely cause is an LLM call hanging. Solutions:
1. Increase timeout to 300s (max for API Gateway is 30s -- see workaround below)
2. Use Lambda function URLs instead of API Gateway (supports up to 15-minute timeout)
3. Switch to an async pattern: return 200 immediately, process in background, reply via messaging API

**API Gateway 30-second limit workaround:**

```mermaid
flowchart LR
    APIGW["API Gateway"] -->|"Sync (< 30s)"| LambdaSync["Lambda: Validate + Queue"]
    LambdaSync -->|"SQS message"| SQS["SQS Queue"]
    SQS -->|"Async trigger"| LambdaAsync["Lambda: Process URL + Reply"]
    LambdaAsync -->|"Reply via platform API"| Messaging["WhatsApp / Telegram / Slack"]
```

This pattern is recommended for production because webhook platforms expect fast responses (< 5s ideally).

### Cold starts are slow

- Increase memory to 1024 MB (more CPU = faster init)
- Use Lambda SnapStart (Java only) -- not applicable here
- Use provisioned concurrency for consistent latency:

```bash
aws lambda put-provisioned-concurrency-config \
  --function-name ai-social-post-agent \
  --qualifier prod \
  --provisioned-concurrent-executions 2
```

Cost: ~$15/month for 2 provisioned instances.

### "Module not found" errors

Ensure the container image includes all dependencies. Test locally:

```bash
docker run --rm -p 9000:8080 ai-social-post-agent:latest
curl -X POST "http://localhost:9000/2015-03-31/functions/function/invocations" \
  -d '{"httpMethod": "GET", "path": "/health"}'
```

### Webhook verification fails

API Gateway can strip or modify headers. Make sure:
1. You're using HTTP API v2 (not REST API v1)
2. Payload format version is 2.0
3. The raw body is preserved (needed for HMAC signature verification)

---

## CI/CD Pipeline

Automate deployments with GitHub Actions:

```mermaid
flowchart LR
    Push["git push"] --> GHA["GitHub Actions"]
    GHA -->|"1. Run tests"| Tests["pytest"]
    GHA -->|"2. Build image"| Docker["docker build"]
    GHA -->|"3. Push image"| ECR["ECR"]
    GHA -->|"4. Update Lambda"| Lambda["Lambda\nupdate-function-code"]
```

Example workflow (`.github/workflows/deploy.yml`):

```yaml
name: Deploy to AWS Lambda
on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Run tests
        run: |
          pip install -e ".[dev]"
          pytest tests/ -v

      - name: Configure AWS
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: us-east-1

      - name: Login to ECR
        uses: aws-actions/amazon-ecr-login@v2

      - name: Build and push
        run: |
          docker build -t ${{ secrets.ECR_URI }}:${{ github.sha }} -f Dockerfile.lambda .
          docker push ${{ secrets.ECR_URI }}:${{ github.sha }}

      - name: Update Lambda
        run: |
          aws lambda update-function-code \
            --function-name ai-social-post-agent \
            --image-uri ${{ secrets.ECR_URI }}:${{ github.sha }}
```
