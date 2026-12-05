// Lightweight world: a stylised F1 circuit in Three.js (no map tiles), same interface the game uses for world.js.
// Tracks are generated from a seed, so chat can vote between several circuits without downloading anything.
import * as THREE from 'three';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';

export const ROAD_W = 20;
export const LANES = [-6.4, -3.2, 0, 3.2, 6.4];
const SEG = 1600;

export const MAPS = [
	{id: 'bosphorus', city: 'MATH GP', name: 'BOĞAZ CIRCUIT', seed: 11, sky: '#2c6cff', grass: '#3f8f2c'},
	{id: 'anatolia', city: 'MATH GP', name: 'ANADOLU PARK', seed: 23, sky: '#4a7fe0', grass: '#7a9a3a'},
	{id: 'sunset', city: 'MATH GP', name: 'SUNSET RING', seed: 37, sky: '#ff7a45', grass: '#4d7a2a'},
	{id: 'desert', city: 'MATH GP', name: 'DESERT GP', seed: 41, sky: '#3f8fe0', grass: '#c9a86a'},
	{id: 'snow', city: 'MATH GP', name: 'KAR PİSTİ', seed: 53, sky: '#8fb6e8', grass: '#e9eef3'},
	{id: 'night', city: 'MATH GP', name: 'GECE YARIŞI', seed: 67, sky: '#0b1430', grass: '#1f3a1c', night: true},
	{id: 'coast', city: 'MATH GP', name: 'SAHİL YOLU', seed: 79, sky: '#3d9cff', grass: '#58a34a'},
];

export const world = {L: 1, frames: [], current: null, ready: false};
let renderer, trackGroup, LOW = true, dayEnv = null;

function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
function canvasTex(w, h, draw, ru = 1, rv = 1) {
	const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
	const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(ru, rv);
	t.colorSpace = THREE.SRGBColorSpace; return t;
}

// Scene objects exist from module load so the game can create cars before the renderer starts
const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0x9cc6ff, 180, 620);
const camera = new THREE.PerspectiveCamera(62, 1080 / 1920, 0.5, 2000);
const sky = new THREE.Mesh(new THREE.SphereGeometry(1200, 24, 12), new THREE.MeshBasicMaterial({side: THREE.BackSide, fog: false}));
scene.add(sky);
const hemi = new THREE.HemisphereLight(0xcfe3ff, 0x2f5a22, 0.9); scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff2dd, 2.2);
sun.shadow.mapSize.set(1024, 1024);
Object.assign(sun.shadow.camera, {left: -60, right: 60, top: 60, bottom: -60, near: 10, far: 400});
scene.add(sun, sun.target);
const ground = new THREE.Mesh(new THREE.PlaneGeometry(3000, 3000), new THREE.MeshStandardMaterial({roughness: 1}));
ground.rotation.x = -Math.PI / 2; ground.position.y = -0.05; ground.receiveShadow = true; scene.add(ground);

export async function initWorld(canvasId, low) {
	LOW = low;
	renderer = new THREE.WebGLRenderer({canvas: document.getElementById(canvasId), antialias: !low, powerPreference: 'high-performance'});
	renderer.setPixelRatio(low ? 0.75 : Math.min(1.25, devicePixelRatio || 1));
	renderer.setSize(1080, 1920, false);
	renderer.shadowMap.enabled = !low;
	renderer.outputColorSpace = THREE.SRGBColorSpace;
	renderer.toneMapping = THREE.ACESFilmicToneMapping;
	renderer.toneMappingExposure = 1.05;
	renderer.shadowMap.type = THREE.PCFSoftShadowMap;
	// reflections: glossy paint and carbon need something to reflect, or they look like plastic
	const pmrem = new THREE.PMREMGenerator(renderer);
	dayEnv = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
	scene.environment = dayEnv;
	sun.castShadow = !low;
	sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.02;
	world.ready = true;
}

export function at(d) {
	const {frames, L} = world;
	const u = (((d / L) % 1) + 1) % 1;
	const f = u * SEG, i = Math.min(SEG - 1, Math.floor(f)), k = f - i, a = frames[i], b = frames[i + 1];
	return {p: a.p.clone().lerp(b.p, k), t: a.t.clone().lerp(b.t, k).normalize(), n: a.n.clone().lerp(b.n, k).normalize()};
}
export const bearingOf = (t) => (Math.atan2(t.x, -t.z) * 180) / Math.PI;

function ribbon(group, o1, o2, y, mat, vScale) {
	const pos = [], uv = [], idx = [];
	for (let i = 0; i <= SEG; i++) {
		const {p, n} = world.frames[i];
		pos.push(p.x + n.x * o1, y, p.z + n.z * o1, p.x + n.x * o2, y, p.z + n.z * o2);
		const v = ((i / SEG) * world.L) / vScale; uv.push(0, v, 1, v);
		if (i < SEG) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
	}
	const g = new THREE.BufferGeometry();
	g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
	g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
	g.setIndex(idx); g.computeVertexNormals();
	mat.side = THREE.DoubleSide;
	const m = new THREE.Mesh(g, mat); m.receiveShadow = true; group.add(m);
}

function wall(group, off, y0, y1, mat, uScale) {
	const pos = [], uv = [], idx = [];
	for (let i = 0; i <= SEG; i++) {
		const {p, n} = world.frames[i];
		const x = p.x + n.x * off, z = p.z + n.z * off, u = ((i / SEG) * world.L) / uScale;
		pos.push(x, y0, z, x, y1, z); uv.push(u, 0, u, 1);
		if (i < SEG) { const a = i * 2; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
	}
	const g = new THREE.BufferGeometry();
	g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
	g.setIndex(idx); g.computeVertexNormals(); mat.side = THREE.DoubleSide;
	const m = new THREE.Mesh(g, mat); m.receiveShadow = true; group.add(m);
}

/** Painted dashes along the track at a lateral offset: dash metres on, gap metres off. */
function dashes(group, off, width, dash, gap, mat) {
	const pos = [], idx = [];
	for (let d = 0; d < world.L - dash; d += dash + gap) {
		for (const dd of [d, d + dash]) {
			const {p, n} = at(dd);
			pos.push(p.x + n.x * (off - width / 2), 0.045, p.z + n.z * (off - width / 2), p.x + n.x * (off + width / 2), 0.045, p.z + n.z * (off + width / 2));
		}
		const a = pos.length / 3 - 4; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
	}
	const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
	mat.side = THREE.DoubleSide; const m = new THREE.Mesh(g, mat); m.receiveShadow = true; group.add(m);
}

/** A closed circuit from a seed: a wobbly loop with a couple of hairpins, about 1.3-1.8 km. */
function circuit(seed) {
	const r = rng(seed), n = 14, pts = [];
	for (let i = 0; i < n; i++) {
		const a = (i / n) * Math.PI * 2;
		const rad = 190 + r() * 120 * (i % 3 === 0 ? 1.4 : 1);
		pts.push(new THREE.Vector3(Math.cos(a) * rad * 1.15, 0, Math.sin(a) * rad * 0.85));
	}
	return pts;
}

export async function loadMap(m) {
	m = m || MAPS[0];
	if (trackGroup) { scene.remove(trackGroup); trackGroup.traverse((o) => o.geometry?.dispose()); }
	const curve = new THREE.CatmullRomCurve3(circuit(m.seed), true, 'centripetal');
	world.L = curve.getLength();
	world.frames = [];
	for (let i = 0; i <= SEG; i++) {
		const u = (i / SEG) % 1, p = curve.getPointAt(u), t = curve.getTangentAt(u);
		world.frames.push({p, t, n: new THREE.Vector3(-t.z, 0, t.x).normalize()});
	}
	// sky, grass and light for this track's mood
	const skyTex = canvasTex(m.night ? 512 : 4, 256, (x, w, h) => {
		const gr = x.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, m.night ? '#02040b' : m.sky); gr.addColorStop(0.5, m.night ? '#0a1230' : '#bcd6ff'); gr.addColorStop(1, m.night ? '#1a2244' : '#d6e7ff');
		x.fillStyle = gr; x.fillRect(0, 0, w, h);
		if (m.night) for (let i = 0; i < 500; i++) { x.fillStyle = `rgba(255,255,255,${0.3 + Math.random() * 0.7})`; x.fillRect(Math.random() * w, Math.random() * h * 0.5, 1, 1); }
	});
	sky.material.map = skyTex; sky.material.needsUpdate = true;
	scene.fog.color.set(m.night ? 0x0f1a3a : 0xb8d3f2);
	ground.material.color.set(0xffffff);
	ground.material.map = canvasTex(512, 512, (x, w, h) => {
		x.fillStyle = m.night ? '#0f1f10' : m.grass; x.fillRect(0, 0, w, h);
		for (let i = 0; i < 8; i++) { x.fillStyle = i % 2 ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.06)'; x.fillRect(0, (i * h) / 8, w, h / 8); }
		for (let i = 0; i < 9000; i++) { x.fillStyle = Math.random() < 0.5 ? 'rgba(0,0,0,0.08)' : 'rgba(255,255,255,0.06)'; x.fillRect(Math.random() * w, Math.random() * h, 2, 2); }
	}, 120, 120);
	ground.material.needsUpdate = true;
	// night: no sky reflections, dim blue ambient, a cool floodlight key, lamp posts along the track
	scene.environment = m.night ? null : dayEnv;
	if (renderer) renderer.toneMappingExposure = m.night ? 0.9 : 1.05;
	hemi.color.set(m.night ? 0x3a4f8a : 0xcfe3ff); hemi.groundColor.set(m.night ? 0x05070d : 0x2f5a22);
	hemi.intensity = m.night ? 0.22 : 0.9;
	sun.color.set(m.night ? 0xcfe0ff : 0xfff2dd);
	sun.intensity = m.night ? 1.25 : 2.2;
	scene.fog.near = m.night ? 90 : 180; scene.fog.far = m.night ? 420 : 620;

	const g = new THREE.Group();
	const asphalt = canvasTex(512, 512, (x, w, h) => {
		x.fillStyle = m.night ? '#2a2c31' : '#3a3c42'; x.fillRect(0, 0, w, h);
		for (let i = 0; i < 26000; i++) { const v = 30 + Math.random() * 60; x.fillStyle = `rgba(${v},${v},${v + 4},0.55)`; x.fillRect(Math.random() * w, Math.random() * h, 1 + Math.random(), 1 + Math.random()); }
		for (let i = 0; i < 40; i++) { x.fillStyle = 'rgba(0,0,0,0.05)'; x.beginPath(); x.ellipse(Math.random() * w, Math.random() * h, 20 + Math.random() * 60, 10 + Math.random() * 30, Math.random() * 3, 0, Math.PI * 2); x.fill(); }
	});
	const aniso = renderer ? renderer.capabilities.getMaxAnisotropy() : 1;
	asphalt.anisotropy = aniso;
	const kerb = canvasTex(64, 128, (x, w, h) => { x.fillStyle = '#d6140c'; x.fillRect(0, 0, w, h / 2); x.fillStyle = '#f3f3f3'; x.fillRect(0, h / 2, w, h / 2); x.fillStyle = 'rgba(0,0,0,0.18)'; x.fillRect(0, h / 2 - 3, w, 3); x.fillRect(0, h - 3, w, 3); });
	kerb.anisotropy = aniso;
	ribbon(g, -ROAD_W / 2 - 7, ROAD_W / 2 + 7, 0.0, new THREE.MeshStandardMaterial({color: m.id === 'snow' ? 0xc9d3dc : 0x9b8d74, roughness: 1}), 10);
	// asphalt: u spans the road width (20 m), v every 20 m, so the grain is square instead of stretched
	ribbon(g, -ROAD_W / 2, ROAD_W / 2, 0.02, new THREE.MeshStandardMaterial({map: asphalt, roughness: 0.9}), 20);
	// darker rubbered-in racing line down the middle
	ribbon(g, -3.5, 3.5, 0.025, new THREE.MeshStandardMaterial({color: 0x000000, transparent: true, opacity: 0.16, roughness: 0.7, depthWrite: false}), 20);
	// lane lines as real geometry: crisp at any distance, dashed between the five lanes
	const paintMat = new THREE.MeshStandardMaterial({color: 0xf4f4f4, roughness: 0.55, polygonOffset: true, polygonOffsetFactor: -2});
	for (const off of [-4.8, -1.6, 1.6, 4.8]) dashes(g, off, 0.16, 3, 9, paintMat);
	for (const s of [-1, 1]) {
		ribbon(g, s * ROAD_W / 2, s * (ROAD_W / 2 + 1.6), 0.04, new THREE.MeshStandardMaterial({map: kerb, roughness: 0.7}), 3);
		ribbon(g, s * (ROAD_W / 2 - 0.35), s * (ROAD_W / 2 - 0.1), 0.05, paintMat, 4);
	}
	const adBand = canvasTex(1024, 64, (x, w, h) => {
		[['#e10600', 'MATH GP'], ['#111318', 'ZEYN MEDYA'], ['#1e6bff', 'YORUM YAZ'], ['#ffc800', 'HIZ = PUAN']].forEach(([c, t], i) => { x.fillStyle = c; x.fillRect((i * w) / 4, 0, w / 4, h); x.fillStyle = c === '#ffc800' ? '#111' : '#fff'; x.font = 'italic 900 40px sans-serif'; x.textAlign = 'center'; x.fillText(t, ((i + 0.5) * w) / 4, 47); });
	});
	adBand.anisotropy = aniso;
	// barriers along the run-off edge: red/white tecpro blocks under a steel catch fence
	const tecpro = canvasTex(64, 32, (x, w, h) => { x.fillStyle = '#d8231f'; x.fillRect(0, 0, w / 2, h); x.fillStyle = '#f2f2f2'; x.fillRect(w / 2, 0, w / 2, h); x.fillStyle = 'rgba(0,0,0,0.25)'; x.fillRect(0, h - 4, w, 4); });
	const fence = canvasTex(64, 64, (x, w, h) => { x.strokeStyle = 'rgba(200,205,215,0.6)'; x.lineWidth = 2; for (let i = -w; i < w * 2; i += 10) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i + h, h); x.stroke(); x.beginPath(); x.moveTo(i + h, 0); x.lineTo(i, h); x.stroke(); } });
	for (const sd of [-1, 1]) {
		wall(g, sd * (ROAD_W / 2 + 8.2), 0, 1.0, new THREE.MeshStandardMaterial({map: tecpro, roughness: 0.6}), 2);
		wall(g, sd * (ROAD_W / 2 + 8.2), 1.0, 1.9, new THREE.MeshBasicMaterial({map: adBand, color: m.night ? 0xbbbbbb : 0xffffff}), 24);
		wall(g, sd * (ROAD_W / 2 + 8.6), 1.9, 4.6, new THREE.MeshStandardMaterial({map: fence, transparent: true, alphaTest: 0.2, roughness: 0.5, metalness: 0.6}), 3);
	}
	const {p, t} = at(0);
	const chk = canvasTex(128, 32, (x) => { for (let i = 0; i < 16; i++) for (let j = 0; j < 4; j++) { x.fillStyle = (i + j) % 2 ? '#111' : '#fff'; x.fillRect(i * 8, j * 8, 8, 8); } });
	const line = new THREE.Mesh(new THREE.PlaneGeometry(ROAD_W, 2), new THREE.MeshStandardMaterial({map: chk}));
	line.position.copy(p).setY(0.06); line.rotation.x = -Math.PI / 2; line.rotation.z = Math.atan2(t.x, t.z); g.add(line);
	const steel = new THREE.MeshStandardMaterial({color: 0x1b1b22, metalness: 0.6, roughness: 0.4});
	const gantry = new THREE.Group();
	for (const s of [-1, 1]) { const post = new THREE.Mesh(new THREE.BoxGeometry(1, 11, 1), steel); post.position.set(s * (ROAD_W / 2 + 2), 5.5, 0); gantry.add(post); }
	const beam = new THREE.Mesh(new THREE.BoxGeometry(ROAD_W + 6, 2.2, 1.2), steel); beam.position.y = 11; gantry.add(beam);
	const banner = canvasTex(512, 48, (x, w) => { x.fillStyle = '#e10600'; x.fillRect(0, 0, w, 48); x.fillStyle = '#fff'; x.font = 'italic 900 34px sans-serif'; x.textAlign = 'center'; x.fillText(`MATH GP · ${m.name}`, w / 2, 36); });
	for (const z of [-0.65, 0.65]) { const b = new THREE.Mesh(new THREE.PlaneGeometry(ROAD_W + 4, 2), new THREE.MeshBasicMaterial({map: banner})); b.position.set(0, 11, z); if (z < 0) b.rotation.y = Math.PI; gantry.add(b); }
	gantry.position.copy(p); gantry.lookAt(p.clone().add(t)); g.add(gantry);
	// grandstands at the start and on a few corners
	const crowd = canvasTex(256, 128, (x, w, h) => {
		x.fillStyle = '#2b2f45'; x.fillRect(0, 0, w, h);
		const cols = ['#e10600', '#ffc800', '#1e6bff', '#ffffff', '#00d26a', '#ff7a00', '#f2c9a0'];
		for (let i = 0; i < 2200; i++) { x.fillStyle = cols[Math.floor(Math.random() * cols.length)]; x.fillRect(Math.random() * w, Math.random() * h, 3, 3); }
	}, 4, 1);
	const grey = new THREE.MeshStandardMaterial({color: 0x3a3f55}), crowdMat = new THREE.MeshStandardMaterial({map: crowd});
	for (const [u, side, len] of [[0, 1, 70], [0, -1, 70], [0.3, 1, 50], [0.55, -1, 60], [0.8, 1, 50]]) {
		const f = at(u * world.L);
		const st = new THREE.Group();
		const box = new THREE.Mesh(new THREE.BoxGeometry(len, 9, 10), [grey, grey, grey, grey, crowdMat, grey]);
		box.position.y = 4.5; box.rotation.x = -0.35; st.add(box);
		const roof = new THREE.Mesh(new THREE.BoxGeometry(len + 2, 0.6, 12), new THREE.MeshStandardMaterial({color: 0xeeeeee})); roof.position.set(0, 11, -1); st.add(roof);
		st.position.copy(f.p).addScaledVector(f.n, side * (ROAD_W / 2 + 22)); st.lookAt(f.p.x, 0, f.p.z);
		g.add(st);
	}
	// trees (instanced: cheap to draw); ad boards are printed on the barrier band
	if (m.night) {
		const pole = new THREE.MeshStandardMaterial({color: 0x30343c, metalness: 0.6, roughness: 0.4});
		const lamp = new THREE.MeshBasicMaterial({color: 0xfff6e0});
		const glowTex = canvasTex(64, 64, (x, w) => { const gr = x.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2); gr.addColorStop(0, 'rgba(255,245,220,1)'); gr.addColorStop(0.25, 'rgba(255,230,180,0.25)'); gr.addColorStop(1, 'rgba(255,230,180,0)'); x.fillStyle = gr; x.fillRect(0, 0, w, w); });
		const glow = new THREE.SpriteMaterial({map: glowTex, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true});
		const pool = new THREE.MeshBasicMaterial({map: glowTex, transparent: true, opacity: 0.22, blending: THREE.AdditiveBlending, depthWrite: false});
		for (let d = 0, k = 0; d < world.L; d += 45, k++) {
			const f = at(d), sd = k % 2 ? 1 : -1, base = f.p.clone().addScaledVector(f.n, sd * (ROAD_W / 2 + 10));
			const post = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.25, 14, 8), pole); post.position.copy(base).setY(7); g.add(post);
			const head = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.5, 0.6), lamp); head.position.copy(base).setY(14.2); head.lookAt(f.p.x, 14.2, f.p.z); g.add(head);
			const sp = new THREE.Sprite(glow); sp.scale.set(3.2, 3.2, 1); sp.position.copy(head.position); g.add(sp);
			const spot = new THREE.Mesh(new THREE.CircleGeometry(14, 24), pool); spot.rotation.x = -Math.PI / 2; spot.position.copy(f.p).addScaledVector(f.n, sd * 4).setY(0.06); g.add(spot);
		}
	}
	const r = rng(m.seed + 1), treeN = LOW ? 120 : 260;
	const trunks = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.4, 0.6, 3, 6), new THREE.MeshStandardMaterial({color: 0x5b3a1e}), treeN);
	const crowns = new THREE.InstancedMesh(new THREE.ConeGeometry(3, 7, 7), new THREE.MeshStandardMaterial({color: m.id === 'snow' ? 0xdfe9ef : m.id === 'desert' ? 0x6f8f3a : 0x2f7d32, roughness: 1}), treeN);
	const M = new THREE.Matrix4(), v = new THREE.Vector3();
	let placed = 0;
	for (let i = 0; i < treeN * 4 && placed < treeN; i++) {
		v.set((r() - 0.5) * 1100, 0, (r() - 0.5) * 900);
		let near = false;
		for (let j = 0; j < SEG; j += 25) if (world.frames[j].p.distanceTo(v) < ROAD_W + 35) { near = true; break; }
		if (near) continue;
		const s = 0.8 + r() * 0.9;
		M.makeScale(s, s, s).setPosition(v.x, 1.5 * s, v.z); trunks.setMatrixAt(placed, M);
		M.makeScale(s, s, s).setPosition(v.x, 6 * s, v.z); crowns.setMatrixAt(placed, M);
		placed++;
	}
	trunks.count = crowns.count = placed;
	g.add(trunks, crowns);
	g.traverse((o) => { if (o.isMesh) o.castShadow = !LOW; });
	trackGroup = g; scene.add(g);
	world.current = m;
	TV_SPOTS = [0.08, 0.2, 0.33, 0.47, 0.6, 0.74, 0.88].map((u) => { const f = at(u * world.L); return f.p.clone().addScaledVector(f.n, ROAD_W / 2 + 12).setY(4); });
	console.log(`[map] ${m.name}: ${Math.round(world.L)} m`);
}

// ---------- cars: a modern F1-style single seater, built from lofted sections (no downloads, team colours) ----------
const carbonTex = canvasTex(64, 64, (x, w, h) => {
	x.fillStyle = '#16171b'; x.fillRect(0, 0, w, h);
	for (let i = 0; i < w; i += 8) for (let j = 0; j < h; j += 8) { x.fillStyle = (i + j) % 16 ? '#22242a' : '#101114'; x.fillRect(i, j, 8, 4); x.fillStyle = (i + j) % 16 ? '#101114' : '#22242a'; x.fillRect(i, j + 4, 8, 4); }
}, 6, 6);
const carbon = new THREE.MeshStandardMaterial({map: carbonTex, metalness: 0.35, roughness: 0.38});
const matte = new THREE.MeshStandardMaterial({color: 0x0d0e11, metalness: 0.2, roughness: 0.6});
const chrome = new THREE.MeshStandardMaterial({color: 0x9aa0a8, metalness: 1, roughness: 0.22});

/** Lofts superellipse cross-sections along z: stations [z, halfWidth, halfHeight, centreY, flatBottom 0..1]. */
function loft(st, seg = 20, xOff = 0, expo = 2.6) {
	const pos = [], idx = [], rows = st.length;
	for (const [z, w, h, y, fb = 0.6] of st) {
		for (let i = 0; i <= seg; i++) {
			const a = (i / seg) * Math.PI * 2, c = Math.cos(a), sn = Math.sin(a);
			const px = Math.sign(c) * Math.pow(Math.abs(c), 2 / expo) * w;
			let py = Math.sign(sn) * Math.pow(Math.abs(sn), 2 / expo) * h;
			if (py < 0) py *= 1 - fb * 0.5;
			pos.push(px + xOff, y + py, z);
		}
	}
	for (let r = 0; r < rows - 1; r++) for (let i = 0; i < seg; i++) {
		const a = r * (seg + 1) + i, b = a + seg + 1;
		idx.push(a, b, a + 1, b, b + 1, a + 1);
	}
	// end caps
	for (const r of [0, rows - 1]) {
		const c0 = pos.length / 3; const [z, , , y] = st[r]; pos.push(xOff, y, z);
		for (let i = 0; i < seg; i++) { const a = r * (seg + 1) + i; r ? idx.push(c0, a, a + 1) : idx.push(c0, a + 1, a); }
	}
	const g = new THREE.BufferGeometry();
	g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
	return g;
}
/** Thin wing element: an extruded airfoil spanning x. */
function airfoil(span, chord, thick) {
	const sh = new THREE.Shape();
	sh.moveTo(0, 0); sh.bezierCurveTo(chord * 0.15, thick, chord * 0.55, thick * 0.9, chord, thick * 0.15);
	sh.lineTo(chord, 0); sh.bezierCurveTo(chord * 0.6, thick * 0.2, chord * 0.2, -thick * 0.3, 0, 0);
	const g = new THREE.ExtrudeGeometry(sh, {depth: span, bevelEnabled: false, curveSegments: 6});
	g.translate(-chord / 2, 0, -span / 2); g.rotateY(Math.PI / 2); // chord along z, leading edge forward
	return g;
}
function plate(points, depth) {
	const sh = new THREE.Shape(points.map(([a, b]) => new THREE.Vector2(a, b)));
	const g = new THREE.ExtrudeGeometry(sh, {depth, bevelEnabled: false}); g.translate(0, 0, -depth / 2); g.rotateY(-Math.PI / 2); return g;
}
function tyreSide(compound) {
	return canvasTex(256, 256, (x, w) => {
		const c = w / 2; x.fillStyle = '#121212'; x.fillRect(0, 0, w, w);
		x.strokeStyle = compound; x.lineWidth = 10; x.beginPath(); x.arc(c, c, w * 0.40, 0, Math.PI * 2); x.stroke();
		x.fillStyle = '#d9d9d9'; x.font = 'bold 22px sans-serif'; x.textAlign = 'center';
		for (const a of [0, Math.PI]) { x.save(); x.translate(c, c); x.rotate(a); x.fillText('MATH GP', 0, -w * 0.30); x.restore(); }
		x.fillStyle = '#1d1f24'; x.beginPath(); x.arc(c, c, w * 0.27, 0, Math.PI * 2); x.fill();
		x.strokeStyle = '#3a3d44'; x.lineWidth = 6; for (let i = 0; i < 10; i++) { const a = (i / 10) * Math.PI * 2; x.beginPath(); x.moveTo(c, c); x.lineTo(c + Math.cos(a) * w * 0.26, c + Math.sin(a) * w * 0.26); x.stroke(); }
		x.fillStyle = '#c9ccd2'; x.beginPath(); x.arc(c, c, w * 0.06, 0, Math.PI * 2); x.fill();
	});
}
const TYRES = ['#ff2a2a', '#ffd400', '#f2f2f2'].map((c) => new THREE.MeshStandardMaterial({map: tyreSide(c), roughness: 0.8}));
const treadMat = new THREE.MeshStandardMaterial({color: 0x161616, roughness: 0.92});
function numberTex(num, css) {
	return canvasTex(128, 128, (x, w) => { x.fillStyle = '#fff'; x.beginPath(); x.arc(w / 2, w / 2, w * 0.46, 0, Math.PI * 2); x.fill(); x.fillStyle = '#111'; x.font = 'italic 900 84px sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(String(num), w / 2, w / 2 + 4); });
}

export function makeCar(team) {
	const car = new THREE.Group();
	const paint = new THREE.MeshPhysicalMaterial({color: team.color, metalness: 0.55, roughness: 0.32, clearcoat: 1, clearcoatRoughness: 0.08});
	const accent = new THREE.MeshPhysicalMaterial({color: 0xf4f4f4, metalness: 0.3, roughness: 0.35, clearcoat: 1, clearcoatRoughness: 0.1});
	const add = (geo, mat, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.rotation.set(rx, ry, rz); m.castShadow = !LOW; car.add(m); return m; };

	// chassis: nose -> cockpit -> engine cover, one smooth body
	add(loft([[2.78, 0.07, 0.05, 0.27, 0.9], [2.45, 0.13, 0.09, 0.31], [1.9, 0.2, 0.14, 0.39], [1.25, 0.27, 0.2, 0.47], [0.65, 0.33, 0.25, 0.52],
		[0.1, 0.38, 0.29, 0.55], [-0.45, 0.4, 0.31, 0.57], [-1.05, 0.33, 0.28, 0.56], [-1.6, 0.21, 0.21, 0.5], [-2.12, 0.1, 0.12, 0.44], [-2.3, 0.05, 0.06, 0.42]], 24), paint);
	// lower chassis in carbon so the body reads like a real car, not a toy
	add(loft([[2.3, 0.12, 0.05, 0.25, 1], [1.2, 0.27, 0.07, 0.31, 1], [0.1, 0.38, 0.08, 0.31, 1], [-1.0, 0.33, 0.08, 0.31, 1], [-2.1, 0.12, 0.05, 0.33, 1]], 16), carbon);
	// cockpit opening + driver
	add(new THREE.CylinderGeometry(0.27, 0.3, 0.06, 20).scale(1, 1, 1.8), matte, 0, 0.83, 0.32);
	const helmet = add(new THREE.SphereGeometry(0.17, 20, 14), accent, 0, 0.93, 0.22);
	add(new THREE.SphereGeometry(0.172, 20, 10, -Math.PI * 0.35, Math.PI * 0.7, Math.PI * 0.32, Math.PI * 0.22), new THREE.MeshPhysicalMaterial({color: 0x111318, metalness: 0.9, roughness: 0.05, clearcoat: 1}), 0, 0.93, 0.22, 0, 0, 0);
	add(new THREE.TorusGeometry(0.171, 0.022, 6, 24), paint, 0, 0.93, 0.22, 0, Math.PI / 2, 0);
	void helmet;
	// airbox + roll hoop over the driver's head, shark fin down the engine cover
	add(loft([[0.02, 0.1, 0.13, 0.95, 0.2], [-0.35, 0.13, 0.13, 0.92], [-0.9, 0.09, 0.1, 0.83], [-1.4, 0.03, 0.05, 0.7]], 16), paint);
	add(new THREE.CircleGeometry(0.075, 16), matte, 0, 0.99, 0.025);
	add(plate([[-0.3, 0.98], [-1.95, 0.78], [-1.95, 0.6], [-0.9, 0.7]], 0.02), paint);
	// sidepods with inlets and undercut, mirrors on stalks
	for (const sd of [-1, 1]) {
		add(loft([[0.55, 0.13, 0.13, 0.58, 0.2], [0.25, 0.22, 0.17, 0.55], [-0.5, 0.22, 0.17, 0.5, 0.9], [-1.25, 0.13, 0.11, 0.42, 0.9], [-1.75, 0.04, 0.05, 0.36]], 18, sd * 0.5), paint);
		add(new THREE.PlaneGeometry(0.22, 0.2), matte, sd * 0.5, 0.6, 0.56);
		add(new THREE.BoxGeometry(0.025, 0.2, 0.9), accent, sd * 0.73, 0.55, -0.35);
		add(new THREE.CylinderGeometry(0.012, 0.012, 0.22, 6), carbon, sd * 0.42, 0.78, 0.72, 0, 0, sd * 0.9);
		add(new THREE.BoxGeometry(0.16, 0.06, 0.05), paint, sd * 0.52, 0.85, 0.72);
		// number on the nose sides
		add(new THREE.PlaneGeometry(0.22, 0.22), new THREE.MeshBasicMaterial({map: numberTex(team.num), transparent: true}), sd * 0.235, 0.47, 1.55, 0, sd * Math.PI / 2 * 0.92, 0);
	}
	// floor with edge wings, plank and diffuser
	const floorShape = new THREE.Shape([[-0.25, 1.15], [0.25, 1.15], [0.72, 0.65], [0.8, -1.7], [0.45, -2.2], [-0.45, -2.2], [-0.8, -1.7], [-0.72, 0.65]].map(([x, z]) => new THREE.Vector2(x, z)));
	const floor = new THREE.ExtrudeGeometry(floorShape, {depth: 0.03, bevelEnabled: false}); floor.rotateX(Math.PI / 2);
	add(floor, carbon, 0, 0.12, 0);
	add(new THREE.BoxGeometry(0.85, 0.22, 0.45), carbon, 0, 0.2, -2.05, -0.35);
	for (const x of [-0.25, 0, 0.25]) add(new THREE.BoxGeometry(0.015, 0.2, 0.42), carbon, x, 0.22, -2.05, -0.35);
	// front wing: main plane + two flaps, endplates, nose pylons
	add(airfoil(1.86, 0.32, 0.05), carbon, 0, 0.1, 2.72);
	add(airfoil(1.7, 0.22, 0.035), paint, 0, 0.16, 2.56, -0.25);
	add(airfoil(1.6, 0.17, 0.03), accent, 0, 0.23, 2.45, -0.45);
	for (const sd of [-1, 1]) add(plate([[2.95, 0.07], [2.4, 0.07], [2.35, 0.3], [2.8, 0.26]], 0.02), carbon, sd * 0.94, 0, 0);
	for (const sd of [-1, 1]) add(new THREE.BoxGeometry(0.02, 0.15, 0.25), carbon, sd * 0.06, 0.2, 2.6);
	// rear wing: main plane, DRS flap, endplates, beam wing, swan-neck pylon, rain light
	add(airfoil(1.0, 0.34, 0.05), carbon, 0, 0.88, -2.42);
	add(airfoil(0.98, 0.24, 0.035), paint, 0, 1.0, -2.3, -0.5);
	for (const sd of [-1, 1]) add(plate([[-2.15, 0.48], [-2.62, 0.48], [-2.62, 1.08], [-2.2, 1.12], [-2.12, 0.9]], 0.025), paint, sd * 0.51, 0, 0);
	add(airfoil(0.95, 0.2, 0.03), carbon, 0, 0.46, -2.36);
	add(new THREE.BoxGeometry(0.03, 0.42, 0.12), carbon, 0, 0.68, -2.2);
	const rain = add(new THREE.BoxGeometry(0.1, 0.05, 0.02), new THREE.MeshStandardMaterial({color: 0xff1010, emissive: 0xff1010, emissiveIntensity: 1.5}), 0, 0.38, -2.31);
	// halo: titanium hoop + centre strut
	const haloCurve = new THREE.CatmullRomCurve3([[-0.33, 0.8, -0.12], [-0.33, 0.97, 0.2], [-0.2, 1.02, 0.48], [0, 1.03, 0.56], [0.2, 1.02, 0.48], [0.33, 0.97, 0.2], [0.33, 0.8, -0.12]].map((a) => new THREE.Vector3(...a)));
	add(new THREE.TubeGeometry(haloCurve, 40, 0.032, 8), matte);
	add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([new THREE.Vector3(0, 1.03, 0.56), new THREE.Vector3(0, 0.92, 0.75), new THREE.Vector3(0, 0.75, 0.86)]), 12, 0.028, 8), matte);
	// suspension arms
	const arm = (a, b) => { const v = new THREE.Vector3(...b).sub(new THREE.Vector3(...a)); const m = add(new THREE.CylinderGeometry(0.014, 0.014, v.length(), 6), carbon, ...a.map((q, i) => q + v.getComponent(i) / 2)); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.normalize()); };
	for (const sd of [-1, 1]) {
		arm([sd * 0.2, 0.5, 2.15], [sd * 0.76, 0.42, 1.95]); arm([sd * 0.2, 0.32, 1.75], [sd * 0.76, 0.26, 1.95]); arm([sd * 0.2, 0.42, 1.55], [sd * 0.76, 0.3, 1.95]);
		arm([sd * 0.18, 0.55, -1.35], [sd * 0.74, 0.46, -1.6]); arm([sd * 0.18, 0.3, -1.8], [sd * 0.74, 0.24, -1.6]);
	}
	// wheels: 18-inch rims, low-profile tyres with compound sidewalls; the spin group turns, the outer group steers
	car.userData.wheels = [];
	const compound = TYRES[team.num % 3];
	for (const [x, z, r, wdt] of [[-0.8, 1.95, 0.36, 0.3], [0.8, 1.95, 0.36, 0.3], [-0.8, -1.6, 0.36, 0.4], [0.8, -1.6, 0.36, 0.4]]) {
		const spin = new THREE.Group();
		const geo = new THREE.CylinderGeometry(r, r, wdt, 32, 1);
		const t = new THREE.Mesh(geo, [treadMat, compound, compound]); t.rotation.z = Math.PI / 2; t.castShadow = !LOW;
		const lip = new THREE.Mesh(new THREE.TorusGeometry(r - 0.015, 0.02, 6, 32), treadMat); lip.rotation.y = Math.PI / 2;
		const lip2 = lip.clone(); lip.position.x = wdt / 2 - 0.01; lip2.position.x = -wdt / 2 + 0.01;
		spin.add(t, lip, lip2);
		const w = new THREE.Group(); w.add(spin); w.position.set(x, r, z); car.add(w); car.userData.wheels.push(spin);
		// wheel covers / brake ducts
		add(new THREE.CylinderGeometry(0.1, 0.1, 0.08, 16), carbon, x - Math.sign(x) * (wdt / 2 + 0.04), r, z, 0, 0, Math.PI / 2);
	}
	const flame = new THREE.Mesh(new THREE.ConeGeometry(0.12, 1.1, 12, 1, true), new THREE.MeshBasicMaterial({color: 0x6fd0ff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false}));
	flame.rotation.x = -Math.PI / 2; flame.position.set(0, 0.42, -2.9); car.add(flame); car.userData.flame = flame;
	car.userData.rain = rain;
	scene.add(car);
	return car;
}
export function tagSprite() {
	const c = document.createElement('canvas'); c.width = 512; c.height = 96;
	const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
	const s = new THREE.Sprite(new THREE.SpriteMaterial({map: t, transparent: true, depthTest: false}));
	s.scale.set(4.2, 0.8, 1); s.visible = false; scene.add(s);
	s.userData.draw = (text, color) => {
		const x = c.getContext('2d'); x.clearRect(0, 0, 512, 96);
		x.font = '900 52px sans-serif'; const w = Math.min(500, x.measureText(text).width + 40);
		x.fillStyle = color; x.beginPath(); x.roundRect(256 - w / 2, 10, w, 76, 38); x.fill();
		x.fillStyle = '#111'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(text, 256, 50); t.needsUpdate = true;
	};
	return s;
}

// ---------- camera: same call shape as the map version (centre, bearing, pitch, zoom) ----------
export function placeCamera(pos, bearing, pitch, zoom) {
	const d = 11 * Math.pow(2, 19.8 - zoom);
	const b = (bearing * Math.PI) / 180, p = (pitch * Math.PI) / 180;
	const fwd = new THREE.Vector3(Math.sin(b), 0, -Math.cos(b));
	camera.position.copy(pos).addScaledVector(fwd, -d * Math.sin(p)).setY(Math.max(1.6, d * Math.cos(p)));
	camera.lookAt(pos.x, 1, pos.z);
	sun.position.copy(pos).add(new THREE.Vector3(60, 140, 40)); sun.target.position.copy(pos);
}
export function repaint() { renderer.render(scene, camera); }

// ---------- classic TV camera: lerp toward a wanted position and look target ----------
let lookAt = null;
export function aim(want, look, k, fov, dt) {
	camera.position.lerp(want, k);
	lookAt = k >= 1 || !lookAt ? look.clone() : lookAt.lerp(look, k);
	camera.lookAt(lookAt);
	camera.fov += (fov - camera.fov) * Math.min(1, dt * 4);
	camera.updateProjectionMatrix();
	sun.position.copy(look).add(new THREE.Vector3(60, 140, 40)); sun.target.position.copy(look);
}
export let TV_SPOTS = [];
