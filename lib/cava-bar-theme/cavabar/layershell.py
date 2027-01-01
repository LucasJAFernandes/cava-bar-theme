"""Preloads gtk4-layer-shell, which must be loaded before libwayland."""
import ctypes.util
import glob
import os
import sys

_MARK = "CAVABAR_PRELOADED"
_ORIGINAL_PRELOAD = "CAVABAR_ORIGINAL_LD_PRELOAD"


def _find_library():
    found = ctypes.util.find_library("gtk4-layer-shell")
    if found:
        return found
    local = sorted(glob.glob("/usr/local/lib/**/libgtk4-layer-shell.so*", recursive=True))
    return local[0] if local else None


def ensure_preloaded():
    """Restart the program once with the library preloaded. Call before importing gi."""
    if os.environ.pop(_MARK, None):
        # Already loaded here: do not pass it on to cava, playerctl, matugen...
        original = os.environ.pop(_ORIGINAL_PRELOAD, "")
        if original:
            os.environ["LD_PRELOAD"] = original
        else:
            os.environ.pop("LD_PRELOAD", None)
        return

    env = dict(os.environ)
    env[_MARK] = "1"
    env[_ORIGINAL_PRELOAD] = env.get("LD_PRELOAD", "")
    library = _find_library()
    if library:
        env["LD_PRELOAD"] = ":".join(filter(None, (library, env.get("LD_PRELOAD"))))
    typelibs = glob.glob("/usr/local/lib/**/girepository-1.0", recursive=True)
    if typelibs:
        env["GI_TYPELIB_PATH"] = ":".join(
            filter(None, (typelibs[0], env.get("GI_TYPELIB_PATH"))))
    os.execve(sys.executable, [sys.executable, *sys.argv], env)
