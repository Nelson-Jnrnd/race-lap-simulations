import { ask, latest, loading, ready } from './engine.js';
import { lapTime, number, signed } from './draw.js';
import { views } from './views.js';

const $ = (id) => document.getElementById(id);
const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const STORAGE = 'atelier-1';
const COMPOUNDS = { soft: 'tendres', medium: 'moyens', hard: 'durs' };
const SLIDERS = [
  { key: 'wing', name: 'Aileron', min: 0.5, max: 1.2, step: 0.01, show: (v) => number(v, 2), short: (v) => `aileron ${number(v, 2)}` },
  { key: 'power', name: 'Puissance du moteur', min: 90, max: 110, step: 1, show: (v) => `${v} %`, short: (v) => `puissance ${v} %` },
  { key: 'downforce', name: 'Appui total', min: 90, max: 110, step: 1, show: (v) => `${v} %`, short: (v) => `appui ${v} %` },
  { key: 'drag', name: 'Traînée', min: 90, max: 110, step: 1, show: (v) => `${v} %`, short: (v) => `traînée ${v} %` },
  { key: 'grip', name: 'Adhérence', min: 90, max: 110, step: 1, show: (v) => `${v} %`, short: (v) => `adhérence ${v} %` },
  { key: 'mass', name: 'Masse', min: 720, max: 880, step: 1, show: (v) => `${v} kg`, short: (v) => `${v} kg` },
  { key: 'harvest', name: 'Recharge permise', min: 0, max: 9, step: 0.5, show: (v) => `${number(v, 1)} MJ`, short: (v) => `recharge ${number(v, 1)} MJ`, season: 2026 },
];

export const state = {
  tracks: [], track: null, setup: null, lap: null, runs: [], reference: null, cursor: 0, corner: 0, view: null,
  get referenceLap() { return state.reference?.lap; },
};
const tracks = new Map();

async function loadTrack(name, season) {
  const key = `${name} ${season}`;
  if (!tracks.has(key)) tracks.set(key, await ask('describe_track', name, season));
  return tracks.get(key);
}

const baseSetup = (name, season, track) => ({ track: name, season, wing: 1, power: 100, downforce: 100, drag: 100, grip: 100, mass: track.mass, compound: 'soft', harvest: track.harvest, moves: null, plan: null });

function describe(setup, base) {
  const changes = SLIDERS.filter(({ key, season }) => setup[key] !== base[key] && (!season || season === setup.season)).map(({ key, short }) => short(setup[key]));
  if (setup.compound !== 'soft') changes.push(`pneus ${COMPOUNDS[setup.compound]}`);
  if (setup.moves) changes.push('ma ligne');
  if (setup.plan) changes.push('mon plan de batterie');
  return `${setup.season} ${changes.length ? changes.join(', ') : 'de base'}`;
}

export const base = () => baseSetup(state.setup.track, state.setup.season, state.track);
export const sameSetup = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function save() {
  try {
    localStorage.setItem(STORAGE, JSON.stringify({ setup: state.setup, runs: state.runs.map(({ setup }) => setup), reference: state.runs.indexOf(state.reference) }));
  } catch { /* the page also works without storage */ }
}

function fail(error) {
  console.error(error);
  document.body.classList.remove('busy');
  $('message').textContent = `Le calcul a échoué. Détail : ${error.message.split('\n').filter(Boolean).at(-1)}`;
}

const drive = latest('run_lap', (lap, setup) => {
  if (setup.track !== state.setup.track) return; // the answer for a track already left
  state.lap = lap;
  $('message').textContent = '';
  if (sameSetup(setup, state.setup)) document.body.classList.remove('busy');
  refresh();
}, fail);

// Changes the setup and computes the lap again
export function change(values) {
  Object.assign(state.setup, values);
  document.body.classList.add('busy');
  showSetup();
  drive(structuredClone(state.setup));
  save();
}

export function moveCursor(i) {
  state.cursor = i;
  state.view?.moveTo?.(i);
}

function refresh() {
  const difference = state.lap.time - state.reference.lap.time;
  $('time').textContent = lapTime(state.lap.time);
  $('versus').textContent = 'Écart avec la référence';
  $('gap').textContent = `${signed(difference, 3)} s`;
  const real = state.track.real;
  const row = (name, time, buttons = '') => `<li>${name}<div><b>${lapTime(time)}</b><span>${signed(time - state.reference.lap.time)} s</span>${buttons}</div></li>`;
  const rows = state.runs.map((run, i) => {
    const name = escape(run.name);
    return row(`<label><input type="radio" name="reference" value="${i}" ${run === state.reference ? 'checked' : ''}> ${name}</label>`, run.lap.time,
      run.fixed ? '' : `<button type="button" data-load="${i}" aria-label="Reprendre les réglages de ${name}">Reprendre</button><button type="button" data-remove="${i}" aria-label="Supprimer ${name}">×</button>`);
  });
  if (real) rows.push(row(`<span class="real">Vraie pole ${state.setup.season}</span>`, real.time));
  $('laps').innerHTML = rows.join('');
  $('keep').disabled = state.runs.some((run) => sameSetup(run.setup, state.setup));
  state.view.update();
}

function showSetup() {
  const { setup } = state;
  for (const { key, show, season } of SLIDERS) {
    const input = $(`set-${key}`);
    input.closest('.slider').hidden = Boolean(season) && season !== setup.season;
    input.closest('.slider').style.display = input.closest('.slider').hidden ? 'none' : '';
    input.value = setup[key];
    input.setAttribute('aria-valuetext', show(setup[key]));
    $(`out-${key}`).textContent = show(setup[key]);
  }
  for (const button of $('compound').children) button.setAttribute('aria-pressed', button.dataset.compound === setup.compound);
  for (const button of $('season').children) button.setAttribute('aria-pressed', Number(button.dataset.season) === setup.season);
  $('track').value = setup.track;
}

// Opens a track with the base car as the reference, or with laps kept earlier
let opened = 0;
async function open(name, season, kept) {
  const turn = ++opened;
  document.body.classList.add('busy');
  $('message').textContent = 'Calcul du tour de référence…';
  try {
    const track = await loadTrack(name, season);
    const start = baseSetup(name, season, track);
    const runs = [];
    const add = async (setup) => {
      const its = await loadTrack(setup.track, setup.season);
      const from = baseSetup(setup.track, setup.season, its);
      runs.push({ setup, name: describe(setup, from), lap: await ask('run_lap', setup), fixed: sameSetup(setup, from) });
    };
    const others = (kept?.runs || state.runs.filter((run) => run.setup.track === name).map((run) => run.setup)).filter((setup) => !sameSetup(setup, start));
    await add(start);
    for (const setup of others) await add(setup);
    if (turn !== opened) return; // another track was chosen meanwhile
    const reference = kept?.runs[kept.reference];
    Object.assign(state, { track, runs, reference: runs.find((run) => sameSetup(run.setup, reference)) || runs[0], setup: kept?.setup || structuredClone(start), cursor: Math.min(state.cursor, track.distance.length - 1), corner: 0 });
    state.lap = state.reference.lap;
    $('wing-note').textContent = '';
    route();
    change({});
  } catch (error) { fail(error); }
}

function route() {
  if (!state.setup) return;
  const name = location.hash.slice(1) in views ? location.hash.slice(1) : 'atelier';
  for (const link of $('views').children) {
    if (link.hash === `#${name}`) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  state.view?.leave?.();
  $('view').replaceChildren();
  state.view = views[name]($('view'));
  state.view.update();
  state.view.moveTo?.(state.cursor);
}

async function findWing() {
  const button = $('best-wing');
  const setup = structuredClone(state.setup);
  button.disabled = true;
  try {
    // The laps of 2026 are much longer to compute
    const levels = await ask('wing_levels', setup.season === 2026 ? 8 : 15);
    const times = [];
    for (const wing of levels) {
      $('wing-note').textContent = `Essai ${times.length + 1} sur ${levels.length}…`;
      times.push(await ask('lap_time', { ...setup, wing }));
    }
    const best = await ask('best_wing', levels, times);
    // Nothing else moves if the setup changed during the search
    const same = sameSetup(setup, state.setup);
    $('wing-note').textContent = `Meilleur aileron : ${number(best, 2)}${best >= 1.2 ? ', le maximum permis' : ''}.${same ? '' : ' Tes réglages ont changé pendant la recherche, je ne les ai pas touchés.'}`;
    if (same) change({ wing: best });
  } catch (error) { fail(error); }
  button.disabled = false;
}

function bind() {
  // On a phone, the settings would hide the view
  if (matchMedia('(max-width: 820px)').matches) $('settings').open = false;
  $('track').innerHTML = state.tracks.map(({ name }) => `<option>${name}</option>`).join('');
  $('sliders').innerHTML = SLIDERS.map(({ key, name, min, max, step }) => `<div class="slider"><label for="set-${key}">${name}</label><output for="set-${key}" id="out-${key}"></output><input type="range" id="set-${key}" min="${min}" max="${max}" step="${step}"></div>`).join('');
  for (const { key } of SLIDERS) $(`set-${key}`).addEventListener('input', (event) => change({ [key]: Number(event.target.value) }));
  $('compound').addEventListener('click', ({ target }) => target.dataset.compound && change({ compound: target.dataset.compound }));
  $('season').addEventListener('click', ({ target }) => target.dataset.season && Number(target.dataset.season) !== state.setup.season && open(state.setup.track, Number(target.dataset.season)));
  $('track').addEventListener('change', ({ target }) => open(target.value, state.setup.season));
  $('reset').addEventListener('click', () => { $('wing-note').textContent = ''; change(base()); });
  $('best-wing').addEventListener('click', findWing);
  $('keep').addEventListener('click', () => {
    // The lap shown may still be the one of an older setup
    const setup = structuredClone(state.setup);
    ask('run_lap', setup).then((lap) => {
      if (setup.track !== state.setup.track || state.runs.some((run) => sameSetup(run.setup, setup))) return;
      state.runs.push({ setup, name: describe(setup, baseSetup(setup.track, setup.season, tracks.get(`${setup.track} ${setup.season}`))), lap });
      refresh();
      save();
    }, fail);
  });
  $('laps').addEventListener('change', ({ target }) => { state.reference = state.runs[target.value]; refresh(); save(); });
  $('laps').addEventListener('click', async ({ target }) => {
    if (target.dataset.remove) {
      const [removed] = state.runs.splice(target.dataset.remove, 1);
      if (removed === state.reference) state.reference = state.runs[0];
      refresh();
      save();
    } else if (target.dataset.load) {
      const { setup } = state.runs[target.dataset.load];
      state.track = await loadTrack(setup.track, setup.season);
      state.setup = structuredClone(setup);
      route();
      change({});
    }
  });
  addEventListener('hashchange', route);
}

function stored() {
  try {
    const data = JSON.parse(localStorage.getItem(STORAGE));
    return data?.setup && state.tracks.some(({ name }) => name === data.setup.track) ? data : null;
  } catch { return null; }
}

loading.onStep = (step) => { $('message').textContent = `${step}… La première ouverture prend quelques secondes.`; };
try {
  await ready;
  state.tracks = await ask('list_tracks');
  bind();
  document.querySelector('main').hidden = false;
  const kept = stored();
  await open(kept?.setup.track || 'Silverstone', kept?.setup.season || 2024, kept);
} catch (error) { fail(error); }
