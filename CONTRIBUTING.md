# Contributing to ClawVoice

Thanks for your interest in contributing.

## Getting Started

1. Fork this repository.
2. Create a branch from `main`.
3. Make focused changes with clear commit messages.
4. Open a Pull Request with context, test steps, and screenshots/logs when relevant.

## Development Setup

```bash
cd apps/desktop-ui
npm install
npm run dev
```

For backend development, use the root Python environment and run local API through the desktop runtime flow.

## Contribution Guidelines

- Keep PRs small and scoped.
- Update docs when behavior changes.
- Preserve compatibility with OpenClaw bridge endpoints:
  - `/api/boot`
  - `/api/voice`
- Include reproduction steps for bug fixes.

## Issues

Use issue templates for bug reports and feature requests.
