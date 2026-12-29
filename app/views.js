import { ask } from './engine.js';
import { base, change, moveCursor, state } from './main.js';
import { COLORS, Chart, SPEED_STEPS, colored, drawIn, fit, forces, label, lapTime, number, path, signed, stroke, tireLoads } from './draw.js';

const SPEEDS = { range: [50, 360], ticks: [100, 200, 300] };
const html = (host, text) => { host.insertAdjacentHTML('beforeend', text); };
const points = (lap) => lap.x.map((x, i) => [x, lap.y[i]]);
const minus = (a, b) => a.map((value, i) => value - b[i]);
const total = (lap) => lap.time;

// The range of a chart of time differences, with round marks
function around(values) {
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const step = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 50, 500].find((size) => (high - low) / size <= 4) || 2000;
  const ticks = [];
  for (let k = Math.floor(low / step); k <= Math.ceil(high / step); k++) ticks.push(k * step);
  if (ticks.length < 2) ticks.push(step);
  return { range: [ticks[0] - step * 0.15, ticks.at(-1) + step * 0.15], ticks, digits: step < 0.1 ? 2 : step < 1 ? 1 : 0 };
}

const speedLines = (withReference = true) => [
  { name: 'Vraie pole', color: COLORS.real, values: state.track.real?.speed },
  { name: 'Référence', color: COLORS.reference, values: withReference && state.referenceLap.speed },
  { name: 'Moi', color: COLORS.mine, values: state.lap.speed },
];

export function follow(...charts) {
  for (const chart of charts) chart.onPoint = (i) => moveCursor(i);
  return (i) => charts.forEach((chart) => chart.moveTo(i));
}

// The point of a lap reached after some seconds
export function pointAt(elapsed, seconds) {
  let low = 0;
  let high = elapsed.length;
  while (high - low > 1) { const middle = (low + high) >> 1; if (elapsed[middle] > seconds) high = middle; else low = middle; }
  return low;
}

function batteryColor(power) { return power > 20 ? COLORS.mine : power < -20 ? COLORS.charge : null; }

export function trackMap(host, { colorOf, others = () => [] }) {
  let place;
  const draw = drawIn(host, (width) => {
    const height = Math.min(Math.max(width * 0.55, 240), 440);
    const line = points(state.lap);
    place = fit(line, width, height);
    const placed = line.map(place);
    host.innerHTML = `<svg width="${width}" height="${height}" role="img" aria-label="Plan du circuit"><path d="${path(placed, true)}" fill="none" stroke="${COLORS.road}" stroke-width="5" stroke-linejoin="round"/>${colored(placed, colorOf, 9)}<g></g></svg>`;
    dots(state.cursor);
  });
  function dots(i) {
    const group = host.querySelector('g');
    if (!group || !state.lap) return;
    const mark = (index, color, size) => { const [x, y] = place([state.lap.x[index], state.lap.y[index]]); return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${size}" fill="${color}" stroke="${COLORS.panel}" stroke-width="3"/>`; };
    group.innerHTML = others().map(([index, color]) => mark(index, color, 9)).join('') + mark(i, COLORS.text, 11);
  }
  host.addEventListener('pointerdown', (event) => {
    const box = host.getBoundingClientRect();
    let best = [Infinity, 0];
    state.lap.x.forEach((x, i) => {
      const [left, top] = place([x, state.lap.y[i]]);
      const away = Math.hypot(left - event.clientX + box.left, top - event.clientY + box.top);
      if (away < best[0]) best = [away, i];
    });
    if (best[0] < 60) moveCursor(best[1]);
  });
  return { draw, dots };
}

// ---- The whole lap at once
function workshop(host) {
  html(host, `<div class="row">
    <section><div class="chart-head"><h2>Le circuit</h2><div class="group" role="group" aria-label="Couleur du circuit" id="colors"><button type="button" data-color="speed">Vitesse</button><button type="button" data-color="battery">Batterie</button></div></div>
      <div class="map"></div><div class="legend" id="map-legend"></div>
      <div class="play"><button type="button" class="strong" id="play">Lecture</button><label for="position">Temps</label><input type="range" id="position" min="0" step="0.05"><b id="clock"></b></div></section>
    <section><h2>À cet instant</h2><div class="big" id="now"></div><div class="pair"><div><span class="note">Charge des pneus, en kN</span><div id="tires"></div></div><div><span class="note">Forces, en g</span><div id="forces"></div></div></div><p class="note" id="wings"></p></section>
  </div><section id="charts"><h2>Tout le tour</h2><div></div><div></div><div></div><div></div></section>`);
  let coloring = 'speed';
  let seconds = null; // the time of the replay, or null when it is stopped
  const [, one, two, three, four] = host.querySelector('#charts').children;
  const speed = new Chart(one, { title: 'Vitesse, en km/h', height: 200, ...SPEEDS });
  const gap = new Chart(two, { title: 'Avance sur la référence', height: 110, range: [-1, 1], ticks: [0], digits: 2, unit: ' s', axis: false });
  const push = new Chart(three, { title: 'Accélération et freinage, en g', height: 110, range: [-6, 2.5], ticks: [-4, 0, 2], digits: 1, axis: false });
  const charge = new Chart(four, { title: 'Énergie dans la batterie, en MJ', height: 120, range: [0, 4.2], ticks: [0, 2, 4], digits: 1 });
  const moveCharts = follow(speed, gap, push, charge);
  const step = (value) => SPEED_STEPS[[130, 180, 230, 280, 310].filter((limit) => value >= limit).length];
  const map = trackMap(host.querySelector('.map'), {
    colorOf: (i) => coloring === 'speed' ? step(state.lap.speed[i]) : batteryColor(state.lap.power[i]),
    others: () => {
      const now = state.lap.elapsed[state.cursor];
      return [...(state.track.real ? [[pointAt(state.track.real.elapsed, now), COLORS.real]] : []), [pointAt(state.referenceLap.elapsed, now), COLORS.reference]];
    },
  });
  const position = host.querySelector('#position');
  const play = host.querySelector('#play');
  let frame = 0;
  let before = 0;
  function tick(time) {
    seconds += Math.min(time - before, 100) / 1000;
    before = time;
    if (seconds >= total(state.lap)) seconds = 0;
    moveCursor(pointAt(state.lap.elapsed, seconds));
    frame = requestAnimationFrame(tick);
  }
  const stop = () => { cancelAnimationFrame(frame); seconds = null; play.textContent = 'Lecture'; };
  play.addEventListener('click', () => {
    if (seconds !== null) return stop();
    seconds = state.lap.elapsed[state.cursor];
    before = performance.now();
    play.textContent = 'Pause';
    frame = requestAnimationFrame(tick);
  });
  position.addEventListener('input', () => { if (seconds !== null) seconds = Number(position.value); moveCursor(pointAt(state.lap.elapsed, Number(position.value))); });
  host.querySelector('#colors').addEventListener('click', ({ target }) => { if (target.dataset.color) { coloring = target.dataset.color; update(); } });

  function moveTo(i) {
    const { lap } = state;
    map.dots(i);
    moveCharts(i);
    if (document.activeElement !== position || seconds !== null) position.value = lap.elapsed[i];
    host.querySelector('#clock').textContent = lapTime(lap.elapsed[i], 1);
    host.querySelector('#now').innerHTML = [['km/h', number(lap.speed[i])], ['Rapport', lap.gear[i]], ...(state.setup.season === 2026 ? [['Batterie, MJ', number(lap.charge[i], 1)]] : [])].map(([name, value]) => `<div><span>${name}</span><strong>${value}</strong></div>`).join('');
    host.querySelector('#tires').innerHTML = tireLoads(lap.loads.map((tire) => tire[i]));
    host.querySelector('#forces').innerHTML = forces(lap.lateral[i], lap.longitudinal[i]);
    const power = lap.power[i];
    host.querySelector('#wings').textContent = `${state.setup.season === 2026 ? 'Ailes' : 'Aileron arrière'} ${lap.open[i] ? 'en position ouverte' : 'en position fermée'}.${state.setup.season === 2026 ? ` ${power > 0 ? `La batterie pousse à ${number(power)} kW.` : power < 0 ? `La batterie recharge à ${number(-power)} kW.` : 'La batterie est au repos.'}` : ''}`;
  }

  function update() {
    const { lap, track } = state;
    const battery = state.setup.season === 2026;
    if (!battery) coloring = 'speed';
    for (const button of host.querySelector('#colors').children) button.setAttribute('aria-pressed', button.dataset.color === coloring);
    host.querySelector('#colors').hidden = !battery;
    host.querySelector('#colors').style.display = battery ? '' : 'none';
    host.querySelector('#map-legend').innerHTML = (coloring === 'speed' ? `<span>Vitesse de ${number(Math.min(...lap.speed))} à ${number(Math.max(...lap.speed))} km/h, du plus sombre au plus clair.</span>` : `<span><i style="background:${COLORS.mine}"></i>Elle pousse</span><span><i style="background:${COLORS.charge}"></i>Elle recharge</span>`) + `<span>Points : <i style="background:${COLORS.text}"></i>moi <i style="background:${COLORS.reference};margin-left:8px"></i>référence${track.real ? ` <i style="background:${COLORS.real};margin-left:8px"></i>vraie pole` : ''}, au même instant.</span>`;
    position.max = lap.time;
    const { distance } = track;
    const difference = minus(state.referenceLap.elapsed, lap.elapsed);
    speed.set({ distance, series: speedLines() });
    gap.set({ distance, series: [{ name: 'Moi', color: COLORS.mine, values: difference }], ...around(difference) });
    push.set({ distance, series: [{ name: 'Référence', color: COLORS.reference, values: state.referenceLap.longitudinal, width: 1.5 }, { name: 'Moi', color: COLORS.mine, values: lap.longitudinal, width: 1.5 }] });
    four.hidden = !battery;
    if (battery) charge.set({ distance, series: [{ name: 'Moi', color: COLORS.mine, values: lap.charge }] });
    map.draw();
    moveTo(state.cursor);
  }
  return { update, moveTo, leave: stop };
}

// ---- Corners
const wrap = (i, count) => ((i % count) + count) % count;

// The points around a corner, for a close view. They don't go over the start line
function near(corner, before = 170, after = 190) {
  const { distance, corners } = state.track;
  const middle = distance[corners[corner]];
  const from = Math.max(distance.findIndex((value) => value >= middle - before), 0);
  const to = distance.findLastIndex((value) => value <= middle + after);
  return [from, to];
}

// The time lost in each part of the lap. The parts are cut where the car is the fastest between two corners,
// so that they add up to the whole lap
function partTimes(elapsed, time) {
  const { corners } = state.track;
  const { speed } = state.runs[0].lap;
  const cuts = corners.map((start, k) => {
    const count = (wrap(corners[(k + 1) % corners.length] - start, speed.length)) || speed.length;
    let best = start;
    for (let j = 0; j < count; j++) { const i = (start + j) % speed.length; if (speed[i] > speed[best]) best = i; }
    return best;
  });
  return corners.map((_, k) => wrapTime(elapsed[cuts[k]] - elapsed[cuts[(k + corners.length - 1) % corners.length]], time));
}
const wrapTime = (duration, time) => (duration < 0 ? duration + time : duration);

const lowest = (speed, i) => {
  const { distance } = state.track;
  let low = Infinity;
  for (let k = -20; k <= 20; k++) { const j = wrap(i + k, speed.length); if (Math.abs(distance[j] - distance[i]) < 60) low = Math.min(low, speed[j]); }
  return low;
};

function edges(from, to) {
  const { x, y, left, right } = state.track;
  const closest = (i) => { let best = [Infinity, 0]; left.forEach(([lx, ly], k) => { const away = Math.hypot((lx + right[k][0]) / 2 - x[i], (ly + right[k][1]) / 2 - y[i]); if (away < best[0]) best = [away, k]; }); return best[1]; };
  const [start, end] = [closest(from), closest(to)];
  const list = [];
  for (let k = start; ; k = (k + 1) % left.length) { list.push(k); if (k === end) break; }
  return [list.map((k) => left[k]), list.map((k) => right[k])];
}

const cornerName = (k) => `Virage à ${number(state.track.distance[state.track.corners[k]] / 1000, 2)} km`;

// Puts the cursor in the corner shown, unless it is already there
function showCorner() {
  const [from, to] = near(state.corner);
  if (state.cursor < from || state.cursor > to) state.cursor = state.track.corners[state.corner];
}

function selectCorner(k) {
  state.corner = wrap(k, state.track.corners.length);
  state.view.update();
  moveCursor(state.track.corners[state.corner]);
}

function closeMap(host, lines, extra = () => '') {
  let place;
  const draw = drawIn(host, (width) => {
    const [from, to] = near(state.corner);
    const [left, right] = edges(from, to);
    const height = Math.min(Math.max(width * 0.62, 260), 520);
    place = fit([...left, ...right], width, height, 26);
    const [placedLeft, placedRight] = [left.map(place), right.map(place)];
    host.innerHTML = `<svg width="${width}" height="${height}" role="group" aria-label="Le virage vu de dessus"><path d="${path([...placedLeft, ...placedRight.slice().reverse()], true)}" fill="#343C47"/>${stroke(placedLeft, COLORS.text, 2)}${stroke(placedRight, COLORS.text, 2)}${lines().map(({ line, color, dash }) => stroke(line.slice(from, to + 1).map(place), color, dash ? 2.5 : 3.5, dash ? 'stroke-dasharray="9 7"' : '')).join('')}${extra(from, to, place)}<g></g></svg>`;
    dot(state.cursor);
  });
  function dot(i) {
    const group = host.querySelector('g');
    const [from, to] = near(state.corner);
    if (!group || !place) return;
    if (i < from || i > to) { group.innerHTML = ''; return; }
    const [x, y] = place([state.lap.x[i], state.lap.y[i]]);
    group.innerHTML = `<circle cx="${x}" cy="${y}" r="6" fill="${COLORS.text}" stroke="${COLORS.panel}" stroke-width="2" pointer-events="none"/>`;
  }
  return { draw, dot, get place() { return place; } };
}

function cornerView(host, { title, other, otherName, color, missing }) {
  html(host, `<section><h2>${title}</h2><p class="note" id="help"></p><div class="scroll"><table id="corners"><thead><tr><th scope="col">Virage</th><th scope="col">Moi</th><th scope="col">${otherName}</th><th scope="col">Temps</th></tr></thead><tbody></tbody></table></div></section>
    <div class="row"><section><h2 id="corner-name"></h2><div class="map-close"></div></section><section><div id="close-speed"></div><div id="close-gap"></div></section></div>
    <section><div id="all-speed"></div><div id="all-gap"></div></section>`);
  showCorner();
  const $ = (id) => host.querySelector(id);
  const closeSpeed = new Chart($('#close-speed'), { title: 'Vitesse dans ce virage, en km/h', height: 220, ...SPEEDS });
  const closeGap = new Chart($('#close-gap'), { title: `Avance sur ${missing ? 'la vraie pole' : 'la référence'}`, height: 130, range: [-1, 1], ticks: [0], digits: 2, unit: ' s' });
  const allSpeed = new Chart($('#all-speed'), { title: 'Vitesse sur tout le tour, en km/h', height: 200, ...SPEEDS });
  const allGap = new Chart($('#all-gap'), { title: `Avance sur ${missing ? 'la vraie pole' : 'la référence'} sur tout le tour`, height: 130, range: [-1, 1], ticks: [0], digits: 2, unit: ' s' });
  const moveCharts = follow(closeSpeed, closeGap, allSpeed, allGap);
  const map = closeMap($('.map-close'), () => [...(missing ? [] : [{ line: points(state.referenceLap), color: COLORS.reference, dash: true }]), { line: points(state.lap), color: COLORS.mine }]);
  $('#corners').addEventListener('click', ({ target }) => target.dataset.corner && selectCorner(Number(target.dataset.corner)));

  function update() {
    const { lap, track } = state;
    const against = other();
    const [mine, theirs] = [partTimes(lap.elapsed, lap.time), partTimes(against.elapsed, against.time)];
    $('#help').textContent = `Vitesse la plus basse, en km/h, et temps gagné (−) ou perdu (+) dans la partie du tour autour du virage. Total : ${signed(lap.time - against.time)} s.`;
    $('#corners').tBodies[0].innerHTML = track.corners.map((i, k) => `<tr ${k === state.corner ? 'aria-current="true"' : ''}><td><button type="button" data-corner="${k}" aria-pressed="${k === state.corner}">${number(track.distance[i] / 1000, 2)} km</button></td><td>${number(lowest(lap.speed, i))}</td><td>${number(lowest(against.speed, i))}</td><td>${signed(mine[k] - theirs[k])} s</td></tr>`).join('');
    $('#corner-name').textContent = cornerName(state.corner);
    const [from, to] = near(state.corner);
    const difference = minus(against.elapsed, lap.elapsed);
    const inside = difference.map((value) => value - difference[from]);
    const { distance } = track;
    const series = [{ name: otherName, color, values: against.speed }, { name: 'Moi', color: COLORS.mine, values: lap.speed }];
    closeSpeed.set({ distance, series, from, to });
    closeGap.set({ distance, series: [{ name: 'Moi', color: COLORS.mine, values: inside }], from, to, ...around(inside.slice(from, to + 1)) });
    allSpeed.set({ distance, series, shade: [from, to] });
    allGap.set({ distance, series: [{ name: 'Moi', color: COLORS.mine, values: difference }], shade: [from, to], ...around(difference) });
    map.draw();
  }
  return { update, moveTo: (i) => { moveCharts(i); map.dot(i); } };
}

function realLaps(host) {
  if (state.track.real) return cornerView(host, { title: `Face à la vraie pole de ${state.setup.season}`, other: () => state.track.real, otherName: 'Vraie pole', color: COLORS.real, missing: true });
  const known = state.tracks.filter(({ real }) => real.length).map(({ name, real }) => `${name} (${real.join(' et ')})`).join(', ');
  html(host, `<section><h2>Pas de vrai tour ici</h2><p class="note">Il n’y a pas de télémétrie pour ${state.setup.track} en ${state.setup.season}. Choisis en haut un de ces tours : ${known}.</p></section>`);
  return { update() {} };
}

// ---- Racing line
const HANDLE_STEP = 25; // m
const MOVE_WIDTH = 60; // m, on each side of the point that moves

function racingLine(host) {
  html(host, `<section><div class="chart-head"><h2 id="corner-name"></h2><div class="buttons"><button type="button" id="previous">Virage précédent</button><button type="button" id="next">Virage suivant</button></div></div>
    <p class="note">Tire les points pour déplacer ta ligne. Au clavier : flèches gauche et droite sur un point.</p><div class="map-close"></div>
    <div class="legend"><span><i style="background:${COLORS.mine}"></i>Ma ligne</span><span><i style="background:${COLORS.reference}"></i>Ligne la plus rapide trouvée</span></div>
    <div class="buttons"><button type="button" id="undo">Annuler</button><button type="button" id="fastest">Ligne la plus rapide</button><button type="button" id="curved">Ligne la moins courbée</button></div></section>
    <div class="row"><section><div id="line-speed"></div></section><section><h2>Ma ligne</h2><div class="big" id="line-now"></div><p class="note">L’écart se compte avec les mêmes réglages, sur la ligne la plus rapide trouvée. Le milieu de la voiture reste entre les bords de la piste.</p></section></div>`);
  showCorner();
  const $ = (id) => host.querySelector(id);
  const speed = new Chart($('#line-speed'), { title: 'Vitesse dans ce virage, en km/h', height: 240, ...SPEEDS });
  const moveChart = follow(speed);
  const history = [];
  let fast = null; // the lap of the same setup on the fastest line
  let asked = '';
  let dragged = null;

  const moves = () => state.setup.moves || new Array(state.track.distance.length).fill(0);
  function shifted(start, point, shift) {
    const { distance, length, lowest: low, highest: high } = state.track;
    return start.map((value, i) => {
      let away = Math.abs(distance[i] - distance[point]);
      away = Math.min(away, length - away);
      if (away >= MOVE_WIDTH) return value;
      return Number(Math.min(Math.max(value + shift * Math.cos(Math.PI / 2 * away / MOVE_WIDTH) ** 2, low[i]), high[i]).toFixed(2));
    });
  }
  const set = (next) => change({ moves: next && next.some((value) => Math.abs(value) > 0.005) ? next : null });
  const remember = () => { history.push(state.setup.moves); if (history.length > 50) history.shift(); };

  // The line is drawn from the moves, so that it follows the hand before the lap is computed
  const myLine = () => { const { x, y, normals } = state.track; const list = moves(); return x.map((value, i) => [value + normals[i][0] * list[i], y[i] + normals[i][1] * list[i]]); };
  const map = closeMap($('.map-close'), () => [{ line: state.track.x.map((x, i) => [x, state.track.y[i]]), color: COLORS.reference, dash: true }, { line: myLine(), color: COLORS.mine }], (from, to, place) => {
    const line = myLine();
    const { distance } = state.track;
    let content = '';
    let last = -Infinity;
    for (let i = from + 2; i < to - 1; i++) {
      if (distance[i] - last < HANDLE_STEP) continue;
      last = distance[i];
      const [x, y] = place(line[i]);
      content += `<g class="handle" tabindex="0" role="slider" aria-label="Point à ${number(distance[i])} mètres" aria-valuenow="${moves()[i].toFixed(1)}" aria-valuetext="${number(moves()[i], 1)} mètres vers la gauche" data-point="${i}"><circle cx="${x}" cy="${y}" r="20" fill="transparent"/><circle cx="${x}" cy="${y}" r="8" fill="${COLORS.panel}" stroke="${COLORS.mine}" stroke-width="3.5"/></g>`;
    }
    return content;
  });
  const area = $('.map-close');
  area.addEventListener('pointerdown', (event) => {
    const handle = event.target.closest('.handle');
    if (!handle) return;
    event.preventDefault();
    remember();
    dragged = { point: Number(handle.dataset.point), start: moves(), x: event.clientX, y: event.clientY };
    area.setPointerCapture(event.pointerId);
  });
  area.addEventListener('pointermove', (event) => {
    if (!dragged) return;
    const [x, y] = map.place.back(event.clientX - dragged.x, event.clientY - dragged.y);
    const [nx, ny] = state.track.normals[dragged.point];
    set(shifted(dragged.start, dragged.point, x * nx + y * ny));
    map.draw();
  });
  for (const name of ['pointerup', 'pointercancel']) area.addEventListener(name, () => { dragged = null; });
  area.addEventListener('keydown', (event) => {
    const shift = { ArrowLeft: 0.25, ArrowRight: -0.25 }[event.key];
    const point = event.target.closest('.handle')?.dataset.point;
    if (!shift || !point) return;
    event.preventDefault();
    remember();
    set(shifted(moves(), Number(point), shift));
    map.draw();
    area.querySelector(`[data-point="${point}"]`)?.focus();
  });
  $('#previous').addEventListener('click', () => selectCorner(state.corner - 1));
  $('#next').addEventListener('click', () => selectCorner(state.corner + 1));
  $('#undo').addEventListener('click', () => { if (history.length) { set(history.pop()); map.draw(); } });
  $('#fastest').addEventListener('click', () => { remember(); set(null); map.draw(); });
  $('#curved').addEventListener('click', () => { remember(); set(state.track.leastCurved); map.draw(); });

  async function compare() {
    const setup = { ...state.setup, moves: null, plan: null };
    const key = JSON.stringify(setup);
    if (key === asked) return;
    asked = key;
    const lap = await ask('run_lap', setup).catch(() => null);
    if (lap && asked === key && state.setup.track === setup.track) { fast = lap; show(); }
  }
  function show() {
    const { lap, track } = state;
    const [from, to] = near(state.corner);
    const i = track.corners[state.corner];
    $('#undo').disabled = !history.length;
    speed.set({ distance: track.distance, from, to, series: [{ name: 'Ligne la plus rapide', color: COLORS.reference, values: fast?.speed }, { name: 'Moi', color: COLORS.mine, values: lap.speed }] });
    const part = (one) => one.elapsed[to] - one.elapsed[from];
    $('#line-now').innerHTML = [['Sur le tour', fast ? `${signed(lap.time - fast.time)} s` : '…'], ['Dans ce virage', fast ? `${signed(part(lap) - part(fast))} s` : '…'], ['Vitesse la plus basse', `${number(lowest(lap.speed, i))} km/h`]].map(([name, value]) => `<div><span>${name}</span><strong>${value}</strong></div>`).join('');
  }
  return {
    update() {
      $('#corner-name').textContent = cornerName(state.corner);
      compare();
      show();
      if (!dragged && !area.contains(document.activeElement)) map.draw();
    },
    moveTo: (i) => { moveChart(i); map.dot(i); },
  };
}

// ---- Battery
function battery(host) {
  if (state.setup.season !== 2026) {
    html(host, '<section><h2>La batterie de 2026</h2><p class="note">Seule la voiture de 2026 a une batterie dans la simulation. Pour celle de 2024, l’électricité est comptée dans la puissance du moteur. Choisis « Voiture 2026 » en haut pour décider où elle pousse et où elle recharge.</p></section>');
    return { update() {} };
  }
  html(host, `<div class="row"><section><h2>Où la batterie travaille</h2><div class="map"></div><div class="legend"><span><i style="background:${COLORS.mine}"></i>Elle pousse</span><span><i style="background:${COLORS.charge}"></i>Elle recharge</span></div></section>
    <section><h2>Mon plan</h2><div class="big" id="battery-now"></div><p class="note" id="plan-note"></p><div class="buttons"><button type="button" id="best-plan">Meilleur plan trouvé</button><button type="button" id="no-push">Tout effacer</button><button type="button" id="undo">Annuler</button></div></section></div>
    <section class="painting"><div class="chart-head"><h2>Peins le tour</h2><div class="group" role="group" aria-label="Pinceau" id="brush"><button type="button" data-brush="1">Pousser</button><button type="button" data-brush="0">Rien</button><button type="button" data-brush="-1">Recharger</button></div></div>
    <p class="note">Glisse sur la courbe de puissance pour dire ce que fait le moteur électrique. Il s’arrête tout seul quand la batterie est vide. Les freins la rechargent toujours.</p><div id="power"></div><div id="energy"></div><div id="battery-speed"></div></section>
    <section><div class="chart-head"><h2>Ce que vaut chaque mégajoule</h2><button type="button" id="worth">Calculer</button></div><p class="note" id="worth-note">Dix tours avec le meilleur plan, de 0 à 9 MJ de recharge permise. Compte une quinzaine de secondes.</p><div class="scroll"><table id="worth-table" hidden><thead><tr><th scope="col">Recharge permise</th><th scope="col">Temps au tour</th><th scope="col">Gain du dernier MJ</th></tr></thead><tbody></tbody></table></div></section>`);
  const $ = (id) => host.querySelector(id);
  const power = new Chart($('#power'), { title: 'Puissance électrique, en kW', height: 220, range: [-380, 380], ticks: [-350, 0, 350], unit: ' kW' });
  const energy = new Chart($('#energy'), { title: 'Énergie dans la batterie, en MJ', height: 130, range: [0, 4.2], ticks: [0, 2, 4], digits: 1 });
  const speed = new Chart($('#battery-speed'), { title: 'Vitesse, en km/h', height: 180, ...SPEEDS });
  const moveCharts = follow(power, energy, speed);
  const map = trackMap($('.map'), { colorOf: (i) => batteryColor(state.lap.power[i]) });
  const history = [];
  let brush = 1;
  let last = null;
  let plan = null;
  const setBrush = (value) => { brush = value; for (const button of $('#brush').children) button.setAttribute('aria-pressed', Number(button.dataset.brush) === value); };
  setBrush(1);
  $('#brush').addEventListener('click', ({ target }) => target.dataset.brush && setBrush(Number(target.dataset.brush)));
  const remember = () => { history.push(state.setup.plan); if (history.length > 50) history.shift(); };
  power.onPoint = (i, pressed, event) => {
    moveCursor(i);
    if (pressed) { remember(); plan = [...(state.setup.plan || state.lap.plan)]; last = i; power.plot.setPointerCapture(event.pointerId); }
    if (!plan) return;
    // Paints about 15 m on each side of the pointer, and all that it passed over
    const { distance } = state.track;
    const [start, end] = [distance[Math.min(last, i)] - 15, distance[Math.max(last, i)] + 15];
    distance.forEach((value, k) => { if (value >= start && value <= end) plan[k] = brush; });
    last = i;
    change({ plan: [...plan] });
  };
  for (const name of ['pointerup', 'pointercancel']) power.plot.addEventListener(name, () => { plan = null; });
  $('#best-plan').addEventListener('click', () => { remember(); change({ plan: null }); });
  $('#no-push').addEventListener('click', () => { remember(); change({ plan: new Array(state.track.distance.length).fill(0) }); });
  $('#undo').addEventListener('click', () => { if (history.length) change({ plan: history.pop() }); });
  $('#worth').addEventListener('click', async ({ target }) => {
    target.disabled = true;
    const setup = { ...structuredClone(state.setup), plan: null };
    const times = [];
    $('#worth-table').hidden = false;
    for (let harvest = 0; harvest <= 9; harvest++) {
      $('#worth-note').textContent = `Tour ${harvest + 1} sur 10…`;
      times.push(await ask('lap_time', { ...setup, harvest }).catch(() => null));
      if (!host.contains(target) || !target.isConnected) return;
      $('#worth-table').tBodies[0].innerHTML = times.map((time, k) => `<tr><td>${k} MJ</td><td>${time ? lapTime(time) : '–'}</td><td>${k && time && times[k - 1] ? `${number(times[k - 1] - time, 2)} s` : '–'}</td></tr>`).join('');
    }
    $('#worth-note').textContent = 'Le plan est cherché de nouveau à chaque tour, à environ 0,1 s près. Une petite perte entre deux lignes vient de cette recherche.';
    target.disabled = false;
  });
  return {
    update() {
      const { lap, track } = state;
      const mine = Boolean(state.setup.plan);
      $('#battery-now').innerHTML = [['Énergie utilisée', `${number(lap.pushed, 1)} MJ`], ['Il reste', `${number(lap.charge.at(-1), 1)} MJ`]].map(([name, value]) => `<div><span>${name}</span><strong>${value}</strong></div>`).join('');
      $('#plan-note').textContent = mine ? 'Tu suis ton propre plan. Il ne change pas quand tu bouges les autres réglages.' : 'La simulation cherche elle-même le meilleur plan.';
      $('#best-plan').disabled = !mine;
      $('#undo').disabled = !history.length;
      const { distance } = track;
      power.set({ distance, series: [{ name: 'Pousse', color: COLORS.mine, area: true, values: lap.power.map((value) => Math.max(value, 0)) }, { name: 'Recharge', color: COLORS.charge, area: true, values: lap.power.map((value) => Math.min(value, 0)) }] });
      energy.set({ distance, series: [{ name: 'Moi', color: COLORS.mine, values: lap.charge }] });
      speed.set({ distance, series: speedLines() });
      map.draw();
    },
    moveTo: (i) => { moveCharts(i); map.dots(i); },
  };
}

// The 3D library is only loaded for this view
function lap3D(host) {
  const message = document.createElement('p');
  message.className = 'note';
  message.textContent = 'Chargement de la vue en 3D…';
  host.append(message);
  let view = null;
  let left = false;
  import('./replay.js').then(({ replay }) => {
    if (left) return;
    message.remove();
    view = replay(host);
    view.update();
    view.moveTo(state.cursor);
  }).catch((error) => { console.error(error); message.textContent = 'La vue en 3D ne peut pas s’ouvrir ici. Il faut un navigateur avec WebGL.'; });
  return { update: () => view?.update(), moveTo: (i) => view?.moveTo(i), leave: () => { left = true; view?.leave(); } };
}

export const views = {
  'tour-3d': lap3D,
  atelier: workshop,
  virages: (host) => cornerView(host, { title: 'Virage par virage, face à la référence', other: () => state.referenceLap, otherName: 'Référence', color: COLORS.reference }),
  trajectoire: racingLine,
  batterie: battery,
  'vrais-tours': realLaps,
};
