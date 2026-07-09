from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from file_encoding_switcher.encoding_tools import (
    apply_conversion_outcomes,
    build_conversion_summary,
    build_summary_text,
    convert_results,
    parse_custom_extensions,
    scan_directory,
)
from file_encoding_switcher.models import ScanOptions, ScanResult

STATUS_LABELS = {
    "unchanged": "\u65e0\u9700\u5904\u7406",
    "convertible": "\u53ef\u8f6c\u6362",
    "ambiguous": "\u5f85\u786e\u8ba4",
    "skipped": "\u5df2\u8df3\u8fc7",
    "error": "\u9519\u8bef",
}


class FileEncodingSwitcherApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("\u6587\u4ef6\u7f16\u7801\u7edf\u4e00\u5de5\u5177")
        self.root.geometry("1380x820")
        self.root.minsize(1080, 720)

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.scan_results: list[ScanResult] = []
        self.last_scan_options: ScanOptions | None = None
        self.is_busy = False

        self.scan_root_var = tk.StringVar(value=str(Path.cwd()))
        self.recursive_var = tk.BooleanVar(value=True)
        self.scope_mode_var = tk.StringVar(value="common")
        self.custom_extensions_var = tk.StringVar()
        self.backup_enabled_var = tk.BooleanVar(value=False)
        self.summary_var = tk.StringVar(value="\u5c31\u7eea\u3002")
        self.scope_buttons: list[ttk.Radiobutton] = []

        self._build_ui()
        self._update_scope_state()
        self.root.after(100, self._drain_ui_queue)

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        controls = ttk.LabelFrame(self.root, text="\u626b\u63cf\u9009\u9879", padding=12)
        controls.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 6))
        controls.columnconfigure(1, weight=1)
        controls.columnconfigure(4, weight=1)

        ttk.Label(controls, text="\u76ee\u5f55").grid(row=0, column=0, sticky="w")
        self.root_entry = ttk.Entry(controls, textvariable=self.scan_root_var)
        self.root_entry.grid(row=0, column=1, columnspan=4, sticky="ew", padx=(8, 8))
        self.browse_button = ttk.Button(controls, text="\u6d4f\u89c8...", command=self._browse_directory)
        self.browse_button.grid(row=0, column=5, sticky="e")

        self.recursive_check = ttk.Checkbutton(controls, text="\u9012\u5f52\u626b\u63cf\u5b50\u76ee\u5f55", variable=self.recursive_var)
        self.recursive_check.grid(row=1, column=0, sticky="w", pady=(10, 0))

        ttk.Label(controls, text="\u5904\u7406\u8303\u56f4").grid(row=1, column=1, sticky="w", pady=(10, 0))
        scope_frame = ttk.Frame(controls)
        scope_frame.grid(row=1, column=2, columnspan=4, sticky="w", pady=(10, 0))
        for text, value in (
            ("\u5e38\u89c1\u4ee3\u7801/\u6587\u672c\u6587\u4ef6", "common"),
            ("\u6240\u6709\u6587\u4ef6", "all"),
            ("\u81ea\u5b9a\u4e49\u6269\u5c55\u540d", "custom"),
        ):
            button = ttk.Radiobutton(
                scope_frame,
                text=text,
                value=value,
                variable=self.scope_mode_var,
                command=self._update_scope_state,
            )
            button.pack(side=tk.LEFT, padx=(0, 12))
            self.scope_buttons.append(button)

        ttk.Label(controls, text="\u81ea\u5b9a\u4e49\u6269\u5c55\u540d").grid(row=2, column=0, sticky="w", pady=(10, 0))
        self.custom_extensions_entry = ttk.Entry(controls, textvariable=self.custom_extensions_var)
        self.custom_extensions_entry.grid(row=2, column=1, columnspan=5, sticky="ew", padx=(8, 0), pady=(10, 0))

        self.backup_check = ttk.Checkbutton(
            controls,
            text="\u8986\u76d6\u524d\u5148\u521b\u5efa\u5907\u4efd",
            variable=self.backup_enabled_var,
        )
        self.backup_check.grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 0))

        ttk.Label(controls, text="\u76ee\u6807\u7f16\u7801").grid(row=3, column=3, sticky="e", pady=(10, 0))
        ttk.Label(controls, text="UTF-8\uff08\u65e0 BOM\uff09").grid(row=3, column=4, sticky="w", padx=(8, 0), pady=(10, 0))

        button_row = ttk.Frame(controls)
        button_row.grid(row=4, column=0, columnspan=6, sticky="ew", pady=(12, 0))
        button_row.columnconfigure(2, weight=1)
        self.scan_button = ttk.Button(button_row, text="\u5f00\u59cb\u626b\u63cf", command=self._start_scan)
        self.scan_button.grid(row=0, column=0, sticky="w")
        self.convert_button = ttk.Button(button_row, text="\u5f00\u59cb\u8f6c\u6362", command=self._start_convert)
        self.convert_button.grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(button_row, textvariable=self.summary_var).grid(row=0, column=2, sticky="e")

        content = ttk.Panedwindow(self.root, orient=tk.VERTICAL)
        content.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

        results_frame = ttk.LabelFrame(content, text="\u626b\u63cf\u7ed3\u679c", padding=8)
        results_frame.columnconfigure(0, weight=1)
        results_frame.rowconfigure(0, weight=1)
        content.add(results_frame, weight=4)

        columns = ("path", "size", "encoding", "confidence", "status", "action", "message")
        self.tree = ttk.Treeview(results_frame, columns=columns, show="headings")
        headings = {
            "path": "\u8def\u5f84",
            "size": "\u5b57\u8282\u6570",
            "encoding": "\u8bc6\u522b\u7f16\u7801",
            "confidence": "\u7f6e\u4fe1\u5ea6",
            "status": "\u72b6\u6001",
            "action": "\u5904\u7406\u65b9\u5f0f",
            "message": "\u8bf4\u660e",
        }
        widths = {
            "path": 460,
            "size": 90,
            "encoding": 140,
            "confidence": 90,
            "status": 110,
            "action": 140,
            "message": 360,
        }
        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], anchor="w")
        self.tree.column("size", anchor="e")
        self.tree.column("confidence", anchor="center")

        self.tree.tag_configure("convertible", background="#edf8ef")
        self.tree.tag_configure("unchanged", background="#f5f5f5")
        self.tree.tag_configure("ambiguous", background="#fff5e6")
        self.tree.tag_configure("skipped", background="#f4f8ff")
        self.tree.tag_configure("error", background="#fdecec")

        tree_scroll_y = ttk.Scrollbar(results_frame, orient=tk.VERTICAL, command=self.tree.yview)
        tree_scroll_x = ttk.Scrollbar(results_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=tree_scroll_y.set, xscrollcommand=tree_scroll_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        tree_scroll_y.grid(row=0, column=1, sticky="ns")
        tree_scroll_x.grid(row=1, column=0, sticky="ew")

        log_frame = ttk.LabelFrame(content, text="\u64cd\u4f5c\u65e5\u5fd7", padding=8)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        content.add(log_frame, weight=1)

        self.log_text = ScrolledText(log_frame, wrap=tk.WORD, height=10)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_text.configure(state=tk.DISABLED)

    def _browse_directory(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.scan_root_var.get() or str(Path.cwd()))
        if selected:
            self.scan_root_var.set(selected)

    def _update_scope_state(self) -> None:
        if self.is_busy:
            self.custom_extensions_entry.configure(state="disabled")
            return
        state = "normal" if self.scope_mode_var.get() == "custom" else "disabled"
        self.custom_extensions_entry.configure(state=state)

    def _start_scan(self) -> None:
        if self.is_busy:
            return

        try:
            options = self._build_scan_options()
        except ValueError as exc:
            messagebox.showerror("\u9009\u9879\u65e0\u6548", str(exc))
            return

        self._set_busy(True)
        self._log(f"\u5f00\u59cb\u626b\u63cf\uff1a{options.scan_root}")
        threading.Thread(target=self._scan_worker, args=(options,), daemon=True).start()

    def _scan_worker(self, options: ScanOptions) -> None:
        try:
            results = scan_directory(options)
            self.ui_queue.put(("scan_finished", (options, results)))
        except Exception as exc:  # noqa: BLE001
            self.ui_queue.put(("scan_failed", str(exc)))

    def _start_convert(self) -> None:
        if self.is_busy:
            return
        if not self.scan_results:
            messagebox.showinfo("\u63d0\u793a", "\u8bf7\u5148\u6267\u884c\u626b\u63cf\uff0c\u518d\u8fdb\u884c\u8f6c\u6362\u3002")
            return
        if not self.last_scan_options:
            messagebox.showinfo("\u63d0\u793a", "\u672a\u627e\u5230\u4e0a\u6b21\u626b\u63cf\u914d\u7f6e\uff0c\u8bf7\u91cd\u65b0\u626b\u63cf\u3002")
            return

        convertible_count = sum(1 for result in self.scan_results if result.status == "convertible")
        if convertible_count == 0:
            messagebox.showinfo("\u63d0\u793a", "\u672c\u6b21\u626b\u63cf\u6ca1\u6709\u627e\u5230\u53ef\u8f6c\u6362\u7684\u6587\u4ef6\u3002")
            return

        overwrite_mode = (
            "\u5e76\u5728\u8986\u76d6\u524d\u521b\u5efa\u5907\u4efd"
            if self.last_scan_options.backup_enabled
            else "\u4e0d\u521b\u5efa\u5907\u4efd\u5e76\u76f4\u63a5\u8986\u76d6"
        )
        message = (
            f"\u5373\u5c06\u628a {convertible_count} \u4e2a\u6587\u4ef6\u8f6c\u6362\u4e3a UTF-8\uff08\u65e0 BOM\uff09\uff0c{overwrite_mode}\u3002\n\n"
            "\u201c\u5f85\u786e\u8ba4\u201d\u3001\u201c\u5df2\u8df3\u8fc7\u201d\u3001\u201c\u9519\u8bef\u201d\u7684\u6761\u76ee\u4e0d\u4f1a\u88ab\u4fee\u6539\u3002\n\n"
            "\u662f\u5426\u7ee7\u7eed\uff1f"
        )
        if not messagebox.askokcancel("\u786e\u8ba4\u8f6c\u6362", message):
            return

        self._set_busy(True)
        self._log(f"\u5f00\u59cb\u8f6c\u6362 {convertible_count} \u4e2a\u6587\u4ef6\u3002")
        threading.Thread(
            target=self._convert_worker,
            args=(self.scan_results.copy(), self.last_scan_options),
            daemon=True,
        ).start()

    def _convert_worker(self, results: list[ScanResult], options: ScanOptions) -> None:
        try:
            outcomes = convert_results(results, options)
            self.ui_queue.put(("convert_finished", outcomes))
        except Exception as exc:  # noqa: BLE001
            self.ui_queue.put(("convert_failed", str(exc)))

    def _drain_ui_queue(self) -> None:
        while True:
            try:
                event_name, payload = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            self._handle_ui_event(event_name, payload)
        self.root.after(100, self._drain_ui_queue)

    def _handle_ui_event(self, event_name: str, payload: object) -> None:
        if event_name == "scan_finished":
            options, results = payload  # type: ignore[misc]
            self.last_scan_options = options
            self.scan_results = list(results)
            self._render_results()
            summary = build_summary_text(self.scan_results)
            self.summary_var.set(summary)
            self._log(f"\u626b\u63cf\u5b8c\u6210\u3002{summary}")
            self._set_busy(False)
            return

        if event_name == "scan_failed":
            self._log(f"\u626b\u63cf\u5931\u8d25\uff1a{payload}")
            messagebox.showerror("\u626b\u63cf\u5931\u8d25", str(payload))
            self._set_busy(False)
            return

        if event_name == "convert_finished":
            outcomes = list(payload)  # type: ignore[arg-type]
            apply_conversion_outcomes(self.scan_results, outcomes)
            self._render_results()
            self.summary_var.set(build_summary_text(self.scan_results))
            summary = build_conversion_summary(outcomes)
            self._log(f"\u8f6c\u6362\u5b8c\u6210\u3002{summary}")
            messagebox.showinfo("\u8f6c\u6362\u5b8c\u6210", summary)
            self._set_busy(False)
            return

        if event_name == "convert_failed":
            self._log(f"\u8f6c\u6362\u5931\u8d25\uff1a{payload}")
            messagebox.showerror("\u8f6c\u6362\u5931\u8d25", str(payload))
            self._set_busy(False)

    def _render_results(self) -> None:
        for item_id in self.tree.get_children():
            self.tree.delete(item_id)

        scan_root = self.last_scan_options.scan_root.resolve() if self.last_scan_options else None
        for result in self.scan_results:
            confidence_text = f"{result.confidence:.2f}" if result.confidence else "-"
            self.tree.insert(
                "",
                tk.END,
                values=(
                    self._display_path(result.path, scan_root),
                    result.size,
                    result.detected_encoding,
                    confidence_text,
                    STATUS_LABELS.get(result.status, result.status),
                    result.planned_action,
                    result.message,
                ),
                tags=(result.status,),
            )

    def _display_path(self, path: Path, scan_root: Path | None) -> str:
        if scan_root is None:
            return str(path)
        try:
            return str(path.resolve().relative_to(scan_root))
        except ValueError:
            return str(path)

    def _build_scan_options(self) -> ScanOptions:
        raw_root = self.scan_root_var.get().strip()
        if not raw_root:
            raise ValueError("\u8bf7\u5148\u9009\u62e9\u8981\u626b\u63cf\u7684\u76ee\u5f55\u3002")

        scan_root = Path(raw_root)
        if not scan_root.exists():
            raise ValueError(f"\u76ee\u5f55\u4e0d\u5b58\u5728\uff1a{scan_root}")
        if not scan_root.is_dir():
            raise ValueError(f"\u8def\u5f84\u4e0d\u662f\u76ee\u5f55\uff1a{scan_root}")

        scope_mode = self.scope_mode_var.get()
        custom_extensions = parse_custom_extensions(self.custom_extensions_var.get())
        if scope_mode == "custom" and not custom_extensions:
            raise ValueError(
                "\u8bf7\u8f93\u5165\u81f3\u5c11\u4e00\u4e2a\u81ea\u5b9a\u4e49\u6269\u5c55\u540d\uff0c\u4f8b\u5982\uff1a.py .txt .md"
            )

        return ScanOptions(
            scan_root=scan_root,
            recursive=self.recursive_var.get(),
            scope_mode=scope_mode,
            custom_extensions=custom_extensions,
            backup_enabled=self.backup_enabled_var.get(),
            target_encoding="utf-8",
        )

    def _set_busy(self, busy: bool) -> None:
        self.is_busy = busy
        state = "disabled" if busy else "normal"
        for widget in (
            self.root_entry,
            self.browse_button,
            self.recursive_check,
            self.backup_check,
            self.scan_button,
            self.convert_button,
        ):
            widget.configure(state=state)
        for button in self.scope_buttons:
            button.configure(state=state)
        self._update_scope_state()

    def _log(self, message: str) -> None:
        current_time = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"[{current_time}] {message}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)


def main() -> None:
    configure_tcl_runtime()
    root = tk.Tk()
    app = FileEncodingSwitcherApp(root)
    app._log("\u7a0b\u5e8f\u5df2\u5c31\u7eea\u3002")
    root.mainloop()


def configure_tcl_runtime() -> None:
    candidates = []

    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS))

    executable_root = Path(sys.executable).resolve().parent
    workspace_root = Path(__file__).resolve().parent.parent
    candidates.extend(
        (
            workspace_root / "vendor_tcl",
            executable_root,
            executable_root / "tcl",
            Path(sys.base_prefix).resolve(),
            Path(sys.base_prefix).resolve() / "tcl",
        )
    )

    for candidate in candidates:
        tcl_data_dir = candidate / "_tcl_data"
        tk_data_dir = candidate / "_tk_data"
        if tcl_data_dir.exists() and tk_data_dir.exists():
            os.environ.setdefault("TCL_LIBRARY", str(tcl_data_dir))
            os.environ.setdefault("TK_LIBRARY", str(tk_data_dir))
            return

        tcl_dir = candidate / "tcl8.6"
        tk_dir = candidate / "tk8.6"
        if tcl_dir.exists() and tk_dir.exists():
            os.environ.setdefault("TCL_LIBRARY", str(tcl_dir))
            os.environ.setdefault("TK_LIBRARY", str(tk_dir))
            return

        nested_tcl_dir = candidate / "tcl" / "tcl8.6"
        nested_tk_dir = candidate / "tcl" / "tk8.6"
        if nested_tcl_dir.exists() and nested_tk_dir.exists():
            os.environ.setdefault("TCL_LIBRARY", str(nested_tcl_dir))
            os.environ.setdefault("TK_LIBRARY", str(nested_tk_dir))
            return
