"""Configuration definitions for the RPA Challenge automation."""

from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CHALLENGE_URL = "https://rpachallenge.com/"
DEFAULT_SHEET_NAME = "Sheet1"
REQUIRED_COLUMNS: tuple[str, ...] = (
    "First Name",
    "Last Name",
    "Company Name",
    "Role in Company",
    "Address",
    "Email",
    "Phone Number",
)


def get_project_root() -> Path:
    """Return the root directory of the project dynamically."""
    return Path(__file__).resolve().parent.parent


@dataclass
class AppConfig:
    """Runtime configuration resolved relative to the project root."""

    project_root: Path = field(default_factory=get_project_root)
    url: str = DEFAULT_CHALLENGE_URL
    sheet_name: str = DEFAULT_SHEET_NAME
    headless: bool = True
    timeout_ms: int = 30000
    skip_download: bool = False
    input_file: Path | None = None
    slow_mo_ms: int = 0

    @property
    def data_dir(self) -> Path:
        return self.project_root / "data"

    @property
    def screenshots_dir(self) -> Path:
        return self.project_root / "screenshots"

    @property
    def reports_dir(self) -> Path:
        return self.project_root / "reports"

    @property
    def logs_dir(self) -> Path:
        return self.project_root / "logs"

    @property
    def resolved_input_file(self) -> Path:
        if self.input_file is not None:
            return self.input_file
        return self.data_dir / "challenge.xlsx"

    @property
    def profile_file(self) -> Path:
        return self.data_dir / "profile.json"

    def ensure_directories(self) -> None:
        """Create required output directories if they do not exist."""
        for directory in (
            self.data_dir,
            self.screenshots_dir,
            self.reports_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
