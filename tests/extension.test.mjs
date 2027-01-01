// Run with: node --test tests/extension.test.mjs
// Checks the logic of the GNOME extension against stubs, not a real GNOME Shell.
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { beforeEach, test } from 'node:test';

register('./gnome-stubs/hooks.mjs', import.meta.url);
const { world } = await import('./gnome-stubs/stubs.mjs');
const helpers = await import('../gnome-extension/helpers.js');
const { default: CavaBarExtension } = await import('../gnome-extension/extension.js');

globalThis.logError = error => { throw error; };
console.warn = () => {};

const STYLE = '/home/.config/cava-bar/style.conf';
const THEME = '/home/.config/cava-bar-theme/config';
const settle = () => new Promise(resolve => setImmediate(resolve));
const tick = async () => { for (const run of [...world.timers.values()]) run(); await settle(); };
const cavas = () => world.processes.filter(process => process.argv[0] === 'cava');

beforeEach(() => {
    Object.assign(world, {
        files: {}, processes: [], monotonic: 100, disposed: 0,
        outputs: { 'pactl get-default-sink': 'speakers\n' },
        monitors: [{ x: 0, y: 0, width: 1000, height: 800 }],
    });
    world.chrome.clear();
    world.timers.clear();
});

async function enabled() {
    const extension = new CavaBarExtension();
    extension.enable();
    await settle();
    return extension;
}

test('helpers', () => {
    assert.deepEqual(helpers.parseKeyValue('# a=1\n b = "x=y" \nbad\n', { c: '3' }), { b: 'x=y', c: '3' });
    assert.equal(helpers.numberSetting(undefined, 4, 0, 10), 4);
    assert.equal(helpers.numberSetting('99', 4, 0, 10), 10);
    assert.deepEqual(helpers.colorSetting('#FF0000'), [1, 0, 0]);
    assert.equal(helpers.colorSetting('red', null), null);
    const config = helpers.buildCavaConfig('[general]\nbars = 9\n', 64, 's.monitor');
    assert.match(config, /^\[general\]\nbars = 64\n/);
    assert.equal(config.match(/bars =/g).length, 1);
    assert.deepEqual(helpers.parseFrame('1;2;3;'), [1, 2, 3]);
    assert.equal(helpers.firstMonitorSource('1\ta.input\tx\n2\tb.monitor\tx'), 'b.monitor');
    assert.deepEqual(helpers.parseTrack('Playing|||200|||50|||Me|||A ||| B\n'),
        { title: 'A ||| B', artist: 'Me', fraction: 0.25 });
    assert.equal(helpers.parseTrack('Paused|||200|||50|||Me|||A'), null);
    assert.equal(helpers.parseTrack(''), null);
});

test('works again after being disabled by the lock screen', async () => {
    const extension = await enabled();
    extension.disable();
    assert.equal(world.chrome.size, 0);
    assert.equal(world.timers.size, 0);
    assert.ok(cavas()[0].killed);
    extension.enable();
    await settle();
    assert.equal(world.chrome.size, 2);
    assert.equal(cavas().length, 2);
    extension.disable();
});

test('disabling while the audio source is being detected starts nothing', async () => {
    const extension = new CavaBarExtension();
    extension.enable();
    extension.disable();
    await settle();
    assert.equal(cavas().length, 0);
});

test('captures the default output and hides after the silence', async () => {
    world.files[STYLE] = 'silence=2\n';
    const extension = await enabled();
    assert.match(world.files['/run/cava-bar-gnome.conf'], /source = speakers\.monitor/);
    const [cava] = cavas();
    await cava.send('50;60;');
    assert.deepEqual(extension._values, [50, 60]);
    world.monotonic += 1;
    await cava.send('0;0;');
    assert.deepEqual(extension._values, [0, 0]);
    world.monotonic += 2;
    await cava.send('0;0;');
    assert.deepEqual(extension._values, []);
    const { repaints } = extension._areas[0];
    await cava.send('0;0;');
    assert.equal(extension._areas[0].repaints, repaints, 'hidden bars are not repainted');
    extension.disable();
});

test('stops reading when cava ends', async () => {
    const extension = await enabled();
    const [cava] = cavas();
    await cava.send('50;60;');
    await cava.send(null);
    assert.equal(cava.waiting, null);
    assert.deepEqual(extension._values, []);
    extension.disable();
});

test('applies changes live and only restarts cava for the number of bars', async () => {
    const extension = await enabled();
    world.files[STYLE] = 'height=200\nbottom_margin=50\nmonitor=all\n';
    world.monitors = [...world.monitors, { x: 1000, y: 0, width: 500, height: 600 }];
    await tick();
    assert.deepEqual(extension._areas.map(area => [area.x, area.y, area.width, area.height]),
        [[0, 550, 1000, 200], [1000, 350, 500, 200]]);
    assert.equal(cavas().length, 1);
    world.files[STYLE] += 'bars=10\n';
    await tick();
    assert.equal(cavas().length, 2);
    assert.ok(cavas()[0].killed);
    world.monitors = world.monitors.slice(0, 1);
    world.monitorHandler();
    assert.equal(extension._areas.length, 1);
    extension.disable();
});

test('paints every style and frees the cairo context', async () => {
    const extension = await enabled();
    await cavas()[0].send('0;50;100;');
    const [area] = extension._areas;
    for (const style of ['rounded', 'bars', 'dots', 'line', 'wave']) {
        world.files[STYLE] = `style=${style}\ngradient=true\n`;
        await tick();
        world.disposed = 0;
        area.handlers.repaint(area);
        assert.ok(area.calls.includes(style === 'line' ? 'stroke' : 'fill'), style);
        assert.ok(area.calls.includes('createLinearGradient'), style);
        assert.equal(world.disposed, 1);
    }
    extension.disable();
});

test('shows and hides the music', async () => {
    world.outputs['playerctl metadata'] = 'Playing|||200|||50|||Me|||Song\n';
    const extension = await enabled();
    await tick();
    const [{ actor }] = extension._cards;
    assert.ok(actor.visible);
    assert.equal(actor.children[0].text, 'Song');
    assert.equal(actor.children[2].children[0].width, 65);
    world.files[THEME] = 'show_audio_status=false\n';
    await tick();
    assert.ok(!actor.visible);
    extension.disable();
});
