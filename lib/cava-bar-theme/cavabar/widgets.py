"""Small GTK4 helpers for the settings window. Every setter receives the new value."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def row(label, widget, hint=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    title = Gtk.Label(label=label, xalign=0, hexpand=True)
    title.set_mnemonic_widget(widget)  # screen readers announce the label
    line.append(title)
    line.append(widget)
    box.append(line)
    if hint:
        box.append(note(hint))
    return box


def note(text):
    label = Gtk.Label(label=text, xalign=0, wrap=True)
    label.add_css_class("dim-label")
    return label


def page(*rows):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16,
                  margin_bottom=16, margin_start=16, margin_end=16)
    for item in rows:
        box.append(item)
    scrolled = Gtk.ScrolledWindow(vexpand=True)
    scrolled.set_child(box)
    return scrolled


def button(label, on_click, **properties):
    widget = Gtk.Button(label=label, **properties)
    widget.connect("clicked", lambda _b: on_click())
    return widget


def entry(text, on_change, **properties):
    widget = Gtk.Entry(text=text, valign=Gtk.Align.CENTER, **properties)
    widget.connect("changed", lambda e: on_change(e.get_text().strip()))
    return widget


def dropdown(options, current, on_change):
    """options is a list of (value, label)."""
    values = [value for value, _ in options]
    widget = Gtk.DropDown(model=Gtk.StringList.new([label for _, label in options]),
                          valign=Gtk.Align.CENTER)
    widget.set_selected(values.index(current) if current in values else 0)
    widget.connect("notify::selected", lambda d, _p: on_change(values[d.get_selected()]))
    return widget


def monitor_dropdown(current, on_change):
    options = [("primary", "Primary display"), ("all", "All displays")]
    display = Gdk.Display.get_default()
    if display:
        monitors = display.get_monitors()
        for index in range(monitors.get_n_items()):
            monitor = monitors.get_item(index)
            model = monitor.get_model() if monitor else None
            options.append((str(index), f"Display {index + 1}" + (f" ({model})" if model else "")))
    return dropdown(options, current, on_change)


def slider(low, high, step, value, digits, on_change):
    widget = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
    widget.set_digits(digits)
    widget.set_draw_value(True)
    widget.set_value_pos(Gtk.PositionType.RIGHT)
    widget.set_size_request(240, -1)
    widget.set_value(value)
    widget.connect("value-changed", lambda w: on_change(w.get_value()))
    return widget


def spin(low, high, step, value, digits, on_change):
    widget = Gtk.SpinButton.new_with_range(low, high, step)
    widget.set_digits(digits)
    widget.set_value(value)
    widget.set_valign(Gtk.Align.CENTER)
    widget.connect("value-changed", lambda w: on_change(w.get_value()))
    return widget


def switch(active, on_change):
    widget = Gtk.Switch(valign=Gtk.Align.CENTER)
    widget.set_active(active)
    widget.connect("notify::active", lambda w, _p: on_change(w.get_active()))
    return widget


def _to_hex(rgba):
    return "#" + "".join(f"{round(c * 255):02X}" for c in (rgba.red, rgba.green, rgba.blue))


def set_color(widget, color):
    """Show the colour in a color_button; invalid values are ignored."""
    rgba = Gdk.RGBA()
    if rgba.parse(color):
        widget.set_rgba(rgba)


def color_button(initial, on_change):
    rgba = Gdk.RGBA()
    if not rgba.parse(initial):
        rgba.parse("#FF0000")
    if hasattr(Gtk, "ColorDialogButton"):  # GTK 4.10+
        widget = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(), valign=Gtk.Align.CENTER)
        widget.set_rgba(rgba)
        widget.connect("notify::rgba", lambda b, _p: on_change(_to_hex(b.get_rgba())))
    else:
        legacy = Gtk.ColorButton.new_with_rgba(rgba)
        legacy.set_valign(Gtk.Align.CENTER)
        legacy.connect("color-set", lambda b: on_change(_to_hex(b.get_rgba())))
        return legacy
    return widget
