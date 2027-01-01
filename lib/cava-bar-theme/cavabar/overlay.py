"""Click-through layer-shell windows shared by the visualizer and «Now playing»."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, Gtk, Gtk4LayerShell as LayerShell  # noqa: E402

try:
    import cairo
except ImportError:
    cairo = None

Edge = LayerShell.Edge


def target_monitors(setting):
    """Monitors for 'primary', 'all' or an index. None lets the compositor choose."""
    display = Gdk.Display.get_default()
    if not display or setting == "primary":
        return [None]
    model = display.get_monitors()
    monitors = [model.get_item(i) for i in range(model.get_n_items())]
    if setting == "all":
        return monitors or [None]
    try:
        index = int(setting)
    except ValueError:
        return [None]
    return [monitors[index]] if 0 <= index < len(monitors) else [None]


def _ignore_input(window):
    if cairo is not None:
        window.get_surface().set_input_region(cairo.Region())


def create_overlay(app, namespace, monitor, margins):
    """Create a window below the others, anchored to the edges in margins."""
    window = Gtk.ApplicationWindow(application=app)
    window.set_decorated(False)
    LayerShell.init_for_window(window)
    LayerShell.set_layer(window, LayerShell.Layer.BOTTOM)
    LayerShell.set_namespace(window, namespace)
    if monitor:
        LayerShell.set_monitor(window, monitor)
    for edge, margin in margins.items():
        LayerShell.set_anchor(window, edge, True)
        LayerShell.set_margin(window, edge, margin)
    LayerShell.set_exclusive_zone(window, -1)
    LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.NONE)
    window.connect("map", _ignore_input)
    return window


def install_css():
    """Register a style provider for the whole program."""
    provider = Gtk.CssProvider()
    display = Gdk.Display.get_default()
    if display:
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    return provider


def load_css(provider, css):
    if hasattr(provider, "load_from_string"):  # GTK 4.12+
        provider.load_from_string(css)
    else:
        provider.load_from_data(css.encode())


def run_app(application_id, start):
    """Run start(app) once; launching the program again only activates this one."""
    started: list[object] = []

    def on_activate(app):
        if not started:
            started.append(start(app))
            app.hold()  # keep running if the compositor closes the windows

    app = Gtk.Application(application_id=application_id)
    app.connect("activate", on_activate)
    return app.run(None)
