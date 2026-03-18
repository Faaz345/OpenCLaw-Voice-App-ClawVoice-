# ClawVoice - Voice Interface for OpenClaw

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![OpenClaw Ecosystem](https://img.shields.io/badge/openclaw-compatible-blue)](https://github.com/openclaw/openclaw)

ClawVoice is a desktop voice assistant layer for [OpenClaw](https://github.com/openclaw/openclaw), built for developers who want to control AI workflows without constant context switching.

Keywords: openclaw, ai agent, voice assistant, developer tools, ai automation, build in public.

![ClawVoice](assets/clawvoice.png)

## Overview

ClawVoice lets you talk to your OpenClaw setup instead of typing every instruction manually.

It is designed to reduce:

- typing fatigue during long sessions
- context switching between terminal, browser, and dashboards
- friction for non-technical users who want voice-first AI automation

ClawVoice enhances OpenClaw by adding a voice-first client experience on top of OpenClaw gateway/agent workflows.

## Demo

- YouTube demo: https://youtu.be/Dzh1j6N5n7o?si=Pw2PuD8Vl6vG61UR
- Instagram reel: https://www.instagram.com/reel/DVt6GI_AfBd/?utm_source=ig_web_copy_link&igsh=MzRlODBiNWFlZA==

Demo GIF placeholder (replace with product flow capture):

![ClawVoice demo flow](demo/demo.gif)

Screenshots:

![Voice mode](demo/screenshots/voice-mode.png)
![Chat mode](demo/screenshots/chat-mode.png)
![UI overview](demo/screenshots/ui-overview.png)

## Features

- Voice commands for OpenClaw tasks
- OpenClaw integration using `/api/boot` and `/api/voice`
- Desktop app with startup-friendly local backend management
- Telegram-compatible OpenClaw channel workflows (via OpenClaw channels)
- Voice responses with local TTS and ElevenLabs support
- Wake word and speech-trigger modes (configurable)
- Setup Wizard for local and cloud instances

## Why ClawVoice

Instead of typing to OpenClaw, interact with it using voice.

ClawVoice is for builders running ai agent workflows who want faster loop speed with less manual interaction overhead.

## Installation

### Option A: Use release installer (recommended)

1. Download the latest Windows installer from GitHub Releases.
2. Install and launch ClawVoice.
3. Open Setup Wizard.
4. Configure OpenClaw endpoints:
   - Boot: `http://<host>:3001/api/boot`
   - Voice: `http://<host>:3001/api/voice`
5. Test connection and save.

### Option B: Run from source

Prerequisites:

- Python 3.11+
- Node.js 20+
- npm

Steps:

```bash
git clone https://github.com/Faaz345/OpenCLaw-Voice-App-ClawVoice-.git
cd OpenCLaw-Voice-App-ClawVoice-
cd apps/desktop-ui
npm install
npm run dev
```

To build Windows installer:

```bash
cd apps/desktop-ui
npm run dist:win
```

## Usage

After setup, use manual text or hold-to-talk and run commands such as:

- "Deploy project"
- "Set reminder for standup in 30 minutes"
- "Check logs and summarize failures"

For cloud usage, ensure your OpenClaw bridge host is reachable on port `3001`.

## OpenClaw Integration

ClawVoice integrates with OpenClaw by calling OpenClaw bridge-compatible HTTP endpoints:

- `/api/boot` for session bootstrap
- `/api/voice` for command/response turns

It is compatible with OpenClaw gateway-based agent execution and can be used alongside OpenClaw channels and agent workflows configured in your OpenClaw environment.

OpenClaw references:

- GitHub: https://github.com/openclaw/openclaw
- Docs/CLI ecosystem: OpenClaw gateway, agents, channels, and automation flows

## Architecture

High-level flow:

1. **Client (Windows app)**  
   Electron + React UI for setup, voice mode, chat mode, and status.
2. **Local Runtime API (`127.0.0.1:8765`)**  
   Python backend handling STT/TTS, recording, and request orchestration.
3. **OpenClaw Backend (local or EC2/cloud)**  
   Bridge endpoints on port `3001` process boot and voice requests.
4. **API Communication**  
   ClawVoice local API forwards requests to OpenClaw bridge and returns responses to UI.

## Roadmap

- Better context awareness per project/session
- DevOps-focused command packs and runbooks
- Screen understanding and visual grounding
- Mobile companion app
- Team profiles and shared voice workflows

## Contributing

Contributions are welcome.

1. Fork the repo
2. Create a feature branch
3. Commit changes with clear messages
4. Open a PR with reproduction steps/screenshots

Please use issue templates for bugs and feature requests.

## Acknowledgement

This project is built on top of OpenClaw.  
Thanks to the OpenClaw maintainers and community for the ecosystem foundation.

## License

MIT License - see [LICENSE](LICENSE).
