from __future__ import annotations

import json
import queue
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

from core.service import ClawVoiceService
from core.status import AssistantStatus


class ClawVoiceDashboard:
    def __init__(self, service: ClawVoiceService, env_path: Path, log_path: Path) -> None:
        self.service = service
        self.env_path = env_path
        self.log_path = log_path

        self.root = tk.Tk()
        self.root.title('ClawVoice Control Center')
        self.root.geometry('980x660')
        self.root.minsize(720, 460)
        self.root.configure(bg='#0b1220')
        self._apply_window_icon()

        self._fullscreen = False
        self._compact = False
        self._event_queue: queue.Queue[tuple[str, str, str]] = queue.Queue()

        self.status_var = tk.StringVar(value='Idle')
        self.input_var = tk.StringVar()

        self._build_ui()
        self.root.protocol('WM_DELETE_WINDOW', self.hide)
        self._load_history()
        self.root.after(120, self._pump_events)

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Top.TFrame', background='#0f172a')
        style.configure('Card.TFrame', background='#111b34')
        style.configure('Primary.TButton', font=('Segoe UI', 10, 'bold'))
        style.configure('Muted.TLabel', background='#0f172a', foreground='#90a4c3', font=('Segoe UI', 10))
        style.configure('Status.TLabel', background='#152241', foreground='#7dd3fc', font=('Segoe UI', 10, 'bold'))

        top = ttk.Frame(self.root, style='Top.TFrame', padding=14)
        top.pack(fill='x')

        title = tk.Label(
            top,
            text='ClawVoice',
            bg='#0f172a',
            fg='#e2e8f0',
            font=('Segoe UI Semibold', 20),
        )
        title.pack(side='left')

        subtitle = ttk.Label(top, text='OpenClaw Voice Console', style='Muted.TLabel')
        subtitle.pack(side='left', padx=(12, 0), pady=(6, 0))

        status_badge = ttk.Label(top, textvariable=self.status_var, style='Status.TLabel', padding=(10, 6))
        status_badge.pack(side='right')

        controls = ttk.Frame(self.root, style='Card.TFrame', padding=12)
        controls.pack(fill='x', padx=14, pady=(0, 10))

        ttk.Button(controls, text='Start', command=self._start_assistant, style='Primary.TButton').pack(side='left')
        ttk.Button(controls, text='Stop', command=self._stop_assistant).pack(side='left', padx=8)
        ttk.Button(controls, text='Talk Now', command=self._talk_now).pack(side='left')
        ttk.Button(controls, text='Open Logs', command=self._open_logs).pack(side='left', padx=8)
        ttk.Button(controls, text='Settings', command=self._open_settings).pack(side='left')
        ttk.Button(controls, text='Compact', command=self._toggle_compact).pack(side='right')
        ttk.Button(controls, text='Fullscreen', command=self._toggle_fullscreen).pack(side='right', padx=8)

        chat_wrap = ttk.Frame(self.root, style='Card.TFrame', padding=14)
        chat_wrap.pack(fill='both', expand=True, padx=14, pady=(0, 10))

        self.chat = scrolledtext.ScrolledText(
            chat_wrap,
            wrap=tk.WORD,
            bg='#0b1327',
            fg='#e5e7eb',
            insertbackground='#e5e7eb',
            relief=tk.FLAT,
            borderwidth=0,
            font=('Consolas', 11),
        )
        self.chat.pack(fill='both', expand=True)
        self.chat.config(state=tk.DISABLED)

        send_wrap = ttk.Frame(self.root, style='Card.TFrame', padding=12)
        send_wrap.pack(fill='x', padx=14, pady=(0, 14))

        entry = ttk.Entry(send_wrap, textvariable=self.input_var, font=('Segoe UI', 11))
        entry.pack(side='left', fill='x', expand=True)
        entry.bind('<Return>', self._send_text_event)
        ttk.Button(send_wrap, text='Send', command=self._send_text).pack(side='left', padx=(8, 0))

    def _apply_window_icon(self) -> None:
        assets_dir = Path(__file__).resolve().parents[1] / 'assets'
        ico_path = assets_dir / 'clawvoice.ico'
        png_path = assets_dir / 'clawvoice.png'
        try:
            if ico_path.exists():
                self.root.iconbitmap(default=str(ico_path))
                return
            self._tk_icon_image = tk.PhotoImage(file=str(png_path))
            self.root.iconphoto(True, self._tk_icon_image)
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()

    def show(self) -> None:
        self.root.after(0, self._show_now)

    def _show_now(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self) -> None:
        self.root.withdraw()

    def update_status(self, status: AssistantStatus) -> None:
        self._event_queue.put(('status', status.value, ''))

    def append_message(self, role: str, text: str) -> None:
        self._event_queue.put(('message', role, text))

    def _pump_events(self) -> None:
        while True:
            try:
                kind, a, b = self._event_queue.get_nowait()
            except queue.Empty:
                break

            if kind == 'status':
                self.status_var.set(a)
            elif kind == 'message':
                self._append_to_chat(a, b)

        self.root.after(120, self._pump_events)

    def _append_to_chat(self, role: str, text: str) -> None:
        tag = 'USR' if role == 'user' else 'BOT'
        self.chat.config(state=tk.NORMAL)
        self.chat.insert(tk.END, f'[{tag}] {text}\n\n')
        self.chat.see(tk.END)
        self.chat.config(state=tk.DISABLED)

    def _load_history(self) -> None:
        history_path = self.log_path.parent / 'chat_history.jsonl'
        if not history_path.exists():
            return

        try:
            with history_path.open('r', encoding='utf-8') as f:
                lines = f.readlines()[-120:]
            for line in lines:
                payload = json.loads(line)
                role = payload.get('role', 'assistant')
                text = payload.get('text', '')
                if text:
                    self._append_to_chat(role, text)
        except Exception:
            pass

    def _start_assistant(self) -> None:
        self.service.start()

    def _stop_assistant(self) -> None:
        self.service.stop()

    def _talk_now(self) -> None:
        self.service.trigger_manual_roundtrip()

    def _send_text_event(self, _: tk.Event) -> str:
        self._send_text()
        return 'break'

    def _send_text(self) -> None:
        text = self.input_var.get().strip()
        if not text:
            return
        self.input_var.set('')
        self.service.send_text_prompt(text)

    def _toggle_fullscreen(self) -> None:
        self._fullscreen = not self._fullscreen
        self.root.attributes('-fullscreen', self._fullscreen)

    def _toggle_compact(self) -> None:
        self._compact = not self._compact
        if self._compact:
            self.root.geometry('540x360')
        else:
            self.root.geometry('980x660')

    def _open_settings(self) -> None:
        subprocess.Popen(['notepad.exe', str(self.env_path)])

    def _open_logs(self) -> None:
        if not self.log_path.exists():
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_path.touch()
        subprocess.Popen(['notepad.exe', str(self.log_path)])
