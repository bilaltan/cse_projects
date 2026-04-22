from datetime import datetime, timezone
from collections import defaultdict
from models import (
    FileDiff,
    RiskFinding,
    RiskReport,
    FileRiskScore,
    Severity,
    SEVERITY_WEIGHTS,
)


def generate_report(
    pr_metadata: dict,
    file_diffs: list[FileDiff],
    findings: list[RiskFinding],
    analysis_time_seconds: float,
) -> RiskReport:
    """
    Aggregate findings into a RiskReport with per-file scores and an
    overall PR risk score (0–100).
    """
    # --- Per-file stats ---
    file_findings: dict[str, list[RiskFinding]] = defaultdict(list)
    for f in findings:
        file_findings[f.file].append(f)

    file_language_map = {fd.path: fd.language for fd in file_diffs}
    file_scores: list[FileRiskScore] = []

    max_possible_per_file = SEVERITY_WEIGHTS[Severity.CRITICAL] * 10  # cap denominator

    for path, file_f_list in file_findings.items():
        raw_score = sum(SEVERITY_WEIGHTS[f.severity] for f in file_f_list)
        normalized = min(100.0, (raw_score / max_possible_per_file) * 100)
        top_sev = max(file_f_list, key=lambda f: SEVERITY_WEIGHTS[f.severity]).severity

        file_scores.append(
            FileRiskScore(
                path=path,
                language=file_language_map.get(path, "unknown"),
                score=round(normalized, 1),
                finding_count=len(file_f_list),
                top_severity=top_sev,
            )
        )

    file_scores.sort(key=lambda x: x.score, reverse=True)

    # --- Overall PR score ---
    if file_scores:
        total_raw = sum(SEVERITY_WEIGHTS[f.severity] for f in findings)
        max_possible_pr = max_possible_per_file * max(len(file_scores), 1)
        overall = min(100.0, (total_raw / max_possible_pr) * 100)
    else:
        overall = 0.0

    # --- Category breakdown ---
    category_breakdown: dict[str, int] = defaultdict(int)
    for f in findings:
        category_breakdown[f.category.value] += 1

    # --- Top files (up to 3) ---
    top_files = [fs.path for fs in file_scores[:3]]

    return RiskReport(
        repo=pr_metadata["repo"],
        pr_number=pr_metadata["number"],
        pr_title=pr_metadata["title"],
        pr_url=pr_metadata["url"],
        overall_score=round(overall, 1),
        file_scores=file_scores,
        findings=findings,
        category_breakdown=dict(category_breakdown),
        top_files=top_files,
        analysis_time_seconds=round(analysis_time_seconds, 2),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
