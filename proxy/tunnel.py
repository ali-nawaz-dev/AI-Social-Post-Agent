"""Cloudflare Tunnel management helper."""

from __future__ import annotations

import logging
import subprocess
import sys

from proxy.config import proxy_settings

logger = logging.getLogger(__name__)


def start_tunnel() -> subprocess.Popen:
    """Start a Cloudflare quick tunnel exposing the local proxy."""
    port = proxy_settings.proxy_port
    cmd = ["cloudflared", "tunnel", "--url", f"http://localhost:{port}"]
    logger.info("Starting Cloudflare Tunnel on port %d ...", port)
    logger.info("Command: %s", " ".join(cmd))

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return proc


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    proc = start_tunnel()
    try:
        for line in proc.stdout:
            print(line, end="")
    except KeyboardInterrupt:
        proc.terminate()
        sys.exit(0)
