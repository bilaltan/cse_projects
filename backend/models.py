from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RiskCategory(str, Enum):
    AUTHENTICATION = "Authentication"
    AUTHORIZATION = "Authorization"
    INPUT_HANDLING = "Input Handling"
    SECRETS = "Secrets / Credentials"
    CRYPTOGRAPHY = "Cryptography"
    PRIVILEGED_OPS = "Privileged Ops / SQL"


class LineChange(BaseModel):
    line_no: int
    content: str
    change_type: str  # "added" | "removed" | "context"


class HunkDiff(BaseModel):
    start_line: int
    lines: list[LineChange]


class FileDiff(BaseModel):
    path: str
    language: str  # "python" | "javascript" | "typescript" | "unknown"
    lines_added: int
    lines_removed: int
    hunks: list[HunkDiff]


class RiskFinding(BaseModel):
    file: str
    line_start: int
    line_end: int
    category: RiskCategory
    severity: Severity
    matched_pattern: str
    raw_code_snippet: str
    cwe_id: Optional[str] = None
    # Populated by Gemini enricher
    explanation: Optional[str] = None
    reviewer_checklist: Optional[list[str]] = None
    ai_severity: Optional[Severity] = None


SEVERITY_WEIGHTS = {
    Severity.LOW: 1,
    Severity.MEDIUM: 3,
    Severity.HIGH: 7,
    Severity.CRITICAL: 15,
}


class FileRiskScore(BaseModel):
    path: str
    language: str
    score: float = Field(ge=0, le=100)
    finding_count: int
    top_severity: Optional[Severity] = None


class RiskReport(BaseModel):
    repo: str
    pr_number: int
    pr_title: str
    pr_url: str
    overall_score: float = Field(ge=0, le=100)
    file_scores: list[FileRiskScore]
    findings: list[RiskFinding]
    category_breakdown: dict[str, int]
    top_files: list[str]
    analysis_time_seconds: float
    created_at: str
