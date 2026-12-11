"""CLI entry point for the Linux-native RPA Challenge automation."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

from src.browser_automation import AutomationError, RPAChallengeAutomator
from src.config import AppConfig, DEFAULT_CHALLENGE_URL
from src.excel_handler import DataValidationError, load_and_validate_excel
from src.logger_setup import setup_logging
from src.reporter import (
    ExecutionReport,
    build_validation_dict,
    get_runtime_platform,
    utc_now_iso,
    write_execution_reports,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        description="Linux-native RPA Challenge employee onboarding automation."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--headless",
        action="store_true",
        help="Run Chromium in headless mode (default).",
    )
    mode_group.add_argument(
        "--headed",
        action="store_true",
        help="Run Chromium in headed mode (requires DISPLAY/Wayland).",
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_CHALLENGE_URL,
        help=f"Target RPA Challenge URL (default: {DEFAULT_CHALLENGE_URL}).",
    )
    parser.add_argument(
        "--input-file",
        type=Path,
        default=None,
        help="Path to Excel file to save/read (default: data/challenge.xlsx).",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Skip clicking Download Excel and validate/use --input-file directly.",
    )
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=30000,
        help="Playwright timeout in milliseconds (default: 30000).",
    )
    parser.add_argument(
        "--slow-mo-ms",
        type=int,
        default=0,
        help="Optional Playwright slow-motion delay per action in ms (default: 0).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the end-to-end onboarding automation and persist logs and reports."""
    args = parse_args(argv)
    headless = not args.headed

    config = AppConfig(
        url=args.url,
        headless=headless,
        timeout_ms=args.timeout_ms,
        skip_download=args.skip_download,
        input_file=args.input_file,
        slow_mo_ms=args.slow_mo_ms,
    )
    config.ensure_directories()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    started_at = utc_now_iso()
    os_platform, py_version = get_runtime_platform()
    logger, log_file = setup_logging(config.logs_dir, run_id=run_id)
    rel_log_file = str(log_file.relative_to(config.project_root))

    logger.info("Initialized RPA Challenge run %s (headless=%s)", run_id, headless)

    validation_summary = None
    rounds = []
    outcome = None
    screenshots: list[str] = []
    status = "FAILED"
    error_message: str | None = None

    try:
        if config.skip_download:
            # Validate input upfront before launching browser if using a local file.
            _, validation_summary = load_and_validate_excel(
                config.resolved_input_file,
                sheet_name=config.sheet_name,
                logger=logger,
            )

        def _load_and_validate(excel_path: Path):
            return load_and_validate_excel(
                excel_path,
                sheet_name=config.sheet_name,
                logger=logger,
            )

        automator = RPAChallengeAutomator(config=config, logger=logger)
        artifacts, validation_summary = automator.run_full_workflow(_load_and_validate)
        rounds = artifacts.rounds
        outcome = artifacts.outcome
        screenshots = artifacts.screenshots
        status = "SUCCESS"
        logger.info("RPA Challenge workflow completed and verified successfully.")
        exit_code = 0
    except (DataValidationError, AutomationError) as exc:
        error_message = str(exc)
        logger.error("Workflow failed: %s", error_message)
        exit_code = 1
    except Exception as exc:
        error_message = f"Unexpected error: {exc}"
        logger.exception("Unhandled error during automation run")
        exit_code = 1

    finished_at = utc_now_iso()
    report = ExecutionReport(
        run_id=run_id,
        started_at_utc=started_at,
        finished_at_utc=finished_at,
        status=status,
        target_url=config.url,
        headless=config.headless,
        os_platform=os_platform,
        python_version=py_version,
        log_file=rel_log_file,
        validation=build_validation_dict(validation_summary),
        rounds=rounds,
        outcome=outcome,
        screenshots=screenshots,
        error_message=error_message,
    )
    json_path, md_path = write_execution_reports(report, config.reports_dir)
    logger.info("Execution reports saved: %s, %s", json_path, md_path)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
