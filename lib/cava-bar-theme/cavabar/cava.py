"""Runs cava on every audio output and merges the results."""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

DEFAULT_CONFIG = """[general]
framerate = 60

[output]
method = raw
raw_target = /dev/stdout
data_format = ascii
ascii_max_range = 100
bar_delimiter = 59
frame_delimiter = 10
"""
MIN_FRAME_INTERVAL = 0.015


def build_config(text, bars, source=None):
    """Return the cava configuration with the number of bars and the audio source."""
    text = re.sub(r"(?im)^[ \t]*bars[ \t]*=.*$", "", text)
    text, replaced = re.subn(r"(?im)^[ \t]*\[general\][ \t]*$",
                             f"[general]\nbars = {bars}", text, count=1)
    if not replaced:
        text = f"[general]\nbars = {bars}\n{text}"
    if source:
        text += f"\n[input]\nmethod = pulse\nsource = {source}\n"
    return text


def parse_frame(line):
    """Convert '1;2;3;' to [1, 2, 3], or None if the line is not valid."""
    try:
        return [int(value) for value in line.strip().split(";") if value]
    except ValueError:
        return None


def merge_frames(frames):
    """Highest value of each bar."""
    return [max(values) for values in zip(*frames, strict=False)]


def monitor_sources():
    """PulseAudio/PipeWire sources that capture what is being played."""
    try:
        out = subprocess.run(["pactl", "list", "short", "sources"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    fields = [line.split("\t") for line in out.splitlines()]
    return [f[1] for f in fields if len(f) > 1 and ".monitor" in f[1]]


class CavaReader:
    """Calls on_levels(values) from other threads; an empty list means cava ended."""

    def __init__(self, config_file, bars, on_levels):
        self._config_file = config_file
        self._bars = bars
        self._on_levels = on_levels
        self._lock = threading.Lock()
        self._processes = {}
        self._frames = {}
        self._last_push = 0.0
        self._stopped = False
        # Private folder: predictable names in /tmp could be hijacked by other users.
        self._folder = tempfile.TemporaryDirectory(
            prefix="cava-bar-", dir=os.environ.get("XDG_RUNTIME_DIR") or None)

    def start(self):
        threading.Thread(target=self._start_sources, daemon=True).start()

    def stop(self):
        with self._lock:
            if self._stopped:
                return
            self._stopped = True
            processes = list(self._processes.values())
        for process in processes:
            process.terminate()
        self._folder.cleanup()

    def _start_sources(self):
        try:
            with open(self._config_file, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            text = DEFAULT_CONFIG
        for index, source in enumerate(monitor_sources() or [None]):
            config = build_config(text, self._bars, source)
            if not self._launch(index, config):
                return

    def _launch(self, index, config):
        with self._lock:
            if self._stopped:
                return False
            path = os.path.join(self._folder.name, f"{index}.conf")
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(config)
                process = subprocess.Popen(["cava", "-p", path],
                                           stdout=subprocess.PIPE, text=True)
            except OSError as error:
                print(f"cava-bar: could not start cava: {error}", file=sys.stderr)
                return False
            self._processes[index] = process
        threading.Thread(target=self._read, args=(index, process), daemon=True).start()
        return True

    def _read(self, index, process):
        with process.stdout:
            for line in process.stdout:
                values = parse_frame(line)
                if values:
                    self._push(index, values)
        code = process.wait()
        with self._lock:
            del self._processes[index]
            self._frames.pop(index, None)  # do not keep its last frame on screen
            finished = not self._processes
            stopped = self._stopped
        if stopped:
            return
        print(f"cava-bar: cava ended with code {code}", file=sys.stderr)
        if finished:
            self._on_levels([])

    def _push(self, index, values):
        with self._lock:
            self._frames[index] = values
            now = time.monotonic()
            if now - self._last_push < MIN_FRAME_INTERVAL:
                return
            self._last_push = now
            merged = merge_frames(self._frames.values())
        self._on_levels(merged)
