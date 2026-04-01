import asyncio
import hashlib
import hmac
import os
import time

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import firebase_client
import github_client
from diff_extractor import parse_diff
from gemini_enricher import enrich_findings
from models import RiskReport
from report_generator import generate_report
from risk_classifier import classify

load_dotenv()

GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")

app = FastAPI(title="GitRisk Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to your frontend domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Webhook signature validation
# ---------------------------------------------------------------------------

def _verify_signature(payload: bytes, signature_header: str | None) -> bool:
    if not GITHUB_WEBHOOK_SECRET or not signature_header:
        return not GITHUB_WEBHOOK_SECRET  # Allow if no secret configured (dev only)
    if not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        GITHUB_WEBHOOK_SECRET.encode(), msg=payload, digestmod=hashlib.sha256
    ).hexdigest()
    provided = signature_header[len("sha256="):]
    return hmac.compare_digest(expected, provided)


# ---------------------------------------------------------------------------
# Core analysis pipeline (runs in background)
# ---------------------------------------------------------------------------

async def run_analysis(repo_full_name: str, pr_number: int) -> None:
    t_start = time.time()
    print(f"[pipeline] Starting analysis for {repo_full_name}#{pr_number}")

    try:
        pr = github_client.get_pull_request(repo_full_name, pr_number)
        pr_meta = github_client.get_pr_metadata(pr)
        raw_diff = github_client.get_diff(pr)

        file_diffs = parse_diff(raw_diff)
        if not file_diffs:
            print(f"[pipeline] No supported files in diff for {repo_full_name}#{pr_number}")
            return

        findings = classify(file_diffs)
        print(f"[pipeline] {len(findings)} raw findings in {len(file_diffs)} files")

        # Gemini enrichment (skip if no API key)
        if os.getenv("GEMINI_API_KEY"):
            file_language_map = {fd.path: fd.language for fd in file_diffs}
            findings = await enrich_findings(findings, file_language_map)
        else:
            print("[pipeline] GEMINI_API_KEY not set — skipping enrichment")

        report = generate_report(
            pr_meta, file_diffs, findings, time.time() - t_start
        )
        firebase_client.save_report(report)
        github_client.post_pr_comment(pr, github_client.build_risk_comment(report))
        print(f"[pipeline] Done for {repo_full_name}#{pr_number} in {report.analysis_time_seconds}s")

    except Exception as e:
        print(f"[pipeline] ERROR for {repo_full_name}#{pr_number}: {e}")
        raise


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/webhook/github")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    payload_bytes = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not _verify_signature(payload_bytes, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    event = request.headers.get("X-GitHub-Event")
    if event != "pull_request":
        return JSONResponse({"ignored": True, "event": event})

    payload = await request.json()
    action = payload.get("action")
    if action not in ("opened", "synchronize", "reopened"):
        return JSONResponse({"ignored": True, "action": action})

    repo_full_name: str = payload["repository"]["full_name"]
    pr_number: int = payload["pull_request"]["number"]

    background_tasks.add_task(run_analysis, repo_full_name, pr_number)
    return JSONResponse({"accepted": True, "repo": repo_full_name, "pr": pr_number})


@app.get("/reports/{repo_owner}/{repo_name}/{pr_number}")
def get_report(repo_owner: str, repo_name: str, pr_number: int):
    repo_full_name = f"{repo_owner}/{repo_name}"
    report = firebase_client.get_report(repo_full_name, pr_number)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@app.get("/reports/{repo_owner}/{repo_name}")
def list_reports(repo_owner: str, repo_name: str, limit: int = 20):
    repo_full_name = f"{repo_owner}/{repo_name}"
    return firebase_client.list_reports(repo_full_name, limit)


@app.get("/repositories")
def list_repositories():
    return firebase_client.list_repositories()


@app.post("/repositories/{repo_owner}/{repo_name}")
def register_repository(repo_owner: str, repo_name: str):
    repo_full_name = f"{repo_owner}/{repo_name}"
    firebase_client.save_repository(repo_full_name, {"owner": repo_owner, "name": repo_name})
    return {"registered": repo_full_name}


@app.post("/analyze/{repo_owner}/{repo_name}/{pr_number}")
async def trigger_analysis(
    repo_owner: str, repo_name: str, pr_number: int, background_tasks: BackgroundTasks
):
    """Manually trigger analysis for a PR (useful for testing without a live webhook)."""
    repo_full_name = f"{repo_owner}/{repo_name}"
    background_tasks.add_task(run_analysis, repo_full_name, pr_number)
    return {"accepted": True, "repo": repo_full_name, "pr": pr_number}
