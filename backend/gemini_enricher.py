import asyncio
import os
from dotenv import load_dotenv
import google.generativeai as genai
from models import RiskFinding, Severity

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-1.5-flash"  # Fast + cheap; swap to gemini-1.5-pro for higher accuracy
MAX_CONCURRENT = 5  # Max parallel Gemini calls

genai.configure(api_key=GEMINI_API_KEY)
_model = genai.GenerativeModel(GEMINI_MODEL)


PROMPT_TEMPLATE = """You are a security code reviewer. A pull request contains the following code change in a {language} file:

File: {file}
Line {line}: `{code_snippet}`

This line was flagged by an automated rule as a potential `{category}` risk (rule matched: "{matched_pattern}").

Please respond in this exact JSON format (no markdown, no extra text):
{{
  "explanation": "<1-2 sentence explanation of why this specific code change could be a security risk>",
  "reviewer_checklist": [
    "<specific thing reviewer should verify #1>",
    "<specific thing reviewer should verify #2>",
    "<specific thing reviewer should verify #3>"
  ],
  "ai_severity": "<LOW|MEDIUM|HIGH|CRITICAL>",
  "cwe_id": "<CWE-XXX or null>"
}}
"""


async def _enrich_single(finding: RiskFinding, language: str) -> RiskFinding:
    """Call Gemini for one RiskFinding. Returns enriched finding."""
    prompt = PROMPT_TEMPLATE.format(
        language=language,
        file=finding.file,
        line=finding.line_start,
        code_snippet=finding.raw_code_snippet,
        category=finding.category.value,
        matched_pattern=finding.matched_pattern,
    )
    try:
        response = await asyncio.to_thread(_model.generate_content, prompt)
        import json, re
        raw = response.text.strip()
        # Strip markdown code fences if present
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        data = json.loads(raw)

        finding.explanation = data.get("explanation")
        finding.reviewer_checklist = data.get("reviewer_checklist", [])
        ai_sev = data.get("ai_severity", "").upper()
        if ai_sev in Severity.__members__:
            finding.ai_severity = Severity(ai_sev)
        if data.get("cwe_id") and not finding.cwe_id:
            finding.cwe_id = data["cwe_id"]

    except Exception as e:
        print(f"[gemini_enricher] Failed to enrich finding in {finding.file}:{finding.line_start} — {e}")
        finding.explanation = "Automated enrichment unavailable."
        finding.reviewer_checklist = ["Review this change manually for security implications."]

    return finding


async def enrich_findings(
    findings: list[RiskFinding], file_language_map: dict[str, str]
) -> list[RiskFinding]:
    """
    Enrich all findings with Gemini explanations.
    Runs up to MAX_CONCURRENT calls in parallel.
    """
    if not findings:
        return findings

    semaphore = asyncio.Semaphore(MAX_CONCURRENT)

    async def bounded_enrich(finding: RiskFinding) -> RiskFinding:
        async with semaphore:
            lang = file_language_map.get(finding.file, "unknown")
            # Small jitter to avoid burst rate limits
            await asyncio.sleep(0.1)
            return await _enrich_single(finding, lang)

    enriched = await asyncio.gather(*[bounded_enrich(f) for f in findings])
    return list(enriched)
