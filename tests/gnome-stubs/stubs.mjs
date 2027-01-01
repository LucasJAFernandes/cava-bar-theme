// Minimal imitation of the GNOME Shell APIs used by the extension.
export const world = globalThis.__gnomeStubs ??= {
    files: {}, processes: [], chrome: new Set(), timers: new Map(), monitorHandler: null,
    monotonic: 0, disposed: 0, nextId: 1, outputs: {},
    monitors: [{ x: 0, y: 0, width: 1000, height: 800 }],
};

class Actor {
    constructor(properties = {}) { Object.assign(this, { visible: true, children: [], handlers: {} }, properties); }
    connect(signal, handler) { this.handlers[signal] = handler; }
    set_style(style) { this.style = style; }
    set_size(width, height) { this.width = width; this.height = height; }
    set_width(width) { this.width = width; }
    set_position(x, y) { this.x = x; this.y = y; }
    set_text(text) { this.text = text; }
    add_child(child) { this.children.push(child); }
    destroy() {
        if (this.destroyed) throw new Error('destroyed twice');
        this.destroyed = true;
        world.chrome.delete(this);
    }
}
class DrawingArea extends Actor {
    repaints = 0;
    queue_repaint() { this.repaints++; }
    get_surface_size() { return [this.width, this.height]; }
    get_context() {
        const calls = this.calls = [];
        return new Proxy({}, { get: (_, name) => (...args) => {
            if (name === '$dispose') world.disposed++;
            calls.push(name);
            return { addColorStopRGBA() {} };
        } });
    }
}

class Cancellable {
    cancelled = false;
    cancel() { this.cancelled = true; this.onCancel?.(); }
    is_cancelled() { return this.cancelled; }
}
class Process {
    constructor(argv) { this.argv = argv; this.lines = []; this.waiting = null; world.processes.push(this); }
    static new(argv) { return new Process(argv); }
    get_stdout_pipe() { return this; }
    get_successful() { return true; }
    force_exit() { this.killed = true; }
    communicate_utf8_async(_input, cancellable, callback) {
        queueMicrotask(() => callback(this, cancellable));
    }
    communicate_utf8_finish(cancellable) {
        if (cancellable?.cancelled) throw new Error('cancelled');
        return [true, world.outputs[this.argv.slice(0, 2).join(' ')] ?? ''];
    }
    async send(line) {
        const callback = this.waiting;
        if (!callback) throw new Error('nobody is reading');
        this.waiting = null;
        callback(line);
        await null;
    }
}
class DataInputStream {
    constructor({ base_stream }) { this.process = base_stream; }
    read_line_async(_priority, _cancellable, callback) {
        if (this.process.waiting) throw new Error('pending operation');
        this.process.waiting = line => callback(this, line);
    }
    read_line_finish_utf8(line) { return [line, 0]; }
}

const Gio = {
    Cancellable, Subprocess: Process, DataInputStream,
    SubprocessFlags: { STDOUT_PIPE: 1, STDERR_SILENCE: 2 }, FileQueryInfoFlags: { NONE: 0 },
    File: { new_for_path: path => ({ query_info() {
        if (!(path in world.files)) throw new Error('not found');
        return { get_etag: () => world.files[path] };
    } }) },
};
const GLib = {
    PRIORITY_DEFAULT: 0, SOURCE_CONTINUE: true, FileTest: { EXISTS: 1 },
    build_filenamev: parts => parts.join('/'),
    get_home_dir: () => '/home', get_user_runtime_dir: () => '/run',
    file_test: path => path in world.files,
    file_get_contents: path => [true, new TextEncoder().encode(world.files[path])],
    file_set_contents: (path, text) => { world.files[path] = text; },
    unlink: path => { delete world.files[path]; },
    get_monotonic_time: () => world.monotonic * 1e6,
    timeout_add_seconds: (_priority, _seconds, callback) => {
        world.timers.set(world.nextId, callback);
        return world.nextId++;
    },
    source_remove: id => { if (!world.timers.delete(id)) throw new Error('unknown source'); },
};
// Only the classes that exist in St: using another one must fail
const St = { DrawingArea, Widget: Actor, BoxLayout: Actor, Label: Actor };

const query = new URL(import.meta.url).search;
export default { '?gi://Gio': Gio, '?gi://GLib': GLib, '?gi://St': St }[query];
export const layoutManager = {
    get monitors() { return world.monitors; },
    primaryIndex: 0,
    connect: (_signal, handler) => { world.monitorHandler = handler; return 7; },
    disconnect: () => { world.monitorHandler = null; },
    addChrome: actor => world.chrome.add(actor),
};
export class Extension {}
