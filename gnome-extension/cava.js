import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import { buildCavaConfig, firstMonitorSource, parseFrame } from './helpers.js';

const CAVA_CONFIG = GLib.build_filenamev([GLib.get_home_dir(), '.config', 'cava-bar', 'config']);
// Private to the user, unlike /tmp
const TEMP_CONFIG = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'cava-bar-gnome.conf']);

// Runs a command without blocking the shell and returns its output.
export function runCommand(argv, cancellable) {
    return new Promise((resolve, reject) => {
        const process = Gio.Subprocess.new(
            argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        process.communicate_utf8_async(null, cancellable, (source, result) => {
            try {
                const [, stdout] = source.communicate_utf8_finish(result);
                resolve(source.get_successful() ? stdout : '');
            } catch (error) {
                process.force_exit();
                reject(error);
            }
        });
    });
}

// Source that captures what is being played, or null to let cava choose.
async function findSource(cancellable) {
    try {
        const sink = (await runCommand(['pactl', 'get-default-sink'], cancellable)).trim();
        if (sink)
            return `${sink}.monitor`;
        return firstMonitorSource(
            await runCommand(['pactl', 'list', 'short', 'sources'], cancellable));
    } catch (error) {
        if (!cancellable.is_cancelled())
            logError(error, 'Could not detect a PulseAudio/PipeWire monitor');
        return null;
    }
}

function readBaseConfig() {
    if (!GLib.file_test(CAVA_CONFIG, GLib.FileTest.EXISTS))
        return '';
    const [, bytes] = GLib.file_get_contents(CAVA_CONFIG);
    return new TextDecoder().decode(bytes);
}

// One run of cava. onFrame receives the bars; an empty list means cava ended.
export class CavaProcess {
    constructor(bars, onFrame) {
        this._onFrame = onFrame;
        this._cancellable = new Gio.Cancellable();
        this._process = null;
        this._start(bars).catch(error => {
            if (!this._cancellable.is_cancelled())
                logError(error, 'Could not start cava for the GNOME extension');
        });
    }

    stop() {
        this._cancellable.cancel();
        this._process?.force_exit();
        this._process = null;
        GLib.unlink(TEMP_CONFIG);
    }

    async _start(bars) {
        const source = await findSource(this._cancellable);
        if (this._cancellable.is_cancelled())
            return;
        GLib.file_set_contents(TEMP_CONFIG, buildCavaConfig(readBaseConfig(), bars, source));
        this._process = Gio.Subprocess.new(
            ['cava', '-p', TEMP_CONFIG],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        this._readLine(new Gio.DataInputStream({ base_stream: this._process.get_stdout_pipe() }));
    }

    _readLine(reader) {
        reader.read_line_async(GLib.PRIORITY_DEFAULT, this._cancellable, (stream, result) => {
            let line;
            try {
                [line] = stream.read_line_finish_utf8(result);
            } catch (error) {
                if (this._cancellable.is_cancelled())
                    return;
                logError(error, 'Could not read cava output');
                line = null;
            }
            if (this._cancellable.is_cancelled())
                return;
            if (line === null) {   // end of the output: reading again would loop forever
                console.warn('cava-bar: cava ended');
                this._onFrame([]);
                return;
            }
            const values = parseFrame(line);
            if (values.length)
                this._onFrame(values);
            this._readLine(reader);
        });
    }
}
