import St from 'gi://St';

const CARD_WIDTH = 280;
const PADDING = 10;
const PROGRESS_WIDTH = CARD_WIDTH - 2 * PADDING;
const PROGRESS_HEIGHT = 6;
const MARGIN_TOP = 50;
const MARGIN_RIGHT = 24;

// Title, artist and progress bar on one monitor.
export class NowPlayingCard {
    constructor() {
        this.actor = new St.BoxLayout({ vertical: true, reactive: false, visible: false });
        this.actor.set_style(`padding: ${PADDING}px; background-color: rgba(0, 0, 0, 0.45); border-radius: 12px;`);
        this._title = new St.Label({ text: '' });
        this._title.set_style('color: white; font-weight: bold; font-size: 16px;');
        this._artist = new St.Label({ text: '' });
        this._artist.set_style('color: rgba(255,255,255,0.85); font-size: 13px; padding-bottom: 8px;');
        // St has no progress bar widget
        this._trough = new St.Widget({ reactive: false });
        this._trough.set_style('background-color: rgba(255,255,255,0.20); border-radius: 3px;');
        this._trough.set_size(PROGRESS_WIDTH, PROGRESS_HEIGHT);
        this._progress = new St.Widget({ reactive: false });
        this._progress.set_size(0, PROGRESS_HEIGHT);
        this._trough.add_child(this._progress);
        for (const child of [this._title, this._artist, this._trough])
            this.actor.add_child(child);
    }

    setColor(color) {
        const channels = color.map(channel => Math.round(channel * 255)).join(',');
        this._progress.set_style(`background-color: rgb(${channels}); border-radius: 3px;`);
    }

    moveTo(monitor) {
        this.actor.set_position(
            monitor.x + monitor.width - CARD_WIDTH - MARGIN_RIGHT, monitor.y + MARGIN_TOP);
        this.actor.set_size(CARD_WIDTH, -1);
    }

    // track is null when nothing is playing
    update(track) {
        if (track) {
            this._title.set_text(track.title);
            this._artist.set_text(track.artist);
            this._progress.set_width(Math.round(PROGRESS_WIDTH * track.fraction));
        }
        this.actor.visible = track !== null;
    }

    destroy() {
        this.actor.destroy();
    }
}
