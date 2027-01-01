import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';

import { CavaProcess, runCommand } from './cava.js';
import {
    PLAYERCTL_FORMAT, boolSetting, colorSetting, numberSetting, parseKeyValue, parseTrack,
} from './helpers.js';
import { NowPlayingCard } from './nowPlayingCard.js';
import { paintBars } from './painter.js';

const CONFIG_DIR = GLib.build_filenamev([GLib.get_home_dir(), '.config']);
const STYLE_FILE = GLib.build_filenamev([CONFIG_DIR, 'cava-bar', 'style.conf']);
const THEME_CONFIG = GLib.build_filenamev([CONFIG_DIR, 'cava-bar-theme', 'config']);
const SOUND_THRESHOLD = 1;

// Value that changes whenever the file is edited or replaced ('' if it does not exist).
function fileStamp(path) {
    try {
        return Gio.File.new_for_path(path)
            .query_info('etag::value', Gio.FileQueryInfoFlags.NONE, null).get_etag() ?? '';
    } catch (_) {
        return '';
    }
}

function readKeyValue(path) {
    if (!GLib.file_test(path, GLib.FileTest.EXISTS))
        return {};
    try {
        const [, bytes] = GLib.file_get_contents(path);
        return parseKeyValue(new TextDecoder().decode(bytes));
    } catch (error) {
        logError(error, `Could not read ${path}`);
        return {};
    }
}

function readSettings() {
    const style = readKeyValue(STYLE_FILE);
    const theme = readKeyValue(THEME_CONFIG);
    const color = colorSetting(style.color, [1, 0, 0]);
    return {
        style: style.style || 'rounded',
        color,
        color2: colorSetting(style.color2, color),
        gradient: boolSetting(style.gradient),
        opacity: numberSetting(style.opacity, 0.85, 0, 1),
        sensitivity: numberSetting(style.sensitivity, 100, 25, 300),
        gap: numberSetting(style.gap, 4, 0, 100),
        height: numberSetting(style.height, 180, 20, 1000),
        bottomMargin: numberSetting(style.bottom_margin, 0, 0, 1000),
        bars: Math.round(numberSetting(style.bars, 64, 4, 512)),
        silence: numberSetting(style.silence, 2, 0.2, 120),
        monitor: style.monitor || 'primary',
        nowPlayingMonitor: theme.nowplaying_monitor || 'primary',
        showNowPlaying: boolSetting(theme.show_audio_status || 'true'),
        player: theme.player ?? '',
    };
}

function selectMonitors(setting) {
    const { monitors, primaryIndex } = Main.layoutManager;
    if (setting === 'all')
        return monitors;
    const monitor = monitors[Number.parseInt(setting, 10)] ?? monitors[primaryIndex] ?? monitors[0];
    return monitor ? [monitor] : [];
}

export default class CavaBarExtension extends Extension {
    enable() {
        // GNOME disables and enables the same object again when the screen is locked
        this._settings = null;
        this._stamp = null;
        this._values = [];
        this._lastSound = 0;
        this._cava = null;
        this._areas = [];
        this._cards = [];
        this._playerQuery = null;
        this._monitorSignal = Main.layoutManager.connect('monitors-changed', () => this._rebuild());
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
            this._reloadSettings();
            this._pollNowPlaying();
            return GLib.SOURCE_CONTINUE;
        });
        this._reloadSettings();
    }

    disable() {
        GLib.source_remove(this._timer);
        this._timer = 0;
        Main.layoutManager.disconnect(this._monitorSignal);
        this._monitorSignal = 0;
        this._cava?.stop();
        this._cava = null;
        this._playerQuery?.cancel();
        this._playerQuery = null;
        this._destroyActors();
        this._settings = null;
        this._values = [];
    }

    _reloadSettings() {
        const stamp = `${fileStamp(STYLE_FILE)}|${fileStamp(THEME_CONFIG)}`;
        if (stamp === this._stamp)
            return;
        this._stamp = stamp;
        const previous = this._settings;
        this._settings = readSettings();
        const changed = key => previous?.[key] !== this._settings[key];

        if (['monitor', 'nowPlayingMonitor', 'height', 'bottomMargin'].some(changed))
            this._rebuild();
        for (const card of this._cards)
            card.setColor(this._settings.color);
        if (changed('bars')) {
            this._cava?.stop();
            this._values = [];
            this._cava = new CavaProcess(this._settings.bars, values => this._onFrame(values));
        }
        this._repaint();
    }

    _destroyActors() {
        for (const item of [...this._areas, ...this._cards])
            item.destroy();
        this._areas = [];
        this._cards = [];
    }

    _rebuild() {
        this._destroyActors();
        const { height, bottomMargin, monitor: barsMonitor, nowPlayingMonitor, color } = this._settings;
        const chrome = { trackFullscreen: false, affectsInputRegion: false };
        this._areas = selectMonitors(barsMonitor).map(monitor => {
            const area = new St.DrawingArea({ reactive: false });
            area.connect('repaint', actor => this._paint(actor));
            Main.layoutManager.addChrome(area, chrome);
            area.set_size(monitor.width, height);
            area.set_position(monitor.x, monitor.y + monitor.height - height - bottomMargin);
            return area;
        });
        this._cards = selectMonitors(nowPlayingMonitor).map(monitor => {
            const card = new NowPlayingCard();
            Main.layoutManager.addChrome(card.actor, chrome);
            card.setColor(color);
            card.moveTo(monitor);
            return card;
        });
    }

    _paint(area) {
        const cr = area.get_context();
        try {
            paintBars(cr, ...area.get_surface_size(), this._values, this._settings);
        } finally {
            cr.$dispose();   // the garbage collector does not free cairo contexts in time
        }
    }

    _repaint() {
        for (const area of this._areas)
            area.queue_repaint();
    }

    _onFrame(values) {
        const now = GLib.get_monotonic_time() / 1e6;
        if (Math.max(0, ...values) > SOUND_THRESHOLD)
            this._lastSound = now;
        else if (now - this._lastSound > this._settings.silence)
            values = [];
        if (!values.length && !this._values.length)
            return;   // already hidden
        this._values = values;
        this._repaint();
    }

    async _pollNowPlaying() {
        if (this._playerQuery)
            return;
        if (!this._settings.showNowPlaying) {
            this._showTrack(null);
            return;
        }
        const query = new Gio.Cancellable();
        this._playerQuery = query;
        const player = this._settings.player ? ['-p', this._settings.player] : [];
        let output = '';
        try {
            output = await runCommand(
                ['playerctl', ...player, 'metadata', '--format', PLAYERCTL_FORMAT], query);
        } catch (_) {
            // playerctl is not installed or the query was cancelled
        }
        if (query.is_cancelled())
            return;
        this._playerQuery = null;
        this._showTrack(parseTrack(output));
    }

    _showTrack(track) {
        for (const card of this._cards)
            card.update(track);
    }
}
