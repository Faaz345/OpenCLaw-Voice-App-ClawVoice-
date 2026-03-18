# ClawVoice

ClawVoice is a desktop voice client for OpenClaw.  
It provides a setup wizard, manual hold-to-talk, chat mode, and cloud/local endpoint support.

## Features

- Desktop app (Electron + React)
- Local API supervisor on `127.0.0.1:8765`
- OpenClaw bridge connectivity via `/api/boot` and `/api/voice`
- Setup Wizard for non-technical users
- ElevenLabs + local TTS fallback
- STT + real-time status/events

## Repository Layout

- `apps/desktop-ui` - Electron desktop app and frontend
- `apps/voice_api` - Local backend API served on port `8765`
- `core`, `audio`, `api`, `utils` - Runtime service and voice pipeline

## Development

### 1. Prerequisites

- Python 3.11+
- Node.js 20+
- npm

### 2. Install frontend dependencies

```bash
cd apps/desktop-ui
npm install
```

### 3. Run desktop app in development

```bash
npm run dev
```

## Build Windows Installer

From `apps/desktop-ui`:

```bash
npm run dist:win
```

Generated installer:

- `apps/desktop-ui/release/ClawVoice Setup 0.1.0.exe`

## End User Setup

### Local mode

1. Install and launch ClawVoice.
2. Open Setup Wizard.
3. Keep default local OpenClaw bridge if running locally:
   - `http://127.0.0.1:3001/api/boot`
   - `http://127.0.0.1:3001/api/voice`
4. Test connection and save.

### Cloud mode (AWS/GCP/etc.)

1. Deploy and run OpenClaw bridge on your server (commonly port `3001`).
2. Open security rules for inbound TCP `3001`.
3. In Setup Wizard, set:
   - `http://<public-ip-or-domain>:3001/api/boot`
   - `http://<public-ip-or-domain>:3001/api/voice`
4. Test connection and save.

## Troubleshooting

- If Boot and Voice both timeout, check network reachability and security group/NACL.
- If `voice` times out but `boot` works, backend/model response is slow or bridge is unstable.
- If the desktop app says local API already running, stop stale processes on port `8765`.

## License

Project license/EULA can be configured in `apps/desktop-ui/LICENSE-EULA.txt`.
