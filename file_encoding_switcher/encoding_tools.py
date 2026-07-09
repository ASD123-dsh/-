from __future__ import annotations

import os
import re
import shutil
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

import chardet

from file_encoding_switcher.constants import (
    COMMON_TEXT_EXTENSIONS,
    COMMON_TEXT_FILENAMES,
    SAFE_CONFIDENCE_THRESHOLD,
    STATUS_AMBIGUOUS,
    STATUS_CONVERTIBLE,
    STATUS_ERROR,
    STATUS_SKIPPED,
    STATUS_UNCHANGED,
)
from file_encoding_switcher.models import ConversionOutcome, ScanOptions, ScanResult

BOM_SIGNATURES = (
    (b"\xff\xfe\x00\x00", "utf-32-le", "utf-32"),
    (b"\x00\x00\xfe\xff", "utf-32-be", "utf-32"),
    (b"\xef\xbb\xbf", "utf-8-sig", "utf-8-sig"),
    (b"\xff\xfe", "utf-16-le", "utf-16"),
    (b"\xfe\xff", "utf-16-be", "utf-16"),
)

COMMON_FALLBACK_ENCODINGS = (
    ("gb18030", "gb18030"),
    ("gbk", "gb18030"),
    ("gb2312", "gb18030"),
    ("cp936", "gb18030"),
    ("big5", "big5"),
    ("utf-16-le", "utf-16-le"),
    ("utf-16-be", "utf-16-be"),
)

ENCODING_ALIASES = {
    "ascii": "utf-8",
    "big5hkscs": "big5",
    "cp936": "cp936",
    "gb18030": "gb18030",
    "gb2312": "gb2312",
    "gbk": "gbk",
    "utf16": "utf-16",
    "utf16be": "utf-16-be",
    "utf16le": "utf-16-le",
    "utf32": "utf-32",
    "utf32be": "utf-32-be",
    "utf32le": "utf-32-le",
    "utf8": "utf-8",
    "utf8sig": "utf-8-sig",
    "windows1252": "windows-1252",
}

PRINTABLE_WHITESPACE = {"\n", "\r", "\t", "\f", "\b"}
TEXT_BYTE_ALLOWLIST = set(range(32, 256)) | {7, 8, 9, 10, 12, 13, 27}
COMMON_CHINESE_HINT_CHARS = set(
    "\u7684\u4e00\u662f\u5728\u4e0d\u4e86\u6709\u4eba\u8fd9\u4e2d\u5927\u4e3a\u4e0a\u4e2a\u56fd\u6211\u4ee5\u8981\u4ed6\u65f6"
    "\u6765\u7528\u4eec\u751f\u5230\u4f5c\u5730\u4e8e\u51fa\u5c31\u5206\u5bf9\u6210\u4f1a\u53ef\u4e3b\u53d1\u5e74\u52a8\u540c"
    "\u5de5\u4e5f\u80fd\u4e0b\u8fc7\u5b50\u8bf4\u4ea7\u79cd\u9762\u800c\u65b9\u540e\u591a\u5b9a\u884c\u5b66\u6cd5\u6240\u6c11"
    "\u5f97\u7ecf\u5341\u4e09\u4e4b\u8fdb\u7740\u7b49\u90e8\u5ea6\u5bb6\u7535\u529b\u91cc\u5982\u6c34\u5316\u9ad8\u81ea\u4e8c"
    "\u7406\u8d77\u5c0f\u7269\u73b0\u5b9e\u52a0\u91cf\u90fd\u4e24\u4f53\u5236\u673a\u5f53\u4f7f\u70b9\u4ece\u4e1a\u672c\u53bb"
    "\u628a\u6027\u597d\u5e94\u5f00\u5b83\u5408\u8fd8\u56e0\u7531\u5176\u4e9b\u7136\u524d\u5916\u5929\u653f\u56db\u65e5\u90a3"
    "\u793e\u4e49\u4e8b\u5e73\u5f62\u76f8\u5168\u8868\u95f4"
)
DOMAIN_HINT_CHARS = set(
    "\u4e2d\u6587\u6ce8\u91ca\u7f16\u7801\u683c\u5f0f\u8f6c\u6362\u6587\u4ef6\u8def\u5f84\u76ee\u5f55\u5de5\u5177\u626b\u63cf"
    "\u7ed3\u679c\u5907\u4efd\u9012\u5f52\u9519\u8bef\u8df3\u8fc7\u5b89\u5168\u786e\u8ba4\u8f93\u51fa\u811a\u672c\u6587\u672c"
)
ACTION_NO_CHANGE = "\u65e0\u9700\u5904\u7406"
ACTION_CONVERT = "\u8f6c\u6362\u4e3a UTF-8"
ACTION_SKIP = "\u8df3\u8fc7"


@dataclass(slots=True)
class DetectionInfo:
    detected_encoding: str
    read_encoding: str | None
    confidence: float
    status: str
    planned_action: str
    message: str
    is_binary: bool = False


def parse_custom_extensions(raw_value: str) -> tuple[str, ...]:
    tokens = [item.strip().lower() for item in re.split(r"[,;\s]+", raw_value) if item.strip()]
    normalized = []
    for token in tokens:
        normalized.append(token if token.startswith(".") else f".{token}")
    return tuple(dict.fromkeys(normalized))


def scan_directory(options: ScanOptions) -> list[ScanResult]:
    scan_root = options.scan_root.expanduser().resolve()
    if not scan_root.exists():
        raise FileNotFoundError(f"Directory does not exist: {scan_root}")
    if not scan_root.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {scan_root}")

    results: list[ScanResult] = []
    for path in iter_candidate_files(scan_root, options):
        try:
            data = path.read_bytes()
        except OSError as exc:
            results.append(
                ScanResult(
                    path=path,
                    size=0,
                    detected_encoding="unknown",
                    confidence=0.0,
                    is_binary=False,
                    status=STATUS_ERROR,
                    planned_action=ACTION_SKIP,
                    message=str(exc),
                    read_encoding=None,
                )
            )
            continue

        detection = detect_file_encoding(data)
        results.append(
            ScanResult(
                path=path,
                size=len(data),
                detected_encoding=detection.detected_encoding,
                confidence=detection.confidence,
                is_binary=detection.is_binary,
                status=detection.status,
                planned_action=detection.planned_action,
                message=detection.message,
                read_encoding=detection.read_encoding,
            )
        )

    results.sort(key=lambda item: str(item.path).lower())
    return results


def iter_candidate_files(scan_root: Path, options: ScanOptions) -> Iterable[Path]:
    excluded = {name.lower() for name in options.excluded_dirs}

    if options.recursive:
        for current_root, dir_names, file_names in os.walk(scan_root):
            dir_names[:] = [name for name in dir_names if name.lower() not in excluded]
            current_path = Path(current_root)
            for file_name in file_names:
                candidate = current_path / file_name
                if should_process_file(candidate, options):
                    yield candidate
        return

    for entry in scan_root.iterdir():
        if entry.is_dir():
            continue
        if should_process_file(entry, options):
            yield entry


def should_process_file(path: Path, options: ScanOptions) -> bool:
    if not path.is_file():
        return False

    if options.scope_mode == "all":
        return True

    lower_name = path.name.lower()
    if options.scope_mode == "common":
        return lower_name in COMMON_TEXT_FILENAMES or path.suffix.lower() in COMMON_TEXT_EXTENSIONS

    if options.scope_mode == "custom":
        return path.suffix.lower() in set(options.custom_extensions)

    return False


def detect_file_encoding(data: bytes) -> DetectionInfo:
    if not data:
        return DetectionInfo(
            detected_encoding="utf-8",
            read_encoding="utf-8",
            confidence=1.0,
            status=STATUS_UNCHANGED,
            planned_action=ACTION_NO_CHANGE,
            message="\u7a7a\u6587\u4ef6\u3002",
        )

    bom_match = detect_bom(data)
    if bom_match is not None:
        return bom_match

    if try_decode_text(data, "utf-8") is not None:
        return DetectionInfo(
            detected_encoding="utf-8",
            read_encoding="utf-8",
            confidence=1.0,
            status=STATUS_UNCHANGED,
            planned_action=ACTION_NO_CHANGE,
            message="\u5df2\u662f UTF-8\uff08\u65e0 BOM\uff09\u3002",
        )

    binary_hint = looks_binary(data)
    chardet_result = chardet.detect(data)
    detected_name = normalize_encoding_name(chardet_result.get("encoding"))
    confidence = float(chardet_result.get("confidence") or 0.0)

    if detected_name and confidence >= SAFE_CONFIDENCE_THRESHOLD:
        read_encoding = preferred_read_encoding(detected_name)
        decoded = try_decode_text(data, read_encoding)
        if decoded is not None and is_textlike(decoded) and not should_skip_due_to_binary_hint(binary_hint, detected_name):
            return DetectionInfo(
                detected_encoding=detected_name,
                read_encoding=read_encoding,
                confidence=confidence,
                status=STATUS_CONVERTIBLE,
                planned_action=ACTION_CONVERT,
                message=f"\u901a\u8fc7 chardet \u9ad8\u7f6e\u4fe1\u8bc6\u522b\uff08{confidence:.2f}\uff09\u3002",
            )

    fallback_info = try_common_fallback_encodings(data, binary_hint)
    if fallback_info is not None:
        return fallback_info

    if binary_hint:
        return DetectionInfo(
            detected_encoding="binary",
            read_encoding=None,
            confidence=0.0,
            status=STATUS_SKIPPED,
            planned_action=ACTION_SKIP,
            message="\u68c0\u6d4b\u5230\u4e8c\u8fdb\u5236\u6587\u4ef6\u3002",
            is_binary=True,
        )

    if detected_name:
        return DetectionInfo(
            detected_encoding=detected_name,
            read_encoding=None,
            confidence=confidence,
            status=STATUS_AMBIGUOUS,
            planned_action=ACTION_SKIP,
            message=f"\u8bc6\u522b\u7f6e\u4fe1\u5ea6\u8fc7\u4f4e\uff08{confidence:.2f}\uff09\u3002",
        )

    return DetectionInfo(
        detected_encoding="unknown",
        read_encoding=None,
        confidence=0.0,
        status=STATUS_AMBIGUOUS,
        planned_action=ACTION_SKIP,
        message="\u65e0\u6cd5\u5b89\u5168\u786e\u5b9a\u6587\u4ef6\u7f16\u7801\u3002",
    )


def detect_bom(data: bytes) -> DetectionInfo | None:
    for signature, detected_encoding, read_encoding in BOM_SIGNATURES:
        if not data.startswith(signature):
            continue
        decoded = try_decode_text(data, read_encoding)
        if decoded is None:
            return DetectionInfo(
                detected_encoding=detected_encoding,
                read_encoding=None,
                confidence=1.0,
                status=STATUS_ERROR,
                planned_action=ACTION_SKIP,
                message=f"\u5339\u914d\u5230 {detected_encoding} BOM\uff0c\u4f46\u89e3\u7801\u5931\u8d25\u3002",
            )
        return DetectionInfo(
            detected_encoding=detected_encoding,
            read_encoding=read_encoding,
            confidence=1.0,
            status=STATUS_CONVERTIBLE,
            planned_action=ACTION_CONVERT,
            message=f"\u68c0\u6d4b\u5230 {detected_encoding} BOM\u3002",
        )
    return None


def try_common_fallback_encodings(data: bytes, binary_hint: bool) -> DetectionInfo | None:
    matches: dict[str, tuple[str, str, str]] = {}
    for detected_encoding, read_encoding in COMMON_FALLBACK_ENCODINGS:
        decoded = try_decode_text(data, read_encoding)
        if decoded is None or not is_textlike(decoded):
            continue
        family = canonical_family(detected_encoding)
        matches.setdefault(family, (detected_encoding, read_encoding, decoded))

    if not matches:
        return None

    if len(matches) > 1:
        choice = choose_best_fallback_match(matches)
        if choice is None:
            encodings = ", ".join(sorted(matches))
            return DetectionInfo(
                detected_encoding="multiple",
                read_encoding=None,
                confidence=0.0,
                status=STATUS_AMBIGUOUS,
                planned_action=ACTION_SKIP,
                message=f"\u5907\u9009\u7f16\u7801\u5339\u914d\u7ed3\u679c\u51b2\u7a81\uff1a{encodings}\u3002",
            )
        detected_encoding, read_encoding, _ = choice
    else:
        detected_encoding, read_encoding, _ = next(iter(matches.values()))

    if should_skip_due_to_binary_hint(binary_hint, detected_encoding):
        return None

    return DetectionInfo(
        detected_encoding=detected_encoding,
        read_encoding=read_encoding,
        confidence=SAFE_CONFIDENCE_THRESHOLD,
        status=STATUS_CONVERTIBLE,
        planned_action=ACTION_CONVERT,
        message=f"\u4f7f\u7528\u5907\u9009\u7f16\u7801 {detected_encoding} \u4e25\u683c\u89e3\u7801\u6210\u529f\u3002",
    )


def canonical_family(encoding_name: str) -> str:
    normalized = normalize_encoding_name(encoding_name) or encoding_name.lower()
    if normalized in {"gb18030", "gbk", "gb2312", "cp936"}:
        return "gb18030"
    return normalized


def choose_best_fallback_match(matches: dict[str, tuple[str, str, str]]) -> tuple[str, str, str] | None:
    ranked = sorted(
        matches.values(),
        key=lambda item: score_decoded_text(item[2]),
        reverse=True,
    )
    if len(ranked) < 2:
        return ranked[0] if ranked else None

    top_score = score_decoded_text(ranked[0][2])
    next_score = score_decoded_text(ranked[1][2])
    if top_score >= 0.45 and top_score - next_score >= 0.20:
        return ranked[0]
    return None


def preferred_read_encoding(encoding_name: str) -> str:
    normalized = normalize_encoding_name(encoding_name) or encoding_name
    if normalized in {"gbk", "gb2312", "cp936"}:
        return "gb18030"
    return normalized


def normalize_encoding_name(value: str | None) -> str | None:
    if not value:
        return None
    key = re.sub(r"[^a-z0-9]+", "", value.lower())
    return ENCODING_ALIASES.get(key, value.lower())


def try_decode_text(data: bytes, encoding_name: str | None) -> str | None:
    if not encoding_name:
        return None
    try:
        decoded = data.decode(encoding_name, errors="strict")
    except (LookupError, UnicodeDecodeError):
        return None
    if "\x00" in decoded:
        return None
    return decoded


def is_textlike(text: str) -> bool:
    if not text:
        return True
    printable = sum(1 for char in text if char.isprintable() or char in PRINTABLE_WHITESPACE)
    return printable / len(text) >= 0.95


def score_decoded_text(text: str) -> float:
    if not text:
        return 0.0

    cjk_chars = [char for char in text if is_cjk(char)]
    if not cjk_chars:
        return 0.0

    common_hits = sum(1 for char in cjk_chars if char in COMMON_CHINESE_HINT_CHARS)
    domain_hits = sum(1 for char in cjk_chars if char in DOMAIN_HINT_CHARS)
    cjk_count = len(cjk_chars)
    return (common_hits / cjk_count) + (domain_hits / cjk_count) * 0.35


def is_cjk(char: str) -> bool:
    code_point = ord(char)
    return 0x3400 <= code_point <= 0x9FFF or 0xF900 <= code_point <= 0xFAFF


def should_skip_due_to_binary_hint(binary_hint: bool, encoding_name: str) -> bool:
    if not binary_hint:
        return False
    normalized = normalize_encoding_name(encoding_name) or encoding_name
    return normalized not in {"utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"}


def looks_binary(data: bytes) -> bool:
    if not data:
        return False
    if b"\x00" in data and not could_be_utf16_or_utf32(data):
        return True
    sample = data[:8192]
    non_text_bytes = sum(1 for byte in sample if byte not in TEXT_BYTE_ALLOWLIST)
    return non_text_bytes / len(sample) > 0.30


def could_be_utf16_or_utf32(data: bytes) -> bool:
    if len(data) < 4:
        return False
    half_length = max(1, len(data) // 2)
    even_null_ratio = data[0::2].count(0) / half_length
    odd_null_ratio = data[1::2].count(0) / half_length
    if even_null_ratio > 0.30 or odd_null_ratio > 0.30:
        return True
    quarter_length = max(1, len(data) // 4)
    return any(data[offset::4].count(0) / quarter_length > 0.50 for offset in range(4))


def summarize_results(results: list[ScanResult]) -> dict[str, int]:
    counter = Counter(result.status for result in results)
    counter["total"] = len(results)
    counter["convertible"] = counter.get(STATUS_CONVERTIBLE, 0)
    counter["ambiguous"] = counter.get(STATUS_AMBIGUOUS, 0)
    counter["skipped"] = counter.get(STATUS_SKIPPED, 0)
    counter["error"] = counter.get(STATUS_ERROR, 0)
    counter["unchanged"] = counter.get(STATUS_UNCHANGED, 0)
    return dict(counter)


def build_summary_text(results: list[ScanResult]) -> str:
    summary = summarize_results(results)
    return (
        f"\u5df2\u626b\u63cf {summary['total']} \u4e2a\u6587\u4ef6 | "
        f"\u53ef\u8f6c\u6362 {summary['convertible']} | "
        f"\u65e0\u9700\u5904\u7406 {summary['unchanged']} | "
        f"\u5f85\u786e\u8ba4 {summary['ambiguous']} | "
        f"\u5df2\u8df3\u8fc7 {summary['skipped']} | "
        f"\u9519\u8bef {summary['error']}"
    )


def convert_results(results: list[ScanResult], options: ScanOptions) -> list[ConversionOutcome]:
    outcomes: list[ConversionOutcome] = []
    for result in results:
        if result.status != STATUS_CONVERTIBLE or not result.read_encoding:
            continue
        outcomes.append(convert_single_file(result, options))
    return outcomes


def convert_single_file(result: ScanResult, options: ScanOptions) -> ConversionOutcome:
    try:
        original_bytes = result.path.read_bytes()
        decoded = original_bytes.decode(result.read_encoding, errors="strict")
        converted_bytes = decoded.encode(options.target_encoding)
        backup_path = create_backup(result.path) if options.backup_enabled else None
        replace_file_bytes(result.path, converted_bytes)
        return ConversionOutcome(
            path=result.path,
            success=True,
            backup_path=backup_path,
            message="\u5df2\u6210\u529f\u8f6c\u6362\u4e3a UTF-8\u3002",
        )
    except (OSError, UnicodeError) as exc:
        return ConversionOutcome(
            path=result.path,
            success=False,
            backup_path=None,
            message=str(exc),
        )


def create_backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = path.with_name(f"{path.name}.{stamp}.bak")
    counter = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.{stamp}.{counter}.bak")
        counter += 1
    shutil.copy2(path, candidate)
    return candidate


def replace_file_bytes(path: Path, content: bytes) -> None:
    temp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp_path.write_bytes(content)
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


def apply_conversion_outcomes(results: list[ScanResult], outcomes: list[ConversionOutcome]) -> None:
    outcome_map = {outcome.path: outcome for outcome in outcomes}
    for result in results:
        outcome = outcome_map.get(result.path)
        if outcome is None:
            continue
        if outcome.success:
            result.detected_encoding = "utf-8"
            result.confidence = 1.0
            result.status = STATUS_UNCHANGED
            result.planned_action = ACTION_NO_CHANGE
            result.message = "\u5df2\u8f6c\u6362\u4e3a UTF-8\u3002"
            result.read_encoding = "utf-8"
            result.is_binary = False
        else:
            result.status = STATUS_ERROR
            result.planned_action = ACTION_SKIP
            result.message = outcome.message


def build_conversion_summary(outcomes: list[ConversionOutcome]) -> str:
    success_count = sum(1 for outcome in outcomes if outcome.success)
    failure_count = sum(1 for outcome in outcomes if not outcome.success)
    backup_count = sum(1 for outcome in outcomes if outcome.backup_path is not None)
    return (
        f"\u6210\u529f\u8f6c\u6362 {success_count} \u4e2a\u6587\u4ef6 | "
        f"\u5931\u8d25 {failure_count} | "
        f"\u521b\u5efa\u5907\u4efd {backup_count}"
    )
