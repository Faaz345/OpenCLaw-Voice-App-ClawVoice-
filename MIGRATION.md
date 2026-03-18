# ClawVoice Product UI Migration (Phase 1)

## Runtime Architecture

- `apps/voice_api/server.py`: Local Python API wrapper around existing `ClawVoiceService`.
- `apps/desktop-ui`: Electron + React command center UI.
- Existing core modules (`core/`, `audio/`, `api/`) remain source-of-truth for voice runtime.

## Start Sequence

1. Install Python deps:

```powershell
pip install -r requirements.txt
```

2. Start local API (new terminal):

```powershell
python run_local_api.py
```

3. Start desktop UI (new terminal):

```powershell
cd apps/desktop-ui
npm install
npm run dev
```

## Local API Endpoints

- `GET /health`
- `GET /assistant/status`
- `POST /assistant/start`
- `POST /assistant/stop`
- `POST /assistant/talk-now`
- `POST /assistant/send-text`
- `GET /history?limit=200`
- `GET /events` (SSE)
