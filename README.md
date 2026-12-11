# Red Hat Native RPA Challenge Automation

**Repository:** `RedHat-RPA-Challenge`

## Developer / Profile Information

- **First Name:** Abdulrahman
- **Last Name:** Khattab
- **Company Name:** Pi
- **Role in Company:** UiPath Developer
- **Job Title:** UiPath Developer
- **Email:** `aaa.khattab10@gmail.com`
- **Phone Number:** `01115588729`
- **Address:** Ismailia
- **Profile Data File:** `data/profile.json` (kept separate from `data/challenge.xlsx`, which preserves the official 10-employee RPA Challenge dataset required for 100% / 70-of-70 live scoring)

An independent, standalone Python 3 and Playwright automation project built for **Red Hat Enterprise Linux (RHEL 10)** that reproduces the employee onboarding workflow from an RPA Challenge reference workflow without requiring UiPath Studio or Windows.

> **Disclaimer:** This is an independent project developed for execution on Red Hat Enterprise Linux (RHEL). It has no official Red Hat affiliation, endorsement, or certification.

## Overview

**Red Hat Native RPA Challenge Automation** targets `https://rpachallenge.com/` natively on RHEL 10.3. It downloads the onboarding Excel workbook (`challenge.xlsx`), normalizes and validates every employee record with `pandas` and `openpyxl`, submits all 10 dynamically shuffling web form rounds using label-anchored Playwright selectors, and records execution logs, screenshots, and JSON/Markdown verification reports achieving **100% (70 out of 70 fields)**.

## Business Workflow

1. Launches Chromium via Playwright (supports both `--headless` and `--headed` modes on RHEL).
2. Navigates to `https://rpachallenge.com/` and captures an initial page screenshot.
3. Clicks **Download Excel** and saves `challenge.xlsx` into `data/challenge.xlsx` (unless `--skip-download` is specified).
4. Reads `Sheet1` using `pandas` and `openpyxl`, normalizes column headers (handling quirks such as the trailing space in `'Last Name '`), and validates schema and every row before submitting:
   - Verifies all 7 required columns: `First Name`, `Last Name`, `Company Name`, `Role in Company`, `Address`, `Email`, `Phone Number`.
   - Rejects empty cells, invalid email formats, and invalid phone numbers with structured `DataValidationError` details.
5. Clicks **Start** to begin the timed 10-round challenge.
6. For each validated employee record:
   - Dynamically locates each `<input>` by anchoring on its visible `<label>` text (surviving randomized `id`/`name` attributes and changing grid positions after every submit).
   - Fills all 7 fields and verifies each `input_value()` matches the expected value before clicking **Submit**.
   - Logs per-round timing and dynamically resolved field IDs (employee names and emails are deliberately not written to logs or reports).
7. Extracts and verifies the final completion screen (`Congratulations!`, `100%`, `70 out of 70 fields`) and writes structured reports (`reports/execution_report.json` and `reports/execution_report.md`), execution logs (`logs/`), and screenshots (`screenshots/`).

## Architecture

The project uses a modular, layered Python design with no hardcoded machine-specific paths:

1. **Configuration (`src/config.py`)**: `AppConfig` resolves all workspace paths (`data/`, `screenshots/`, `reports/`, `logs/`) dynamically relative to the project root and centralizes runtime settings (`url`, `headless`, `timeout_ms`, `skip_download`).
2. **Excel Ingestion & Validation (`src/excel_handler.py`)**: `load_and_validate_excel()` loads `Sheet1` with `openpyxl`/`pandas`, strips header whitespace (`'Last Name '` -> `'Last Name'`), normalizes numeric cells (such as phone numbers), validates schema and every row (`EmployeeRecord`), and raises `DataValidationError` before browser submission if any field fails checks.
3. **Browser Automation (`src/browser_automation.py`)**: `RPAChallengeAutomator` drives Playwright Chromium, downloads `challenge.xlsx` via `expect_download()`, clicks **Start**, locates each dynamic `<input>` via label-anchored selectors (`_resolve_input_by_label`) rather than brittle randomized `id`/`name` attributes, verifies `input_value()` after filling, captures milestone screenshots, and parses/verifies the final score via `parse_challenge_result()`.
4. **Logging & Reporting (`src/logger_setup.py`, `src/reporter.py`)**: Streams structured logs to stdout and `logs/rpa_challenge_<UTC_TIMESTAMP>.log`, and persists `reports/execution_report.json` and `reports/execution_report.md` with per-round timing, dynamically resolved field IDs, and outcome verification. Challenge employee personal data (names, emails) is intentionally excluded from logs and reports.
5. **CLI & Wrapper (`src/main.py`, `run.sh`)**: Exposes `--headless`, `--headed`, `--skip-download`, `--input-file`, `--setup`, and `--test` entry points.

## Project Structure

```text
RedHat-RPA-Challenge/
├── src/
│   ├── __init__.py
│   ├── config.py              # Relative paths and runtime configuration
│   ├── logger_setup.py        # Console + file logging setup
│   ├── excel_handler.py       # Excel ingestion, normalization, and validation
│   ├── browser_automation.py  # Playwright dynamic form automation & verification
│   ├── reporter.py            # JSON and Markdown execution report generator
│   └── main.py                # CLI entry point
├── tests/
│   ├── __init__.py
│   ├── test_excel_handler.py
│   └── test_automation_and_reporting.py
├── data/                      # Downloaded / input Excel spreadsheets and profile.json
├── screenshots/               # Real execution screenshots
├── reports/                   # JSON and Markdown execution reports
├── logs/                      # Timestamped execution log files
├── requirements.txt
├── .gitignore
├── run.sh
└── README.md
```

## Prerequisites (Red Hat Enterprise Linux 10)

- Red Hat Enterprise Linux 10 (tested on RHEL 10.3 x86_64)
- Python 3.10+ (tested with Python 3.12.16)
- `python3-venv` and `pip`
- Outbound HTTPS access to PyPI, Playwright CDN (during installation), and `https://rpachallenge.com/` (during live runs)

On a minimal RHEL 10 installation where Chromium shared libraries are not yet installed, install the required OS packages via `dnf`:

```bash
sudo dnf install -y python3 python3-pip nss atk at-spi2-atk cups-libs libdrm libxkbcommon mesa-libgbm alsa-lib pango cairo
```

## Installation

1. Clone or extract the repository and enter the project directory:
   ```bash
   cd rpa_challenge_linux   # or cd RedHat-RPA-Challenge if cloned from GitHub
   ```
2. Run the setup helper (creates `.venv`, installs `requirements.txt`, and installs Playwright Chromium):
   ```bash
   chmod +x run.sh
   ./run.sh --setup
   ```
   Or install manually:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install -r requirements.txt
   .venv/bin/playwright install chromium
   ```
   *(If Chromium fails to launch due to missing OS libraries on a minimal RHEL host, run `.venv/bin/playwright install-deps chromium` with root privileges.)*

## Usage

### Run the Full Live Automation (Headless, Default)

```bash
./run.sh --headless
```

### Run in Headed Mode (Visible Browser Window)

Requires an active RHEL X11 or Wayland desktop session (`DISPLAY` or `WAYLAND_DISPLAY`):

```bash
./run.sh --headed
```

### Run Using an Existing Local Excel File

```bash
./run.sh --skip-download --input-file data/challenge.xlsx
```

### Run Automated Tests

```bash
./run.sh --test
```

Or directly via `pytest`:

```bash
.venv/bin/pytest -v
```

## Outputs

- **Input Data**: `data/challenge.xlsx` (official 10-employee challenge dataset, re-downloaded from rpachallenge.com on every live run). It contains the site's own sample employee records and is kept unmodified because the website scores submissions against them; these sample records are not the developer profile.
- **Developer Profile**: `data/profile.json`
- **Screenshots**: `01_initial_page.png`, `02_challenge_started.png`, `03_round_01_filled.png`, `04_round_04_filled.png` (mid-run), `05_round_10_filled.png`, `06_final_result.png` in `screenshots/`
- **Reports**: `reports/execution_report.json` and `reports/execution_report.md`
- **Logs**: `logs/rpa_challenge_<UTC_TIMESTAMP>.log`

## Limitations & Compatibility Notes

- This is a standalone Python/Playwright implementation for RHEL; it is **not** a `.xaml` / UiPath Studio-compatible package and carries no official Red Hat affiliation or certification.
- Live execution requires outbound HTTPS access to `https://rpachallenge.com/`.
- Headed mode (`--headed`) requires a graphical session (`DISPLAY` / `WAYLAND_DISPLAY`); headless mode (`--headless`) works on headless RHEL servers.
