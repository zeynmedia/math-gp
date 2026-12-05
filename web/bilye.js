// Bilye Yarışı: every TikTok LIVE viewer who comments drops a marble with their profile photo into a physics course.
// First marble over the finish line wins. Likes push your marble, a gift makes it giant, a follow turns it gold.
// Physics: Matter.js 0.20 (MIT). The course follows the geometry rules that brepre109/marble-machine (MIT) found by
// testing: ramps of 12°+ slope 330px apart with a gap at the low end, bumpers only inside pin fields, bladed wheels
// driven by a constraint plus a fixed angular velocity.
// Events come from stream/pc.py through window.ttEvent; window.chatMessage keeps YouTube chat working.
const {Engine, Bodies, Body, Composite, Events, Constraint, Vector} = Matter;
const params = new URLSearchParams(location.search);
const W = 1080, VH = 1920, TAU = Math.PI * 2;
const LOBBY_S = Number(params.get('lobby') || 20), RESULT_S = 10, MAX_RACE_S = 120, AFTER_WIN_S = 8;
const MAX_IN = 70, HOUSE_MIN = 6, R = 34, CAP = 20;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const rand = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

const events = [];
function emit(kind, data = {}) { events.push({kind, at: Date.now(), ...data}); if (events.length > 50) events.shift(); }
window.drainEvents = () => events.splice(0);

// ---------------------------------------------------------------- course
const engine = Engine.create();
engine.gravity.y = 1; engine.positionIterations = 8; engine.velocityIterations = 6;
const world = engine.world;
const art = {walls: [], pegs: [], bumpers: [], wheels: []};
const mechs = [];
function wall(x1, y1, x2, y2, w = 18, draw = true) {
	const len = Math.hypot(x2 - x1, y2 - y1), a = Math.atan2(y2 - y1, x2 - x1);
	const b = Bodies.rectangle((x1 + x2) / 2, (y1 + y2) / 2, len, w, {isStatic: true, angle: a, friction: 0.01, restitution: 0.2, chamfer: {radius: w / 2 - 1}});
	Composite.add(world, b);
	if (draw) art.walls.push({x1, y1, x2, y2, w});
	return b;
}
function peg(x, y, r = 13) { Composite.add(world, Bodies.circle(x, y, r, {isStatic: true, restitution: 0.5, friction: 0.02})); art.pegs.push({x, y, r}); }
function bumper(x, y, r = 34, power = 12) {
	const b = Bodies.circle(x, y, r, {isStatic: true, restitution: 0.4, friction: 0.01});
	b.plugin.bump = power; const a = {x, y, r, lit: 0}; b.plugin.art = a;
	Composite.add(world, b); art.bumpers.push(a);
}
function pinField(y0, rows, bumpers) {
	for (let r = 0; r < rows; r++) {
		const odd = r % 2, y = y0 + r * 110;
		for (let x = odd ? 60 : 120; x <= (odd ? 1020 : 960); x += 120) {   // odd rows reach the walls: no free lane down the side
			if (bumpers.some(([bx, by]) => Math.hypot(bx - x, by - y) < 90)) continue;
			peg(x, y);
		}
	}
	for (const [x, y] of bumpers) bumper(x, y);
	return y0 + (rows - 1) * 110;
}
function wheel(x, y, r, blades, speed) {
	const parts = [];
	for (let i = 0; i < blades; i++) {
		const a = (i / blades) * TAU;
		parts.push(Bodies.rectangle(x + Math.cos(a) * r * 0.5, y + Math.sin(a) * r * 0.5, r, 18, {angle: a, chamfer: {radius: 5}}));
	}
	parts.push(Bodies.circle(x, y, 30));
	const body = Body.create({parts, friction: 0.05, frictionAir: 0, restitution: 0.1});
	Body.setMass(body, 160); Body.setInertia(body, 8e5);
	Composite.add(world, body);
	Composite.add(world, Constraint.create({bodyA: body, pointB: {x, y}, length: 0, stiffness: 1, damping: 0.4}));
	mechs.push(() => { Body.setAngularVelocity(body, speed); const d = Vector.sub({x, y}, body.position); if (Vector.magnitude(d) > 1) Body.translate(body, d); });
	art.wheels.push({x, y, r, blades, body});
}

const BIN_TOP = -60, GATE_Y = 420;
let y = 0;
const END_GUESS = 12000;
wall(-20, -900, -20, END_GUESS, 40); wall(W + 20, -900, W + 20, END_GUESS, 40);
let gate = wall(0, GATE_Y, W, GATE_Y, 22, false);
y = pinField(560, 9, [[300, 780], [780, 780], [540, 1110]]);              // plinko under the start gate
const SLOPE = Math.tan((13 * Math.PI) / 180);
for (let set = 0; set < 2; set++) {
	const ZIG0 = y + 200;
	for (let i = 0; i < 5; i++) {                                          // switchback ramps
		const yy = ZIG0 + i * 340, drop = (W - 190) * SLOPE, left = (i + set) % 2 === 0;
		if (left) wall(0, yy, W - 190, yy + drop); else wall(W, yy, 190, yy + drop);
		y = yy + drop;
	}
	const WHEEL_Y = y + 340, sp = set ? -0.03 : 0.035;                    // three paddle wheels
	wheel(210, WHEEL_Y, 125, 4, sp); wheel(540, WHEEL_Y + 40, 125, 4, -sp); wheel(870, WHEEL_Y, 125, 4, sp);
	y = pinField(WHEEL_Y + 320, 8, set ? [[360, WHEEL_Y + 650], [720, WHEEL_Y + 650]] : [[240, WHEEL_Y + 540], [840, WHEEL_Y + 540], [540, WHEEL_Y + 760]]);
}
const FIN = y + 260, FLOOR = FIN + 330;
wall(0, FLOOR, W, FLOOR, 40);
const CAM_MAX = FLOOR + 80 - VH;

// bumper kicks + hit sparks
const parts = [];
function burst(x, y, c, n) { for (let k = 0; k < n; k++) { const a = rand(0, TAU), s = rand(2, 6); parts.push({x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 1.5, life: rand(18, 36), c}); } }
Events.on(engine, 'collisionStart', (ev) => {
	for (const {bodyA, bodyB} of ev.pairs) {
		const m = bodyA.plugin.marble ? bodyA : bodyB.plugin.marble ? bodyB : null;
		if (!m) continue;
		const other = m === bodyA ? bodyB : bodyA;
		if (other.plugin.bump) {
			Body.setVelocity(m, Vector.mult(Vector.normalise(Vector.sub(m.position, other.position)), other.plugin.bump));
			other.plugin.art.lit = 12; burst(m.position.x, m.position.y, '#ff7aa2', 8);
		}
	}
});

// ---------------------------------------------------------------- players and marbles
const COLORS = ['#e5484d', '#3e8cff', '#2fbf71', '#ff9f1a', '#a463f2', '#12b3c9', '#f25ca8', '#8bc34a'];
const HOUSE_NAMES = ['Kırmızı', 'Mavi', 'Yeşil', 'Turuncu', 'Mor', 'Turkuaz', 'Pembe', 'Fıstık'];
const players = new Map();   // name -> {avatar, img, gold, lastRound, wins}
let marbles = [];            // {name, house, color, body, finished, place, stuck, bigUntil}
let phase = 'lobby', phaseEnds = Date.now() + LOBBY_S * 1000, round = 1, raceStart = 0, firstFinish = 0, finishers = [];
let camY = GATE_Y - 1180, leaderName = null;

function player(name, avatar) {
	let p = players.get(name);
	if (!p) { p = {avatar: '', img: null, gold: false, lastRound: 0, wins: 0}; players.set(name, p); }
	if (avatar && avatar !== p.avatar) { p.avatar = avatar; p.img = new Image(); p.img.referrerPolicy = 'no-referrer'; p.img.src = avatar; }
	return p;
}
function avHtml(name) {
	const p = players.get(name), ini = esc((name || '?').replace(/^@/, '').slice(0, 1).toUpperCase());
	return p?.avatar ? `<img class="av" src="${esc(p.avatar)}" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=&quot;av&quot;>${ini}</span>'">` : `<span class="av" style="background:${colorOf(name)}">${ini}</span>`;
}
function colorOf(name) { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0; return COLORS[h % COLORS.length]; }
const marbleOf = (name) => marbles.find((m) => m.name === name);

function addMarble(name, house = false) {
	if (marbleOf(name) || marbles.filter((m) => !m.house).length >= MAX_IN) return null;
	if (!house) { const h = marbles.find((m) => m.house); if (h) removeMarble(h); }   // a real player takes a house marble's place
	const inLobby = phase === 'lobby';
	const x = rand(80, W - 80), yy = inLobby ? rand(BIN_TOP + 60, GATE_Y - 60) : rand(BIN_TOP, 200);
	const body = Bodies.circle(x, yy, R, {restitution: 0.3, friction: 0.004, frictionStatic: 0.006, frictionAir: 0.002, density: 0.006, slop: 0.02});
	body.plugin.marble = true;
	Composite.add(world, body);
	const m = {name, house, color: colorOf(name), body, finished: false, place: 0, stuck: 0, bigUntil: 0};
	marbles.push(m);
	return m;
}
function removeMarble(m) { Composite.remove(world, m.body); marbles = marbles.filter((x) => x !== m); }
function fillHouse() {
	const humans = marbles.filter((m) => !m.house).length;
	for (let i = 0; marbles.length < HOUSE_MIN && i < HOUSE_NAMES.length; i++) {
		if (humans >= HOUSE_MIN) break;
		addMarble('🤖 ' + HOUSE_NAMES[i], true);
	}
}

// ---------------------------------------------------------------- TikTok events
window.ttEvent = (e) => {
	const name = String(e.name || e.id || 'izleyici');
	const p = player(name, e.avatar);
	p.lastRound = round;
	let m = marbleOf(name);
	if (e.type === 'comment' || e.type === 'share' || (e.type === 'like' && !m)) {
		if (!m) {
			m = addMarble(name);
			if (m) { if (p.gold) m.gold = true; toast(name, phase === 'lobby' ? 'bilyen hazır! 🟢' : 'bilyen düştü! 🟢'); emit('mr_join', {user: name}); }
		} else if (e.type === 'comment' && phase === 'race') boost(m, 6);
	}
	if (!m) return;
	if (e.type === 'like') boost(m, Math.min(10, 3 + (e.count || 1) * 0.5));
	if (e.type === 'follow') {
		p.gold = true; m.gold = true; boost(m, 12);
		spotlight(name, 'TAKİP ETTİ!', 'bilyesi ALTIN oldu 🥇');
		emit('mr_follow', {user: name});
	}
	if (e.type === 'gift') {
		const coins = Math.max(1, e.diamonds || 1);
		grow(m, coins >= 30 ? 2.2 : coins >= 5 ? 1.8 : 1.5, coins >= 30 ? 25000 : 15000);
		spotlight(name, `${esc((e.gift || 'HEDİYE').toLocaleUpperCase('tr'))} ATTI!`, 'bilyesi DEV oldu 💥');
		emit('mr_gift', {user: name, gift: e.gift || 'hediye'});
	}
};
window.chatMessage = (user, text) => window.ttEvent({type: 'comment', name: user, text});
window.loadBoard = () => {}; window.exportBoard = () => null;

function boost(m, power) {
	if (phase !== 'race' || m.finished) return;
	const b = m.body;
	Body.setVelocity(b, {x: b.velocity.x + rand(-2, 2), y: Math.max(b.velocity.y, 0) + power * 0.6});
	burst(b.position.x, b.position.y, '#ff4d6d', 5);
}
function grow(m, s, ms) {
	const cur = m.body.circleRadius / R;
	if (cur < s) Body.scale(m.body, s / cur, s / cur);
	m.bigUntil = Date.now() + ms;
}

// ---------------------------------------------------------------- HUD
function toast(name, text) {
	const box = $('toasts'), d = document.createElement('div');
	d.className = 't'; d.innerHTML = `${avHtml(name)}<span>${esc(name.slice(0, 18))} ${text}</span>`;
	box.prepend(d); while (box.children.length > 2) box.lastChild.remove();
	setTimeout(() => d.classList.add('out'), 2600); setTimeout(() => d.remove(), 3000);
}
let spotTimer = 0;
function spotlight(name, title, sub) {
	const s = $('spot');
	s.innerHTML = `${avHtml(name)}<h2>${esc(name.slice(0, 20))}<br>${title}</h2><p>${sub}</p>`;
	s.classList.remove('show'); void s.offsetWidth; s.classList.add('show');
	clearTimeout(spotTimer); spotTimer = setTimeout(() => s.classList.remove('show'), 3500);
}
let lastLeadHtml = '';
function hud() {
	const left = Math.max(0, Math.ceil((phaseEnds - Date.now()) / 1000));
	const humans = marbles.filter((m) => !m.house).length;
	$('status').textContent = phase === 'lobby'
		? `YARIŞ ${left} sn'de BAŞLIYOR · ${humans} oyuncu`
		: phase === 'race' ? '❤️ beğen = HIZLAN · ➕ takip = ALTIN · 🌹 = DEV BİLYE' : 'YENİ YARIŞ GELİYOR…';
	const lead = $('lead');
	if (phase === 'race' && leaderName) {
		const html = `${avHtml(leaderName)}<div><small>LİDER</small><div class="nm">${esc(leaderName.slice(0, 20))}</div></div>`;
		if (html !== lastLeadHtml) { lead.innerHTML = html; lastLeadHtml = html; }
		lead.classList.add('on');
	} else { lead.classList.remove('on'); lastLeadHtml = ''; }
}

// ---------------------------------------------------------------- phases
function startRace() {
	phase = 'race'; raceStart = Date.now(); firstFinish = 0; finishers = [];
	Composite.remove(world, gate);
	for (const m of marbles) Body.setVelocity(m.body, {x: rand(-1, 1), y: 2});
	emit('mr_go', {n: marbles.filter((m) => !m.house).length});
}
function endRace() {
	phase = 'result'; phaseEnds = Date.now() + RESULT_S * 1000;
	const order = finishers.length ? finishers : [...marbles].sort((a, b) => b.body.position.y - a.body.position.y);
	const top = order.slice(0, 3);
	const w = $('win');
	if (top.length) {
		const [first, ...rest] = top;
		if (!first.house) { const p = players.get(first.name); if (p) p.wins++; }
		const crowns = players.get(first.name)?.wins > 1 ? ` · 👑${players.get(first.name).wins}` : '';
		w.innerHTML = `<h3>🏁 KAZANAN</h3><div class="first">${avHtml(first.name)}</div><h1>${esc(first.name.slice(0, 22))}${crowns}</h1>
			<div class="rest">${rest.map((m, i) => `<div>${avHtml(m.name)}<span>${i + 2}. ${esc(m.name.slice(0, 14))}</span></div>`).join('')}</div>
			<div class="next">Yorum yaz, sonraki yarışta SEN ol!</div>`;
		w.classList.add('show');
		confetti();
		emit('mr_win', {user: first.name, house: first.house});
	}
}
function newLobby() {
	$('win').classList.remove('show');
	for (const m of [...marbles]) removeMarble(m);
	round++;
	phase = 'lobby'; phaseEnds = Date.now() + LOBBY_S * 1000; leaderName = null;
	gate = wall(0, GATE_Y, W, GATE_Y, 22, false);
	for (const [name, p] of players) if (round - p.lastRound <= 2) { const m = addMarble(name); if (m && p.gold) m.gold = true; }
	fillHouse();
	emit('mr_lobby', {n: round});
}

// ---------------------------------------------------------------- simulation
let lastLeadEmit = 0;
function step() {
	for (const f of mechs) f();
	Engine.update(engine, 1000 / 60);
	const now = Date.now();
	for (const m of marbles) {
		const b = m.body, v = Math.hypot(b.velocity.x, b.velocity.y);
		if (v > CAP) Body.setVelocity(b, {x: (b.velocity.x / v) * CAP, y: (b.velocity.y / v) * CAP});
		if (m.bigUntil && now > m.bigUntil) { const s = R / b.circleRadius; Body.scale(b, s, s); m.bigUntil = 0; }
		if (phase === 'race' && !m.finished) {
			if (v < 0.4) { if (++m.stuck > 90) { m.stuck = 0; Body.setVelocity(b, {x: rand(-6, 6), y: -5}); } } else m.stuck = 0;
			if (b.position.y > FIN) {
				m.finished = true; m.place = finishers.push(m);
				burst(b.position.x, FIN, '#ffc400', 30);
				if (m.place === 1) { firstFinish = now; emit('mr_first', {user: m.name, house: m.house}); }
			}
		}
		if (b.position.y > FLOOR + 200 || b.position.x < -100 || b.position.x > W + 100) Body.setPosition(b, {x: rand(100, W - 100), y: FIN + 100});
	}
	for (let i = parts.length - 1; i >= 0; i--) { const p = parts[i]; p.x += p.vx; p.y += p.vy; p.vy += 0.25; if (--p.life <= 0) parts.splice(i, 1); }
	for (const a of art.bumpers) if (a.lit > 0) a.lit--;
}
function tick() {
	const now = Date.now();
	if (phase === 'lobby' && now >= phaseEnds) startRace();
	else if (phase === 'race') {
		const running = marbles.filter((m) => !m.finished);
		if ((firstFinish && (now - firstFinish > AFTER_WIN_S * 1000 || finishers.length >= 3)) || now - raceStart > MAX_RACE_S * 1000 || !running.length) endRace();
		const lead = running.sort((a, b) => b.body.position.y - a.body.position.y)[0];
		const ln = finishers[0]?.name || lead?.name || null;
		if (ln && ln !== leaderName) {
			leaderName = ln;
			const m = marbleOf(ln);
			if (m && !m.house && now - lastLeadEmit > 8000) { lastLeadEmit = now; emit('mr_lead', {user: ln}); }
		}
	} else if (phase === 'result' && now >= phaseEnds) newLobby();
	hud();
}

// ---------------------------------------------------------------- drawing
const cv = $('cv'), ctx = cv.getContext('2d');
function updateCam() {
	let target;
	if (phase === 'lobby') target = GATE_Y - 1180;   // the pile sits below the banner and the spotlight
	else if (phase === 'race') {
		const lead = finishers.length ? null : marbles.filter((m) => !m.finished).sort((a, b) => b.body.position.y - a.body.position.y)[0];
		target = lead ? lead.body.position.y - 1050 : FIN - 1100;
	} else target = camY;
	camY += (clamp(target, GATE_Y - 1180, CAM_MAX) - camY) * 0.07;
}
function line(x1, y1, x2, y2, w, c) { ctx.strokeStyle = c; ctx.lineWidth = w; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); }
function drawMarble(m) {
	const {x, y} = m.body.position, r = m.body.circleRadius, p = players.get(m.name);
	ctx.save();
	ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.closePath();
	if (p?.img?.complete && p.img.naturalWidth) { ctx.save(); ctx.clip(); ctx.drawImage(p.img, x - r, y - r, 2 * r, 2 * r); ctx.restore(); }
	else {
		const g = ctx.createRadialGradient(x - r * 0.35, y - r * 0.35, r * 0.1, x, y, r);
		g.addColorStop(0, '#fff'); g.addColorStop(0.25, m.color); g.addColorStop(1, '#00000088');
		ctx.fillStyle = m.color; ctx.fill(); ctx.fillStyle = g; ctx.fill();
		if (!m.house) { ctx.fillStyle = '#fff'; ctx.font = `900 ${Math.round(r * 1.05)}px Montserrat`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(m.name.replace(/^@/, '').slice(0, 1).toUpperCase(), x, y + 2); }
	}
	ctx.lineWidth = m.gold ? 8 : 4; ctx.strokeStyle = m.gold ? '#ffc400' : m.house ? 'rgba(255,255,255,.45)' : '#fff';
	ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.stroke();
	ctx.restore();
}
function label(m, big) {
	const {x, y} = m.body.position, r = m.body.circleRadius;
	const t = m.name.slice(0, 14);
	ctx.font = `900 ${big ? 30 : 24}px Montserrat`; ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
	const w = ctx.measureText(t).width + 20;
	ctx.fillStyle = big ? '#ffc400' : 'rgba(16,16,20,.8)';
	ctx.beginPath(); ctx.roundRect(x - w / 2, y - r - (big ? 48 : 40), w, big ? 40 : 34, 10); ctx.fill();
	ctx.fillStyle = big ? '#101014' : '#fff'; ctx.fillText(t, x, y - r - (big ? 18 : 15));
}
function draw() {
	ctx.setTransform(1, 0, 0, 1, 0, 0);
	const g = ctx.createLinearGradient(0, 0, 0, VH); g.addColorStop(0, '#141a33'); g.addColorStop(1, '#0b0e1c');
	ctx.fillStyle = g; ctx.fillRect(0, 0, W, VH);
	ctx.setTransform(1, 0, 0, 1, 0, -camY);
	const top = camY - 100, bot = camY + VH + 100;
	// back grid
	ctx.strokeStyle = 'rgba(255,255,255,.04)'; ctx.lineWidth = 2;
	for (let gy = Math.floor(top / 120) * 120; gy < bot; gy += 120) { ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke(); }
	// start bin and gate
	if (BIN_TOP - 200 < bot) {
		ctx.fillStyle = 'rgba(255,255,255,.05)'; ctx.fillRect(0, BIN_TOP - 200, W, GATE_Y - BIN_TOP + 200);
		ctx.fillStyle = 'rgba(255,255,255,.35)'; ctx.font = '900 54px Montserrat'; ctx.textAlign = 'center'; ctx.fillText('BAŞLANGIÇ', W / 2, BIN_TOP - 110);
		if (phase === 'lobby') { line(0, GATE_Y, W, GATE_Y, 22, '#e5484d'); for (let x = 30; x < W; x += 120) line(x, GATE_Y, x + 50, GATE_Y, 22, '#fff'); }
	}
	// finish line
	if (FIN > top && FIN < bot) {
		for (let x = 0, k = 0; x < W; x += 40, k++) for (let j = 0; j < 2; j++) { ctx.fillStyle = (k + j) % 2 ? '#fff' : '#111'; ctx.fillRect(x, FIN - 20 + j * 20, 40, 20); }
		ctx.fillStyle = '#ffc400'; ctx.font = '900 64px Montserrat'; ctx.textAlign = 'center'; ctx.fillText('🏁 BİTİŞ', W / 2, FIN - 50);
	}
	// walls, pegs, bumpers, wheels
	for (const a of art.walls) if (Math.max(a.y1, a.y2) > top && Math.min(a.y1, a.y2) < bot) { line(a.x1, a.y1, a.x2, a.y2, a.w + 6, '#2a1d10'); line(a.x1, a.y1, a.x2, a.y2, a.w, '#d39555'); line(a.x1, a.y1 - 3, a.x2, a.y2 - 3, Math.max(2, a.w - 12), 'rgba(255,230,190,.35)'); }
	for (const p of art.pegs) if (p.y > top && p.y < bot) { ctx.fillStyle = '#8fa4d6'; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, TAU); ctx.fill(); ctx.fillStyle = 'rgba(255,255,255,.4)'; ctx.beginPath(); ctx.arc(p.x - 4, p.y - 4, p.r * 0.4, 0, TAU); ctx.fill(); }
	for (const a of art.bumpers) if (a.y > top && a.y < bot) {
		ctx.fillStyle = a.lit ? '#fff' : '#ff5c84'; ctx.beginPath(); ctx.arc(a.x, a.y, a.r + (a.lit ? 4 : 0), 0, TAU); ctx.fill();
		ctx.strokeStyle = '#ffc400'; ctx.lineWidth = 6; ctx.beginPath(); ctx.arc(a.x, a.y, a.r - 9, 0, TAU); ctx.stroke();
	}
	for (const wh of art.wheels) if (wh.y + wh.r > top && wh.y - wh.r < bot) {
		ctx.save(); ctx.translate(wh.body.position.x, wh.body.position.y); ctx.rotate(wh.body.angle);
		for (let i = 0; i < wh.blades; i++) { const a = (i / wh.blades) * TAU; line(0, 0, Math.cos(a) * wh.r, Math.sin(a) * wh.r, 18, '#5fd0ff'); }
		ctx.fillStyle = '#20263f'; ctx.beginPath(); ctx.arc(0, 0, 30, 0, TAU); ctx.fill(); ctx.strokeStyle = '#5fd0ff'; ctx.lineWidth = 6; ctx.stroke();
		ctx.restore();
	}
	// marbles: house first, then players; labels for the top 5 and the gold/giant ones
	const vis = marbles.filter((m) => m.body.position.y > top && m.body.position.y < bot);
	vis.sort((a, b) => (a.house === b.house ? 0 : a.house ? -1 : 1));
	for (const m of vis) drawMarble(m);
	const ranked = phase === 'lobby' ? [] : [...finishers, ...marbles.filter((m) => !m.finished).sort((a, b) => b.body.position.y - a.body.position.y)];
	const labelled = new Set(ranked.slice(0, 5));
	for (const m of vis) if (!m.house && (labelled.has(m) || m.gold || m.bigUntil || phase === 'lobby')) label(m, ranked[0] === m);
	for (const p of parts) if (p.y > top && p.y < bot) { ctx.globalAlpha = clamp(p.life / 30, 0, 1); ctx.fillStyle = p.c; ctx.fillRect(p.x - 3, p.y - 3, 6, 6); }
	ctx.globalAlpha = 1;
}

function confetti() {
	const c = $('confetti'), x = c.getContext('2d');
	const cols = ['#ffc400', '#e5484d', '#3e8cff', '#2fbf71', '#ffffff'];
	const bits = Array.from({length: 220}, () => ({x: Math.random() * 1080, y: -Math.random() * 600, vx: (Math.random() - 0.5) * 4, vy: 4 + Math.random() * 6, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.3, c: cols[Math.floor(Math.random() * cols.length)], s: 10 + Math.random() * 14}));
	const t0 = performance.now();
	(function stepC(now) {
		x.clearRect(0, 0, 1080, 1920);
		for (const b of bits) { b.x += b.vx; b.y += b.vy; b.r += b.vr; x.save(); x.translate(b.x, b.y); x.rotate(b.r); x.fillStyle = b.c; x.fillRect(-b.s / 2, -b.s / 4, b.s, b.s / 2); x.restore(); }
		if (now - t0 < 6000) requestAnimationFrame(stepC); else x.clearRect(0, 0, 1080, 1920);
	})(t0);
}

// ---------------------------------------------------------------- loop
let last = performance.now(), acc = 0, frames = 0;
setInterval(() => { window.fps = frames / 5; frames = 0; }, 5000);
function frame(now) {
	requestAnimationFrame(frame); frames++;
	acc += Math.min(50, now - last); last = now;
	let n = 0;
	while (acc >= 1000 / 60 && n < 4) { step(); acc -= 1000 / 60; n++; }
	if (n === 4) acc = 0;
	updateCam(); draw();
}
const stage = $('stage');
function fit() { stage.style.transform = `translate(-50%, -50%) scale(${Math.min(innerWidth / 1080, innerHeight / 1920)})`; }
addEventListener('resize', fit); fit();
fillHouse();
setInterval(tick, 200);
setInterval(() => { if (phase !== 'result') emit('mr_cta'); }, 45000);
requestAnimationFrame(frame);
emit('mr_lobby', {n: round});
window.mrState = () => ({phase, secs: raceStart ? Math.round((Date.now() - raceStart) / 1000) : 0, finished: finishers.length, n: marbles.length});
window.gameReady = true;

// ?demo=1: fake viewers for local screenshots only (never on the live stream)
if (params.get('demo')) {
	const names = ['ahmet_34', 'zeynep.06', 'kral35', 'elif', 'mert_16', 'bursalı', 'ece07', 'deniz', 'can.10', 'aslı', 'efe', 'burak_61', 'seda', 'onur', 'yağmur', 'kaan'];
	names.forEach((n, i) => setTimeout(() => window.ttEvent({type: 'comment', name: n, text: 'selam'}), 200 + i * 120));
	setInterval(() => window.ttEvent({type: 'like', name: names[Math.floor(Math.random() * names.length)], count: 4}), 400);
	setTimeout(() => window.ttEvent({type: 'follow', name: 'zeynep.06'}), 3000);
	setTimeout(() => window.ttEvent({type: 'gift', name: 'kral35', gift: 'Gül', diamonds: 1}), Number(params.get('giftAt') || 9000));
}
