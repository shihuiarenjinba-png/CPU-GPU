"""CPU-GPU Monitor bilingual Windows GUI. Monitoring is off until Start."""
from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from monitor_core import Monitor, export_csv
from telemetry_plot import draw_telemetry
from alert_ui import AlertPanel
from process_control import request_graceful_close
from dark_theme import CYAN, SOFT, apply_theme, dark_text, header, metric

WORDS = {
    "ja": {
        "title": "CPU・GPU モニター — ローカル計測", "overview": "概要",
        "processes": "メモリ使用量上位", "start": "計測開始", "stop": "停止",
        "close_app": "選択アプリに終了を依頼", "process_hint": "対象を選択して終了要求。強制終了はしません。",
        "export": "履歴をCSV保存", "clear": "履歴消去", "language": "English",
        "off": "停止中（自動計測しません）", "on": "計測中（2秒ごと）",
        "cpu": "CPU使用率", "ram": "メモリ使用率", "disk": "ディスク使用率",
        "gpu": "GPU使用率（NVIDIA GPU 0のみ）", "vram": "VRAM使用量",
        "alert_warning": "注意中", "alert_critical": "重大警告",
        "temp": "GPU温度", "unsupported": "取得不可", "history": "履歴件数",
        "process_head": "計測開始中のプロセス一覧。対象を選んで終了を依頼できます。", "notice":
        "GPU値は対応するnvidia-smiがある場合のみ表示。CPU温度は未対応。\n"
        "AI使用状況の判定・通信・ファイル内容の検査は行いません。",
        "no_data": "保存する履歴がありません", "saved": "CSVを保存しました",
        "close_confirm": "選択したアプリに終了を依頼しますか？未保存の作業がある場合、アプリ側で保存確認が表示されることがあります。",
        "closed": "アプリが終了しました", "close_result": "終了要求の結果",
        "confirm": "既存のファイルを上書きしますか？", "error": "エラー",
    },
    "en": {
        "title": "CPU / GPU Monitor — local only", "overview": "Overview",
        "processes": "Top memory processes", "start": "Start monitoring", "stop": "Stop",
        "close_app": "Request app close", "process_hint": "Select an app and request a graceful close. Never force-killed.",
        "export": "Export CSV", "clear": "Clear history", "language": "日本語",
        "off": "Stopped (no automatic sampling)", "on": "Running (every 2 seconds)",
        "cpu": "CPU usage", "ram": "RAM usage", "disk": "Disk usage",
        "gpu": "GPU usage (NVIDIA GPU 0 only)", "vram": "VRAM used",
        "alert_warning": "WARNING", "alert_critical": "CRITICAL",
        "temp": "GPU temperature", "unsupported": "Unavailable", "history": "History samples",
        "process_head": "PID    RAM(MiB)    Process name", "notice":
        "GPU readings require compatible nvidia-smi. CPU temperature is unsupported.\n"
        "This tool does not infer AI usage, access file contents, or connect to a server.",
        "no_data": "No history to export", "saved": "CSV exported",
        "close_confirm": "Ask the selected app to close? If work is unsaved, the app may ask whether to save it.",
        "closed": "The app closed", "close_result": "Close request result",
        "confirm": "Overwrite existing file?", "error": "Error",
    },
}


class Application:
    def __init__(self, root: tk.Tk):
        self.root = root
        apply_theme(root, accent=CYAN)
        self.lang = "ja"
        self.monitor = Monitor(interval=2)
        self.messages: queue.Queue[dict] = queue.Queue()
        self.monitor.on_sample = self.messages.put
        self.last: dict | None = None
        self.root.geometry("980x700")
        self.root.minsize(740, 540)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.hero_title, self.hero_subtitle = header(
            root, "●  SYSTEM / PERFORMANCE", "CPU / GPU MONITOR",
            "PCの状態をひと目で。データは端末内に。",
            right="LOCAL  •  USER CONTROLLED")
        bar = ttk.Frame(root, style="Toolbar.TFrame", padding=(14, 10))
        bar.pack(fill="x")
        self.start_button = ttk.Button(bar, command=self.start, style="Primary.TButton")
        self.start_button.pack(side="left", padx=4)
        self.stop_button = ttk.Button(bar, command=self.stop)
        self.stop_button.pack(side="left", padx=4)
        self.export_button = ttk.Button(bar, command=self.export)
        self.export_button.pack(side="left", padx=4)
        self.clear_button = ttk.Button(bar, command=self.clear, style="Quiet.TButton")
        self.clear_button.pack(side="left", padx=4)
        self.language_button = ttk.Button(bar, command=self.switch_language, style="Quiet.TButton")
        self.language_button.pack(side="right", padx=4)

        self.status_var = tk.StringVar()
        ttk.Label(root, textvariable=self.status_var, style="Status.TLabel", padding=(19, 4)).pack(anchor="w")

        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=10)
        self.overview_tab = ttk.Frame(self.tabs, style="Panel.TFrame", padding=15)
        self.process_tab = ttk.Frame(self.tabs, style="Panel.TFrame", padding=15)
        self.tabs.add(self.overview_tab)
        self.tabs.add(self.process_tab)
        self.alert_text = tk.StringVar(value="")
        ttk.Label(root, textvariable=self.alert_text, style="Status.TLabel",
                  padding=(19, 1)).pack(anchor="w", before=self.tabs)
        self.alert_panel = AlertPanel(root, self.tabs, "CPU_GPU_Monitor",
                                      lambda: self.lang, accent=CYAN,
                                      on_status=self.alert_text.set,
                                      on_processes=lambda: self.tabs.select(self.process_tab))

        self.values = {}
        self.row_labels = {}
        self.metric_cards = {}
        self.metric_base_value_styles = {}
        cards = ttk.Frame(self.overview_tab, style="Panel.TFrame")
        cards.pack(fill="both", expand=True)
        for col in range(3):
            cards.columnconfigure(col, weight=1, uniform="metrics")
        for idx, name in enumerate(("cpu", "ram", "gpu", "disk", "vram", "temp", "history")):
            frame, label, value = metric(cards, name, accent=name in {"cpu", "gpu", "history"})
            frame.grid(row=idx // 3, column=idx % 3, sticky="nsew", padx=5, pady=5)
            self.row_labels[name] = label
            self.values[name] = value
            self.metric_cards[name] = frame
            self.metric_base_value_styles[name] = ("AccentValue.TLabel"
                                                   if name in {"cpu", "gpu", "history"}
                                                   else "Value.TLabel")
        self.live_chart = tk.Canvas(self.overview_tab, height=135, background=SOFT,
                                    highlightthickness=1, highlightbackground="#30425A")
        self.live_chart.pack(fill="x", pady=(9, 0))
        self.live_chart.bind("<Configure>", lambda event: self.draw_live_chart())
        self.notice = ttk.Label(self.overview_tab, wraplength=780, justify="left", style="PanelText.TLabel")
        self.notice.pack(anchor="w", pady=(12, 0))
        self.process_head = ttk.Label(self.process_tab, style="PanelText.TLabel")
        self.process_head.pack(anchor="w", pady=(2, 12))
        process_holder = ttk.Frame(self.process_tab, style="Panel.TFrame")
        process_holder.pack(fill="both", expand=True, pady=8)
        self.process_table = ttk.Treeview(process_holder, columns=("pid", "memory", "name"),
                                          show="headings", height=6, selectmode="browse")
        self.process_table.column("pid", width=90, anchor="e")
        self.process_table.column("memory", width=130, anchor="e")
        self.process_table.column("name", width=400, anchor="w")
        process_scroll = ttk.Scrollbar(process_holder, orient="vertical",
                                       command=self.process_table.yview)
        self.process_table.configure(yscrollcommand=process_scroll.set)
        self.process_table.pack(side="left", fill="both", expand=True)
        process_scroll.pack(side="right", fill="y")
        self.process_hint = ttk.Label(self.process_tab, style="PanelText.TLabel")
        self.process_hint.pack(anchor="w", pady=(2, 5))
        self.close_process_button = ttk.Button(self.process_tab, command=self.close_selected_process,
                                               style="Quiet.TButton")
        self.close_process_button.pack(anchor="e")
        self.translate()
        self.root.after(250, self.poll)

    def w(self, key):
        return WORDS[self.lang][key]

    def translate(self):
        self.root.title(self.w("title"))
        self.hero_subtitle.configure(text=("PCの状態をひと目で。データは端末内に。" if self.lang == "ja" else "Your PC at a glance. Your data stays on device."))
        self.start_button.configure(text=self.w("start"))
        self.stop_button.configure(text=self.w("stop"))
        self.export_button.configure(text=self.w("export"))
        self.clear_button.configure(text=self.w("clear"))
        self.language_button.configure(text=self.w("language"))
        self.tabs.tab(self.overview_tab, text=self.w("overview"))
        self.tabs.tab(self.process_tab, text=self.w("processes"))
        self.alert_panel.refresh_locale()
        self.notice.configure(text=self.w("notice"))
        self.process_head.configure(text=self.w("process_head"))
        self.process_table.heading("pid", text="PID")
        self.process_table.heading("memory", text=("メモリ (MiB)" if self.lang == "ja" else "RAM (MiB)"))
        self.process_table.heading("name", text=("プロセス名" if self.lang == "ja" else "Process"))
        self.process_hint.configure(text=self.w("process_hint"))
        self.close_process_button.configure(text=self.w("close_app"))
        for key, label in self.row_labels.items():
            label.configure(text=self.w(key))
        self.refresh()

    def switch_language(self):
        self.lang = "en" if self.lang == "ja" else "ja"
        self.translate()

    def start(self):
        self.alert_panel.engine.clear_runtime()
        self.monitor.start()
        self.refresh()

    def stop(self):
        self.monitor.stop()
        self.alert_panel.engine.clear_runtime()
        self.refresh()

    def refresh(self):
        running = bool(self.monitor.thread and self.monitor.thread.is_alive())
        self.status_var.set(self.w("on") if running else self.w("off"))
        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")
        d = self.last or {}
        missing = self.w("unsupported")
        def pct(key):
            x = d.get(key)
            return f"{x:.1f} %" if isinstance(x, (int, float)) else missing
        self.values["cpu"].configure(text=pct("cpu_percent"))
        self.values["ram"].configure(text=pct("ram_percent"))
        self.values["disk"].configure(text=pct("disk_percent"))
        self.values["gpu"].configure(text=pct("gpu_percent"))
        used, total = d.get("vram_used_mib"), d.get("vram_total_mib")
        self.values["vram"].configure(text=f"{used:.0f} / {total:.0f} MiB"
                                      if isinstance(used, (int, float)) and isinstance(total, (int, float))
                                      else missing)
        temperature = d.get("gpu_temp_c")
        self.values["temp"].configure(text=f"{temperature:.1f} °C"
                                       if isinstance(temperature, (int, float)) else missing)
        self.values["history"].configure(text=str(len(self.monitor.history)))
        self.update_alert_visuals()
        self.refresh_process_table(d.get("top_processes", []))
        self.draw_live_chart()

    def update_alert_visuals(self):
        severities = self.alert_panel.active_metric_severities()
        for key, card in self.metric_cards.items():
            caption = self.row_labels[key]
            value = self.values[key]
            level = severities.get(key)
            if level not in {"warning", "critical"}:
                card.configure(style="Card.TFrame")
                caption.configure(text=self.w(key), style="Caption.TLabel")
                value.configure(style=self.metric_base_value_styles[key])
                continue
            label = self.w("alert_warning" if level == "warning" else "alert_critical")
            card.configure(style=f"{level.title()}.Card.TFrame")
            caption.configure(text=f"{self.w(key)}  •  {label}",
                              style=f"{level.title()}.Caption.TLabel")
            value.configure(style=f"{level.title()}.Value.TLabel")

    def refresh_process_table(self, processes):
        selected = self.process_table.selection()
        keep = selected[0] if selected else None
        self.process_table.delete(*self.process_table.get_children())
        for index, process in enumerate(processes):
            pid, created = process.get("pid"), process.get("create_time")
            if pid is None or int(pid) <= 4 or created is None:
                continue
            self.process_table.insert("", "end", iid=f"{pid}-{int(float(created) * 1000)}",
                values=(pid, f"{process.get('memory_mib', 0):.1f}", process.get("name", "")),
                tags=(f"{pid}|{created}|{process.get('name', '')}",))
        if keep and self.process_table.exists(keep):
            self.process_table.selection_set(keep)

    def close_selected_process(self):
        selected = self.process_table.selection()
        if not selected:
            return
        item = self.process_table.item(selected[0])
        pid, created, name = self.process_table.item(selected[0], "tags")[0].split("|", 2)
        if not messagebox.askyesno(self.w("close_result"),
                                   f"{name} (PID {pid})\n\n{self.w('close_confirm')}", parent=self.root):
            return
        status, detail = request_graceful_close(int(pid), name, float(created))
        if status == "closed":
            self.process_table.delete(selected[0])
        messagebox.showinfo(self.w("close_result"), detail, parent=self.root)

    def draw_live_chart(self):
        draw_telemetry(self.live_chart, self.monitor.history,
                       empty_label=("計測開始後に推移を表示します" if self.lang == "ja"
                                    else "Start monitoring to see the trend"))

    def poll(self):
        changed = False
        try:
            while True:
                self.last = self.messages.get_nowait()
                if self.monitor.thread and self.monitor.thread.is_alive():
                    self.alert_panel.on_sample(self.last)
                changed = True
        except queue.Empty:
            pass
        if changed:
            self.refresh()
        if self.monitor.errors:
            err = self.monitor.errors.popleft()
            self.stop()
            messagebox.showerror(self.w("error"), err)
        self.root.after(250, self.poll)

    def export(self):
        if not self.monitor.history:
            messagebox.showinfo(self.w("export"), self.w("no_data"))
            return
        target = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not target:
            return
        if Path(target).exists() and not messagebox.askyesno(self.w("export"), self.w("confirm")):
            return
        try:
            export_csv(list(self.monitor.history), Path(target))
            messagebox.showinfo(self.w("export"), self.w("saved"))
        except (OSError, ValueError) as exc:
            messagebox.showerror(self.w("error"), str(exc))

    def clear(self):
        self.monitor.clear()
        self.refresh()

    def close(self):
        self.monitor.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Application(root)
    root.mainloop()
