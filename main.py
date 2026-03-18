from __future__ import annotations

from config import BASE_DIR, load_settings
from core.service import ClawVoiceService
from ui.dashboard import ClawVoiceDashboard
from ui.tray_app import ClawVoiceTrayApp


def main() -> None:
    settings = load_settings()

    service = ClawVoiceService(settings=settings)
    dashboard = ClawVoiceDashboard(service=service, env_path=BASE_DIR / '.env', log_path=settings.log_file)

    tray_app = ClawVoiceTrayApp(
        service=service,
        env_path=BASE_DIR / '.env',
        log_path=settings.log_file,
        icon_path=(BASE_DIR / 'assets' / 'clawvoice.ico')
        if (BASE_DIR / 'assets' / 'clawvoice.ico').exists()
        else (BASE_DIR / 'assets' / 'clawvoice.png'),
        on_open_panel=dashboard.show,
        on_exit=lambda: dashboard.root.after(0, dashboard.root.quit),
    )

    def on_status(status) -> None:
        dashboard.update_status(status)
        tray_app.update_status(status)

    service.set_callbacks(status_callback=on_status, message_callback=dashboard.append_message)
    on_status(service.status)

    tray_app.run_async()
    dashboard.run()


if __name__ == '__main__':
    main()
