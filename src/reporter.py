"""Execution report generation in JSON and Markdown formats."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from typing import Any

from src.excel_handler import ValidationSummary


@dataclass
class RoundExecutionResult:
    """Telemetry recorded for a single employee submission round."""

    round_number: int
    employee_name: str
    email: str
    resolved_field_ids: dict[str, str]
    duration_ms: float
    status: str
    error: str | None = None


@dataclass
class ChallengeOutcome:
    """Parsed final score screen returned by rpachallenge.com."""

    congratulations_text: str
    result_message: str
    success_rate_percent: float
    fields_correct: int
    fields_total: int
    site_reported_ms: int | None
    verified: bool


@dataclass
class ExecutionReport:
    """Complete execution report persisted to JSON and Markdown."""

    run_id: str
    started_at_utc: str
    finished_at_utc: str
    status: str
    target_url: str
    headless: bool
    os_platform: str
    python_version: str
    log_file: str
    validation: dict[str, Any] | None = None
    rounds: list[RoundExecutionResult] = field(default_factory=list)
    outcome: ChallengeOutcome | None = None
    screenshots: list[str] = field(default_factory=list)
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "started_at_utc": self.started_at_utc,
            "finished_at_utc": self.finished_at_utc,
            "status": self.status,
            "target_url": self.target_url,
            "headless": self.headless,
            "os_platform": self.os_platform,
            "python_version": self.python_version,
            "log_file": self.log_file,
            "validation": self.validation,
            "rounds": [asdict(r) for r in self.rounds],
            "outcome": asdict(self.outcome) if self.outcome else None,
            "screenshots": self.screenshots,
            "error_message": self.error_message,
        }


def build_validation_dict(summary: ValidationSummary | None) -> dict[str, Any] | None:
    """Convert ValidationSummary to a JSON-serializable dictionary."""
    if summary is None:
        return None
    return asdict(summary)


def write_execution_reports(
    report: ExecutionReport,
    reports_dir: Path,
) -> tuple[Path, Path]:
    """Write JSON and Markdown execution reports and return their paths."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "execution_report.json"
    md_path = reports_dir / "execution_report.md"

    json_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    lines: list[str] = [
        "# RPA Challenge Execution Report",
        "",
        "## Summary",
        "",
        f"- **Run ID**: `{report.run_id}`",
        f"- **Status**: `{report.status}`",
        f"- **Started (UTC)**: `{report.started_at_utc}`",
        f"- **Finished (UTC)**: `{report.finished_at_utc}`",
        f"- **Target URL**: {report.target_url}",
        f"- **Browser Mode**: `{'headless' if report.headless else 'headed'}`",
        f"- **Platform**: `{report.os_platform}`",
        f"- **Python**: `{report.python_version}`",
        f"- **Log File**: `{report.log_file}`",
        "",
    ]

    if report.error_message:
        lines.extend(
            [
                "## Error",
                "",
                f"```text\n{report.error_message}\n```",
                "",
            ]
        )

    if report.validation:
        v = report.validation
        lines.extend(
            [
                "## Input Data Validation",
                "",
                f"- **File**: `{v.get('file_path')}`",
                f"- **Sheet**: `{v.get('sheet_name')}`",
                f"- **Rows Validated**: `{v.get('row_count')}`",
                f"- **Raw Headers**: `{v.get('raw_columns')}`",
                f"- **Normalized Headers**: `{v.get('normalized_columns')}`",
                f"- **Valid**: `{v.get('valid')}`",
                "",
            ]
        )

    if report.outcome:
        o = report.outcome
        lines.extend(
            [
                "## Final Challenge Verification",
                "",
                f"- **Headline**: {o.congratulations_text}",
                f"- **Result Message**: {o.result_message}",
                f"- **Success Rate**: `{o.success_rate_percent:.2f}%`",
                f"- **Fields Correct**: `{o.fields_correct} / {o.fields_total}`",
                f"- **Challenge Timer (ms)**: `{o.site_reported_ms}`",
                f"- **Verification Passed**: `{o.verified}`",
                "",
            ]
        )

    if report.rounds:
        lines.extend(
            [
                "## Round-by-Round Execution",
                "",
                "| Round | Employee | Email | Duration (ms) | Status | Sample Dynamic Input IDs |",
                "|------:|----------|-------|--------------:|--------|--------------------------|",
            ]
        )
        for r in report.rounds:
            sample_ids = ", ".join(
                f"{k}={v}" for k, v in list(r.resolved_field_ids.items())[:3]
            )
            lines.append(
                f"| {r.round_number} | {r.employee_name} | {r.email} | "
                f"{r.duration_ms:.1f} | {r.status} | `{sample_ids}` |"
            )
        lines.append("")

    if report.screenshots:
        lines.extend(["## Captured Screenshots", ""])
        for shot in report.screenshots:
            lines.append(f"- `{shot}`")
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_runtime_platform() -> tuple[str, str]:
    """Return (os_platform, python_version)."""
    return platform.platform(), platform.python_version()
