#!/usr/bin/env bash
# Usage: ./install.sh [--autostart] | ./install.sh --uninstall
set -euo pipefail
cd "$(dirname "$0")"

BIN="${HOME:?}/.local/bin"
LIB="$HOME/.local/lib/cava-bar-theme"
APPS="$HOME/.local/share/applications"
AUTO="$HOME/.config/autostart"
CONF="$HOME/.config"
PROGS=(cava-bar cava-nowplaying cava-bar-settings next-wallpaper)
GNOME_EXTENSION_ID=cava-bar@local
GNOME_EXTENSION_DIR="$HOME/.local/share/gnome-shell/extensions/$GNOME_EXTENSION_ID"

is_gnome_session() {
  local desktop="${XDG_CURRENT_DESKTOP:-}:${XDG_SESSION_DESKTOP:-}"
  [[ ${desktop,,} == *gnome* ]]
}

copy_new() { [[ -e $2 ]] || cp "$1" "$2"; }   # do not overwrite existing files

autostart_entry() { # autostart_entry NAME COMMAND
  printf '[Desktop Entry]\nType=Application\nName=%s\nExec=%s\nX-GNOME-Autostart-Delay=3\n' \
    "$1" "$2" > "$AUTO/$1.desktop"
}

uninstall() {
  local p
  for p in "${PROGS[@]}"; do rm -f -- "${BIN:?}/${p:?}"; done
  rm -rf -- "${LIB:?}/cavabar"
  if [[ -d $LIB ]]; then rmdir "$LIB"; fi
  rm -f -- "${APPS:?}/cava-bar-settings.desktop" "${AUTO:?}/cava-bar.desktop" \
           "${AUTO:?}/cava-nowplaying.desktop" "${AUTO:?}/cava-bar-wallpaper.desktop"
  if command -v gnome-extensions >/dev/null 2>&1; then
    gnome-extensions disable "$GNOME_EXTENSION_ID" >/dev/null 2>&1 || true
  fi
  rm -rf -- "${GNOME_EXTENSION_DIR:?}"
  echo "Removed. Config files in ~/.config/cava-bar* remain (delete manually if you want)."
}

install_files() {
  local p t
  mkdir -p "$BIN" "$LIB/cavabar" "$APPS" "$CONF/cava-bar" "$CONF/cava-bar-theme" \
           "$CONF/matugen/templates" "$HOME/Pictures/Wallpapers" "$GNOME_EXTENSION_DIR"

  for p in "${PROGS[@]}"; do install -m755 "bin/$p" "$BIN/$p"; done
  install -m644 lib/cava-bar-theme/cavabar/*.py "$LIB/cavabar/"
  cp -R gnome-extension/. "$GNOME_EXTENSION_DIR/"

  copy_new config/cava.conf             "$CONF/cava-bar/config"
  copy_new config/style.conf.example    "$CONF/cava-bar/style.conf"
  copy_new config/settings.conf.example "$CONF/cava-bar-theme/config"
  copy_new config/matugen.toml          "$CONF/matugen/config.toml"
  for t in templates/*; do copy_new "$t" "$CONF/matugen/templates/$(basename "$t")"; done

  cat > "$APPS/cava-bar-settings.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Cava Bar Theme
Comment=Visualizer settings, the «Now playing» widget and the automatic theme
Exec=$BIN/cava-bar-settings
Icon=preferences-desktop-wallpaper
Categories=Settings;GTK;
Terminal=false
DESK
}

enable_autostart() {
  mkdir -p "$AUTO"
  autostart_entry cava-bar-wallpaper "$BIN/next-wallpaper restore"
  if is_gnome_session; then
    rm -f -- "${AUTO:?}/cava-bar.desktop" "${AUTO:?}/cava-nowplaying.desktop"
    gnome-extensions enable "$GNOME_EXTENSION_ID" >/dev/null 2>&1 || \
      echo "Warning: enable '$GNOME_EXTENSION_ID' from GNOME Extensions (log out and in first)."
    echo "Automatic startup created (GNOME extension and wallpaper)."
  else
    autostart_entry cava-bar "$BIN/cava-bar"
    autostart_entry cava-nowplaying "$BIN/cava-nowplaying"
    echo "Automatic startup created (cava-bar, cava-nowplaying and wallpaper)."
  fi
}

check_dependencies() {
  local cmd
  for cmd in cava matugen jq pactl playerctl; do
    command -v "$cmd" >/dev/null || echo "Warning: '$cmd' not found (see README)."
  done
  python3 -c 'import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk' 2>/dev/null || \
    echo "Warning: GTK 4 Python bindings not found (install python3-gi and gir1.2-gtk-4.0)."
  if ! is_gnome_session; then
    python3 -c 'import gi; gi.require_version("Gtk4LayerShell", "1.0"); from gi.repository import Gtk4LayerShell' 2>/dev/null || \
      echo "Warning: gtk4-layer-shell Python bindings not found (see README)."
  fi
  case ":$PATH:" in *":$BIN:"*) ;; *) echo "Warning: ~/.local/bin not in PATH." ;; esac
}

case "${1:-}" in
  --uninstall)    uninstall; exit 0 ;;
  ""|--autostart) ;;
  *) echo "Usage: $0 [--autostart | --uninstall]" >&2; exit 2 ;;
esac

install_files
if [[ ${1:-} == --autostart ]]; then enable_autostart; fi
check_dependencies

echo
echo "Installed."
echo "  1. Put wallpapers in ~/Pictures/Wallpapers"
echo "  2. Open the settings:  cava-bar-settings   (or search for 'Cava Bar Theme' in apps)"
echo "  3. Test:               cava-bar &  cava-nowplaying &  next-wallpaper"
