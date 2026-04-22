import os
import firebase_admin
from firebase_admin import credentials, firestore
from dotenv import load_dotenv
from models import RiskReport

load_dotenv()

FIREBASE_CREDENTIALS_PATH = os.getenv("FIREBASE_CREDENTIALS_PATH", "./firebase-credentials.json")

_db: firestore.Client | None = None


def _get_db() -> firestore.Client:
    global _db
    if _db is None:
        if not firebase_admin._apps:
            cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)
            firebase_admin.initialize_app(cred)
        _db = firestore.client()
    return _db


def save_report(report: RiskReport) -> str:
    """
    Save a RiskReport to Firestore.
    Path: repositories/{repo_id}/pull_requests/{pr_number}
    Returns the Firestore document path.
    """
    db = _get_db()
    repo_id = report.repo.replace("/", "_")
    doc_ref = (
        db.collection("repositories")
        .document(repo_id)
        .collection("pull_requests")
        .document(str(report.pr_number))
    )
    doc_ref.set(report.model_dump())
    return doc_ref.path


def get_report(repo_full_name: str, pr_number: int) -> dict | None:
    """Fetch a report from Firestore. Returns None if not found."""
    db = _get_db()
    repo_id = repo_full_name.replace("/", "_")
    doc = (
        db.collection("repositories")
        .document(repo_id)
        .collection("pull_requests")
        .document(str(pr_number))
        .get()
    )
    return doc.to_dict() if doc.exists else None


def list_reports(repo_full_name: str, limit: int = 20) -> list[dict]:
    """List the most recent reports for a repo, ordered by creation time."""
    db = _get_db()
    repo_id = repo_full_name.replace("/", "_")
    docs = (
        db.collection("repositories")
        .document(repo_id)
        .collection("pull_requests")
        .order_by("created_at", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .stream()
    )
    return [doc.to_dict() for doc in docs]


def list_repositories() -> list[dict]:
    """List all tracked repositories."""
    db = _get_db()
    repos = db.collection("repositories").stream()
    return [{"id": doc.id, **doc.to_dict()} for doc in repos]


def save_repository(repo_full_name: str, metadata: dict) -> None:
    """Register a repository in Firestore."""
    db = _get_db()
    repo_id = repo_full_name.replace("/", "_")
    db.collection("repositories").document(repo_id).set(
        {"full_name": repo_full_name, **metadata}, merge=True
    )
