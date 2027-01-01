#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
source packaging/common.sh
require appimagetool ""
make_build_dir

APP_DIR="$BUILD_DIR/${PACKAGE}.AppDir"
copy_payload "$APP_DIR/usr/share/$PACKAGE"

cat > "$APP_DIR/AppRun" <<'EOF'
#!/bin/sh
set -eu
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
if [ "$#" -eq 0 ]; then
  set -- --autostart
fi
exec "$APP_DIR/usr/share/cava-bar-theme/install.sh" "$@"
EOF
chmod 755 "$APP_DIR/AppRun"

# appimagetool refuses to build without a desktop entry and its icon
cat > "$APP_DIR/$PACKAGE.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Cava Bar Theme installer
Exec=AppRun
Icon=$PACKAGE
Categories=Utility;
Terminal=true
EOF
cp packaging/cava-bar-theme.svg "$APP_DIR/$PACKAGE.svg"

mkdir -p "$OUTPUT_DIR"
ARCH="${ARCH:-$(uname -m)}"
export ARCH
appimagetool "$APP_DIR" "$OUTPUT_DIR/${PACKAGE}-${VERSION}-${ARCH}.AppImage"
echo "Built $OUTPUT_DIR/${PACKAGE}-${VERSION}-${ARCH}.AppImage"
