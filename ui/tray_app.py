from __future__ import annotations

import logging
import subprocess
import threading
from pathlib import Path
from collections.abc import Callable

import pystray
from PIL import Image, ImageOps

from core.service import ClawVoiceService
from core.status import AssistantStatus


logger = logging.getLogger(__name__)


class ClawVoiceTrayApp:
    def __init__(
        self,
        service: ClawVoiceService | None,
        env_path: Path,
        log_path: Path,
        icon_path: Path,
        on_open_panel: Callable[[], None] | None = None,
        on_exit: Callable[[], None] | None = None,
    ) -> None:
        self.service = service
        self.env_path = env_path
        self.log_path = log_path
        self.icon_path = icon_path
        self.on_open_panel = on_open_panel
        self.on_exit = on_exit

        self._status = AssistantStatus.IDLE
        self._icon: pystray.Icon | None = None
        self._status_lock = threading.Lock()
        self._base_image: Image.Image | None = None

    def run(self) -> None:
        image = self._load_icon_image()
        self._base_image = image.copy()
        self._icon = pystray.Icon('clawvoice', image, title='ClawVoice', menu=self._build_menu())
        self._icon.run()

    def run_async(self) -> None:
        thread = threading.Thread(target=self.run, name='tray-ui', daemon=True)
        thread.start()

    def update_status(self, status: AssistantStatus) -> None:
        with self._status_lock:
            self._status = status

        if self._icon is not None:
            self._icon.title = f'ClawVoice - {status.value}'
            if self._base_image is not None:
                self._icon.icon = self._status_tinted_image(status)
            self._icon.update_menu()

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(self._status_text, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                'Start Assistant',
                self._start_assistant,
                enabled=lambda _: self.service is not None and not self.service.is_running,
            ),
            pystray.MenuItem(
                'Stop Assistant',
                self._stop_assistant,
                enabled=lambda _: self.service is not None and self.service.is_running,
            ),
            pystray.MenuItem('Settings', self._open_settings),
            pystray.MenuItem('View Logs', self._open_logs),
            pystray.MenuItem('Open Control Panel', self._open_panel),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem('Exit', self._exit_app),
        )

    def _status_text(self, _: pystray.MenuItem) -> str:
        with self._status_lock:
            return f'Status: {self._status.value}'

    def _start_assistant(self, _: pystray.Icon, __: pystray.MenuItem) -> None:
        if self.service is None:
            return
        threading.Thread(target=self.service.start, name='tray-start-assistant', daemon=True).start()
        if self._icon is not None:
            self._icon.update_menu()

    def _stop_assistant(self, _: pystray.Icon, __: pystray.MenuItem) -> None:
        if self.service is None:
            return
        threading.Thread(target=self.service.stop, name='tray-stop-assistant', daemon=True).start()
        if self._icon is not None:
            self._icon.update_menu()

    def _open_settings(self, _: pystray.Icon, __: pystray.MenuItem) -> None:
        self._open_in_notepad(self.env_path)

    def _open_logs(self, _: pystray.Icon, __: pystray.MenuItem) -> None:
        if not self.log_path.exists():
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_path.touch()
        self._open_in_notepad(self.log_path)

    def _exit_app(self, icon: pystray.Icon, _: pystray.MenuItem) -> None:
        if self.service is not None:
            self.service.stop()
        icon.stop()
        if self.on_exit is not None:
            self.on_exit()

    def _open_panel(self, _: pystray.Icon, __: pystray.MenuItem) -> None:
        if self.on_open_panel is None:
            return
        self.on_open_panel()

    @staticmethod
    def _open_in_notepad(path: Path) -> None:
        try:
            subprocess.Popen(['notepad.exe', str(path)])
        except Exception:
            logger.exception('Failed to open %s', path)

    def _load_icon_image(self) -> Image.Image:
        try:
            with Image.open(self.icon_path) as img:
                return img.convert('RGBA').resize((64, 64))
        except Exception:
            logger.exception('Failed to load tray icon from %s. Using fallback icon.', self.icon_path)
            fallback = Image.new('RGBA', (64, 64), (32, 32, 32, 255))
            return fallback

    def _status_tinted_image(self, status: AssistantStatus) -> Image.Image:
        base = self._base_image.copy()
        gray = ImageOps.grayscale(base)
        lum = ImageOps.colorize(gray, black='#2a2a2a', white='#f0f0f0').convert('RGBA')
        if status == AssistantStatus.LISTENING:
            tint = (72, 201, 142, 96)
        elif status == AssistantStatus.PROCESSING:
            tint = (245, 166, 35, 96)
        elif status == AssistantStatus.SPEAKING:
            tint = (87, 177, 255, 96)
        elif status == AssistantStatus.ERROR:
            tint = (224, 91, 91, 112)
        else:
            tint = (160, 160, 160, 72)
        overlay = Image.new('RGBA', lum.size, tint)
        return Image.alpha_composite(lum, overlay)
