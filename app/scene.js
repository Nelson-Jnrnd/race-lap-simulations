// The track and the cars in 3D. Distances are in meters: x to the east, y up, z to the south.
import * as THREE from './three/three.module.js';

const KERB_WIDTH = 1.3;
const SKY = '#9DB7CC';
const on = ([x, y], height = 0) => new THREE.Vector3(x, height, -y);

// The same "random" numbers at each visit, so that a track keeps its trees
function numbers(seed) {
  let value = seed;
  return () => { value = (value * 16807) % 2147483647; return value / 2147483647; };
}

// A band between two lines of points. `colorOf(k)` gives the colour of each step, or null to leave a hole
function band(first, second, height, colorOf, closed = true) {
  const positions = [];
  const colors = [];
  const color = new THREE.Color();
  const count = first.length;
  for (let k = 0; k < (closed ? count : count - 1); k++) {
    const paint = colorOf(k);
    if (!paint) continue;
    const next = (k + 1) % count;
    color.set(paint);
    // Each triangle must face up, whichever side the second line is on: a face seen from below is dark
    const [a, b, c] = [first[k], second[k], second[next]];
    const up = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0;
    const [one, two] = up ? [first, second] : [second, first];
    for (const [x, y] of [one[k], two[k], one[next], two[k], two[next], one[next]]) {
      positions.push(x, height, -y);
      colors.push(color.r, color.g, color.b);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(positions.map((_, i) => (i % 3 === 1 ? 1 : 0)), 3));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }));
  mesh.receiveShadow = true;
  return mesh;
}

// Points every `step` meters or so along a closed line, with the unit vector to the left
function resample(points, step) {
  const result = [];
  points.forEach((point, k) => {
    const next = points[(k + 1) % points.length];
    const parts = Math.max(Math.round(Math.hypot(next[0] - point[0], next[1] - point[1]) / step), 1);
    for (let part = 0; part < parts; part++) result.push(point.map((value, i) => value + (next[i] - value) * part / parts));
  });
  return result;
}

export function makeTrack(track) {
  const group = new THREE.Group();
  const both = resample(track.left.map((left, k) => [...left, ...track.right[k]]), 3);
  const left = both.map(([x, y]) => [x, y]);
  const right = both.map(([, , x, y]) => [x, y]);
  const count = both.length;
  const across = both.map(([lx, ly, rx, ry]) => { const size = Math.hypot(lx - rx, ly - ry); return [(lx - rx) / size, (ly - ry) / size]; });
  const beside = (line, meters) => line.map(([x, y], k) => [x + across[k][0] * meters, y + across[k][1] * meters]);
  const center = both.map(([lx, ly, rx, ry]) => [(lx + rx) / 2, (ly + ry) / 2]);
  // How much the track turns around each point, in radians for 30 m
  const bend = center.map((_, k) => {
    const [a, b, c] = [center[(k - 5 + count) % count], center[k], center[(k + 5) % count]];
    const angle = Math.atan2(c[1] - b[1], c[0] - b[0]) - Math.atan2(b[1] - a[1], b[0] - a[0]);
    return Math.atan2(Math.sin(angle), Math.cos(angle));
  });
  const xs = center.map(([x]) => x);
  const ys = center.map(([, y]) => y);
  const middle = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  const size = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) + 5000;

  const grass = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshLambertMaterial({ color: '#5F7F4A' }));
  grass.rotation.x = -Math.PI / 2;
  grass.position.copy(on(middle, -0.12));
  group.add(grass);
  group.add(band(beside(left, 9), beside(right, -9), -0.06, () => '#7C8F66'));
  group.add(band(left, right, 0, (k) => (Math.floor(k / 4) % 2 ? '#4B5058' : '#4E535B')));
  for (const [line, side] of [[left, 1], [right, -1]]) {
    group.add(band(line, beside(line, -0.2 * side), 0.02, () => '#E8E8E4'));
    const near = (k) => { for (let j = -4; j <= 4; j++) if (Math.abs(bend[(k + j + count) % count]) > 0.09) return true; return false; };
    group.add(band(line, beside(line, KERB_WIDTH * side), 0.03, (k) => (near(k) ? (k % 2 ? '#C8402F' : '#F0EEE8') : null)));
  }

  // Posts every 45 m, to feel the speed
  const post = new THREE.InstancedMesh(new THREE.BoxGeometry(0.15, 1, 0.15), new THREE.MeshLambertMaterial({ color: '#F0EEE8' }), 2 * Math.ceil(count / 15));
  const place = new THREE.Matrix4();
  let posts = 0;
  for (const line of [beside(left, 4), beside(right, -4)]) for (let k = 0; k < count; k += 15) post.setMatrixAt(posts++, place.setPosition(on(line[k], 0.5)));
  post.count = posts;
  group.add(post);

  // Trees, away from every part of the track
  const random = numbers(track.distance.length * 7 + 1);
  const trees = new THREE.InstancedMesh(new THREE.ConeGeometry(3, 9, 7), new THREE.MeshLambertMaterial({ color: '#FFFFFF' }), 900);
  const scale = new THREE.Vector3();
  let planted = 0;
  for (let k = 0; k < 2600 && planted < 900; k++) {
    const start = Math.floor(random() * count);
    const away = (30 + random() ** 2 * 170) * (random() < 0.5 ? 1 : -1);
    const [x, y] = [center[start][0] + across[start][0] * away, center[start][1] + across[start][1] * away];
    if (center.some(([cx, cy]) => (cx - x) ** 2 + (cy - y) ** 2 < 26 ** 2)) continue;
    const tall = 0.7 + random() * 0.8;
    trees.setMatrixAt(planted, place.compose(on([x, y], 4.5 * tall), new THREE.Quaternion(), scale.setScalar(tall)));
    trees.setColorAt(planted++, new THREE.Color().setHSL(0.28 + random() * 0.06, 0.3, 0.22 + random() * 0.1));
  }
  trees.count = planted;
  group.add(trees);
  return group;
}

// The line of a lap on the ground, lighter where the car brakes, and the start line
export function makeLine(lap, track) {
  const group = new THREE.Group();
  const points = lap.x.map((x, i) => [x, lap.y[i]]);
  const beside = (meters) => points.map(([x, y], i) => [x + track.normals[i][0] * meters, y + track.normals[i][1] * meters]);
  group.add(band(beside(0.18), beside(-0.18), 0.045, (i) => (lap.longitudinal[i] < -0.5 ? '#FFE3D2' : '#F0702C')));
  const [nx, ny] = track.normals[0];
  const [x, y] = [track.x[0], track.y[0]];
  const cross = (side, along) => [x + nx * side + ny * along, y + ny * side - nx * along];
  group.add(band([cross(track.highest[0], 0), cross(track.lowest[0], 0)], [cross(track.highest[0], 0.8), cross(track.lowest[0], 0.8)], 0.035, () => '#FFFFFF', false));
  return group;
}

const TIRE = new THREE.Color('#17191D');

export class RaceCar {
  constructor(color, transparent = false) {
    this.group = new THREE.Group();
    this.body = new THREE.Group(); // leans with the forces, unlike the wheels
    this.group.add(this.body);
    const options = transparent ? { transparent: true, opacity: 0.6 } : {};
    const paint = new THREE.MeshLambertMaterial({ name: 'paint', color, ...options });
    const carbon = new THREE.MeshLambertMaterial({ color: '#23262B', ...options });
    const rubber = new THREE.MeshLambertMaterial({ color: TIRE, ...options });
    const rim = new THREE.MeshLambertMaterial({ color: '#8D97A3', ...options });
    const add = (geometry, material, x, y, z, parent = this.body) => {
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.set(x, y, z);
      mesh.castShadow = !transparent;
      parent.add(mesh);
      return mesh;
    };
    const box = (w, h, d, material, x, y, z, parent) => add(new THREE.BoxGeometry(w, h, d), material, x, y, z, parent);
    // A box whose front end (towards +z) is smaller
    const wedge = (w, h, d, narrow, low, material, x, y, z) => {
      const geometry = new THREE.BoxGeometry(w, h, d);
      const position = geometry.attributes.position;
      for (let i = 0; i < position.count; i++) if (position.getZ(i) > 0) position.setXYZ(i, position.getX(i) * narrow, position.getY(i) * low - h * (1 - low) / 2, position.getZ(i));
      geometry.computeVertexNormals();
      return add(geometry, material, x, y, z);
    };
    // The car drives towards +z. The origin is on the ground, between the axles
    box(1.5, 0.05, 3.3, carbon, 0, 0.08, -0.3); // floor
    wedge(0.72, 0.52, 1.5, 0.75, 0.85, paint, 0, 0.38, 0.85); // cockpit
    wedge(0.54, 0.4, 1.6, 0.45, 0.45, paint, 0, 0.36, 2.4); // nose
    for (const side of [-1, 1]) wedge(0.5, 0.42, 1.7, 0.95, 0.9, paint, side * 0.5, 0.33, -0.45); // sidepods
    const cover = wedge(0.42, 0.62, 2.1, 1, 1, paint, 0, 0.62, -0.75); // engine cover, lower at the back
    const position = cover.geometry.attributes.position;
    for (let i = 0; i < position.count; i++) if (position.getZ(i) < 0) position.setXYZ(i, position.getX(i) * 0.35, position.getY(i) > 0 ? -0.02 : position.getY(i), position.getZ(i));
    cover.geometry.computeVertexNormals();
    add(new THREE.SphereGeometry(0.15, 14, 10), new THREE.MeshLambertMaterial({ color: '#F4F1EA', ...options }), 0, 0.78, 0.62); // helmet
    const halo = add(new THREE.TorusGeometry(0.3, 0.035, 6, 16, Math.PI), carbon, 0, 0.84, 0.72);
    halo.rotation.x = -Math.PI / 2;
    halo.rotation.z = Math.PI;
    halo.scale.y = 1.4;
    box(0.05, 0.28, 0.06, carbon, 0, 0.73, 1.13); // front pillar of the halo
    box(1.85, 0.04, 0.42, carbon, 0, 0.12, 3.2); // front wing
    this.frontFlap = box(1.8, 0.035, 0.24, paint, 0, 0.23, 3);
    for (const side of [-1, 1]) {
      box(0.04, 0.26, 0.6, carbon, side * 0.92, 0.2, 3.12);
      box(0.04, 0.5, 0.5, carbon, side * 0.5, 0.72, -2.15); // ends of the rear wing
    }
    box(0.05, 0.4, 0.2, carbon, 0, 0.55, -2.05);
    box(1, 0.04, 0.3, carbon, 0, 0.8, -2.08); // rear wing
    this.rearFlap = box(1, 0.035, 0.24, paint, 0, 0.92, -2.25);
    this.light = box(0.12, 0.12, 0.05, new THREE.MeshBasicMaterial({ color: '#5A1212', ...options }), 0, 0.32, -2.25);

    this.wheels = [];
    for (const [x, z, width] of [[0.78, 1.75, 0.32], [-0.78, 1.75, 0.32], [0.76, -1.75, 0.4], [-0.76, -1.75, 0.4]]) {
      const hub = new THREE.Group(); // turns with the steering wheel, and the wheel turns inside it
      hub.position.set(x, 0.36, z);
      const wheel = new THREE.Group();
      hub.add(wheel);
      const tire = add(new THREE.CylinderGeometry(0.36, 0.36, width, 22), rubber, 0, 0, 0, wheel);
      const center = add(new THREE.CylinderGeometry(0.22, 0.22, width + 0.02, 5), rim, 0, 0, 0, wheel);
      tire.rotation.z = center.rotation.z = Math.PI / 2;
      this.group.add(hub);
      this.wheels.push({ hub, wheel, front: z > 0 });
    }
  }

  // `pose`: position, heading (rad), steering (rad), speed (m/s), lateral and longitudinal (g), open, charging
  set(pose, seconds, both) {
    this.group.position.copy(pose.position);
    this.group.rotation.y = pose.heading;
    const follow = Math.min(seconds * 10, 1);
    this.body.rotation.z += (pose.lateral * -0.006 - this.body.rotation.z) * follow;
    this.body.rotation.x += (-pose.longitudinal * 0.004 - this.body.rotation.x) * follow;
    for (const { hub, wheel, front } of this.wheels) {
      wheel.rotation.x += pose.speed * seconds / 0.36;
      if (front) hub.rotation.y = pose.steering;
    }
    this.rearFlap.rotation.x += ((pose.open ? 0 : 0.9) - this.rearFlap.rotation.x) * follow;
    this.frontFlap.rotation.x += ((pose.open && both ? 0 : 0.5) - this.frontFlap.rotation.x) * follow;
    this.light.material.color.set(pose.charging ? '#FF3B30' : '#5A1212');
  }
}

export function makeScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, logarithmicDepthBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(SKY);
  scene.fog = new THREE.Fog(SKY, 350, 1900);
  scene.add(new THREE.HemisphereLight('#EAF3FF', '#6C7A55', 2.1));
  const sun = new THREE.DirectionalLight('#FFF4E0', 2.4);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14, near: 1, far: 90 });
  scene.add(sun, sun.target);
  const camera = new THREE.PerspectiveCamera(55, 16 / 9, 0.1, 9000);
  return {
    renderer, scene, camera,
    light(position) { sun.position.copy(position).add(new THREE.Vector3(25, 40, 18)); sun.target.position.copy(position); },
    clear(group) {
      if (!group) return;
      scene.remove(group);
      group.traverse((item) => { item.geometry?.dispose(); item.material?.dispose(); if (item.isInstancedMesh) item.dispose(); });
    },
    stop() { this.clear(scene); renderer.dispose(); renderer.forceContextLoss(); },
  };
}

export { THREE, on };
