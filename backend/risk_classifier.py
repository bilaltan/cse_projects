import re
from models import FileDiff, RiskFinding, RiskCategory, Severity
from diff_extractor import get_added_lines


# ---------------------------------------------------------------------------
# Risk rule definitions
# Each rule: (pattern, category, severity, cwe_id, label)
# ---------------------------------------------------------------------------

PYTHON_RULES: list[tuple[re.Pattern, RiskCategory, Severity, str, str]] = [
    # Authentication
    (re.compile(r"\b(login|authenticate|check_password|verify_token|verify_password|set_password)\s*\(", re.I), RiskCategory.AUTHENTICATION, Severity.HIGH, "CWE-287", "auth function call"),
    (re.compile(r"request\.(user|session)\b"), RiskCategory.AUTHENTICATION, Severity.MEDIUM, "CWE-287", "session/user access"),
    # Authorization
    (re.compile(r"@(requires_role|permission_required|login_required|admin_required)\b"), RiskCategory.AUTHORIZATION, Severity.HIGH, "CWE-285", "authorization decorator"),
    (re.compile(r"\b(has_perm|is_superuser|is_staff|is_admin)\b"), RiskCategory.AUTHORIZATION, Severity.MEDIUM, "CWE-285", "privilege check"),
    # Input Handling
    (re.compile(r"\beval\s*\("), RiskCategory.INPUT_HANDLING, Severity.CRITICAL, "CWE-95", "eval() usage"),
    (re.compile(r"\bexec\s*\("), RiskCategory.INPUT_HANDLING, Severity.CRITICAL, "CWE-95", "exec() usage"),
    (re.compile(r"pickle\.(loads?|dumps?|load)\s*\("), RiskCategory.INPUT_HANDLING, Severity.HIGH, "CWE-502", "pickle deserialization"),
    (re.compile(r"yaml\.load\s*\((?!.*Loader=yaml\.SafeLoader)"), RiskCategory.INPUT_HANDLING, Severity.HIGH, "CWE-502", "unsafe yaml.load"),
    (re.compile(r"request\.(data|json|form|args|POST|GET)\b"), RiskCategory.INPUT_HANDLING, Severity.MEDIUM, "CWE-20", "unvalidated user input"),
    (re.compile(r"json\.loads?\s*\("), RiskCategory.INPUT_HANDLING, Severity.LOW, "CWE-20", "JSON deserialization"),
    # Secrets / Credentials
    (re.compile(r'(password|passwd|secret|api_key|apikey|token|private_key)\s*=\s*["\'][^"\']+["\']', re.I), RiskCategory.SECRETS, Severity.CRITICAL, "CWE-798", "hardcoded credential"),
    (re.compile(r'(AWS_SECRET|DATABASE_URL|DB_PASSWORD)\s*=\s*["\'][^"\']+["\']', re.I), RiskCategory.SECRETS, Severity.CRITICAL, "CWE-798", "hardcoded cloud credential"),
    # Cryptography
    (re.compile(r"\bhashlib\.(md5|sha1)\s*\("), RiskCategory.CRYPTOGRAPHY, Severity.MEDIUM, "CWE-327", "weak hash algorithm"),
    (re.compile(r"\b(DES|RC4|Blowfish)\b"), RiskCategory.CRYPTOGRAPHY, Severity.HIGH, "CWE-327", "weak cipher"),
    (re.compile(r"random\.(random|randint|choice)\s*\("), RiskCategory.CRYPTOGRAPHY, Severity.MEDIUM, "CWE-338", "non-cryptographic random"),
    # Privileged Ops / SQL
    (re.compile(r"\bos\.(system|popen)\s*\("), RiskCategory.PRIVILEGED_OPS, Severity.CRITICAL, "CWE-78", "OS command execution"),
    (re.compile(r"\bsubprocess\.(run|call|Popen|check_output)\s*\("), RiskCategory.PRIVILEGED_OPS, Severity.HIGH, "CWE-78", "subprocess call"),
    (re.compile(r'(execute|cursor\.execute)\s*\(.*%\s*["\']|\.format\s*\(|f"[^"]*SELECT|f\'[^\']*SELECT', re.I), RiskCategory.PRIVILEGED_OPS, Severity.HIGH, "CWE-89", "potential SQL injection"),
    (re.compile(r"\bos\.(chmod|chown|setuid|setgid)\s*\("), RiskCategory.PRIVILEGED_OPS, Severity.HIGH, "CWE-732", "file permission change"),
]

JS_TS_RULES: list[tuple[re.Pattern, RiskCategory, Severity, str, str]] = [
    # Authentication
    (re.compile(r"\b(authenticate|verifyToken|verify_token|checkPassword|loginUser)\s*\(", re.I), RiskCategory.AUTHENTICATION, Severity.HIGH, "CWE-287", "auth function call"),
    (re.compile(r"passport\.(use|authenticate)\s*\("), RiskCategory.AUTHENTICATION, Severity.MEDIUM, "CWE-287", "passport.js auth"),
    (re.compile(r"req\.(user|session)\b"), RiskCategory.AUTHENTICATION, Severity.MEDIUM, "CWE-287", "session/user access"),
    # Authorization
    (re.compile(r"\b(isAdmin|checkPermission|authorize|requiresRole|hasRole)\s*\(", re.I), RiskCategory.AUTHORIZATION, Severity.HIGH, "CWE-285", "authorization check"),
    (re.compile(r"req\.user\.role\b"), RiskCategory.AUTHORIZATION, Severity.MEDIUM, "CWE-285", "role-based check"),
    # Input Handling
    (re.compile(r"\beval\s*\("), RiskCategory.INPUT_HANDLING, Severity.CRITICAL, "CWE-95", "eval() usage"),
    (re.compile(r"innerHTML\s*="), RiskCategory.INPUT_HANDLING, Severity.HIGH, "CWE-79", "innerHTML assignment (XSS)"),
    (re.compile(r"dangerouslySetInnerHTML"), RiskCategory.INPUT_HANDLING, Severity.HIGH, "CWE-79", "dangerouslySetInnerHTML (XSS)"),
    (re.compile(r"req\.(body|query|params)\b"), RiskCategory.INPUT_HANDLING, Severity.MEDIUM, "CWE-20", "unvalidated user input"),
    (re.compile(r"JSON\.parse\s*\("), RiskCategory.INPUT_HANDLING, Severity.LOW, "CWE-20", "JSON deserialization"),
    (re.compile(r"document\.(write|writeln)\s*\("), RiskCategory.INPUT_HANDLING, Severity.HIGH, "CWE-79", "document.write (XSS)"),
    # Secrets / Credentials
    (re.compile(r'(password|passwd|secret|apiKey|api_key|token|privateKey)\s*[:=]\s*["\'][^"\']+["\']', re.I), RiskCategory.SECRETS, Severity.CRITICAL, "CWE-798", "hardcoded credential"),
    (re.compile(r'process\.env\.[A-Z_]+=\s*["\'][^"\']+["\']', re.I), RiskCategory.SECRETS, Severity.HIGH, "CWE-798", "env var override with literal"),
    # Cryptography
    (re.compile(r"\bcrypto\.createHash\s*\(\s*[\"'](md5|sha1)[\"']"), RiskCategory.CRYPTOGRAPHY, Severity.MEDIUM, "CWE-327", "weak hash algorithm"),
    (re.compile(r"jwt\.sign\s*\("), RiskCategory.CRYPTOGRAPHY, Severity.MEDIUM, "CWE-347", "JWT signing"),
    (re.compile(r"Math\.random\s*\(\s*\)"), RiskCategory.CRYPTOGRAPHY, Severity.MEDIUM, "CWE-338", "non-cryptographic random"),
    # Privileged Ops / SQL
    (re.compile(r"child_process\.(exec|spawn|execSync|spawnSync)\s*\("), RiskCategory.PRIVILEGED_OPS, Severity.CRITICAL, "CWE-78", "child_process execution"),
    (re.compile(r"require\s*\(\s*[\"']child_process[\"']\s*\)"), RiskCategory.PRIVILEGED_OPS, Severity.HIGH, "CWE-78", "child_process import"),
    (re.compile(r"(query|db\.execute)\s*\(\s*`[^`]*(SELECT|INSERT|UPDATE|DELETE)", re.I), RiskCategory.PRIVILEGED_OPS, Severity.HIGH, "CWE-89", "potential SQL injection (template literal)"),
    (re.compile(r'\.(query|execute)\s*\(\s*["\'].*\+'), RiskCategory.PRIVILEGED_OPS, Severity.HIGH, "CWE-89", "potential SQL injection (string concat)"),
]

RULES_BY_LANGUAGE = {
    "python": PYTHON_RULES,
    "javascript": JS_TS_RULES,
    "typescript": JS_TS_RULES,
}


def classify(file_diffs: list[FileDiff]) -> list[RiskFinding]:
    """Run all rule sets over the added lines of each file diff."""
    findings: list[RiskFinding] = []

    for file_diff in file_diffs:
        rules = RULES_BY_LANGUAGE.get(file_diff.language, [])
        if not rules:
            continue

        added_lines = get_added_lines(file_diff)

        for line in added_lines:
            for pattern, category, severity, cwe_id, label in rules:
                if pattern.search(line.content):
                    findings.append(
                        RiskFinding(
                            file=file_diff.path,
                            line_start=line.line_no,
                            line_end=line.line_no,
                            category=category,
                            severity=severity,
                            matched_pattern=label,
                            raw_code_snippet=line.content.strip(),
                            cwe_id=cwe_id,
                        )
                    )
                    break  # One finding per line (highest priority rule wins)

    return findings
