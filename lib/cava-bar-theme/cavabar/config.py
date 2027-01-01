"""The key=value files through which the programs communicate."""
import os
import re
import tempfile

HOME = os.path.expanduser("~")
STYLE_FILE = f"{HOME}/.config/cava-bar/style.conf"
CAVA_CONFIG_FILE = f"{HOME}/.config/cava-bar/config"
CONFIG_FILE = f"{HOME}/.config/cava-bar-theme/config"
MATUGEN_CONFIG_FILE = f"{HOME}/.config/matugen/config.toml"
CACHE_DIR = f"{HOME}/.cache/cava-bar-theme"

STYLE_DEFAULTS = {
    "style": "rounded", "color": "#FF0000", "color2": "#FF0000", "gradient": "false",
    "opacity": "0.85", "sensitivity": "100", "gap": "4", "height": "180", "bars": "64",
    "silence": "2", "monitor": "primary", "bottom_margin": "0",
}
CONFIG_DEFAULTS = {
    "wallpaper_dir": "~/Pictures/Wallpapers", "order": "sequential", "mode": "dark",
    "theme": "on", "color_mode": "auto", "animated": "mpvpaper",
    "pause_on_battery": "true", "backend": "auto", "disabled_templates": "",
    "show_audio_status": "true", "player": "", "nowplaying_monitor": "primary",
}


def read_kv(path, defaults):
    """Return the defaults updated with the file; a missing file is not an error."""
    data = dict(defaults)
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] == '"':
                    value = value[1:-1]
                data[key.strip()] = value
    except OSError:
        pass
    return data


def write_kv(path, updates):
    """Update only the given keys, preserving comments and the rest of the file."""
    path = os.path.realpath(path)  # keep symlinked configuration files as symlinks
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    mode = 0o644
    lines = []
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            lines = f.read().splitlines()
            mode = os.fstat(f.fileno()).st_mode & 0o777
    except FileNotFoundError:
        pass

    missing = dict(updates)
    out = []
    for line in lines:
        match = re.match(r"\s*([A-Za-z0-9_]+)\s*=", line)
        key = match.group(1) if match else None
        if key in updates:
            line = f"{key}={updates[key]}"
            missing.pop(key, None)
        out.append(line)
    out += [f"{key}={value}" for key, value in missing.items()]

    # A unique temporary file: several programs can write the same file at once.
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=f".{os.path.basename(path)}.")
    try:
        with open(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write("\n".join(out) + "\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
        raise


def file_stamp(path):
    """Value that changes whenever the file is edited or replaced."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return info.st_mtime_ns, info.st_ino, info.st_size


class WatchedFile:
    """A key=value file that is only read again when it changes."""

    def __init__(self, path, defaults):
        self.path = path
        self.defaults = defaults
        self._stamp = file_stamp(path)
        self.data = read_kv(path, defaults)

    def reload(self):
        """Return True if the file changed and was read again."""
        stamp = file_stamp(self.path)
        if stamp == self._stamp:
            return False
        self._stamp = stamp
        self.data = read_kv(self.path, self.defaults)
        return True


def to_bool(value):
    return str(value).strip().lower() in ("1", "true", "on", "yes")


def from_bool(value):
    return "true" if value else "false"


def to_float(value, default, low=float("-inf"), high=float("inf")):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return min(high, max(low, number))


def parse_hex(value, default):
    """Convert #RRGGBB to an (r, g, b) tuple between 0 and 1."""
    match = re.fullmatch(r"#?([0-9A-Fa-f]{6})", (value or "").strip())
    if not match:
        return default
    r, g, b = bytes.fromhex(match.group(1))
    return r / 255, g / 255, b / 255


def split_names(value):
    """Split a comma-separated list, ignoring spaces and empty items."""
    return {name.strip() for name in value.split(",") if name.strip()}
