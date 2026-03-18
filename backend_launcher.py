from __future__ import annotations

import signal
import socket
import subprocess
import sys
import time


RESTART_DELAY_SECONDS = 2.0
HOST = '127.0.0.1'
PORT = 8765


def _is_local_api_running(host: str = HOST, port: int = PORT, timeout: float = 0.6) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _run_child() -> int:
    cmd = [sys.executable, '--child']
    print(f'[supervisor] starting child: {" ".join(cmd)}', flush=True)
    proc = subprocess.Popen(cmd)
    try:
        return proc.wait()
    except KeyboardInterrupt:
        print('[supervisor] Ctrl+C received, stopping child...', flush=True)
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        return 130


def _run_server_child() -> int:
    from apps.voice_api.server import run

    try:
        run()
        return 0
    except KeyboardInterrupt:
        return 130


def main() -> None:
    if '--child' in sys.argv:
        raise SystemExit(_run_server_child())

    if _is_local_api_running():
        print(f'[supervisor] local API already running on {HOST}:{PORT}; exiting.', flush=True)
        return

    while True:
        exit_code = _run_child()
        if _is_local_api_running():
            print(f'[supervisor] detected active API on {HOST}:{PORT}; stopping supervisor loop.', flush=True)
            break
        if exit_code == 130:
            print('[supervisor] stopped by user', flush=True)
            break
        print(
            f'[supervisor] child exited with code {exit_code}; restarting in {RESTART_DELAY_SECONDS:.1f}s',
            flush=True,
        )
        time.sleep(RESTART_DELAY_SECONDS)


if __name__ == '__main__':
    main()
