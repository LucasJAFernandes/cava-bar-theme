"""Programs of the project, autostart and restart."""
import os
import re
import shutil
import subprocess
import time

from .config import HOME, MATUGEN_CONFIG_FILE

BIN_DIR = os.path.join(
    os.path.dirname(os.path.realpath(__file__)), *[os.pardir] * 3, "bin")
AUTOSTART_DIR = f"{HOME}/.config/autostart"
GNOME_EXTENSION_ID = "cava-bar@local"
OVERLAYS = ("cava-bar", "cava-nowplaying")


def find_bin(name):
    for folder in (os.path.normpath(BIN_DIR), f"{HOME}/.local/bin"):
        path = os.path.join(folder, name)
        if os.access(path, os.X_OK):
            return path
    return shutil.which(name)


def list_templates():
    """Names of the [templates.name] blocks of matugen."""
    try:
        with open(MATUGEN_CONFIG_FILE, encoding="utf-8") as f:
            return re.findall(r"(?m)^\[templates\.([^\].\s]+)\]", f.read())
    except OSError:
        return []


def is_gnome_session():
    names = (os.environ.get("XDG_CURRENT_DESKTOP", ""), os.environ.get("XDG_SESSION_DESKTOP", ""))
    return "gnome" in ":".join(names).lower()


def _set_gnome_extension(enabled):
    command = shutil.which("gnome-extensions")
    if command:
        subprocess.run([command, "enable" if enabled else "disable", GNOME_EXTENSION_ID],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _autostart_entries():
    """Return {name: command} for this session; on GNOME the extension draws the overlays."""
    entries = {"cava-bar-wallpaper": f"{find_bin('next-wallpaper') or 'next-wallpaper'} restore"}
    if not is_gnome_session():
        entries.update({name: find_bin(name) or name for name in OVERLAYS})
    return entries


def _autostart_path(name):
    return f"{AUTOSTART_DIR}/{name}.desktop"


def autostart_enabled():
    return os.path.exists(
        _autostart_path("cava-bar-wallpaper" if is_gnome_session() else "cava-bar"))


def set_autostart(enabled):
    if is_gnome_session():
        _set_gnome_extension(enabled)
    for name, command in _autostart_entries().items():
        path = _autostart_path(name)
        if enabled:
            os.makedirs(AUTOSTART_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nType=Application\n"
                        f"Name={name}\nExec={command}\nX-GNOME-Autostart-Delay=3\n")
        elif os.path.exists(path):
            os.remove(path)


def _process_filter(name):
    # Only the program run by python, not an editor that has the file open.
    return ["-u", str(os.getuid()), "-f", rf"python[0-9.]* (.*/)?{re.escape(name)}$"]


def restart_overlays():
    """Restart the visualizer and «Now playing». Blocks until the old ones end."""
    if is_gnome_session():
        _set_gnome_extension(False)
        _set_gnome_extension(True)
        return
    for name in OVERLAYS:
        path = find_bin(name)
        if not path:
            continue
        subprocess.run(["pkill", *_process_filter(name)], check=False)
        # While the old one is running, a new one would only activate it and exit.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and subprocess.run(
                ["pgrep", *_process_filter(name)], stdout=subprocess.DEVNULL,
                check=False).returncode == 0:
            time.sleep(0.1)
        subprocess.Popen([path], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
