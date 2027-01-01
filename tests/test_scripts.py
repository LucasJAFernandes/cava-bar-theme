"""Tests of next-wallpaper and install.sh in a temporary HOME, with fake external programs."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Like matugen 4: without --source-color-index it fails when there is no terminal.
MATUGEN = """#!/bin/bash
echo "$*" >> "$HOME/matugen.log"
case "$*" in
  *--help*) echo "  --source-color-index <INDEX>" ;;
  image*--source-color-index*) cat "$HOME/colors.json" ;;
  image*) exit 1 ;;
  --config*) cp "$2" "$HOME/used.toml" ;;
esac
"""
# The average of the image is given by the name of the file.
MAGICK = """#!/bin/bash
case "$1" in
  *black*) echo "0 0 0" ;;
  *white*) echo "255 255 255" ;;
  *) echo "10 20 30" ;;
esac
"""
RECORD = '#!/bin/bash\necho "$(basename "$0") $*" >> "$HOME/calls.log"\n'


class ScriptTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.fake_bin = self.home / "fake"
        self.style = self.home / ".config/cava-bar/style.conf"
        self.config = self.home / ".config/cava-bar-theme/config"
        self.walls = self.home / "walls"
        self.write(self.style, "color=#112233\ncolor2=#112233\n")
        self.write(self.config, "")
        self.colors("#99ccfa", "#d4c872")
        for name, script in (("matugen", MATUGEN), ("magick", MAGICK), ("notify-send", RECORD),
                             ("gsettings", RECORD), ("mpvpaper", RECORD), ("pkill", RECORD)):
            self.fake(name, script)

    def write(self, path, text=""):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def fake(self, name, script):
        self.write(self.fake_bin / name, script).chmod(0o755)

    def colors(self, primary, tertiary):
        self.write(self.home / "colors.json", json.dumps({"colors": {
            "primary": {"dark": {"color": primary}}, "tertiary": {"dark": {"color": tertiary}}}}))

    def run_script(self, script, *args, code=0, **env):
        environment = {"HOME": str(self.home), "PATH": f"{self.fake_bin}:/usr/bin:/bin",
                       "WALLPAPER_DIR": str(self.walls), "WALLPAPER_BACKEND": "gnome", **env}
        result = subprocess.run([ROOT / script, *args], env=environment, text=True,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout + result.stderr

    def wallpaper(self, *args, **kwargs):
        return self.run_script("bin/next-wallpaper", *args, **kwargs)

    def current(self):
        return Path((self.home / ".cache/current-wallpaper").read_text().strip()).name

    def log(self, name="calls.log"):
        path = self.home / name
        return path.read_text() if path.exists() else ""


class NextWallpaperTest(ScriptTest):
    def test_order(self):
        for name in ("1.png", "2.jpg", "10.webp", "notes.txt"):
            self.write(self.walls / name)
        seen = []
        for action in ("next", "next", "next", "next", "prev", "restore", "reapply"):
            self.wallpaper(action)
            seen.append(self.current())
        self.assertEqual(seen, ["1.png", "2.jpg", "10.webp", "1.png",
                                "10.webp", "10.webp", "10.webp"])
        for _ in range(8):
            before = self.current()
            self.wallpaper("random")
            self.assertNotEqual(self.current(), before)

    def test_folder_can_be_a_symlink(self):
        self.write(self.home / "real/a.png")
        self.walls.symlink_to(self.home / "real")
        self.wallpaper()
        self.assertEqual(self.current(), "a.png")

    def test_errors(self):
        self.assertIn("No images", self.wallpaper(code=1))
        self.assertIn("Usage", self.wallpaper("wrong", code=2))
        self.assertIn("recolor", self.wallpaper("--help"))

    def test_gnome_uri_is_encoded(self):
        self.write(self.walls / "maçã #1 100%.png")
        self.wallpaper("restore")
        self.assertIn("/walls/ma%C3%A7%C3%A3%20%231%20100%25.png", self.log())

    def test_cosmic_path_is_escaped(self):
        self.write(self.walls / 'a"b.png')
        self.wallpaper("restore", WALLPAPER_BACKEND="cosmic")
        text = (self.home / ".config/cosmic/com.system76.CosmicBackground/v1/all").read_text()
        self.assertIn('/walls/a\\"b.png")', text)

    def test_cosmic_follows_the_active_theme_mode(self):
        self.write(self.walls / "a.png")
        cosmic = self.home / ".config/cosmic"
        files = {mode: cosmic / f"com.system76.CosmicBackground.{mode}/v1/all"
                 for mode in ("Dark", "Light")}
        for is_dark, active, other in (("true", "Dark", "Light"), ("false", "Light", "Dark")):
            with self.subTest(active=active):
                for path in files.values():
                    self.write(path, "old")
                self.write(cosmic / "com.system76.CosmicTheme.Mode/v1/is_dark", is_dark)
                self.wallpaper("restore", WALLPAPER_BACKEND="cosmic")
                self.assertIn("/walls/a.png", files[active].read_text())
                self.assertEqual(files[other].read_text(), "old")

    def test_backend_none_does_not_touch_the_wallpaper(self):
        self.write(self.walls / "a.mp4")
        self.write(self.config, "pause_on_battery=false\n")
        self.wallpaper("restore", WALLPAPER_BACKEND="none")
        self.assertNotIn("mpvpaper", self.log())

    def test_auto_colour_contrasts_with_the_wallpaper(self):
        # a light colour stays on a dark wallpaper and is darkened on a light one
        for name, expected in (("black.png", "#99CCFA"), ("white.png", "#4C667D")):
            with self.subTest(wallpaper=name):
                wallpaper = self.write(self.walls / name)
                self.wallpaper()
                self.assertIn(f"color={expected}\n", self.style.read_text())
                self.assertIn(f"color hex {expected} ", self.log("matugen.log"))
                wallpaper.unlink()

    def test_low_contrast_keeps_the_matugen_colours(self):
        self.write(self.walls / "white.png")
        self.write(self.config, "contrast=low\n")
        self.wallpaper()
        self.assertEqual(self.style.read_text(), "color=#99ccfa\ncolor2=#d4c872\n")

    def test_fixed_keeps_the_chosen_colour(self):
        self.write(self.walls / "a.png")
        self.write(self.config, "color_mode=fixed\n")
        self.wallpaper()
        self.assertEqual(self.style.read_text(), "color=#112233\ncolor2=#112233\n")
        self.assertIn("color hex #112233 ", self.log("matugen.log"))

    def test_music_colour_from_a_local_cover(self):
        self.write(self.walls / "a.png")
        cover = self.write(self.home / "my cover.png")
        self.write(self.config, "color_mode=music\nplayer=spotify\n")
        self.fake("playerctl", '#!/bin/bash\n[[ "$1 $2" == "-p spotify" ]] || exit 1\n'
                               f'echo "file://{str(cover).replace(" ", "%20")}"\n')
        self.wallpaper()
        self.assertEqual(self.style.read_text(), "color=#0A141E\ncolor2=#0A141E\n")

    def test_music_without_a_player_keeps_the_colour(self):
        self.write(self.walls / "a.png")
        self.write(self.config, "color_mode=music\n")
        self.fake("playerctl", "#!/bin/bash\nexit 1\n")
        self.wallpaper()
        self.assertEqual(self.style.read_text(), "color=#112233\ncolor2=#112233\n")
        self.assertIn("color hex #112233 ", self.log("matugen.log"))

    def test_disabled_templates_are_removed(self):
        self.write(self.config, "disabled_templates=kitty, other\n")
        folder = self.home / ".config/matugen"
        self.write(folder / "config.toml",
                   "[config]\n[templates.kitty]\na = 1\n[templates.css]\nb = 2\n")
        self.wallpaper("recolor")
        self.assertEqual(self.log("used.toml"), "[config]\n[templates.css]\nb = 2\n")
        self.assertEqual(os.listdir(folder), ["config.toml"])

    def test_theme_off(self):
        self.write(self.config, "theme=off\n")
        self.wallpaper("recolor")
        self.assertEqual(self.log("matugen.log"), "")


class InstallTest(ScriptTest):
    def test_install_and_uninstall(self):
        self.write(self.style, "color=#ABCDEF\n")
        self.run_script("install.sh", "--autostart", XDG_CURRENT_DESKTOP="sway")
        local, settings = self.home / ".local", self.home / ".config"
        for name in ("cava-bar", "cava-nowplaying", "cava-bar-settings", "next-wallpaper"):
            self.assertTrue(os.access(local / "bin" / name, os.X_OK))
        self.assertTrue((local / "lib/cava-bar-theme/cavabar/config.py").exists())
        self.assertEqual({p.stem for p in (settings / "autostart").iterdir()},
                         {"cava-bar", "cava-nowplaying", "cava-bar-wallpaper"})
        self.assertEqual(self.style.read_text(), "color=#ABCDEF\n")  # not overwritten
        # every template of the default configuration must exist
        for line in (settings / "matugen/config.toml").read_text().splitlines():
            if line.startswith("input_path"):
                name = line.split('"')[1].replace("~", str(self.home))
                self.assertTrue(Path(name).exists(), name)
        # the installed programs find the library next to them
        subprocess.run(
            ["python3", "-c", "import sys; sys.path.insert(0, sys.argv[1]);"
             "from cavabar import system; assert system.find_bin('cava-bar') == sys.argv[2]",
             local / "lib/cava-bar-theme", local / "bin/cava-bar"],
            check=True, env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"})

        self.run_script("install.sh", "--uninstall")
        self.assertEqual(list((local / "bin").iterdir()), [])
        self.assertFalse((local / "lib/cava-bar-theme").exists())
        self.assertEqual(list((settings / "autostart").iterdir()), [])
        self.assertTrue(self.style.exists())

    def test_unknown_option_installs_nothing(self):
        self.run_script("install.sh", "--wrong", code=2)
        self.assertFalse((self.home / ".local").exists())


if __name__ == "__main__":
    unittest.main()
