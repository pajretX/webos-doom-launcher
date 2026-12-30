#!/bin/bash
# ===================================================================
# build-all-in-one-ipk.sh
# Builds io.github.pajretx.doomlauncher_1.1.0_arm.ipk with ares-package
# Single-app architecture: bundles LZDoom & Crispy Doom under engines/
# No prerm/postrm hooks, no __pycache__, no separate hidden apps.
# ===================================================================
set -e

APP_ID="io.github.pajretx.doomlauncher"
VERSION="1.1.1"
WORK="/tmp/doom-ares-build"
STAGE="$WORK/app"
OUT_DIR="/home/antigravity/doom-build/release"
BUILD_ROOT="/home/antigravity/doom-build"
LAUNCHER_SRC="/home/antigravity/doom-launcher"
CRISPY_SRC="$BUILD_ROOT/webos-port"
LZDOOM_SRC="$BUILD_ROOT/lzdoom-port"
SYSROOT_LIB="/home/antigravity/kodi-dev/arm-webos-linux-gnueabi_sdk-buildroot/arm-webos-linux-gnueabi/sysroot/usr/lib"

echo "=== 1. Preparing clean staging workspace in $STAGE ==="
rm -rf "$WORK"
mkdir -p "$STAGE/engines/crispy/lib"
mkdir -p "$STAGE/engines/lzdoom"
mkdir -p "$STAGE/licenses"
mkdir -p "$OUT_DIR"

echo "=== 2. Copying launcher files (clean, no __pycache__ or .bak*) ==="
cp "$LAUNCHER_SRC/appinfo.json" "$STAGE/"
cp "$LAUNCHER_SRC/index.html" "$STAGE/"
cp "$LAUNCHER_SRC/catalog.json" "$STAGE/"
cp "$LAUNCHER_SRC/launch.sh" "$STAGE/"
cp "$LAUNCHER_SRC/storage_guard.py" "$STAGE/"
cp "$LAUNCHER_SRC/ram_guard.py" "$STAGE/"
cp "$LAUNCHER_SRC/smb-automount.sh" "$STAGE/"
cp "$LAUNCHER_SRC/pad-bridge.js" "$STAGE/"
cp "$LAUNCHER_SRC/pad-reader" "$STAGE/"
cp "$LAUNCHER_SRC/start-pad-bridge.sh" "$STAGE/"
cp "$LAUNCHER_SRC/uninstall.sh" "$STAGE/"
cp "$LAUNCHER_SRC/icon.png" "$STAGE/"
cp "$LAUNCHER_SRC/icon160.png" "$STAGE/"
cp -a "$LAUNCHER_SRC/assets" "$STAGE/"
cp -a "$LAUNCHER_SRC/factory_defaults" "$STAGE/"
cp -a "$LAUNCHER_SRC/internal_config" "$STAGE/"
cp -a "$LAUNCHER_SRC/licenses/." "$STAGE/licenses/"

# Bundle out-of-the-box WADs (DOOM1.WAD shareware + freedoom2.wad)
if [ -d "$LAUNCHER_SRC/wads" ]; then
  echo "--- Bundling WADs into $STAGE/wads ---"
  cp -a "$LAUNCHER_SRC/wads" "$STAGE/"
  python3 -c "
import sys
sys.path.insert(0, '$STAGE')
import storage_guard
storage_guard.scaffold_doom_structure('$STAGE/wads')
" || true
  chmod -R 755 "$STAGE/wads"
fi

echo "=== 3. Bundling Crispy Doom into engines/crispy ==="
D_CRISPY="$STAGE/engines/crispy"
cp "$CRISPY_SRC/bin/crispy-main" "$D_CRISPY/crispy-main"
cp "$BUILD_ROOT/crispy-doom-v7" "$D_CRISPY/crispy-doom"
cp "$CRISPY_SRC/cfg/default.cfg" "$D_CRISPY/default.cfg"
cp "$CRISPY_SRC/dist/libSDL2-2.0.so.0" "$D_CRISPY/lib/libSDL2-2.0.so.0"
cp "$SYSROOT_LIB/libSDL2_mixer-2.0.so.0.600.3" "$D_CRISPY/lib/libSDL2_mixer-2.0.so.0.600.3"
ln -sf libSDL2_mixer-2.0.so.0.600.3 "$D_CRISPY/lib/libSDL2_mixer-2.0.so.0"

echo "=== 4. Bundling LZDoom into engines/lzdoom ==="
D_LZDOOM="$STAGE/engines/lzdoom"
cp "$LZDOOM_SRC/bin/lzdoom-main" "$D_LZDOOM/lzdoom-main"
cp "$LZDOOM_SRC/pkgroot/lzdoom" "$D_LZDOOM/lzdoom"
cp "$LZDOOM_SRC/pkgroot/"*.pk3 "$D_LZDOOM/"
cp -a "$LZDOOM_SRC/pkgroot/lib" "$D_LZDOOM/"

echo "=== 5. Removing any stray __pycache__, .pyc, .bak*, .orig ==="
find "$STAGE" \( -name "__pycache__" -o -name "*.pyc" -o -name "*.pyo" -o -name "*.bak*" -o -name "*.orig" \) -exec rm -rf {} + 2>/dev/null || true

echo "=== 6. Setting executable bits ==="
chmod 755 "$STAGE/launch.sh" "$STAGE/storage_guard.py" "$STAGE/ram_guard.py" \
          "$STAGE/smb-automount.sh" "$STAGE/pad-reader" "$STAGE/start-pad-bridge.sh" \
          "$STAGE/uninstall.sh" \
          "$D_CRISPY/crispy-main" "$D_CRISPY/crispy-doom" \
          "$D_CRISPY/lib/libSDL2-2.0.so.0" "$D_CRISPY/lib/libSDL2_mixer-2.0.so.0.600.3" \
          "$D_LZDOOM/lzdoom-main" "$D_LZDOOM/lzdoom"

echo "=== 7. Packaging with official ares-package ==="
rm -f "$OUT_DIR/${APP_ID}_${VERSION}_all.ipk" "$OUT_DIR/${APP_ID}_${VERSION}_arm.ipk"
ares-package --no-minify "$STAGE" -o "$OUT_DIR"

BUILT_IPK=$(ls -t "$OUT_DIR/${APP_ID}_${VERSION}"*.ipk | head -n 1)
echo "=== 8. Verification & Inspection ==="
ls -lh "$BUILT_IPK"
sha256sum "$BUILT_IPK"
echo "--- IPK contents ---"
ar -t "$BUILT_IPK"
echo "--- Control archive ---"
rm -rf "$WORK/verify" && mkdir -p "$WORK/verify"
cd "$WORK/verify"
ar -x "$BUILT_IPK"
tar -ztvf control.tar.gz
echo "--- appinfo.json files in data.tar.gz ---"
tar -ztvf data.tar.gz | grep 'appinfo.json' || true
echo "--- Check for __pycache__ or .bak ---"
tar -ztvf data.tar.gz | grep -E '__pycache__|\.pyc|\.bak' || echo "CLEAN: none found"
echo "--- Check bundled licenses ---"
tar -ztvf data.tar.gz | grep 'licenses/' || true
echo "ARES-PACKAGE BUILD SUCCESSFUL: $BUILT_IPK"
