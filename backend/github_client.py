import os
import re
import httpx
from github import Github, GithubException
from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")

_gh_client: Github | None = None


def get_github_client() -> Github:
    global _gh_client
    if _gh_client is None:
        if not GITHUB_TOKEN:
            raise RuntimeError("GITHUB_TOKEN environment variable not set")
        _gh_client = Github(GITHUB_TOKEN)
    return _gh_client


def get_pull_request(repo_full_name: str, pr_number: int):
    """Return a PyGithub PullRequest object."""
    gh = get_github_client()
    repo = gh.get_repo(repo_full_name)
    return repo.get_pull(pr_number)


def get_diff(pr) -> str:
    """Fetch the raw unified diff of a pull request via the GitHub API."""
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3.diff",
    }
    url = pr.url
    response = httpx.get(url, headers=headers, follow_redirects=True)
    response.raise_for_status()
    return response.text


def get_pr_metadata(pr) -> dict:
    """Extract key metadata from a PR object."""
    return {
        "number": pr.number,
        "title": pr.title,
        "url": pr.html_url,
        "repo": pr.base.repo.full_name,
        "author": pr.user.login,
        "base_branch": pr.base.ref,
        "head_branch": pr.head.ref,
        "changed_files": pr.changed_files,
        "additions": pr.additions,
        "deletions": pr.deletions,
    }


def post_pr_comment(pr, body: str) -> None:
    """Post a review comment on a pull request."""
    try:
        pr.create_issue_comment(body)
    except GithubException as e:
        print(f"[github_client] Failed to post PR comment: {e}")


def build_risk_comment(report) -> str:
    """Format a GitRisk risk summary as a GitHub-flavored Markdown PR comment."""
    severity_emoji = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}

    lines = [
        "## 🔐 GitRisk Security Analysis",
        "",
        f"**Overall Risk Score:** `{report.overall_score:.0f} / 100`",
        "",
    ]

    if not report.findings:
        lines += ["✅ No security-relevant changes detected in this PR."]
        return "\n".join(lines)

    lines += [
        f"**{len(report.findings)} finding(s)** across **{len(report.file_scores)} file(s)**",
        "",
        "### Top Risk Files",
        "| File | Score | Findings |",
        "|---|---|---|",
    ]
    for fs in sorted(report.file_scores, key=lambda x: x.score, reverse=True)[:5]:
        emoji = severity_emoji.get(fs.top_severity or "LOW", "🟢")
        lines.append(f"| `{fs.path}` | {emoji} `{fs.score:.0f}` | {fs.finding_count} |")

    lines += [
        "",
        "### Risk Categories",
    ]
    for cat, count in sorted(report.category_breakdown.items(), key=lambda x: x[1], reverse=True):
        lines.append(f"- **{cat}**: {count} finding(s)")

    lines += [
        "",
        f"🔍 [View full report on GitRisk dashboard](https://gitrisk.example.com/pr/{report.repo}/{report.pr_number})",
        "",
        f"*Analyzed in {report.analysis_time_seconds:.1f}s*",
    ]
    return "\n".join(lines)
