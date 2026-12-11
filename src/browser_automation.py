"""Playwright browser automation for the RPA Challenge web workflow."""

from dataclasses import dataclass
import logging
from pathlib import Path
import re
import time

from playwright.sync_api import Browser, BrowserContext, Locator, Page, sync_playwright

from src.config import AppConfig
from src.excel_handler import EmployeeRecord
from src.reporter import ChallengeOutcome, RoundExecutionResult

RESULT_REGEX = re.compile(
    r"Your success rate is\s+(?P<rate>\d+(?:\.\d+)?)%\s*"
    r"\(\s*(?P<correct>\d+)\s+out of\s+(?P<total>\d+)\s+fields\s*\)\s*"
    r"(?:in\s+(?P<ms>\d+)\s+milliseconds)?",
    re.IGNORECASE,
)


class AutomationError(RuntimeError):
    """Raised when browser automation or verification fails."""


def parse_challenge_result(
    congratulations_text: str,
    result_message: str,
    expected_total_fields: int,
) -> ChallengeOutcome:
    """Parse and validate the final score text returned by rpachallenge.com."""
    match = RESULT_REGEX.search(result_message)
    if not match:
        raise AutomationError(
            f"Could not parse final RPA Challenge result message: {result_message!r}"
        )

    rate = float(match.group("rate"))
    correct = int(match.group("correct"))
    total = int(match.group("total"))
    ms_str = match.group("ms")
    site_ms = int(ms_str) if ms_str is not None else None

    verified = (
        rate == 100.0
        and correct == expected_total_fields
        and total == expected_total_fields
    )

    return ChallengeOutcome(
        congratulations_text=congratulations_text.strip(),
        result_message=result_message.strip(),
        success_rate_percent=rate,
        fields_correct=correct,
        fields_total=total,
        site_reported_ms=site_ms,
        verified=verified,
    )


@dataclass
class BrowserRunArtifacts:
    """Artifacts collected during the browser automation phase."""

    downloaded_excel_path: Path
    rounds: list[RoundExecutionResult]
    outcome: ChallengeOutcome
    screenshots: list[str]


class RPAChallengeAutomator:
    """Automates downloading the onboarding sheet and submitting dynamic forms."""

    def __init__(self, config: AppConfig, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger

    def _capture_screenshot(
        self, page: Page, filename: str, screenshots: list[str]
    ) -> Path:
        target = self.config.screenshots_dir / filename
        page.screenshot(path=str(target), full_page=True)
        rel_path = str(target.relative_to(self.config.project_root))
        screenshots.append(rel_path)
        self.logger.info("Captured screenshot: %s", rel_path)
        return target

    def _resolve_input_by_label(self, page: Page, label_text: str) -> Locator:
        """Locate the input anchored to a specific visible form label."""
        xpath_locator = page.locator(
            f"xpath=//label[normalize-space(.)='{label_text}']/..//input"
        )
        if xpath_locator.count() == 1:
            return xpath_locator.first

        container_locator = page.locator(
            "rpa1-field",
            has=page.locator(
                "label",
                has_text=re.compile(rf"^\s*{re.escape(label_text)}\s*$"),
            ),
        ).locator("input")
        if container_locator.count() >= 1:
            return container_locator.first

        raise AutomationError(
            f"Unable to uniquely resolve dynamic input for label '{label_text}'."
        )

    def _download_excel(self, page: Page, target_path: Path) -> Path:
        """Click 'Download Excel' on the RPA Challenge page and persist the file."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        download_locator = page.locator("a", has_text="Download Excel").first
        download_locator.wait_for(state="visible", timeout=self.config.timeout_ms)

        self.logger.info("Clicking 'Download Excel' to fetch onboarding spreadsheet...")
        with page.expect_download(timeout=self.config.timeout_ms) as download_info:
            download_locator.click()

        download = download_info.value
        download.save_as(str(target_path))
        self.logger.info(
            "Saved downloaded Excel file (%s -> %s)",
            download.suggested_filename,
            target_path,
        )
        return target_path

    def _start_challenge(self, page: Page) -> None:
        """Click the 'Start' button to begin the timed RPA Challenge."""
        start_btn = page.locator("button:has-text('Start')").first
        if start_btn.count() == 0:
            start_btn = page.locator("a:has-text('Start')").first
        start_btn.wait_for(state="visible", timeout=self.config.timeout_ms)
        start_btn.click()
        self.logger.info("Clicked 'Start' button; challenge round 1 active.")

    def _fill_and_submit_round(
        self,
        page: Page,
        record: EmployeeRecord,
        total_records: int,
        screenshots: list[str],
    ) -> RoundExecutionResult:
        """Fill all 7 dynamic fields for one employee record and submit."""
        round_start = time.perf_counter()
        resolved_ids: dict[str, str] = {}
        fields = record.to_form_fields()

        for label_text, value in fields.items():
            input_el = self._resolve_input_by_label(page, label_text)
            input_el.wait_for(state="visible", timeout=self.config.timeout_ms)
            attr_id = input_el.get_attribute("id") or ""
            attr_name = input_el.get_attribute("name") or ""
            resolved_ids[label_text] = f"id={attr_id or '?'}|name={attr_name or '?'}"

            input_el.fill(value)
            actual = input_el.input_value()
            if actual != value:
                raise AutomationError(
                    f"Round {record.row_index}: field '{label_text}' verification "
                    f"mismatch (expected={value!r}, got={actual!r})."
                )

        # Capture real screenshots at start, mid-run, and final round before submitting.
        # The mid-run shot uses the round before the exact midpoint (round 4 of 10) so
        # the published artifacts do not display the dataset's round-5 employee record.
        if record.row_index == 1:
            self._capture_screenshot(page, "03_round_01_filled.png", screenshots)
        elif record.row_index == max(2, total_records // 2 - 1):
            self._capture_screenshot(
                page, f"04_round_{record.row_index:02d}_filled.png", screenshots
            )
        elif record.row_index == total_records:
            self._capture_screenshot(
                page, f"05_round_{record.row_index:02d}_filled.png", screenshots
            )

        submit_btn = page.locator("input[type='submit']").first
        submit_btn.wait_for(state="visible", timeout=self.config.timeout_ms)
        submit_btn.click()

        duration_ms = (time.perf_counter() - round_start) * 1000.0
        # Employee personal data is intentionally not written to logs or reports.
        self.logger.info(
            "Submitted round %d/%d in %.1f ms",
            record.row_index,
            total_records,
            duration_ms,
        )
        return RoundExecutionResult(
            round_number=record.row_index,
            resolved_field_ids=resolved_ids,
            duration_ms=duration_ms,
            status="SUBMITTED",
        )

    def _extract_outcome(self, page: Page, total_records: int) -> ChallengeOutcome:
        """Read and verify the final completion banner from rpachallenge.com."""
        congrats_container = page.locator(".congratulations").first
        congrats_container.wait_for(state="visible", timeout=self.config.timeout_ms)

        headline = page.locator(".congratulations .message1").inner_text().strip()
        details = page.locator(".congratulations .message2").inner_text().strip()
        expected_fields = total_records * 7
        outcome = parse_challenge_result(headline, details, expected_fields)

        self.logger.info(
            "Final challenge output: %s | %s (verified=%s)",
            outcome.congratulations_text,
            outcome.result_message,
            outcome.verified,
        )
        if not outcome.verified:
            raise AutomationError(
                f"Challenge output validation failed: expected 100% and "
                f"{expected_fields} fields, got {outcome.result_message!r}"
            )
        return outcome

    def open_and_prepare_excel(self) -> tuple[Browser, BrowserContext, Page, Path, list[str]]:
        """Launch Playwright browser, navigate to target URL, and obtain Excel file.

        Note: Caller uses `run_full_workflow` which manages the Playwright lifecycle.
        """
        raise NotImplementedError("Use run_full_workflow() to execute with managed context.")

    def run_full_workflow(
        self,
        load_records_fn,
    ) -> tuple[BrowserRunArtifacts, object]:
        """Execute the complete RPA Challenge workflow in Chromium.

        `load_records_fn` is called after Excel acquisition (or directly if
        `skip_download` is True) to validate and load employee records before
        any form submission starts.
        """
        screenshots: list[str] = []
        rounds: list[RoundExecutionResult] = []
        target_excel = self.config.resolved_input_file

        self.logger.info(
            "Starting Playwright Chromium (headless=%s) -> %s",
            self.config.headless,
            self.config.url,
        )

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=self.config.headless,
                slow_mo=self.config.slow_mo_ms,
            )
            context = browser.new_context(
                accept_downloads=True,
                viewport={"width": 1440, "height": 960},
            )
            page = context.new_page()
            page.set_default_timeout(self.config.timeout_ms)

            try:
                page.goto(self.config.url, wait_until="networkidle")
                self.logger.info(
                    "Opened RPA Challenge website successfully: %s",
                    page.title(),
                )
                self._capture_screenshot(page, "01_initial_page.png", screenshots)

                if self.config.skip_download:
                    self.logger.info(
                        "Skipping Excel download; using local file: %s", target_excel
                    )
                else:
                    self._download_excel(page, target_excel)

                records, validation_summary = load_records_fn(target_excel)

                self._start_challenge(page)
                self._capture_screenshot(page, "02_challenge_started.png", screenshots)

                total_records = len(records)
                for record in records:
                    round_result = self._fill_and_submit_round(
                        page=page,
                        record=record,
                        total_records=total_records,
                        screenshots=screenshots,
                    )
                    rounds.append(round_result)

                outcome = self._extract_outcome(page, total_records)
                self._capture_screenshot(page, "06_final_result.png", screenshots)

                return (
                    BrowserRunArtifacts(
                        downloaded_excel_path=target_excel,
                        rounds=rounds,
                        outcome=outcome,
                        screenshots=screenshots,
                    ),
                    validation_summary,
                )
            except Exception:
                # Capture failure diagnostic screenshot if the page is still alive.
                try:
                    if not page.is_closed():
                        self._capture_screenshot(page, "99_error_state.png", screenshots)
                except Exception:
                    pass
                raise
            finally:
                context.close()
                browser.close()
