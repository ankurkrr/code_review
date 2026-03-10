"""
PR Review Bot — Unified webhook entrypoint.
Receives GitHub PR webhooks and triggers the integrated code review pipeline.
"""

import os
import sys
import hmac
import hashlib
import logging
from fastapi import FastAPI, Request, HTTPException, Header, BackgroundTasks

# --- Path setup: allow importing from the parent Code Reviewer package ---
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from app.config import GITHUB_WEBHOOK_SECRET, LOG_LEVEL
from app.review_orchestrator import process_pr_review

logging.basicConfig(level=LOG_LEVEL)
logger = logging.getLogger(__name__)

app = FastAPI(title="PR Review Bot — Unified Code Governance")


def verify_signature(payload_body: bytes, signature_header: str) -> bool:
    """Verify GitHub webhook signature (HMAC SHA-256)."""
    if not signature_header:
        logger.error("No signature header provided by GitHub.")
        return False
    hash_object = hmac.new(
        GITHUB_WEBHOOK_SECRET.encode("utf-8"),
        msg=payload_body,
        digestmod=hashlib.sha256,
    )
    expected_signature = "sha256=" + hash_object.hexdigest()
    return hmac.compare_digest(expected_signature, signature_header)


@app.post("/webhook")
async def webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str = Header(None),
):
    """
    GitHub Webhook endpoint for PR events.
    Triggers the full code governance review pipeline on PR open/update.
    """
    payload_body = await request.body()

    payload = await request.json()

    # Fast-path for GitHub ping event
    if "zen" in payload:
        return {"status": "ok", "message": "Pong!", "zen": payload.get("zen")}

    # Signature verification
    if GITHUB_WEBHOOK_SECRET and not verify_signature(payload_body, x_hub_signature_256):
        logger.warning(f"Invalid webhook signature received. Expected via secret, got: {x_hub_signature_256}")
        raise HTTPException(status_code=401, detail="Invalid signature")

    # We only care about pull_request events
    if "pull_request" not in payload:
        return {"status": "ignored", "reason": "Not a pull_request event"}

    action = payload.get("action")
    if action not in ["opened", "synchronize", "reopened"]:
        return {"status": "ignored", "reason": f"Action '{action}' is not handled"}

    pr_metadata = payload.get("pull_request", {})
    repo_metadata = payload.get("repository", {})

    repo_full_name = repo_metadata.get("full_name")
    pr_number = pr_metadata.get("number")

    if not repo_full_name or not pr_number:
        raise HTTPException(status_code=400, detail="Missing repository or PR number")

    logger.info(f"PR webhook received: {repo_full_name}#{pr_number} (action={action})")

    # Queue the review pipeline as a background task
    background_tasks.add_task(process_pr_review, repo_full_name, pr_number)

    return {
        "status": "accepted",
        "message": f"Review queued for {repo_full_name}#{pr_number}",
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "service": "PR Review Bot"}
