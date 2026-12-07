from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_TOKEN_PATTERNS = (
    re.compile(r"\bdapi[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
)
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_NON_PERSONAL_EMAIL_DOMAINS = (
    ".example",
    ".invalid",
    "example.com",
    "users.noreply.github.com",
)
_WORKSPACE_HOST_PATTERN = re.compile(r"dbc-[a-z0-9-]+\.cloud\.databricks\.com", re.IGNORECASE)
_PRIVATE_PROFILE_PATTERN = re.compile(r'(?im)"profile"\s*:\s*"(?!<your-profile>)[^"]+"')
_LIVE_RECEIPT = Path("docs/LIVE_VERIFICATION_RECEIPT.json")


def _project_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return [
        ROOT / path
        for path in result.stdout.splitlines()
        if (ROOT / path).is_file()
    ]


def test_banned_engine_name_is_absent_from_runtime_and_resource_files() -> None:
    scan_roots = (
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
        ROOT / "src",
        ROOT / "notebooks",
        ROOT / "apps",
        ROOT / "resources",
    )
    violations: list[str] = []
    for scan_root in scan_roots:
        paths = [scan_root] if scan_root.is_file() else scan_root.rglob("*")
        for path in paths:
            if not path.is_file():
                continue
            try:
                text = path.read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                continue
            if "duckdb" in text.casefold():
                violations.append(str(path.relative_to(ROOT)))

    assert not violations, f"Forbidden engine name found in: {sorted(set(violations))}"


def test_markdown_contains_no_mermaid_code_fences() -> None:
    markdown_files = [path for path in _project_files() if path.suffix.lower() == ".md"]
    violations = [
        str(path.relative_to(ROOT))
        for path in markdown_files
        if "```mermaid" in path.read_text(encoding="utf-8", errors="ignore").casefold()
    ]

    assert not violations, f"Mermaid code fences found in: {violations}"


def test_project_files_contain_no_hardcoded_tokens_or_personal_emails() -> None:
    violations: list[str] = []
    for path in _project_files():
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        if any(pattern.search(text) for pattern in _TOKEN_PATTERNS):
            violations.append(f"{path.relative_to(ROOT)}: token-like credential")

        relative = path.relative_to(ROOT)
        is_vendored_minified_js = (
            relative.parts[:2] == ("video", "assets") and path.name.endswith(".min.js")
        )
        if not is_vendored_minified_js:
            for match in _EMAIL_PATTERN.finditer(text):
                domain = match.group().rsplit("@", maxsplit=1)[-1].casefold()
                if not any(domain.endswith(allowed) for allowed in _NON_PERSONAL_EMAIL_DOMAINS):
                    violations.append(f"{relative}: email address")

    assert not violations, f"Sensitive literals found: {violations}"


def test_release_files_contain_no_workspace_hosts_or_private_cli_profiles() -> None:
    violations: list[str] = []
    pending_receipt_scrub = False
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", _LIVE_RECEIPT.as_posix()],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    receipt_is_tracked = tracked.returncode == 0

    for path in _project_files():
        relative = path.relative_to(ROOT)
        if path.name == ".live_ids.json":
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue

        has_private_data = _WORKSPACE_HOST_PATTERN.search(text) or _PRIVATE_PROFILE_PATTERN.search(
            text
        )
        if relative == _LIVE_RECEIPT and has_private_data and not receipt_is_tracked:
            pending_receipt_scrub = True
            continue
        if _WORKSPACE_HOST_PATTERN.search(text):
            violations.append(f"{relative}: workspace hostname")
        if _PRIVATE_PROFILE_PATTERN.search(text):
            violations.append(f"{relative}: private CLI profile")

    assert not violations, f"Private workspace details found: {violations}"
    if pending_receipt_scrub:
        pytest.skip("Untracked live verification receipt awaits scrubbing by its owner.")
