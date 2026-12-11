"""Tests for dynamic form automation, result parsing, and reporting."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

import openpyxl
import pytest

from src.browser_automation import (
    AutomationError,
    RPAChallengeAutomator,
    parse_challenge_result,
)
from src.config import AppConfig, REQUIRED_COLUMNS
from src.excel_handler import load_and_validate_excel
from src.logger_setup import setup_logging
from src.reporter import (
    ChallengeOutcome,
    ExecutionReport,
    RoundExecutionResult,
    write_execution_reports,
)

MOCK_CHALLENGE_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Rpa Challenge Mock</title></head>
<body>
  <a href="/assets/downloadFiles/challenge.xlsx" download="challenge.xlsx">Download Excel</a>
  <button id="startBtn" type="button">Start</button>
  <form id="challengeForm"></form>
  <div class="congratulations" style="display:none;">
    <div class="message1"></div>
    <div class="message2"></div>
  </div>
  <script>
    const labels = [
      "First Name", "Last Name", "Company Name",
      "Role in Company", "Address", "Email", "Phone Number"
    ];
    let round = 0;
    let totalRounds = 2;
    let correct = 0;
    const expected = [
      {
        "First Name": "Abdulrahman", "Last Name": "Khattab", "Company Name": "Pi",
        "Role in Company": "UiPath Developer", "Address": "Ismailia",
        "Email": "aaa.khattab10@gmail.com", "Phone Number": "01115588729"
      },
      {
        "First Name": "Jane", "Last Name": "Dorsey", "Company Name": "MediCare",
        "Role in Company": "Medical Engineer", "Address": "11 Crown Street",
        "Email": "jdorsey@mc.com", "Phone Number": "40791345621"
      }
    ];

    function renderForm(seed) {
      const form = document.getElementById("challengeForm");
      form.innerHTML = "";
      const shuffled = [...labels].reverse();
      shuffled.forEach((lbl, idx) => {
        const wrapper = document.createElement("rpa1-field");
        const label = document.createElement("label");
        label.textContent = lbl;
        const input = document.createElement("input");
        input.id = "dyn_" + seed + "_" + idx;
        input.name = "nm_" + seed + "_" + idx;
        wrapper.appendChild(label);
        wrapper.appendChild(input);
        form.appendChild(wrapper);
      });
      const submit = document.createElement("input");
      submit.type = "submit";
      submit.value = "Submit";
      form.appendChild(submit);
    }

    renderForm("init");
    document.getElementById("startBtn").addEventListener("click", () => {
      round = 0;
      correct = 0;
      renderForm("r0");
    });

    document.getElementById("challengeForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const row = expected[round];
      const fields = document.querySelectorAll("rpa1-field");
      fields.forEach((f) => {
        const lbl = f.querySelector("label").textContent.trim();
        const val = f.querySelector("input").value;
        if (row && row[lbl] === val) {
          correct += 1;
        }
      });
      round += 1;
      if (round < totalRounds) {
        renderForm("r" + round);
      } else {
        document.getElementById("challengeForm").style.display = "none";
        const box = document.querySelector(".congratulations");
        box.style.display = "block";
        box.querySelector(".message1").textContent = "Congratulations!";
        box.querySelector(".message2").textContent =
          `Your success rate is 100% ( ${correct} out of ${totalRounds * 7} fields ) in 123 milliseconds`;
      }
    });
  </script>
</body>
</html>
"""


def test_parse_challenge_result_success() -> None:
    outcome = parse_challenge_result(
        "Congratulations!",
        "Your success rate is 100% ( 70 out of 70 fields ) in 4512 milliseconds",
        expected_total_fields=70,
    )
    assert outcome.verified is True
    assert outcome.success_rate_percent == 100.0
    assert outcome.fields_correct == 70
    assert outcome.fields_total == 70
    assert outcome.site_reported_ms == 4512


def test_parse_challenge_result_partial_failure() -> None:
    outcome = parse_challenge_result(
        "Congratulations!",
        "Your success rate is 90% ( 63 out of 70 fields ) in 2000 milliseconds",
        expected_total_fields=70,
    )
    assert outcome.verified is False


def test_parse_challenge_result_invalid_string() -> None:
    with pytest.raises(AutomationError):
        parse_challenge_result("Oops", "Unexpected output", expected_total_fields=70)


def test_write_execution_reports(tmp_path: Path) -> None:
    report = ExecutionReport(
        run_id="test-run",
        started_at_utc="2026-12-11T00:00:00Z",
        finished_at_utc="2026-12-11T00:00:05Z",
        status="SUCCESS",
        target_url="https://rpachallenge.com/",
        headless=True,
        os_platform="Linux",
        python_version="3.12",
        log_file="logs/test.log",
        rounds=[
            RoundExecutionResult(
                round_number=1,
                resolved_field_ids={"First Name": "id=abc|name=xyz"},
                duration_ms=42.5,
                status="SUBMITTED",
            )
        ],
        outcome=ChallengeOutcome(
            congratulations_text="Congratulations!",
            result_message="Your success rate is 100% ( 7 out of 7 fields ) in 42 milliseconds",
            success_rate_percent=100.0,
            fields_correct=7,
            fields_total=7,
            site_reported_ms=42,
            verified=True,
        ),
        screenshots=["screenshots/01_initial_page.png"],
    )
    json_path, md_path = write_execution_reports(report, tmp_path / "reports")
    assert json_path.exists()
    assert md_path.exists()
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["status"] == "SUCCESS"
    assert loaded["outcome"]["verified"] is True
    md_text = md_path.read_text(encoding="utf-8")
    assert "| 1 | 42.5 | SUBMITTED |" in md_text
    # Employee personal data must not be written into execution reports.
    assert "employee_name" not in loaded["rounds"][0]
    assert "email" not in loaded["rounds"][0]


def test_end_to_end_browser_automation_against_mock_server(tmp_path: Path) -> None:
    """Exercise real Playwright Chromium against a local dynamic-DOM test server."""
    site_dir = tmp_path / "site"
    dl_dir = site_dir / "assets" / "downloadFiles"
    dl_dir.mkdir(parents=True)
    (site_dir / "index.html").write_text(MOCK_CHALLENGE_HTML, encoding="utf-8")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(list(REQUIRED_COLUMNS))
    ws.append(
        [
            "Abdulrahman",
            "Khattab",
            "Pi",
            "UiPath Developer",
            "Ismailia",
            "aaa.khattab10@gmail.com",
            "01115588729",
        ]
    )
    ws.append(
        [
            "Jane",
            "Dorsey",
            "MediCare",
            "Medical Engineer",
            "11 Crown Street",
            "jdorsey@mc.com",
            40791345621,
        ]
    )
    wb.save(dl_dir / "challenge.xlsx")
    wb.close()

    handler = partial(SimpleHTTPRequestHandler, directory=str(site_dir))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        proj_dir = tmp_path / "proj"
        config = AppConfig(
            project_root=proj_dir,
            url=f"http://127.0.0.1:{port}/index.html",
            headless=True,
            timeout_ms=15000,
        )
        config.ensure_directories()
        logger, _ = setup_logging(config.logs_dir, run_id="mock-e2e")
        automator = RPAChallengeAutomator(config=config, logger=logger)
        artifacts, summary = automator.run_full_workflow(
            lambda p: load_and_validate_excel(p, logger=logger)
        )

        assert summary.row_count == 2
        assert artifacts.downloaded_excel_path.exists()
        assert len(artifacts.rounds) == 2
        # Verify dynamic IDs changed between round 1 and round 2.
        assert (
            artifacts.rounds[0].resolved_field_ids["First Name"]
            != artifacts.rounds[1].resolved_field_ids["First Name"]
        )
        assert artifacts.outcome.verified is True
        assert artifacts.outcome.fields_correct == 14
        assert any(s.endswith("06_final_result.png") for s in artifacts.screenshots)
    finally:
        server.shutdown()
        server.server_close()


def test_profile_json_matches_expected_developer_profile() -> None:
    config = AppConfig()
    assert config.profile_file.exists()
    profile = json.loads(config.profile_file.read_text(encoding="utf-8"))
    assert profile == {
        "company_name": "Pi",
        "first_name": "Abdulrahman",
        "last_name": "Khattab",
        "email": "aaa.khattab10@gmail.com",
        "phone_number": "01115588729",
        "role_in_company": "UiPath Developer",
        "job_title": "UiPath Developer",
        "address": "Ismailia",
    }
