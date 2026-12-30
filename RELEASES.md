# Releases

Publishing a GitHub release builds the Docker images and adds a row here. The macOS `.dmg` is uploaded by hand: tick its box (✅) once both files are attached.

"code only": the release has no Docker images in GHCR today. "—": released before the macOS app existed.

| Version | Code and Docker images | DMG on the release |
|---|---|---|
| v1.8.0 | ✅ | ✅ `Olibilo-1.8.0-macos-arm64.dmg` |
| v1.7.0 | ✅ | — |
| v1.6.0 | ✅ | — |
| v1.5.0 | ✅ | — |
| v1.4.0 | ✅ | — |
| v1.3.0 | ✅ | — |
| v1.2.0 | ✅ | — |
| v1.1.0 | ✅ | — |
| v1.0.2 | ✅ | — |
| v1.0.1 | ✅ | — |
| v1.0.0 | ✅ | — |

## Upload the DMG

On an Apple Silicon Mac, on an up-to-date `main` (replace `1.8.0`):

```bash
git pull
uv run --project backend python scripts/build_desktop.py --version 1.8.0
cp build/desktop/Olibilo-1.8.0-macos-arm64.dmg build/desktop/Olibilo-macos-arm64.dmg
```

Attach **both** files to the release on GitHub (**Edit → Attach binaries**). The one without a version keeps the download link in the README and on the landing page working.
