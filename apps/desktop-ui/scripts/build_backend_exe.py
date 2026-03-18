from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
import os


def _python_ok(python_exe: str) -> bool:
    probe = [
        python_exe,
        '-c',
        (
            'import fastapi,uvicorn,requests,pyaudio,pyttsx3,webrtcvad,speech_recognition;'
            'print("ok")'
        ),
    ]
    try:
        out = subprocess.run(probe, capture_output=True, text=True, timeout=25)
    except Exception:
        return False
    return out.returncode == 0 and 'ok' in (out.stdout or '')


def _module_exists(python_exe: str, module_name: str) -> bool:
    probe = [python_exe, '-c', f'import {module_name}; print("ok")']
    try:
        out = subprocess.run(probe, capture_output=True, text=True, timeout=20)
    except Exception:
        return False
    return out.returncode == 0 and 'ok' in (out.stdout or '')


def _ensure_pyinstaller(python_exe: str) -> bool:
    if _module_exists(python_exe, 'PyInstaller'):
        return True
    install = [python_exe, '-m', 'pip', 'install', 'pyinstaller']
    out = subprocess.run(install)
    return out.returncode == 0 and _module_exists(python_exe, 'PyInstaller')


def _resolve_builder_python() -> str | None:
    env_python = os.getenv('CLAWVOICE_BUILD_PYTHON', '').strip()
    candidates = [
        env_python,
        r'C:\Program Files\Python313\python.exe',
        r'C:\Program Files\Python312\python.exe',
        'python',
        sys.executable,
    ]
    for candidate in candidates:
        if not candidate:
            continue
        probe = subprocess.run([candidate, '-c', 'print("ok")'], capture_output=True, text=True, timeout=15)
        if probe.returncode != 0:
            continue
        python_exe = candidate
        if _python_ok(python_exe) and _ensure_pyinstaller(python_exe):
            return python_exe
    return None


def main() -> int:
    repo_root = Path(__file__).resolve().parents[3]
    launcher = repo_root / 'backend_launcher.py'
    dist_dir = repo_root / 'dist-backend'
    build_root = repo_root / 'build-backend'
    work_dir = build_root / 'work'
    spec_dir = build_root / 'spec'
    hooks_dir = Path(__file__).resolve().parent / 'pyinstaller-hooks'

    if not launcher.exists():
        print(f'Backend launcher not found: {launcher}')
        return 1

    builder_python = _resolve_builder_python()
    if not builder_python:
        print('Could not find a suitable Python with required backend dependencies.')
        print('Set CLAWVOICE_BUILD_PYTHON to your working interpreter (example: C:\\Program Files\\Python313\\python.exe).')
        return 1

    dist_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    spec_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        builder_python,
        '-m',
        'PyInstaller',
        '--noconfirm',
        '--clean',
        '--onefile',
        '--name',
        'clawvoice-local-api',
        '--distpath',
        str(dist_dir),
        '--workpath',
        str(work_dir),
        '--specpath',
        str(spec_dir),
        '--additional-hooks-dir',
        str(hooks_dir),
        '--collect-data',
        'pvporcupine',
        '--collect-data',
        'pvrecorder',
        str(launcher),
    ]
    print('Running:', ' '.join(cmd))
    completed = subprocess.run(cmd, cwd=str(repo_root))
    if completed.returncode != 0:
        return completed.returncode

    exe_path = dist_dir / 'clawvoice-local-api.exe'
    if not exe_path.exists():
        print(f'Expected backend executable missing: {exe_path}')
        return 1

    print(f'Backend executable built: {exe_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
