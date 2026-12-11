"""Unit tests for Excel ingestion and data validation."""

from pathlib import Path

import openpyxl
import pytest

from src.config import REQUIRED_COLUMNS
from src.excel_handler import DataValidationError, load_and_validate_excel


def _create_workbook(
    path: Path,
    headers: list[str],
    rows: list[list[object]],
    sheet_name: str = "Sheet1",
) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers)
    for row in rows:
        ws.append(row)
    wb.save(path)
    wb.close()
    return path


def test_valid_excel_with_trailing_header_space(tmp_path: Path) -> None:
    """Ensure trailing whitespace in headers (e.g. 'Last Name ') is normalized."""
    headers = [
        "First Name",
        "Last Name ",
        "Company Name",
        "Role in Company",
        "Address",
        "Email",
        "Phone Number",
    ]
    rows = [
        [
            "Abdulrahman",
            "Khattab",
            "Pi",
            "UiPath Developer",
            "Ismailia",
            "aaa.khattab10@gmail.com",
            "01115588729",
        ],
        [
            "Jane",
            "Dorsey",
            "MediCare",
            "Medical Engineer",
            "11 Crown Street",
            "jdorsey@mc.com",
            40791345621,
        ],
    ]
    excel_file = _create_workbook(tmp_path / "valid.xlsx", headers, rows)

    records, summary = load_and_validate_excel(excel_file)

    assert summary.valid is True
    assert summary.row_count == 2
    assert summary.normalized_columns == list(REQUIRED_COLUMNS)
    assert records[0].last_name == "Khattab"
    assert records[0].phone_number == "01115588729"
    assert records[1].phone_number == "40791345621"
    assert records[1].to_form_fields()["Email"] == "jdorsey@mc.com"


def test_missing_file_raises_validation_error(tmp_path: Path) -> None:
    with pytest.raises(DataValidationError, match="not found"):
        load_and_validate_excel(tmp_path / "missing.xlsx")


def test_missing_sheet_raises_validation_error(tmp_path: Path) -> None:
    excel_file = _create_workbook(
        tmp_path / "wrong_sheet.xlsx",
        list(REQUIRED_COLUMNS),
        [["A", "B", "C", "D", "E", "a@b.com", "1234567"]],
        sheet_name="Employees",
    )
    with pytest.raises(DataValidationError, match="Sheet1"):
        load_and_validate_excel(excel_file)


def test_missing_required_column_raises_validation_error(tmp_path: Path) -> None:
    headers = list(REQUIRED_COLUMNS[:-1])  # omit Phone Number
    excel_file = _create_workbook(
        tmp_path / "missing_col.xlsx",
        headers,
        [["Abdulrahman", "Khattab", "Pi", "UiPath Developer", "Ismailia", "a@b.com"]],
    )
    with pytest.raises(DataValidationError, match="Missing required columns"):
        load_and_validate_excel(excel_file)


def test_empty_rows_raises_validation_error(tmp_path: Path) -> None:
    excel_file = _create_workbook(tmp_path / "empty_rows.xlsx", list(REQUIRED_COLUMNS), [])
    with pytest.raises(DataValidationError, match="0 employee data rows"):
        load_and_validate_excel(excel_file)


def test_invalid_email_and_empty_field_raise_validation_error(tmp_path: Path) -> None:
    excel_file = _create_workbook(
        tmp_path / "bad_data.xlsx",
        list(REQUIRED_COLUMNS),
        [
            ["Abdulrahman", "", "Pi", "UiPath Developer", "Ismailia", "not-an-email", "abc"],
        ],
    )
    with pytest.raises(DataValidationError) as exc_info:
        load_and_validate_excel(excel_file)

    msg = " | ".join(exc_info.value.errors)
    assert "Last Name" in msg
    assert "invalid email format" in msg
    assert "invalid phone number" in msg
