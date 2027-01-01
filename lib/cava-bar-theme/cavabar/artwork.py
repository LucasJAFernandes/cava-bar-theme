"""Album covers: download, cache and dominant colour."""
import glob
import hashlib
import http.client
import os
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request

from .config import CACHE_DIR

MAX_BYTES = 10 * 1024 * 1024
MAX_FILES = 50


def fetch(url, cache_dir=CACHE_DIR):
    """Return a local path for the cover, or None. Only file and http(s) are accepted."""
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme == "file":
            path = urllib.parse.unquote(parts.path)
            return path if os.path.isfile(path) else None
        if parts.scheme not in ("http", "https"):
            return None
        path = os.path.join(cache_dir, f"art-{hashlib.sha256(url.encode()).hexdigest()}")
        if not os.path.exists(path):
            _download(url, path)
            _prune(cache_dir)
        return path
    except (OSError, ValueError, http.client.HTTPException):  # URLError is an OSError
        return None


def _download(url, path):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=5) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("cover too large")
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".art-")
    try:
        with open(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
        raise


def _prune(cache_dir):
    files = sorted(glob.glob(os.path.join(cache_dir, "art-*")), key=os.path.getmtime)
    for path in files[:-MAX_FILES]:
        os.unlink(path)


def dominant_color(path):
    """Average colour of the image with increased saturation, as #RRGGBB, or None."""
    command = shutil.which("magick") or shutil.which("convert")
    if not command:
        return None
    # 0-255 values: %[hex:] has 16 bits per channel in Q16 builds. [0] = first frame.
    fx = ",".join(f"%[fx:int(255*p{{0,0}}.{c}+0.5)]" for c in "rgb")
    try:
        out = subprocess.run(
            [command, f"{path}[0]", "-alpha", "off", "-resize", "64x64!",
             "-modulate", "100,200", "-resize", "1x1!", "-depth", "8",
             "-format", fx, "info:"],
            capture_output=True, text=True, timeout=10).stdout
        r, g, b = (max(0, min(255, int(value))) for value in out.split(","))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return f"#{r:02X}{g:02X}{b:02X}"
