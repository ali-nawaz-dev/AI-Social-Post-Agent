"""AWS Lambda entrypoint -- bridges API Gateway events to the FastAPI ASGI app."""

from __future__ import annotations

import json
import logging
import os

import boto3
from mangum import Mangum

logger = logging.getLogger(__name__)


def _load_secrets_into_env() -> None:
    """Fetch secrets from AWS Secrets Manager and inject them as env vars.

    Called once per cold start. Values stay cached in the Lambda execution
    environment's memory for the lifetime of the container.
    """
    secret_name = os.environ.get("AWS_SECRETS_NAME")
    if not secret_name:
        return

    region = os.environ.get("AWS_REGION", "us-east-1")
    client = boto3.client("secretsmanager", region_name=region)

    try:
        resp = client.get_secret_value(SecretId=secret_name)
        secrets = json.loads(resp["SecretString"])
        for key, value in secrets.items():
            if key not in os.environ:
                os.environ[key] = value
        logger.info("Loaded %d secrets from %s", len(secrets), secret_name)
    except Exception:
        logger.exception("Failed to load secrets from %s", secret_name)


_load_secrets_into_env()

from app.main import app  # noqa: E402 -- must import after env vars are set

handler = Mangum(app, lifespan="off")
