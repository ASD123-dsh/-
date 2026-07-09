from __future__ import annotations

from pathlib import Path

from file_encoding_switcher.encoding_tools import (
    apply_conversion_outcomes,
    convert_results,
    parse_custom_extensions,
    scan_directory,
)
from file_encoding_switcher.models import ScanOptions


def test_parse_custom_extensions_normalizes_values() -> None:
    assert parse_custom_extensions(".py txt;MD") == (".py", ".txt", ".md")


def test_utf8_file_is_left_unchanged(tmp_path: Path) -> None:
    file_path = tmp_path / "example.py"
    file_path.write_text("print('hello')\n", encoding="utf-8")

    results = scan_directory(ScanOptions(scan_root=tmp_path))

    assert len(results) == 1
    assert results[0].status == "unchanged"
    assert results[0].detected_encoding == "utf-8"


def test_utf8_bom_file_is_convertible_and_converts(tmp_path: Path) -> None:
    file_path = tmp_path / "bom.py"
    file_path.write_bytes("\ufeffprint('bom')\n".encode("utf-8"))

    options = ScanOptions(scan_root=tmp_path)
    results = scan_directory(options)

    assert results[0].status == "convertible"
    outcomes = convert_results(results, options)
    apply_conversion_outcomes(results, outcomes)

    assert outcomes[0].success is True
    assert file_path.read_bytes() == "print('bom')\n".encode("utf-8")
    assert results[0].status == "unchanged"


def test_gbk_file_is_converted_to_utf8(tmp_path: Path) -> None:
    file_path = tmp_path / "legacy.py"
    text = "# \u4e2d\u6587\u6ce8\u91ca\nprint('ok')\n"
    file_path.write_bytes(text.encode("gbk"))

    options = ScanOptions(scan_root=tmp_path)
    results = scan_directory(options)

    assert results[0].status == "convertible"
    assert results[0].read_encoding == "gb18030"

    outcomes = convert_results(results, options)

    assert outcomes[0].success is True
    assert file_path.read_text(encoding="utf-8") == text


def test_utf16_file_is_detected_via_bom_and_converted(tmp_path: Path) -> None:
    file_path = tmp_path / "utf16.txt"
    text = "line 1\nline 2\n"
    file_path.write_text(text, encoding="utf-16")

    options = ScanOptions(scan_root=tmp_path)
    results = scan_directory(options)

    assert results[0].detected_encoding.startswith("utf-16")
    assert results[0].status == "convertible"

    outcomes = convert_results(results, options)

    assert outcomes[0].success is True
    assert file_path.read_text(encoding="utf-8") == text


def test_binary_file_is_skipped(tmp_path: Path) -> None:
    file_path = tmp_path / "blob.bin"
    file_path.write_bytes(bytes(range(256)))

    options = ScanOptions(scan_root=tmp_path, scope_mode="all")
    results = scan_directory(options)

    assert results[0].status == "skipped"
    assert results[0].is_binary is True


def test_backup_file_is_created_when_enabled(tmp_path: Path) -> None:
    file_path = tmp_path / "source.py"
    text = "# \u4e2d\u6587\nprint('demo')\n"
    file_path.write_bytes(text.encode("gbk"))

    options = ScanOptions(scan_root=tmp_path, backup_enabled=True)
    results = scan_directory(options)
    outcomes = convert_results(results, options)

    assert outcomes[0].success is True
    assert outcomes[0].backup_path is not None
    assert outcomes[0].backup_path.exists()
    assert outcomes[0].backup_path.read_bytes() == text.encode("gbk")


def test_excluded_directories_are_not_scanned(tmp_path: Path) -> None:
    included = tmp_path / "main.py"
    excluded_dir = tmp_path / ".git"
    excluded_dir.mkdir()
    excluded = excluded_dir / "config"

    included.write_text("print('ok')\n", encoding="utf-8")
    excluded.write_text("bad", encoding="utf-8")

    results = scan_directory(ScanOptions(scan_root=tmp_path))

    assert [result.path.name for result in results] == ["main.py"]


def test_failed_conversion_is_reported(monkeypatch, tmp_path: Path) -> None:
    from file_encoding_switcher import encoding_tools

    file_path = tmp_path / "broken.py"
    file_path.write_bytes("# \u4e2d\u6587\n".encode("gbk"))
    options = ScanOptions(scan_root=tmp_path)
    results = scan_directory(options)

    def fake_replace(path: Path, content: bytes) -> None:
        raise PermissionError("Access denied")

    monkeypatch.setattr(encoding_tools, "replace_file_bytes", fake_replace)
    outcomes = convert_results(results, options)
    apply_conversion_outcomes(results, outcomes)

    assert outcomes[0].success is False
    assert results[0].status == "error"
    assert "Access denied" in results[0].message

