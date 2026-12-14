#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${CITEVAULT_VERSION:-0.2.1}"
ARCH="$(uname -m)"
OUT_DIR="$ROOT/release"
DMG_PATH="$OUT_DIR/CiteVault-${VERSION}-macos-${ARCH}.dmg"

echo "==> Building frontend static bundle..."
(cd "$ROOT/frontend" && npm run build)

echo "==> Building CiteVault.app with PyInstaller..."
PYINSTALLER_CONFIG_DIR="$ROOT/build/pyinstaller-cache" \
CITEVAULT_VERSION="$VERSION" "$ROOT/.venv/bin/pyinstaller" \
  --noconfirm --clean \
  --distpath "$ROOT/dist" \
  --workpath "$ROOT/build" \
  "$ROOT/packaging/macos/citevault.spec"

echo "==> Smoke-testing CiteVault.app binary..."
"$ROOT/dist/CiteVault.app/Contents/MacOS/CiteVault" --version

echo "==> Packaging DMG at $DMG_PATH..."
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -R "$ROOT/dist/CiteVault.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp "$ROOT/LICENSE" "$STAGE/LICENSE"
cp "$ROOT/THIRD_PARTY_LICENSES.md" "$STAGE/THIRD_PARTY_LICENSES.md"

mkdir -p "$OUT_DIR"
rm -f "$DMG_PATH"
hdiutil create \
  -volname "CiteVault ${VERSION}" \
  -srcfolder "$STAGE" \
  -ov \
  -format UDZO \
  "$DMG_PATH"

echo "==> Done: $DMG_PATH"
