// Pure functions, without GNOME Shell imports, so they can be tested with Node.js.

const DEFAULT_CAVA_CONFIG = `[general]
framerate = 60

[output]
method = raw
raw_target = /dev/stdout
data_format = ascii
ascii_max_range = 100
bar_delimiter = 59
frame_delimiter = 10
`;

const SEPARATOR = '|||';
// The title goes last, so it can contain the separator.
export const PLAYERCTL_FORMAT =
    ['{{status}}', '{{mpris:length}}', '{{position}}', '{{artist}}', '{{title}}'].join(SEPARATOR);

export function parseKeyValue(text, defaults = {}) {
    const data = { ...defaults };
    for (const rawLine of text.split('\n')) {
        const line = rawLine.trim();
        const separator = line.indexOf('=');
        if (!line || line.startsWith('#') || separator < 0)
            continue;
        data[line.slice(0, separator).trim()] =
            line.slice(separator + 1).trim().replace(/^"(.*)"$/, '$1');
    }
    return data;
}

export function numberSetting(value, fallback, min, max) {
    const number = Number.parseFloat(value);
    return Number.isFinite(number) ? Math.min(max, Math.max(min, number)) : fallback;
}

export function boolSetting(value) {
    return ['1', 'true', 'on', 'yes'].includes(String(value).trim().toLowerCase());
}

export function colorSetting(value, fallback) {
    const match = String(value ?? '').trim().match(/^#?([0-9a-f]{6})$/i);
    if (!match)
        return fallback;
    return [0, 2, 4].map(start => Number.parseInt(match[1].slice(start, start + 2), 16) / 255);
}

export function buildCavaConfig(baseText, bars, source) {
    let text = (baseText || DEFAULT_CAVA_CONFIG).replace(/^[ \t]*bars[ \t]*=.*$/gim, '');
    const general = /^[ \t]*\[general\][ \t]*$/im;
    if (general.test(text))
        text = text.replace(general, `[general]\nbars = ${bars}`);
    else
        text = `[general]\nbars = ${bars}\n${text}`;
    if (source)
        text += `\n[input]\nmethod = pulse\nsource = ${source}\n`;
    return text;
}

export function parseFrame(line) {
    return line.split(';').filter(Boolean).map(Number).filter(Number.isFinite);
}

// First monitor in `pactl list short sources`.
export function firstMonitorSource(text) {
    const line = text.split('\n').find(value => value.includes('.monitor'));
    return line?.split('\t')[1] ?? null;
}

// Returns null unless a track with a title is playing.
export function parseTrack(text) {
    const [status, length, position, artist, ...title] = text.trim().split(SEPARATOR);
    if (status !== 'Playing' || !title.join(SEPARATOR))
        return null;
    const fraction = Number.parseFloat(position) / Number.parseFloat(length);
    return {
        title: title.join(SEPARATOR),
        artist,
        fraction: Number.isFinite(fraction) ? Math.min(1, Math.max(0, fraction)) : 0,
    };
}
