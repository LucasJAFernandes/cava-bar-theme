// Draws the bars with cairo.

export function paintBars(cr, width, height, values, settings) {
    if (!values.length)
        return;
    const levels = values.map(value =>
        Math.max(0, Math.min(100, value * settings.sensitivity / 100)) / 100);
    if (settings.style === 'line' || settings.style === 'wave')
        paintLine(cr, width, height, levels, settings);
    else
        paintColumns(cr, width, height, levels, settings);
}

function setPaint(cr, height, { color, color2, gradient, opacity }, alpha = 1) {
    if (gradient) {
        const pattern = cr.createLinearGradient(0, height, 0, 0);
        pattern.addColorStopRGBA(0, ...color, opacity * alpha);
        pattern.addColorStopRGBA(1, ...color2, opacity * alpha);
        cr.setSource(pattern);
    } else {
        cr.setSourceRGBA(...color, opacity * alpha);
    }
}

function paintLine(cr, width, height, levels, settings) {
    if (levels.length < 2)
        return;
    const slot = width / levels.length;
    const points = levels.map((level, index) =>
        [(index + 0.5) * slot, height - Math.max(2, level * height * 0.95)]);
    const tracePoints = () => {
        cr.moveTo(...points[0]);
        for (const point of points.slice(1))
            cr.lineTo(...point);
    };
    if (settings.style === 'wave') {
        tracePoints();
        cr.lineTo(width, height);
        cr.lineTo(0, height);
        cr.closePath();
        setPaint(cr, height, settings, 0.35);
        cr.fill();
    }
    tracePoints();
    setPaint(cr, height, settings);
    cr.setLineWidth(3);
    cr.stroke();
}

function paintColumns(cr, width, height, levels, settings) {
    const { style, gap } = settings;
    const slot = width / levels.length;
    const columnWidth = Math.max(1, slot - gap);
    setPaint(cr, height, settings);
    for (const [index, level] of levels.entries()) {
        const x = index * slot + gap / 2;
        const columnHeight = Math.max(2, level * height);
        if (style === 'dots')
            addDots(cr, x + columnWidth / 2, height, level, Math.max(4, columnWidth), gap);
        else if (style === 'rounded')
            addRoundedColumn(cr, x, height, columnWidth, columnHeight);
        else
            cr.rectangle(x, height - columnHeight, columnWidth, columnHeight);
    }
    cr.fill();
}

function addDots(cr, x, height, level, size, gap) {
    const step = size + gap;
    const count = Math.max(1, Math.floor(level * height / step));
    for (let dot = 0; dot < count; dot++) {
        cr.newSubPath();
        cr.arc(x, height - size / 2 - dot * step, size / 2, 0, 2 * Math.PI);
    }
}

function addRoundedColumn(cr, x, bottom, width, height) {
    const radius = Math.min(width / 2, height / 2);
    const top = bottom - height;
    cr.newSubPath();
    cr.arc(x + radius, top + radius, radius, Math.PI, 1.5 * Math.PI);
    cr.arc(x + width - radius, top + radius, radius, 1.5 * Math.PI, 2 * Math.PI);
    cr.arc(x + width - radius, bottom - radius, radius, 0, 0.5 * Math.PI);
    cr.arc(x + radius, bottom - radius, radius, 0.5 * Math.PI, Math.PI);
    cr.closePath();
}
