// Drawing of the charts and of the tracks, in SVG.
export const COLORS = { mine: '#F0702C', reference: '#4E9BE8', real: '#8D97A3', charge: '#1FA58C', road: '#59636F', text: '#F4F1EA', muted: '#AEB6C1', line: '#323A45', panel: '#1C2128' };
export const SPEED_STEPS = ['#6B3A20', '#9A4A20', '#CC5C24', '#F0702C', '#F79A67', '#FCC7A8'];

export const number = (value, digits = 0) => {
  const text = Math.abs(value).toFixed(digits).replace('.', ',');
  return value < 0 && Number(value.toFixed(digits)) !== 0 ? `−${text}` : text;
};
export const signed = (value, digits = 2) => (Number(value.toFixed(digits)) > 0 ? '+' : '') + number(value, digits);
export const lapTime = (seconds, digits = 3) => {
  const units = 10 ** digits;
  const total = Math.round(seconds * units);
  const minutes = Math.floor(total / (60 * units));
  const rest = ((total - minutes * 60 * units) / units).toFixed(digits).replace('.', ',');
  return `${minutes}:${rest.padStart(digits ? digits + 3 : 2, '0')}`;
};
export const kilometers = (meters) => `${number(meters / 1000, 1)} km`;

export const path = (points, closed) => points.length ? `M${points.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}${closed ? 'Z' : ''}` : '';
export const stroke = (points, color, width, extra = '') => `<path d="${path(points)}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`;
export const label = (x, y, text, { size = 13, color = COLORS.muted, anchor = 'start', weight = 500 } = {}) => `<text x="${x}" y="${y}" font-size="${size}" fill="${color}" text-anchor="${anchor}" font-weight="${weight}">${text}</text>`;

const resized = new ResizeObserver((entries) => entries.forEach(({ target }) => target.redraw?.()));

// Calls `draw(width)` now, and each time the width of the element changes
export function drawIn(element, draw) {
  let width = 0;
  element.redraw = () => {
    const now = Math.round(element.clientWidth);
    if (now && now !== width) { width = now; draw(now); }
  };
  const again = () => { width = 0; element.redraw(); };
  resized.observe(element);
  again();
  return again;
}

// A chart along the lap. All the charts share the position of the cursor.
export class Chart {
  constructor(host, { height, range, ticks, digits = 0, unit = '', title, axis = true }) {
    Object.assign(this, { height, range, ticks, digits, unit, axis, series: [], distance: [], from: 0, to: 0, cursor: 0 });
    host.innerHTML = `<div class="chart-head"><h3>${title}</h3><div class="legend"></div></div><div class="plot"></div>`;
    this.legend = host.querySelector('.legend');
    this.plot = host.querySelector('.plot');
    this.redraw = drawIn(this.plot, (width) => this.draw(width));
    this.plot.addEventListener('pointerdown', (event) => this.point(event, true));
    this.plot.addEventListener('pointermove', (event) => (event.pointerType === 'mouse' || event.buttons) && this.point(event, false));
    this.onPoint = () => {};
  }

  set({ distance, series, from = 0, to = distance.length - 1, range = this.range, ticks = this.ticks, shade = null }) {
    Object.assign(this, { distance, series: series.filter((line) => line.values), from, to, range, ticks, shade });
    this.redraw();
  }

  x(i) { return 46 + (this.distance[i] - this.distance[this.from]) / (this.distance[this.to] - this.distance[this.from]) * (this.width - 56); }
  y(value) { return this.bottom - (value - this.range[0]) / (this.range[1] - this.range[0]) * (this.bottom - 8); }

  index(event) {
    const box = this.plot.getBoundingClientRect();
    const place = Math.min(Math.max((event.clientX - box.left - 46) / (this.width - 56), 0), 1);
    const distance = this.distance[this.from] + place * (this.distance[this.to] - this.distance[this.from]);
    let low = this.from;
    let high = this.to;
    while (high - low > 1) { const middle = (low + high) >> 1; if (this.distance[middle] > distance) high = middle; else low = middle; }
    return low;
  }

  point(event, pressed) { if (this.distance.length) this.onPoint(this.index(event), pressed, event); }

  draw(width) {
    this.width = width;
    this.bottom = this.height - (this.axis ? 24 : 8);
    if (!this.distance.length) return;
    let content = '';
    if (this.shade) content += `<rect x="${this.x(this.shade[0])}" y="8" width="${Math.max(this.x(this.shade[1]) - this.x(this.shade[0]), 1)}" height="${this.bottom - 8}" fill="#323A45"/>`;
    for (const tick of this.ticks) {
      const y = this.y(tick).toFixed(1);
      content += `<line x1="46" x2="${width - 10}" y1="${y}" y2="${y}" stroke="${COLORS.line}"/>${label(39, Number(y) + 4, number(tick, this.digits), { anchor: 'end' })}`;
    }
    if (this.axis) {
      const start = this.distance[this.from];
      const length = this.distance[this.to] - start;
      const step = [50, 100, 200, 500, 1000, 2000].find((size) => length / size * 62 < width) || 2000;
      for (let meters = Math.ceil(start / step + 0.01) * step; meters < start + length; meters += step) {
        const x = 46 + (meters - start) / length * (width - 56);
        if (x < width - 24) content += label(x.toFixed(1), this.height - 5, step < 500 ? `${number(meters / 1000, 2)} km` : kilometers(meters), { anchor: 'middle' });
      }
    }
    for (const { values, color, area, width: thickness = 2 } of this.series) {
      const points = [];
      for (let i = this.from; i <= this.to; i++) points.push([this.x(i), this.y(Math.min(Math.max(values[i], this.range[0]), this.range[1]))]);
      if (area) {
        const zero = this.y(0);
        content += `<path d="${path([[points[0][0], zero], ...points, [points.at(-1)[0], zero]], true)}" fill="${color}"/>`;
      } else content += stroke(points, color, thickness);
    }
    this.plot.innerHTML = `<svg width="${width}" height="${this.height}" aria-hidden="true">${content}<line class="cursor" y1="4" y2="${this.bottom}" stroke="${COLORS.muted}" stroke-width="1.5" stroke-dasharray="4 4"/></svg>`;
    this.line = this.plot.querySelector('.cursor');
    this.moveTo(this.cursor);
  }

  moveTo(i) {
    this.cursor = i;
    if (!this.line) return;
    const inside = i >= this.from && i <= this.to;
    this.line.style.display = inside ? '' : 'none';
    if (inside) { const x = this.x(i).toFixed(1); this.line.setAttribute('x1', x); this.line.setAttribute('x2', x); }
    this.legend.innerHTML = this.series.filter((line) => line.name).map(({ name, color, values }) => `<span><i style="background:${color}"></i>${name} <b>${number(values[i], this.digits)}${this.unit}</b></span>`).join('');
  }
}

// Turns positions in meters into positions in the picture, after the rotation that fits best
export function fit(points, width, height, margin = 24) {
  let best = null;
  for (let degrees = 0; degrees < 180; degrees += 5) {
    const cos = Math.cos(degrees * Math.PI / 180);
    const sin = Math.sin(degrees * Math.PI / 180);
    let [left, right, top, bottom] = [Infinity, -Infinity, Infinity, -Infinity];
    for (const [x, y] of points) {
      const across = cos * x - sin * y;
      const down = -(sin * x + cos * y);
      left = Math.min(left, across); right = Math.max(right, across); top = Math.min(top, down); bottom = Math.max(bottom, down);
    }
    const scale = Math.min((width - 2 * margin) / (right - left), (height - 2 * margin) / (bottom - top));
    if (!best || scale > best.scale) best = { scale, cos, sin, left, top, dx: (width - scale * (right - left)) / 2, dy: (height - scale * (bottom - top)) / 2 };
  }
  const { scale, cos, sin, left, top, dx, dy } = best;
  const place = ([x, y]) => [(cos * x - sin * y - left) * scale + dx, (-(sin * x + cos * y) - top) * scale + dy];
  place.scale = scale;
  // A move on the screen, as a move in meters
  place.back = (across, down) => [(cos * across - sin * down) / scale, (-sin * across - cos * down) / scale];
  return place;
}

// Cuts a line where its colour changes
export function colored(points, colorOf, width) {
  let content = '';
  for (let start = 0; start < points.length;) {
    let end = start;
    while (end + 1 < points.length && colorOf(end + 1) === colorOf(start)) end++;
    const part = points.slice(start, end + 2);
    if (end === points.length - 1) part.push(points[0]);
    if (colorOf(start)) content += stroke(part, colorOf(start), width);
    start = end + 1;
  }
  return content;
}

export function tireLoads(loads) {
  const places = [[78, 34, 'end'], [190, 34, 'start'], [74, 128, 'end'], [190, 128, 'start']];
  return `<svg viewBox="0 0 300 220" role="img" aria-label="Charge des pneus en kilonewtons : avant gauche ${number(loads[0], 1)}, avant droit ${number(loads[1], 1)}, arrière gauche ${number(loads[2], 1)}, arrière droit ${number(loads[3], 1)}">
    <rect x="134" y="16" width="32" height="188" rx="14" fill="#3B4450"/><rect x="88" y="10" width="124" height="10" rx="3" fill="#3B4450"/><rect x="100" y="200" width="100" height="12" rx="3" fill="#3B4450"/>
    ${places.map(([x, y, anchor], i) => {
    const full = Math.min(loads[i] / 14, 1) * 58;
    return `<rect x="${x}" y="${y}" width="32" height="58" rx="6" fill="#3B4450"/><rect x="${x}" y="${y + 58 - full}" width="32" height="${full}" rx="6" fill="${COLORS.mine}"/>${label(anchor === 'end' ? x - 8 : x + 40, y + 35, number(loads[i], 1), { size: 18, color: COLORS.text, anchor, weight: 600 })}`;
  }).join('')}</svg>`;
}

export function forces(lateral, longitudinal) {
  const scale = 82 / 5.5;
  return `<svg viewBox="0 0 220 220" role="img" aria-label="Force latérale ${number(Math.abs(lateral), 1)} g, longitudinale ${number(longitudinal, 1)} g">
    ${[2, 4].map((g) => `<circle cx="110" cy="110" r="${g * scale}" fill="none" stroke="${COLORS.line}" stroke-width="1.5"/>`).join('')}
    <path d="M110 28V192M28 110H192" stroke="${COLORS.line}"/>${label(114, 110 - 4 * scale - 4, '4 g')}${label(110, 18, 'accélère', { anchor: 'middle' })}${label(110, 212, 'freine', { anchor: 'middle' })}
    <circle cx="${110 - lateral * scale}" cy="${110 - longitudinal * scale}" r="9" fill="${COLORS.mine}" stroke="${COLORS.panel}" stroke-width="3"/></svg>`;
}
