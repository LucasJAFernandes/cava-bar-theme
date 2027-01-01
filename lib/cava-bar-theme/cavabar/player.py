"""Reads the music that is playing with playerctl."""
import subprocess
from typing import NamedTuple

from .config import to_float

SEPARATOR = "|||"
# The title goes last, so it can contain the separator.
FORMAT = SEPARATOR.join(("{{status}}", "{{mpris:length}}", "{{position}}",
                         "{{mpris:artUrl}}", "{{artist}}", "{{title}}"))


class Track(NamedTuple):
    playing: bool
    length: float           # seconds, 0 if unknown
    position: float | None  # seconds, None if the player does not say
    art_url: str
    artist: str
    title: str


def parse_metadata(text):
    parts = text.strip().split(SEPARATOR, 5)
    if len(parts) < 6 or not parts[5]:
        return None
    status, length, position, art_url, artist, title = parts
    position = to_float(position, None)
    return Track(playing=status == "Playing",
                 length=to_float(length, 0.0, low=0.0) / 1_000_000,
                 position=None if position is None else position / 1_000_000,
                 art_url=art_url, artist=artist, title=title)


def read_track(player=""):
    """Return the current Track, or None if there is none."""
    command = ["playerctl"]
    if player:
        command += ["-p", player]
    command += ["metadata", "--format", FORMAT]
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=3).stdout
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return parse_metadata(out)


class PositionTracker:
    """Estimates the position for the players that always report 0."""

    def __init__(self):
        self._key = None
        self._estimate = 0.0

    def update(self, track, elapsed):
        key = (track.title, track.artist, round(track.length), track.art_url)
        if key != self._key:
            self._key = key
            self._estimate = 0.0
        elif track.playing:
            self._estimate += elapsed
        stuck_at_zero = track.position == 0 and self._estimate > 3
        if track.position is not None and not stuck_at_zero:
            self._estimate = track.position
        if track.length:
            return min(self._estimate, track.length)
        return self._estimate


def format_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"
