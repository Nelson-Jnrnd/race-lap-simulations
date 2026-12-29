// The lap in 3D: my car, another one, the cameras and the replay.
import { moveCursor, state } from './main.js';
import { COLORS, Chart, drawIn, forces, lapTime, number, signed, tireLoads } from './draw.js';
import { follow, pointAt, trackMap } from './views.js';
import { RaceCar, THREE, makeLine, makeScene, makeTrack, on } from './scene.js';

const CAMERAS = { chase: 'Poursuite', driver: 'Embarquée', side: 'Bord de piste', top: 'Dessus' };
const WHEELBASE = 3.5;
const wrap = (i, count) => ((i % count) + count) % count;

// What a car does at a time of its lap. The points of the line are 5 m apart, so the car moves on a curve
// that goes through them (Catmull-Rom)
function poseAt(lap, line, seconds) {
  const time = wrap(seconds, lap.time);
  const count = line.x.length;
  const i = pointAt(lap.elapsed, time);
  const next = (i + 1) % count;
  const duration = (next ? lap.elapsed[next] : lap.time) - lap.elapsed[i];
  const [v0, v1] = [lap.speed[i] / 3.6, lap.speed[next] / 3.6];
  const passed = Math.min(Math.max((time - lap.elapsed[i]) / duration, 0), 1);
  // With a constant acceleration between the two points
  const t = passed * (2 * v0 + (v1 - v0) * passed) / (v0 + v1);
  const curve = (values) => {
    const [a, b, c, d] = [values[wrap(i - 1, count)], values[i], values[next], values[(i + 2) % count]];
    return [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3),
      0.5 * ((c - a) + 2 * (2 * a - 5 * b + 4 * c - d) * t + 3 * (3 * b - a - 3 * c + d) * t ** 2)];
  };
  const [[x, dx], [y, dy]] = [curve(line.x), curve(line.y)];
  const between = (values) => (values ? values[i] + (values[next] - values[i]) * t : 0);
  const speed = v0 + (v1 - v0) * passed;
  const lateral = between(lap.lateral);
  return {
    i, position: on([x, y]), heading: Math.atan2(dx, -dy), speed, lateral, longitudinal: between(lap.longitudinal),
    steering: Math.atan(WHEELBASE * lateral * 9.81 / Math.max(speed, 5) ** 2),
    open: lap.open?.[i] || false, charging: (lap.power?.[i] || 0) < -20,
  };
}

export function replay(host) {
  host.insertAdjacentHTML('beforeend', `<section class="stage-section"><div class="stage" id="stage"><canvas aria-label="Le tour en 3D"></canvas>
      <div class="hud"><div><strong id="hud-speed"></strong><span>km/h</span></div><div><strong id="hud-gear"></strong><span>rapport</span></div><div id="hud-battery"><strong></strong><span>MJ</span></div><div class="gap"><strong id="hud-gap"></strong><span id="hud-other"></span></div></div></div>
    <div class="play"><button type="button" class="strong" id="play">Lecture</button><button type="button" id="slow" aria-pressed="false">Ralenti</button><label for="position">Temps</label><input type="range" id="position" min="0" step="0.01"><b id="clock"></b></div>
    <div class="chart-head"><div class="group" role="group" aria-label="Caméra" id="cameras">${Object.entries(CAMERAS).map(([key, name]) => `<button type="button" data-camera="${key}">${name}</button>`).join('')}</div>
      <div class="group"><label class="pick" for="other">Adversaire <select id="other"><option value="reference">Référence</option><option value="real">Vraie pole</option><option value="none">Aucun</option></select></label><button type="button" id="full">Plein écran</button></div></div>
    <p class="note" id="about"></p></section>
    <div class="trio"><section><h2>Charge des pneus, en kN</h2><div id="tires"></div></section><section><h2>Forces, en g</h2><div id="forces"></div></section><section><h2>Sur le circuit</h2><div class="map"></div></section></div>
    <section><div id="speed"></div></section>`);
  const $ = (id) => host.querySelector(`#${id}`);
  const stage = $('stage');
  let world;
  try {
    world = makeScene(stage.querySelector('canvas'));
  } catch (error) {
    host.replaceChildren();
    throw error;
  }
  const { renderer, scene, camera } = world;
  const mine = new RaceCar(COLORS.mine);
  const other = new RaceCar(COLORS.reference, true);
  scene.add(mine.group, other.group);
  const speedChart = new Chart($('speed'), { title: 'Vitesse, en km/h', height: 170, range: [50, 360], ticks: [100, 200, 300] });
  const moveChart = follow(speedChart);

  let seconds = state.lap.elapsed[state.cursor] || 0;
  let playing = false;
  let slow = false;
  let view = 'chase';
  let choice = state.track.real ? 'real' : 'reference';
  let moving = false; // true while this view moves the cursor itself
  let shownTrack = null;
  let shownLap = null;
  let ground = null;
  let line = null;
  let frame = 0;
  let before = 0;
  let jump = true; // the camera goes straight to its place
  let paintedColor = '';
  const target = new THREE.Vector3();
  const side = { at: null, position: new THREE.Vector3() };

  const opponent = () => (choice === 'real' ? state.track.real : choice === 'reference' ? state.referenceLap : null);
  const opponentColor = () => (choice === 'real' ? COLORS.real : COLORS.reference);
  // The real position isn't known well enough: the real car drives on the fastest line found
  const opponentLine = () => (choice === 'real' ? state.track : state.referenceLap);
  const map = trackMap(host.querySelector('.map'), { colorOf: () => null, others: () => (opponent() ? [[pointAt(opponent().elapsed, wrap(seconds, opponent().time)), opponentColor()]] : []) });

  function placeCamera(pose, passed) {
    const forward = new THREE.Vector3(Math.sin(pose.heading), 0, Math.cos(pose.heading));
    const smooth = jump ? 1 : 1 - Math.exp(-passed * 9);
    let fov = 55;
    if (view === 'driver') {
      camera.position.copy(pose.position).addScaledVector(forward, 0.05).setY(1.12);
      target.copy(pose.position).addScaledVector(forward, 30).setY(0.4);
      fov = 68;
    } else if (view === 'top') {
      camera.position.copy(pose.position).setY(75).addScaledVector(forward, -20);
      target.lerp(pose.position.clone().addScaledVector(forward, 12), smooth);
      target.y = 0;
    } else if (view === 'side') {
      // A camera beside the track every 220 m. The next one takes over when the car is past it
      const { distance, normals, x, y, lowest } = state.track;
      const at = Math.floor(distance[pose.i] / 220);
      if (side.at !== at) {
        side.at = at;
        const k = distance.findIndex((value) => value >= Math.min(at * 220 + 130, distance.at(-1)));
        const away = lowest[k] - 9;
        side.position.copy(on([x[k] + normals[k][0] * away, y[k] + normals[k][1] * away], 3));
      }
      camera.position.copy(side.position);
      target.copy(pose.position).setY(0.6);
      fov = Math.min(Math.max(900 / Math.max(camera.position.distanceTo(target), 1), 9), 55);
    } else {
      const wanted = pose.position.clone().addScaledVector(forward, -7.6).setY(2.7);
      // Behind the car at all times, but the turns are softened
      camera.position.lerp(wanted, smooth);
      const away = camera.position.clone().sub(pose.position).setY(0).setLength(7.6);
      camera.position.copy(pose.position).add(away).setY(2.7);
      target.copy(pose.position).addScaledVector(forward, 9).setY(0.7);
    }
    camera.lookAt(target);
    if (camera.fov !== fov) { camera.fov = fov; camera.updateProjectionMatrix(); }
    jump = false;
  }

  function render(passed = 0) {
    const pose = poseAt(state.lap, state.lap, seconds);
    mine.set(pose, passed, state.setup.season === 2026);
    const against = opponent();
    other.group.visible = Boolean(against);
    if (against) {
      if (paintedColor !== opponentColor()) {
        paintedColor = opponentColor();
        other.group.traverse((item) => { if (item.material?.name === 'paint') item.material.color.set(paintedColor); });
      }
      other.set(poseAt(against, opponentLine(), seconds), passed, choice === 'reference' && state.reference.setup.season === 2026);
      // The same car at the same place would only hide mine
      if (other.group.position.distanceTo(mine.group.position) < 0.3) other.group.visible = false;
    }
    world.light(pose.position);
    placeCamera(pose, passed);
    renderer.render(scene, camera);
    if (pose.i !== state.cursor) { moving = true; moveCursor(pose.i); moving = false; }
    $('clock').textContent = lapTime(Math.min(seconds, state.lap.time), 1);
    if (document.activeElement !== $('position') || playing) $('position').value = seconds;
  }

  function tick(time) {
    const passed = Math.min(time - before, 100) / 1000 * (slow ? 0.2 : 1);
    before = time;
    seconds += passed;
    if (seconds >= state.lap.time) { seconds -= state.lap.time; }
    render(passed);
    frame = requestAnimationFrame(tick);
  }

  function setPlaying(value) {
    playing = value;
    cancelAnimationFrame(frame);
    $('play').textContent = playing ? 'Pause' : 'Lecture';
    if (playing) { before = performance.now(); frame = requestAnimationFrame(tick); }
  }

  function setCamera(name) {
    view = name;
    jump = true;
    side.at = null;
    for (const button of $('cameras').children) button.setAttribute('aria-pressed', button.dataset.camera === name);
    if (state.lap) render();
  }

  function showNumbers(i) {
    const { lap } = state;
    $('hud-speed').textContent = number(lap.speed[i]);
    $('hud-gear').textContent = lap.gear[i];
    $('hud-battery').hidden = state.setup.season !== 2026;
    $('hud-battery').firstElementChild.textContent = number(lap.charge[i], 1);
    const against = opponent();
    host.querySelector('.gap').hidden = !against;
    if (against) {
      // Positive when my car reaches this point later
      $('hud-gap').textContent = signed(lap.elapsed[i] - against.elapsed[i]);
      $('hud-other').textContent = `s sur ${choice === 'real' ? 'la vraie pole' : 'la référence'}`;
    }
    $('tires').innerHTML = tireLoads(lap.loads.map((tire) => tire[i]));
    $('forces').innerHTML = forces(lap.lateral[i], lap.longitudinal[i]);
    map.dots(i);
    moveChart(i);
  }

  const resize = drawIn(stage, (width) => {
    const height = document.fullscreenElement === stage ? stage.clientHeight : Math.round(Math.min(Math.max(width * 0.52, 280), innerHeight * 0.72));
    renderer.setSize(width, height);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    if (shownLap) render();
  });

  $('play').addEventListener('click', () => setPlaying(!playing));
  $('slow').addEventListener('click', () => { slow = !slow; $('slow').setAttribute('aria-pressed', slow); });
  $('position').addEventListener('input', ({ target: input }) => { seconds = Math.min(Number(input.value), state.lap.time - 0.001); jump = true; render(); });
  $('cameras').addEventListener('click', ({ target: button }) => button.dataset.camera && setCamera(button.dataset.camera));
  $('other').addEventListener('change', ({ target: select }) => { choice = select.value; update(); });
  $('full').hidden = !document.fullscreenEnabled;
  $('full').addEventListener('click', () => stage.requestFullscreen().catch(() => { $('about').textContent = 'Le plein écran n’est pas permis ici.'; }));
  const onFullscreen = () => resize();
  document.addEventListener('fullscreenchange', onFullscreen);

  function update() {
    const { track, lap } = state;
    if (!track.real && choice === 'real') choice = 'reference';
    $('other').querySelector('[value=real]').disabled = !track.real;
    $('other').value = choice;
    if (shownTrack !== track) {
      shownTrack = track;
      world.clear(ground);
      ground = makeTrack(track);
      scene.add(ground);
      jump = true;
    }
    if (shownLap !== lap) {
      // The car stays at the same place when the lap changes
      if (shownLap) seconds = lap.elapsed[Math.min(state.cursor, lap.elapsed.length - 1)];
      shownLap = lap;
      world.clear(line);
      line = makeLine(lap, track);
      scene.add(line);
    }
    $('position').max = lap.time;
    $('about').textContent = `La ligne au sol est la tienne, plus claire là où tu freines. ${choice === 'real' ? 'La vraie pole a sa vraie vitesse, mais elle roule sur la ligne la plus rapide trouvée. ' : ''}La piste est plate, sans relief${state.setup.track === 'Suzuka' ? ', donc le pont de Suzuka est un croisement' : ''}.`;
    speedChart.set({ distance: track.distance, series: [{ name: choice === 'real' ? 'Vraie pole' : 'Référence', color: opponentColor(), values: opponent()?.speed }, { name: 'Moi', color: COLORS.mine, values: lap.speed }] });
    map.draw();
    render();
    showNumbers(state.cursor);
  }
  setCamera('chase');

  return {
    update,
    moveTo(i) {
      if (!moving && shownLap) { seconds = state.lap.elapsed[i]; jump = true; render(); }
      showNumbers(i);
    },
    leave() {
      setPlaying(false);
      document.removeEventListener('fullscreenchange', onFullscreen);
      world.stop();
    },
  };
}
