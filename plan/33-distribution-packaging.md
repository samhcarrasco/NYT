# Step 33 — Distribution Packaging

## Goal
Package the app for distribution: bundle the Python sidecar with PyInstaller, configure electron-builder for Windows (NSIS installer), macOS (DMG), and Linux (AppImage). Test the installer on the target platform.

## Prerequisites
- Steps 01–32 complete (full app working in dev mode)
- All eval gates passing (step 30)

## Instructions

### 1. Bundle Python sidecar with PyInstaller

The sidecar must be bundled so users don't need Python installed.

```bash
pip install pyinstaller
cd nyc-tenant-data/sidecar
pyinstaller main.py \
  --onedir \
  --name sidecar \
  --add-data "../pipeline:pipeline" \
  --hidden-import pdfplumber \
  --hidden-import fitz \
  --hidden-import bs4 \
  --hidden-import sentence_transformers \
  --hidden-import fastapi \
  --hidden-import uvicorn \
  --collect-all sentence_transformers \
  --collect-all tokenizers \
  --noconfirm
```

This creates `nyc-tenant-data/sidecar/dist/sidecar/` with the bundled executable.

**Test the bundle:**
```bash
./nyc-tenant-data/sidecar/dist/sidecar/sidecar.exe
# Should print SIDECAR_PORT=XXXXX and respond to curl /health
```

**Known issues:**
- `sentence_transformers` model files are large (~90MB). Bundle them with `--add-data "~/.cache/huggingface:huggingface"` or download on first run.
- `sqlite-vec` `.dll` must be bundled with `--add-binary "pipeline/vec0.dll:."` and the path in `embedder.py` updated to use `sys._MEIPASS` in the frozen bundle.

Update `embedder.py` to handle PyInstaller path:

```python
import sys
import os

def _get_dll_path() -> Path:
    if getattr(sys, 'frozen', False):
        # Running in PyInstaller bundle
        return Path(sys._MEIPASS) / "vec0.dll"
    return Path(__file__).parent / "vec0.dll"

DLL_PATH = _get_dll_path()
```

### 2. Update SidecarManager.ts for bundled executable

```typescript
function getSidecarPath(): string {
  if (app.isPackaged) {
    // In packaged app: sidecar is bundled alongside resources
    return path.join(process.resourcesPath, 'sidecar', 'sidecar.exe')
  }
  // In dev: use Python directly
  return 'python'
}

function getSidecarArgs(): string[] {
  if (app.isPackaged) {
    return []  // bundled exe needs no args
  }
  return [path.join(__dirname, '../../../nyc-tenant-data/sidecar/main.py')]
}

// In start():
this.proc = spawn(getSidecarPath(), getSidecarArgs(), { ... })
```

### 3. Configure electron-builder

Create `app/electron-builder.yml`:

```yaml
appId: com.right.tenant-rights
productName: Right
copyright: Copyright © 2026

directories:
  output: dist-installer
  buildResources: build-resources

files:
  - dist/**/*
  - node_modules/**/*
  - package.json

extraResources:
  # Bundle the sidecar alongside the app
  - from: "../nyc-tenant-data/sidecar/dist/sidecar"
    to: "sidecar"
    filter: ["**/*"]
  # Bundle the knowledge database
  - from: "../nyc-tenant-data/processed"
    to: "nyc-tenant-data/processed"
    filter: ["tenant_rights.db"]

win:
  target:
    - target: nsis
      arch: [x64]
  icon: build-resources/icon.ico

nsis:
  oneClick: false
  allowToChangeInstallationDirectory: true
  installerIcon: build-resources/icon.ico
  uninstallerIcon: build-resources/icon.ico
  createDesktopShortcut: true
  createStartMenuShortcut: true

mac:
  target:
    - target: dmg
      arch: [x64, arm64]
  icon: build-resources/icon.icns
  category: public.app-category.reference

dmg:
  sign: false  # set to true with valid Apple Developer ID

linux:
  target:
    - target: AppImage
      arch: [x64]
  icon: build-resources/icon.png
  category: Office
```

### 4. Create app icons

Create `app/build-resources/` and add:
- `icon.ico` (256×256, Windows)
- `icon.icns` (macOS)
- `icon.png` (512×512, Linux)

Use any icon tool or generate from a simple SVG. The icon should reflect the "Right" name — scales (justice), a building outline, or a simple "R".

### 5. Build scripts in `app/package.json`

```json
{
  "scripts": {
    "dist": "npm run build && electron-builder",
    "dist:win": "npm run build && electron-builder --win",
    "dist:mac": "npm run build && electron-builder --mac",
    "dist:linux": "npm run build && electron-builder --linux"
  }
}
```

### 6. Pre-build checklist

Before running `npm run dist`:

- [ ] All TypeScript compiles without errors: `npm run build`
- [ ] PyInstaller bundle works: `./sidecar/dist/sidecar/sidecar.exe` starts correctly
- [ ] `tenant_rights.db` is fully populated (all chunks + embeddings)
- [ ] `settings.json` does NOT contain any API keys (it's in userData, not the bundle)
- [ ] The `onboarding_complete` flag is NOT baked into the bundle (each user gets first-run)

### 7. Build and test

```bash
cd app
npm run dist:win
```

Test the output installer:
1. Run `dist-installer/Right Setup X.X.X.exe`
2. Install to default path
3. Launch from Start Menu
4. Confirm onboarding screen appears
5. Confirm sidecar starts (green status dot)
6. Ask a question — verify real response from knowledge base
7. Uninstall from Control Panel — confirm no leftover processes

### 8. Windows-specific issues to watch for

- **Antivirus false positives**: PyInstaller bundles often trigger Windows Defender. Sign the installer with a code signing certificate to eliminate this.
- **UAC prompt**: NSIS installer triggers UAC by default. This is expected.
- **Python DLL conflicts**: If the system has Python installed, it may conflict. `--onedir` mode reduces this.
- **Path length limit**: Windows 10 may need "Enable Win32 long paths" if `node_modules` nesting is deep. Enable in `electron-builder.yml`: `nsis: allowElevation: true`.

## Verify Before Moving On

- [ ] `npm run build` compiles Electron app without errors
- [ ] PyInstaller bundle starts and responds to `/health`
- [ ] `npm run dist:win` produces a `.exe` installer in `dist-installer/`
- [ ] Installer runs, app launches, sidecar starts
- [ ] Chat screen produces real responses (knowledge base is bundled)
- [ ] App can be uninstalled cleanly
- [ ] User data directory (conversations, uploaded docs, settings) survives reinstall

## Done

With step 33 complete, the MVP is shippable. All 33 steps covered:

**Data pipeline (01–12):** Magic-byte detection, PDF+HTML parsing, chunking, embeddings, 4-stage retrieval, prompt assembly, guardrails, test CLI.

**Electron + sidecar (13–20):** Project scaffold, IPC skeleton, React router, FastAPI sidecar, sidecar manager, chat query IPC, building lookup, SSE streaming.

**UI features (21–28):** Citation chips, sources panel, copy mode, conversation persistence, document upload, settings + BYOK, source library, explain violations bridge.

**Quality + shipping (29–33):** Golden QA eval, retrieval tuning, BYOK LLM, first-run experience, legal disclaimer, distribution packaging.
