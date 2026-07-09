from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from file_encoding_switcher.constants import DEFAULT_EXCLUDED_DIRS


@dataclass(slots=True)
class ScanOptions:
    scan_root: Path
    recursive: bool = True
    scope_mode: str = "common"
    custom_extensions: tuple[str, ...] = ()
    backup_enabled: bool = False
    target_encoding: str = "utf-8"
    excluded_dirs: tuple[str, ...] = field(default_factory=lambda: DEFAULT_EXCLUDED_DIRS)


@dataclass(slots=True)
class ScanResult:
    path: Path
    size: int
    detected_encoding: str
    confidence: float
    is_binary: bool
    status: str
    planned_action: str
    message: str
    read_encoding: str | None = None


@dataclass(slots=True)
class ConversionOutcome:
    path: Path
    success: bool
    backup_path: Path | None
    message: str

