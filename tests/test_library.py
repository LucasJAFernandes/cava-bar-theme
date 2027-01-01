"""Tests of lib/cava-bar-theme that do not need GTK."""
import functools
import http.server
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib" / "cava-bar-theme"))

from cavabar import artwork, cava, config, drawing, player, system  # noqa: E402


class TempDirTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)


class ConfigTest(TempDirTest):
    def test_read_uses_defaults_quotes_and_comments(self):
        path = self.dir / "c"
        path.write_text('# color=no\n color = "#00FF00" \nbroken\nplayer=a=b\n')
        self.assertEqual(config.read_kv(path, {"color": "x", "gap": "4"}),
                         {"color": "#00FF00", "gap": "4", "player": "a=b"})
        self.assertEqual(config.read_kv(self.dir / "missing", {"gap": "4"}), {"gap": "4"})

    def test_write_preserves_the_rest(self):
        path = self.dir / "c"
        path.write_bytes(b"# note \xff\ncolor=old\nstyle=dots\n")
        path.chmod(0o600)
        config.write_kv(path, {"color": "new", "gap": "1"})
        self.assertEqual(path.read_bytes(), b"# note \xff\ncolor=new\nstyle=dots\ngap=1\n")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(os.listdir(self.dir), ["c"])

    def test_write_keeps_symlinks_and_creates_folders(self):
        link, real = self.dir / "link", self.dir / "dotfiles" / "c"
        link.symlink_to(real)
        config.write_kv(link, {"a": "1"})
        self.assertTrue(link.is_symlink())
        self.assertEqual(real.read_text(), "a=1\n")

    def test_watched_file(self):
        path = self.dir / "c"
        watched = config.WatchedFile(path, {"a": "0"})
        self.assertFalse(watched.reload())
        config.write_kv(path, {"a": "1"})
        self.assertTrue(watched.reload())
        self.assertEqual(watched.data["a"], "1")
        self.assertFalse(watched.reload())

    def test_values(self):
        self.assertEqual(config.to_float("999", 1, 0, 10), 10)
        for invalid in ("x", None, "nan"):
            self.assertEqual(config.to_float(invalid, 5, 0, 10), 5)
        self.assertEqual(config.parse_hex("#FF0000", None), (1, 0, 0))
        for invalid in ("#FFF", "red", "", None, "#GG0000"):
            self.assertIsNone(config.parse_hex(invalid, None))
        self.assertEqual(config.split_names(" kitty, css,,"), {"kitty", "css"})


class CavaTest(TempDirTest):
    def test_build_config(self):
        text = cava.build_config("[general]\nbars = 9\nframerate = 30\n", 64, "x.monitor")
        self.assertEqual(text.count("bars ="), 1)
        self.assertIn("[general]\nbars = 64\n", text)
        self.assertTrue(text.endswith("[input]\nmethod = pulse\nsource = x.monitor\n"))
        self.assertTrue(cava.build_config("[output]\n", 8).startswith("[general]\nbars = 8\n"))

    def test_frames(self):
        self.assertEqual(cava.parse_frame("1;20;3;\n"), [1, 20, 3])
        self.assertIsNone(cava.parse_frame("error"))
        self.assertEqual(cava.merge_frames([[1, 5], [3, 2, 9]]), [3, 5])

    def run_reader(self, script):
        """Run the reader with a fake cava and no pactl."""
        fake = self.dir / "cava"
        fake.write_text(script)
        fake.chmod(0o755)
        frames, ended = [], threading.Event()

        def on_levels(values):
            frames.append(values)
            if not values:
                ended.set()
        environment = {"PATH": f"{self.dir}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.dir)}
        with mock.patch.dict(os.environ, environment), \
                mock.patch.object(cava, "monitor_sources", return_value=[]), \
                mock.patch("sys.stderr"):
            reader = cava.CavaReader(self.dir / "missing", 4, on_levels)
            reader.start()
            ended.wait(2)
            reader.stop()
        return frames, ended.is_set()

    def test_reader_reports_the_end_of_cava(self):
        frames, ended = self.run_reader("#!/bin/sh\necho '1;2;3;4;'\n")
        self.assertEqual(frames, [[1, 2, 3, 4], []])
        self.assertTrue(ended)
        self.assertEqual(os.listdir(self.dir), ["cava"])  # no temporary files left

    def test_stop_ends_cava(self):
        frames, ended = self.run_reader(
            f"#!/bin/sh\necho $$ > {self.dir}/pid\necho '5;5;'\nexec sleep 60\n")
        self.assertEqual(frames, [[5, 5]])
        self.assertFalse(ended)
        pid = int((self.dir / "pid").read_text())
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        self.fail("cava is still running")


class PlayerTest(unittest.TestCase):
    def test_parse_metadata(self):
        track = player.parse_metadata("Playing|||180000000|||5000000|||http://a|||Me|||A ||| B\n")
        self.assertEqual(track, player.Track(True, 180, 5, "http://a", "Me", "A ||| B"))
        unknown = player.parse_metadata("Paused" + "|||" * 5 + "Radio")
        self.assertEqual(unknown, player.Track(False, 0, None, "", "", "Radio"))
        for invalid in ("", "No players found", "Playing|||1|||1|||u|||a|||"):
            self.assertIsNone(player.parse_metadata(invalid))

    def test_position_is_estimated_when_the_player_reports_zero(self):
        track = player.Track(True, 6, 0.0, "", "", "A")
        tracker = player.PositionTracker()
        positions = [tracker.update(track, 1) for _ in range(9)]
        self.assertEqual(positions[0], 0)
        self.assertEqual(tracker.update(track._replace(position=2.0), 1), 2)
        self.assertEqual(tracker.update(track._replace(title="B", position=None), 1), 0)
        self.assertEqual(tracker.update(track._replace(title="B", position=None), 99), 6)

    def test_format_time(self):
        self.assertEqual([player.format_time(s) for s in (-1, 59.9, 61)], ["0:00", "0:59", "1:01"])


class ArtworkTest(TempDirTest):
    def test_local_and_rejected_urls(self):
        cover = self.dir / "my cover.png"
        cover.write_bytes(b"x")
        url = "file://" + str(cover).replace(" ", "%20")
        self.assertEqual(artwork.fetch(url, self.dir), str(cover))
        for rejected in ("", "ftp://x/a", "data:text/plain,x", "file:///missing", "http://["):
            self.assertIsNone(artwork.fetch(rejected, self.dir))

    def test_download_limits_and_cache(self):
        (self.dir / "web").mkdir()
        (self.dir / "web" / "a").write_bytes(b"1234")

        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        server = http.server.HTTPServer(
            ("127.0.0.1", 0), functools.partial(Handler, directory=str(self.dir / "web")))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/a"
        cache = self.dir / "cache"
        with mock.patch.object(artwork, "MAX_BYTES", 3):
            self.assertIsNone(artwork.fetch(url, str(cache)))
        path = artwork.fetch(url, str(cache))
        self.assertEqual(Path(path).read_bytes(), b"1234")
        self.assertEqual(os.listdir(cache), [os.path.basename(path)])
        (self.dir / "web" / "a").unlink()
        self.assertEqual(artwork.fetch(url, str(cache)), path)


class SystemTest(TempDirTest):
    def test_programs_are_found_in_the_project(self):
        self.assertEqual(system.find_bin("cava-bar"), str(ROOT / "bin" / "cava-bar"))

    def test_autostart(self):
        for desktop, names in (("sway", {"cava-bar", "cava-nowplaying", "cava-bar-wallpaper"}),
                               ("GNOME", {"cava-bar-wallpaper"})):
            folder = self.dir / desktop
            environment = {"XDG_CURRENT_DESKTOP": desktop, "XDG_SESSION_DESKTOP": ""}
            with mock.patch.dict(os.environ, environment), \
                    mock.patch.object(system, "_set_gnome_extension"), \
                    mock.patch.object(system, "AUTOSTART_DIR", str(folder)):
                system.set_autostart(True)
                self.assertTrue(system.autostart_enabled())
                self.assertEqual({p.stem for p in folder.iterdir()}, names)
                system.set_autostart(False)
                self.assertFalse(system.autostart_enabled())
                self.assertEqual(list(folder.iterdir()), [])


@unittest.skipIf(drawing.cairo is None, "pycairo is not installed")
class DrawingTest(unittest.TestCase):
    def render(self, **settings):
        style = drawing.BarStyle.from_settings({**config.STYLE_DEFAULTS, **settings})
        surface = drawing.cairo.ImageSurface(drawing.cairo.FORMAT_ARGB32, 200, 100)
        drawing.draw(drawing.cairo.Context(surface), 200, 100, [0, 10, 60, 100], style)
        return bytes(surface.get_data())

    def test_every_style_draws(self):
        for name in ("rounded", "bars", "wave", "line", "dots"):
            for gradient in ("true", "false"):
                with self.subTest(style=name, gradient=gradient):
                    self.assertTrue(any(self.render(style=name, gradient=gradient)))

    def test_unknown_style_draws_nothing(self):
        self.assertFalse(any(self.render(style="unknown")))


if __name__ == "__main__":
    unittest.main()
