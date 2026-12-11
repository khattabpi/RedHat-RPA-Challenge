"""Excel input reading and validation for employee onboarding records."""

from dataclasses import asdict, dataclass
import logging
from pathlib import Path
import re
from typing import Any

import openpyxl
import pandas as pd

from src.config import DEFAULT_SHEET_NAME, REQUIRED_COLUMNS

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^\+?[\d\s\-().]{7,20}$")


class DataValidationError(ValueError):
    """Raised when the input Excel file fails schema or row validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        summary = "; ".join(errors[:5])
        if len(errors) > 5:
            summary += f" (+{len(errors) - 5} more)"
        super().__init__(f"Input data validation failed: {summary}")


@dataclass(frozen=True)
class EmployeeRecord:
    """Single validated employee onboarding record."""

    row_index: int
    first_name: str
    last_name: str
    company_name: str
    role_in_company: str
    address: str
    email: str
    phone_number: str

    def to_form_fields(self) -> dict[str, str]:
        """Map record attributes to exact web form label names."""
        return {
            "First Name": self.first_name,
            "Last Name": self.last_name,
            "Company Name": self.company_name,
            "Role in Company": self.role_in_company,
            "Address": self.address,
            "Email": self.email,
            "Phone Number": self.phone_number,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return a serializable dictionary representation."""
        return asdict(self)


@dataclass(frozen=True)
class ValidationSummary:
    """Metadata describing the loaded and validated Excel dataset."""

    file_path: str
    sheet_name: str
    raw_columns: list[str]
    normalized_columns: list[str]
    row_count: int
    valid: bool
    errors: list[str]


def _normalize_cell(value: Any) -> str:
    """Convert an Excel cell value to a clean string without float '.0' artifacts."""
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value).strip()
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def load_and_validate_excel(
    excel_path: Path,
    sheet_name: str = DEFAULT_SHEET_NAME,
    logger: logging.Logger | None = None,
) -> tuple[list[EmployeeRecord], ValidationSummary]:
    """Read an Excel workbook, validate schema/rows, and return typed records."""
    if logger:
        logger.info("Reading employee onboarding Excel file: %s", excel_path)

    if not excel_path.exists() or not excel_path.is_file():
        raise DataValidationError([f"Input Excel file not found: {excel_path}"])

    if excel_path.stat().st_size == 0:
        raise DataValidationError([f"Input Excel file is empty: {excel_path}"])

    try:
        workbook = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    except Exception as exc:
        raise DataValidationError([f"Failed to open Excel workbook '{excel_path}': {exc}"]) from exc

    try:
        available_sheets = list(workbook.sheetnames)
    finally:
        workbook.close()

    if sheet_name not in available_sheets:
        raise DataValidationError(
            [f"Expected sheet '{sheet_name}' not found. Available sheets: {available_sheets}"]
        )

    df = pd.read_excel(excel_path, sheet_name=sheet_name, dtype=object)
    raw_columns = [str(col) for col in df.columns]
    df.columns = [str(col).strip() for col in df.columns]
    normalized_columns = list(df.columns)

    errors: list[str] = []
    missing_columns = [col for col in REQUIRED_COLUMNS if col not in normalized_columns]
    if missing_columns:
        errors.append(
            f"Missing required columns: {missing_columns}. Found: {normalized_columns}"
        )
        raise DataValidationError(errors)

    # Drop completely blank trailing rows that Excel sometimes preserves.
    df = df.dropna(how="all").reset_index(drop=True)
    if df.empty:
        raise DataValidationError(["Excel sheet contains 0 employee data rows."])

    records: list[EmployeeRecord] = []
    for idx, row in df.iterrows():
        excel_row_num = int(idx) + 2  # 1-based header row + 1-based data row
        values = {col: _normalize_cell(row[col]) for col in REQUIRED_COLUMNS}

        for col, val in values.items():
            if not val:
                errors.append(f"Row {excel_row_num}: '{col}' is empty.")

        email = values["Email"]
        if email and not EMAIL_PATTERN.match(email):
            errors.append(f"Row {excel_row_num}: invalid email format '{email}'.")

        phone = values["Phone Number"]
        if phone and not PHONE_PATTERN.match(phone):
            errors.append(f"Row {excel_row_num}: invalid phone number '{phone}'.")

        records.append(
            EmployeeRecord(
                row_index=int(idx) + 1,
                first_name=values["First Name"],
                last_name=values["Last Name"],
                company_name=values["Company Name"],
                role_in_company=values["Role in Company"],
                address=values["Address"],
                email=email,
                phone_number=phone,
            )
        )

    if errors:
        raise DataValidationError(errors)

    summary = ValidationSummary(
        file_path=str(excel_path),
        sheet_name=sheet_name,
        raw_columns=raw_columns,
        normalized_columns=normalized_columns,
        row_count=len(records),
        valid=True,
        errors=[],
    )

    if logger:
        logger.info(
            "Validated %d employee records from sheet '%s' (raw headers=%s)",
            len(records),
            sheet_name,
            raw_columns,
        )

    return records, summary
