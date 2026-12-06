// YUTARIM: a fast cell-eating arena for TikTok LIVE. Every viewer who comments gets a cell with their profile photo.
// Cells play themselves (hunt smaller cells, split onto prey, flee bigger ones, graze). Viewers grow their cell by
// spamming: every comment and like feeds it, a follow gives mass and a gold rim, a gift gives a lot of mass and a split
// attack. Each comment/like also swings the camera to that viewer for a moment.
// Green spiky cells pop anything big into many pieces; feed one with ejected mass and it fires a new one.
// Pieces merge back quickly. Timed games; the winner stays pinned on the scoreboard during the next game.
// The camera follows one player up close (joiners first, then whoever just ate, then the leader).
// Events come from stream/pc.py through window.ttEvent; window.chatMessage keeps YouTube chat working.
const params = new URLSearchParams(location.search);
const WORLD = 3200, VW = 1080, VH = 1920, CX = 540, CY = 1080;
const ROUND_S = Number(params.get('round') || 420), RESULT_S = 10;
// the game ends when one cell gets this big (or holds most of the arena, or time runs out): it turns into a black hole
// a cell this big covers the whole arena (radius ~ 45% of it): then it turns into a black hole and collapses
const HOLE_MASS = Number(params.get('hole') || 21000), HOLE_MS = 8000, COLLAPSE_MS = 1400;
const START_MASS = 45, MAX_MASS = 26000, PELLETS = 900, VIRUSES = 18, VIRUS_MASS = 100, MAX_PIECES = 20;
const HOST = (params.get('host') || 'evora.gp').replace(/^@/, '');   // the streamer's own cell is always in the arena
const TAU = Math.PI * 2;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const rand = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const radius = (m) => Math.sqrt(m) * 10;
const speedOf = (m) => clamp(900 * Math.pow(m, -0.34), 70, 520);   // world units/s: small cells dart, big ones crawl

const events = [];
function emit(kind, data = {}) { events.push({kind, at: Date.now(), ...data}); if (events.length > 60) events.shift(); }
window.drainEvents = () => events.splice(0);

// ---------------------------------------------------------------- state
const COLORS = ['#e5484d', '#3e8cff', '#2fbf71', '#ff9f1a', '#a463f2', '#12b3c9', '#f25ca8', '#8bc34a', '#ffd23f', '#ff6b35'];
const BOT_NAMES = ['Kırmızı', 'Mavi', 'Yeşil', 'Turuncu', 'Mor', 'Turkuaz', 'Pembe', 'Fıstık', 'Sarı', 'Mercan', 'Lacivert', 'Bordo'];
const players = new Map();
let pellets = [], viruses = [], blobs = [];   // blobs: ejected mass
let lastWinnerLine = '';
let round = 1, roundEnds = Date.now() + ROUND_S * 1000, phase = 'lobby', lastWinner = null, leaderName = null;

function colorOf(name) { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0; return COLORS[h % COLORS.length]; }
const newPellet = () => ({x: rand(10, WORLD - 10), y: rand(10, WORLD - 10), c: COLORS[Math.floor(Math.random() * COLORS.length)], r: rand(5, 8)});
function freeSpot(r) {
	for (let k = 0; k < 40; k++) {
		const x = rand(r + 40, WORLD - r - 40), y = rand(r + 40, WORLD - r - 40);
		let ok = true;
		for (const p of players.values()) for (const c of p.cells) if (Math.hypot(c.x - x, c.y - y) < c.r + r + 250) ok = false;
		for (const v of viruses) if (Math.hypot(v.x - x, v.y - y) < v.r + r + 40) ok = false;
		if (ok) return {x, y};
	}
	return {x: rand(200, WORLD - 200), y: rand(200, WORLD - 200)};
}
const cell = (p, x, y, mass) => ({p, x, y, mass, r: radius(mass), vx: 0, vy: 0, mergeAt: 0});
function spawn(p, mass = START_MASS) { const s = freeSpot(radius(mass)); p.cells = [cell(p, s.x, s.y, mass)]; p.alive = true; p.target = {x: s.x, y: s.y}; p.bornAt = Date.now(); }
function player(name, bot = false) {
	let p = players.get(name);
	if (!p) { p = {name, bot, color: colorOf(name), avatar: '', img: null, gold: false, cells: [], target: {x: 1600, y: 1600}, steerUntil: 0, alive: false, nextThink: 0, wander: rand(0, TAU), bornAt: 0, ateAt: 0}; players.set(name, p); }
	return p;
}
// TikTok LIVE only sends a 72px photo: upscale it once, in steps with high-quality smoothing, so big cells look soft, not blocky
function setAvatar(p, url) {
	if (!url || url === p.avatar) return;
	p.avatar = url; p.photo = null;
	const im = new Image(); im.crossOrigin = 'anonymous'; im.referrerPolicy = 'no-referrer';
	im.onload = () => {
		let src = im, w = im.naturalWidth;
		try {
			while (w < 512) {
				const n = Math.min(512, w * 2), c = document.createElement('canvas'); c.width = c.height = n;
				const g = c.getContext('2d'); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high'; g.drawImage(src, 0, 0, n, n);
				src = c; w = n;
			}
		} catch { src = im; }
		p.photo = src;
	};
	im.onerror = () => { if (im.crossOrigin) { im.crossOrigin = null; im.src = url + ''; } };
	im.src = url;
}
const massOf = (p) => p.cells.reduce((s, c) => s + c.mass, 0);
const score = (m) => Math.round(m * 10).toLocaleString('tr');
const biggest = (p) => p.cells.reduce((a, c) => (!a || c.mass > a.mass ? c : a), null);
const centre = (p) => { let x = 0, y = 0, m = 0; for (const c of p.cells) { x += c.x * c.mass; y += c.y * c.mass; m += c.mass; } return m ? {x: x / m, y: y / m} : null; };
// no bots: the only house cell is the streamer's, so the arena is never empty
function balanceBots() {
	for (const p of players.values()) if (p.bot && p.alive) { p.alive = false; p.cells = []; }
	const h = player(HOST);
	if (!h.alive) spawn(h, START_MASS * 3);
}
function setupArena() {
	pellets = Array.from({length: PELLETS}, newPellet);
	viruses = []; blobs = [];
	for (let i = 0; i < VIRUSES; i++) { const s = freeSpot(radius(VIRUS_MASS)); viruses.push({x: s.x, y: s.y, mass: VIRUS_MASS, r: radius(VIRUS_MASS), fed: 0, rot: rand(0, TAU), vx: 0, vy: 0}); }
}

// ---------------------------------------------------------------- viewers
window.ttEvent = (e) => {
	if (e.type === 'viewers') return;
	const name = String(e.id || '').replace(/^@/, '') === HOST || e.type === 'host' ? HOST : String(e.name || e.id || 'izleyici');
	const p = player(name); setAvatar(p, e.avatar);
	if (e.type === 'host') return;
	if (name !== HOST) { p.lastSeen = Date.now(); if (e.type === 'comment' && e.text) p.said = String(e.text).trim().slice(0, 18); }
	if (phase === 'lobby') { if (name !== HOST && e.type !== 'join') lobbyJoin(p); return; }
	if (phase !== 'play') return;
	if (!p.alive) {
		spawn(p, p.gold ? START_MASS + 80 : START_MASS);
		feed(name, p.ever ? 'geri döndü! 🔁' : e.type === 'join' ? 'yayına katıldı, hücresi doğdu! 🟢' : 'arenaya girdi! 🟢'); p.ever = true;
		emit('ag_join', {user: name});
		balanceBots();
		camOn(p, 4500);
	}
	const now = Date.now();
	if (e.type === 'comment') {
		// every comment shows on screen: the text in a bubble over your cell, a big "+120", and a combo for
		// commenting again within 4 s (x2 ... x5), so each one visibly counts
		p.combo = now - (p.comboAt || 0) < 4000 ? Math.min(5, (p.combo || 1) + 1) : 1; p.comboAt = now;
		const add = 30 * p.combo;
		grow(p, add); bumpCam(p); p.pulseAt = now;
		const txt = String(e.text || '').trim();
		if (txt) p.bubble = {text: txt.length > 22 ? txt.slice(0, 21) + '…' : txt, until: now + 2600};
		popText(p, `+${score(add)}`, p.combo > 1 ? `KOMBO x${p.combo} 🔥` : '', p.combo > 1 ? '#ffc400' : '#3dff3d');
	}
	else if (e.type === 'share') { grow(p, 250); bumpCam(p); p.pulseAt = now; popText(p, `+${score(250)}`, 'PAYLAŞTI 🔗', '#3ea8ff'); }
	else if (e.type === 'like') { const add = Math.min(90, 6 + (e.count || 1) * 4); grow(p, add); bumpCam(p); p.pulseAt = now; popText(p, `+${score(add)} ❤️`, '', '#ff4d6d'); }
	else if (e.type === 'follow') {
		p.gold = true; grow(p, 300);
		spotlight(name, 'TAKİP ETTİ!', '+3000 · ALTIN hücre 🥇');
		emit('ag_follow', {user: name});
	} else if (e.type === 'gift') {
		const coins = Math.max(1, e.diamonds || 1), add = Math.min(6000, coins * 300);
		grow(p, add); splitAttack(p);
		spotlight(name, `${esc((e.gift || 'HEDİYE').toLocaleUpperCase('tr'))} ATTI!`, `+${add} · SALDIRI! ⚔️`);
		emit('ag_gift', {user: name, gift: e.gift || 'hediye'});
	}
};
window.chatMessage = (user, text) => window.ttEvent({type: 'comment', name: user, text});
// on YouTube there are no likes or roses: Super Chat is the big move, a new member counts as a follow
if (params.get('yt')) $('status').innerHTML = '💬 her yorum = BÜYÜ &nbsp; ⭐ üye +3000 &nbsp; 💲 Super Chat = DEV';
// make it obvious that viewers play: live player count, and a how-to-play card now and then
setInterval(() => {
	const n = [...players.values()].filter((p) => p.alive && p.name !== HOST).length;
	$('players').textContent = n ? `👥 ŞU AN ${n} İZLEYİCİ OYNUYOR` : '👥 İLK OYNAYAN SEN OL!';
}, 1000);
// one rule at a time, big, in the gold pill under the headline
const RULES = params.get('yt')
	? ['💬 YAZ → BÜYÜ', '🔥 ART ARDA YAZ → KOMBO x5', '⭐ ÜYE OL → ALTIN HÜCRE', '💲 SUPER CHAT → DEV OL', '🕳️ HARİTAYI KAPLA → KAZAN']
	: ['💬 YAZ → BÜYÜ', '❤️ BEĞEN → BÜYÜ', '🔥 ART ARDA YAZ → KOMBO x5', '➕ TAKİP → ALTIN HÜCRE', '🌹 GÜL → DEV OL', '🕳️ HARİTAYI KAPLA → KAZAN'];
let ruleI = 0;
function nextRule() { const el = $('status'); el.textContent = RULES[ruleI++ % RULES.length]; el.classList.remove('flip'); void el.offsetWidth; el.classList.add('flip'); }
nextRule(); setInterval(nextRule, 3000);
setTimeout(renderLobby, 0);
window.loadBoard = () => {}; window.exportBoard = () => null;

// every comment or like puts the camera on that viewer for a moment (spam = screen time), without flickering
function bumpCam(p) { const now = Date.now(); if (p.alive && camA.p !== p && camB.p !== p && now - Math.min(camA.since, camB.since) > 1500) camOn(p, 3500); }
// floating "+120" texts over cells
const floats = [];
function popText(p, text, sub, color) { floats.push({p, text, sub, color, t0: Date.now()}); if (floats.length > 40) floats.shift(); }
function drawOverlays(c) {
	const now = Date.now(), z = c.z;
	ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
	for (let i = floats.length - 1; i >= 0; i--) {
		const f = floats[i], k = (now - f.t0) / 1400;
		if (k >= 1 || !f.p.alive) { if (k >= 1) floats.splice(i, 1); continue; }
		const b = biggest(f.p); if (!b) continue;
		const fs = 64 / z, y = b.y - b.r - (30 + k * 140) / z;
		ctx.globalAlpha = k < 0.7 ? 1 : (1 - k) / 0.3;
		ctx.font = `900 ${fs * (k < 0.12 ? 1 + (0.12 - k) * 4 : 1)}px Montserrat`; ctx.lineWidth = fs * 0.18; ctx.strokeStyle = '#000'; ctx.fillStyle = f.color;
		ctx.strokeText(f.text, b.x, y); ctx.fillText(f.text, b.x, y);
		if (f.sub) { ctx.font = `900 ${fs * 0.6}px Montserrat`; ctx.lineWidth = fs * 0.12; ctx.strokeText(f.sub, b.x, y + fs * 0.8); ctx.fillText(f.sub, b.x, y + fs * 0.8); }
	}
	ctx.globalAlpha = 1;
	// speech bubbles with the comment itself
	for (const p of players.values()) {
		if (!p.alive || !p.bubble || now > p.bubble.until) continue;
		const b = biggest(p); if (!b) continue;
		const fs = 40 / z; ctx.font = `800 ${fs}px Montserrat`;
		const w = ctx.measureText(p.bubble.text).width + fs * 1.2, h = fs * 1.7, x = b.x - w / 2, y = b.y + b.r + 14 / z;
		ctx.globalAlpha = Math.min(1, (p.bubble.until - now) / 400);
		ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.roundRect(x, y, w, h, h / 2); ctx.fill();
		ctx.beginPath(); ctx.moveTo(b.x - fs * 0.4, y + 1); ctx.lineTo(b.x, y - fs * 0.5); ctx.lineTo(b.x + fs * 0.4, y + 1); ctx.fill();
		ctx.fillStyle = '#101014'; ctx.fillText(p.bubble.text, b.x, y + h / 2);
		ctx.globalAlpha = 1;
	}
}
function grow(p, m) { const c = biggest(p); if (c) c.mass = Math.min(MAX_MASS, c.mass + m); }
function mergeDelay(mass) { return 5000 + mass * 0.6; }   // fast merges keep it frantic
function splitCell(c, dx, dy, power = 1500) {
	const p = c.p;
	if (p.cells.length >= MAX_PIECES || c.mass < 36) return null;
	c.mass /= 2;
	const n = cell(p, c.x + dx * c.r * 0.3, c.y + dy * c.r * 0.3, c.mass);
	n.vx = dx * power; n.vy = dy * power;
	c.mergeAt = n.mergeAt = Date.now() + mergeDelay(c.mass * 2);
	p.cells.push(n);
	return n;
}
function nearestPrey(p, c, ratio = 2.5) {
	let best = null, bd = 1e9;
	for (const q of players.values()) if (q !== p && q.alive) for (const o of q.cells) {
		const d = Math.hypot(o.x - c.x, o.y - c.y);
		if (o.mass * ratio < c.mass && d < bd && d < c.r * 4 + 500) { bd = d; best = o; }
	}
	return best;
}
function splitAttack(p) {
	const c = biggest(p); if (!c) return;
	const prey = nearestPrey(p, c);
	const tx = prey ? prey.x : p.target.x, ty = prey ? prey.y : p.target.y;
	for (const piece of [...p.cells]) { const d = Math.hypot(tx - piece.x, ty - piece.y) || 1; splitCell(piece, (tx - piece.x) / d, (ty - piece.y) / d); }
	p.target = {x: tx, y: ty}; p.steerUntil = Math.max(p.steerUntil, Date.now() + 1200);
}
function eject(p, n) {
	for (const c of p.cells) for (let k = 0; k < n; k++) {
		if (c.mass < 40) break;
		const d = Math.hypot(p.target.x - c.x, p.target.y - c.y) || 1, a = Math.atan2(p.target.y - c.y, p.target.x - c.x) + rand(-0.25, 0.25);
		c.mass -= 16;
		blobs.push({x: c.x + Math.cos(a) * c.r, y: c.y + Math.sin(a) * c.r, vx: Math.cos(a) * 1300, vy: Math.sin(a) * 1300, mass: 13, c: c.p.color, born: Date.now()});
	}
}

// ---------------------------------------------------------------- brains
// Plays like a person: hunt the best edible cell in sight and split onto it when it is in reach, run from anything
// that can eat you, and when there is nothing to hunt, farm the green spikes (feed them, then pop/eat them for mass).
function think(p, now) {
	if (!p.alive || now < p.nextThink) return;
	p.nextThink = now + 120 + Math.random() * 80;
	const me = biggest(p); if (!me) return;
	const ctr = centre(p);
	const smallest = p.cells.reduce((a, c) => Math.min(a, c.mass), Infinity);
	let fx = 0, fy = 0, prey = null, preyScore = 0, danger = 0;
	for (const q of players.values()) {
		if (q === p || !q.alive) continue;
		for (const o of q.cells) {
			const dx = o.x - ctr.x, dy = o.y - ctr.y, d = Math.hypot(dx, dy) || 1;
			if (o.mass > smallest * 1.25) {
				const reach = o.r + (o.mass > smallest * 2.6 ? o.r * 2.5 + 250 : 200);   // big ones can split onto you from far
				if (d < reach + 150) { const w = (1 - d / (reach + 150)) * (o.mass / smallest); fx -= (dx / d) * w; fy -= (dy / d) * w; danger = Math.max(danger, w); }
			} else if (o.mass * 1.25 < me.mass && d < 1500) {
				const s = o.mass / Math.pow(d, 1.2);
				if (s > preyScore) { preyScore = s; prey = o; }
			}
		}
	}
	let tx, ty;
	if (danger > 0.35) {
		const n = Math.hypot(fx, fy) || 1; tx = ctr.x + (fx / n) * 700; ty = ctr.y + (fy / n) * 700;
		// cornered against a wall: slide along it instead of pushing into it
		if (tx < me.r || tx > WORLD - me.r) ty += (ty > ctr.y ? 1 : -1) * 500;
		if (ty < me.r || ty > WORLD - me.r) tx += (tx > ctr.x ? 1 : -1) * 500;
	} else if (prey) {
		// lead the target a little, like a person aiming at where it is going
		tx = prey.x + (prey.x - (prey.px ?? prey.x)) * 6; ty = prey.y + (prey.y - (prey.py ?? prey.y)) * 6;
		const d = Math.hypot(prey.x - me.x, prey.y - me.y);
		if (prey.mass * 2.6 < me.mass && d < me.r * 3 + 260 && p.cells.length < 6 && now - (p.lastSplit || 0) > 2500) { p.lastSplit = now; p.target = {x: tx, y: ty}; splitAttack(p); return; }
	} else if (me.mass > 220 && viruses.length) {
		// farm: feed the nearest spike until it is fat, then eat it
		let v = null, vd = 1e9;
		for (const x of viruses) { const d = Math.hypot(x.x - me.x, x.y - me.y); if (d < vd) { vd = d; v = x; } }
		tx = v.x; ty = v.y;
		if (v.mass < VIRUS_MASS * 1.8 && vd < me.r + v.r + 420 && vd > me.r + v.r + 40 && now - (p.lastEject || 0) > 350) {
			p.target = {x: v.x, y: v.y}; p.lastEject = now; eject(p, 1);
			tx = me.x; ty = me.y;   // hold position while feeding
		}
	} else {
		let bp = null, bd = 1e9;
		for (let i = 0; i < pellets.length; i += 2) { const pl = pellets[i], d = Math.hypot(pl.x - ctr.x, pl.y - ctr.y); if (d < bd) { bd = d; bp = pl; } }
		p.wander += rand(-0.4, 0.4);
		tx = bp ? bp.x + Math.cos(p.wander) * 60 : ctr.x + Math.cos(p.wander) * 400;
		ty = bp ? bp.y + Math.sin(p.wander) * 60 : ctr.y + Math.sin(p.wander) * 400;
	}
	p.target = {x: clamp(tx, me.r * 0.5, WORLD - me.r * 0.5), y: clamp(ty, me.r * 0.5, WORLD - me.r * 0.5)};
}

// ---------------------------------------------------------------- physics
function update(dt, now) {
	for (const p of players.values()) {
		if (!p.alive) continue;
		think(p, now);
		for (const c of p.cells) {
			const dx = p.target.x - c.x, dy = p.target.y - c.y, d = Math.hypot(dx, dy);
			const sp = speedOf(c.mass) * Math.min(1, d / 80);
			if (d > 1) { c.x += (dx / d) * sp * dt; c.y += (dy / d) * sp * dt; }
			c.x += c.vx * dt; c.y += c.vy * dt; const f = Math.pow(0.004, dt); c.vx *= f; c.vy *= f;
			if (c.mass > 300) c.mass -= c.mass * 0.006 * dt;   // big cells melt faster: the round lasts longer
			c.r += (radius(c.mass) - c.r) * Math.min(1, dt * 12);
			c.x = clamp(c.x, 0, WORLD); c.y = clamp(c.y, 0, WORLD);
		}
		for (let i = 0; i < p.cells.length; i++) for (let j = i + 1; j < p.cells.length; j++) {
			const a = p.cells[i], b = p.cells[j]; if (!a.mass || !b.mass) continue;
			const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01, min = a.r + b.r;
			if (now > a.mergeAt && now > b.mergeAt) {
				if (d < Math.max(a.r, b.r) * 0.9) { const m = a.mass + b.mass; a.x = (a.x * a.mass + b.x * b.mass) / m; a.y = (a.y * a.mass + b.y * b.mass) / m; a.mass = m; b.mass = 0; }
				else { a.x += dx * 0.02; a.y += dy * 0.02; b.x -= dx * 0.02; b.y -= dy * 0.02; }   // pull together
			} else if (d < min && Math.hypot(a.vx, a.vy) + Math.hypot(b.vx, b.vy) < 300) { const push = (min - d) / 2; a.x -= (dx / d) * push; a.y -= (dy / d) * push; b.x += (dx / d) * push; b.y += (dy / d) * push; }
		}
		p.cells = p.cells.filter((c) => c.mass > 0);
	}
	const all = [];
	for (const p of players.values()) if (p.alive) for (const c of p.cells) all.push(c);
	for (const c of all) { c.px = c.lx ?? c.x; c.py = c.ly ?? c.y; c.lx = c.x; c.ly = c.y; }
	// pellets and ejected blobs
	for (const c of all) {
		for (let i = pellets.length - 1; i >= 0; i--) { const pl = pellets[i]; if (Math.abs(pl.x - c.x) < c.r && Math.abs(pl.y - c.y) < c.r && Math.hypot(pl.x - c.x, pl.y - c.y) < c.r) { c.mass += 1; pellets.splice(i, 1); } }
		for (let i = blobs.length - 1; i >= 0; i--) { const b = blobs[i]; if (now - b.born > 300 && Math.hypot(b.x - c.x, b.y - c.y) < c.r) { c.mass += b.mass; blobs.splice(i, 1); } }
	}
	while (pellets.length < PELLETS) pellets.push(newPellet());
	for (const b of blobs) { b.x += b.vx * dt; b.y += b.vy * dt; const f = Math.pow(0.002, dt); b.vx *= f; b.vy *= f; b.x = clamp(b.x, 0, WORLD); b.y = clamp(b.y, 0, WORLD); }
	// viruses eat blobs; after 7 they fire a new virus
	for (const v of viruses) {
		v.rot += dt * 0.3; v.x += v.vx * dt; v.y += v.vy * dt; const f = Math.pow(0.01, dt); v.vx *= f; v.vy *= f;
		v.x = clamp(v.x, v.r, WORLD - v.r); v.y = clamp(v.y, v.r, WORLD - v.r);
		for (let i = blobs.length - 1; i >= 0; i--) {
			const b = blobs[i];
			if (Math.hypot(b.x - v.x, b.y - v.y) < v.r) {
				blobs.splice(i, 1); v.mass += b.mass; v.r = radius(v.mass);
				if (v.mass >= VIRUS_MASS * 2.2 && viruses.length < VIRUSES * 2) { v.mass = VIRUS_MASS; v.r = radius(v.mass); const a = Math.atan2(b.vy, b.vx); viruses.push({x: v.x, y: v.y, mass: VIRUS_MASS, r: radius(VIRUS_MASS), fed: 0, rot: 0, vx: Math.cos(a) * 1400, vy: Math.sin(a) * 1400}); }
			}
		}
	}
	// eating: 25% bigger and covering the centre
	all.sort((a, b) => b.mass - a.mass);
	for (const a of all) {
		if (a.mass <= 0) continue;
		for (const b of all) {
			if (b === a || b.mass <= 0 || b.p === a.p || a.mass < b.mass * 1.25) continue;
			if (Math.hypot(a.x - b.x, a.y - b.y) < a.r - b.r * 0.35) {
				a.mass = Math.min(MAX_MASS, a.mass + b.mass); b.mass = 0; a.p.ateAt = now;
				const victim = b.p;
				victim.cells = victim.cells.filter((c) => c.mass > 0);
				if (!victim.cells.length) died(victim, a.p);
			}
		}
	}
	for (const p of players.values()) p.cells = p.cells.filter((c) => c.mass > 0);
	// viruses pop big cells into many pieces
	for (let vi = viruses.length - 1; vi >= 0; vi--) {
		const v = viruses[vi];
		for (const c of all) {
			if (c.mass <= v.mass * 1.3 || c.mass <= 0) continue;
			if (Math.hypot(c.x - v.x, c.y - v.y) < c.r - v.r * 0.4) {
				c.mass += v.mass * 0.5;
				const room = MAX_PIECES - c.p.cells.length, n = Math.min(room, Math.max(2, Math.floor(c.mass / 60)), 15);
				if (n >= 1) {
					const each = c.mass / (n + 1); c.mass = each;
					for (let k = 0; k < n; k++) { const a = (k / n) * TAU + rand(-0.2, 0.2), piece = cell(c.p, c.x, c.y, each); piece.vx = Math.cos(a) * 1100; piece.vy = Math.sin(a) * 1100; piece.mergeAt = now + mergeDelay(each * n); c.p.cells.push(piece); }
					c.mergeAt = now + mergeDelay(each * n);
				}
				viruses.splice(vi, 1);
				break;
			}
		}
	}
	while (viruses.length < VIRUSES) { const s = freeSpot(radius(VIRUS_MASS)); viruses.push({x: s.x, y: s.y, mass: VIRUS_MASS, r: radius(VIRUS_MASS), fed: 0, rot: 0, vx: 0, vy: 0}); }
}
function died(victim, eater) {
	victim.alive = false; victim.cells = [];
	if (!victim.bot || !eater.bot) { eatFeed(eater.name, victim.name); emit('ag_eat', {eater: eater.name, eaten: victim.name, eaterBot: eater.bot, eatenBot: victim.bot}); }
	if (!eater.bot) camOn(eater, 3500, 1); else if (!victim.bot) camOn(eater, 3000);
	if (victim.name === HOST) setTimeout(balanceBots, 3000);
}

// ---------------------------------------------------------------- cameras
// Two cameras. Normally the screen is split side by side so two viewers are on screen at once; a big moment
// (someone eaten, a follow, a gift) takes the whole screen for a few seconds. Joiners, commenters and likers are
// put on a camera right away, so everyone sees themselves.
const mkCam = () => ({x: WORLD / 2, y: WORLD / 2, z: 0.5, p: null, until: 0, since: 0});
const camA = mkCam(), camB = mkCam();
let mode = 'single', splitKind = 'v', nextSplit = Date.now() + Number(params.get('firstSplit') || 20000), splitUntil = 0, singleUntil = 0, singlePri = 0, singleSince = 0;
function setCam(c, p, ms) { const now = Date.now(); if (c.p !== p) { c.since = now; if (!c.p) { const k = centre(p); if (k) { c.x = k.x; c.y = k.y; } } } c.p = p; c.until = now + ms; }
// big: 0 = normal, 1 = an eat, 2 = a follow or gift (a gift is never cut off by an eat)
function camOn(p, ms, big = 0) {
	if (!p?.alive || hole) return;
	const now = Date.now();
	if (big && mode === 'single' && now < singleUntil && (big < singlePri || now - singleSince < 2500)) big = 0;
	if (big) { mode = 'single'; singleUntil = now + ms; singlePri = big; singleSince = now; if (camB.p === p) [camA.p, camB.p] = [camB.p, camA.p]; setCam(camA, p, ms); return; }
	if (camA.p === p) { camA.until = Math.max(camA.until, now + ms); return; }
	if (camB.p === p) { camB.until = Math.max(camB.until, now + ms); return; }
	// single screen: the newest viewer takes it unless a big moment is playing; split: the older camera swaps
	const c = mode === 'single' ? (now < singleUntil ? camB : camA) : camA.since <= camB.since ? camA : camB;
	setCam(c, p, ms);
}
function pickFor(c, other, now) {
	const alive = [...players.values()].filter((p) => p.alive && p !== other.p);
	const humans = alive.filter((p) => !p.bot);
	const hunter = humans.filter((p) => now - p.ateAt < 2000).sort((a, b) => massOf(b) - massOf(a))[0];
	if (hunter) return setCam(c, hunter, 4000);
	if (humans.length) { humans.sort((a, b) => (a.camAt || 0) - (b.camAt || 0)); const p = humans[0]; p.camAt = now; return setCam(c, p, 5000); }
	const pick = alive.sort((a, b) => massOf(b) - massOf(a))[Math.floor(Math.random() * Math.min(4, alive.length))];
	if (pick) setCam(c, pick, 5000);
}
function moveCam(c, dt, zoomMul) {
	if (!c.p?.alive) return;
	const k = centre(c.p); if (!k) return;
	let maxD = 0; for (const q of c.p.cells) maxD = Math.max(maxD, Math.hypot(q.x - k.x, q.y - k.y) + q.r);
	const z = clamp((260 * zoomMul) / Math.pow(Math.max(40, maxD), 0.8), 0.12, 1.0);
	const f = Math.min(1, dt * 3);
	c.x += (k.x - c.x) * f; c.y += (k.y - c.y) * f; c.z += (z - c.z) * Math.min(1, dt * 1.5);
}
function updateCam(dt, now) {
	const aliveN = [...players.values()].filter((p) => p.alive).length;
	// mostly one big screen; every ~25 s split for 8 s, alternating side-by-side and top/bottom
	if (mode === 'split' && (now > splitUntil || aliveN < 2)) { mode = 'single'; nextSplit = now + 22000 + Math.random() * 10000; }
	if (mode === 'single' && now > singleUntil && now > nextSplit && aliveN >= 2) { mode = 'split'; splitKind = splitKind === 'v' ? 'h' : 'v'; splitUntil = now + 8000; }
	for (const [c, o] of [[camA, camB], [camB, camA]]) if (!c.p?.alive || now > c.until) pickFor(c, o, now);
	if (hole) { const f = Math.min(1, dt * 2); camA.x += (hole.x - camA.x) * f; camA.y += (hole.y - camA.y) * f; camA.z += (clamp(420 / Math.max(300, hole.r), 0.16, 0.6) - camA.z) * Math.min(1, dt * 0.8); }
	else moveCam(camA, dt, mode === 'single' ? 1 : 0.75);
	moveCam(camB, dt, 0.75);
}

// ---------------------------------------------------------------- HUD
function avHtml(name) {
	const p = players.get(name), ini = esc((name || '?').replace(/^@|^🤖 /, '').slice(0, 1).toUpperCase());
	return p?.avatar ? `<img class="av" src="${esc(p.avatar)}" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=&quot;av&quot;>${ini}</span>'">` : `<span class="av" style="background:${p?.color || '#555'}">${ini}</span>`;
}
function pushFeed(html, cls) {
	const box = $('feed'), d = document.createElement('div');
	d.className = 'f' + (cls ? ' ' + cls : ''); d.innerHTML = html;
	box.prepend(d); while (box.children.length > 3) box.lastChild.remove();
	setTimeout(() => d.classList.add('out'), 3000); setTimeout(() => d.remove(), 3400);
}
function feed(name, text) { pushFeed(`${avHtml(name)}<span>${esc(name.slice(0, 16))} ${text}</span>`); }
function eatFeed(eater, eaten) { pushFeed(`${avHtml(eater)}<span>${esc(eater.slice(0, 12))} YUTTU</span>${avHtml(eaten)}<span>${esc(eaten.slice(0, 12))}</span>`, 'eat'); }
let spotTimer = 0;
function spotlight(name, title, sub) {
	const s = $('spot');
	s.innerHTML = `${avHtml(name)}<h2>${esc(name.slice(0, 20))}<br>${title}</h2><p>${sub}</p>`;
	s.classList.remove('show'); void s.offsetWidth; s.classList.add('show');
	clearTimeout(spotTimer); spotTimer = setTimeout(() => s.classList.remove('show'), 3500);
	camOn(players.get(name), 5000, 2);
}
let lastBoard = '', lastCam = '';
function hud() {
	const top = [...players.values()].filter((p) => p.alive).sort((a, b) => massOf(b) - massOf(a)).slice(0, 12);
	const html = `${lastWinner ? `<div class="last">${esc(lastWinner.slice(0, 18))}</div>` : ''}` +
		top.map((p, i) => `<div class="b${i === 0 ? ' top' : ''}">${i + 1}. ${esc(p.name.slice(0, 16))}</div>`).join('');
	if (html !== lastBoard) { $('board').innerHTML = html; lastBoard = html; }
	const k = top[0];
	if (k && k.name !== leaderName) { if (!k.bot && massOf(k) > 300) emit('ag_king', {user: k.name}); leaderName = k.name; }
	const pill = (c) => (c.p ? `${avHtml(c.p.name)}<div><b>${esc(c.p.name.slice(0, 14))}</b><small>${score(massOf(c.p))}</small></div>` : '');
	const ch = mode + splitKind + pill(camA) + '|' + pill(camB);
	if (ch !== lastCam) {
		lastCam = ch;
		$('cam').innerHTML = pill(camA); $('cam2').innerHTML = mode === 'split' ? pill(camB) : '';
		$('cam').classList.toggle('wide', mode === 'single'); $('cam2').style.display = mode === 'split' && camB.p ? '' : 'none';
		$('stage').classList.toggle('hsplit', mode === 'split' && splitKind === 'h');
	}
	const left = Math.max(0, Math.ceil((roundEnds - Date.now()) / 1000));
	const lead = top[0], pct = lead ? Math.min(99, Math.floor((massOf(lead) / HOLE_MASS) * 100)) : 0;
	$('timer').innerHTML = `<b>🕳️ KARA DELİĞE %${pct}</b>${lastWinnerLine ? `<span>${lastWinnerLine}</span>` : ''}`;
}

// ---------------------------------------------------------------- black hole finale
let hole = null;
function startHole(p) {
	if (phase !== 'play' || !p?.alive) return;
	phase = 'hole';
	const c = centre(p), m = massOf(p), big = biggest(p);
	p.cells = [{...big, x: c.x, y: c.y, mass: m, r: radius(m)}];
	hole = {p, x: c.x, y: c.y, R: radius(m), r0: radius(m), r: radius(m), t0: Date.now(), ate: 0};
	mode = 'single'; singleUntil = Date.now() + HOLE_MS + COLLAPSE_MS + 500; singlePri = 9; setCam(camA, p, HOLE_MS + COLLAPSE_MS + 500);
	const b = $('hole');
	b.innerHTML = `${avHtml(p.name)}<div><b>🕳️ KARA DELİK!</b><span>${esc(p.name.slice(0, 18))} herkesi yutuyor</span></div>`;
	b.classList.add('show');
	emit('ag_hole', {user: p.name});
}
function holeStep(dt) {
	const now = Date.now(), k = (now - hole.t0) / HOLE_MS;
	if (k >= 1) {
		// collapse: shrink to a point, flash, then the winner screen
		const q = (now - hole.t0 - HOLE_MS) / COLLAPSE_MS;
		hole.r = hole.r0 * Math.max(0, 1 - q * q);
		if (q >= 1) { flashAt = now; $('hole').classList.remove('show'); const p = hole.p; hole = null; endRound(p); }
		return;
	}
	hole.r0 = hole.R * (1 - 0.72 * Math.pow(k, 1.4));   // the whole-map cell shrinks into itself
	hole.r = hole.r0 * (1 + 0.03 * Math.sin(now * 0.02));
	const G = 40 + k * k * k * 2600;
	const pull = (o) => {
		const dx = hole.x - o.x, dy = hole.y - o.y, d = Math.hypot(dx, dy) || 1;
		const sp = Math.min(d, G * dt * (1 + 600 / (d + 200)));
		o.x += (dx / d) * sp - (dy / d) * sp * 0.55; o.y += (dy / d) * sp + (dx / d) * sp * 0.55;   // spiral in
		return Math.hypot(hole.x - o.x, hole.y - o.y);
	};
	const core = hole.r * 0.4;
	for (let i = pellets.length - 1; i >= 0; i--) if (pull(pellets[i]) < core) pellets.splice(i, 1);
	for (let i = blobs.length - 1; i >= 0; i--) if (pull(blobs[i]) < core) blobs.splice(i, 1);
	for (let i = viruses.length - 1; i >= 0; i--) { const v = viruses[i]; v.rot += dt * 4; if (pull(v) < core) { viruses.splice(i, 1); hole.ate += 0.01; } }
	for (const q of players.values()) {
		if (!q.alive || q === hole.p) continue;
		for (let i = q.cells.length - 1; i >= 0; i--) {
			const c = q.cells[i], d = pull(c);
			const core = hole.r * 0.4;
			if (d < core + c.r) { c.mass *= Math.pow(0.04, dt); c.r = radius(c.mass); }   // spaghettified on the way in
			if (d < core * 0.9 || c.mass < 4) { hole.p.cells[0].mass += c.mass; q.cells.splice(i, 1); hole.ate += 0.03; }
		}
		if (!q.cells.length) { q.alive = false; q.swallowed = true; }
	}
}
function drawHole(t, front) {
	const {x, y} = hole, r = hole.r * 0.4, p = hole.p;
	if (r < 1) return;
	ctx.save(); ctx.translate(x, y);
	if (!front) {
	// glowing accretion disk
	const g = ctx.createRadialGradient(0, 0, r * 0.95, 0, 0, r * 3.2);
	g.addColorStop(0, 'rgba(255,190,80,.95)'); g.addColorStop(0.18, 'rgba(255,90,40,.6)'); g.addColorStop(0.5, 'rgba(150,40,255,.3)'); g.addColorStop(1, 'rgba(0,0,0,0)');
	ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, r * 3.2, 0, TAU); ctx.fill();
	// spiral arms turning inward
	ctx.lineCap = 'round';
	for (let a = 0; a < 7; a++) {
		ctx.beginPath();
		for (let s = 0; s <= 50; s++) { const f = s / 50, ang = a * TAU / 7 + f * 4.2 - t * 0.003, rr = r * (1 + (1 - f) * 2.1); ctx.lineTo(Math.cos(ang) * rr, Math.sin(ang) * rr); }
		ctx.lineWidth = r * 0.07; ctx.strokeStyle = a % 2 ? 'rgba(255,220,160,.45)' : 'rgba(190,120,255,.4)'; ctx.stroke();
	}
	}
	if (!front) { ctx.restore(); return; }
	// event horizon with a hot rim
	ctx.fillStyle = '#000'; ctx.beginPath(); ctx.arc(0, 0, r, 0, TAU); ctx.fill();
	ctx.lineWidth = r * 0.06; ctx.strokeStyle = '#ffb347'; ctx.shadowColor = '#ff7a00'; ctx.shadowBlur = 60; ctx.stroke(); ctx.shadowBlur = 0;
	// the winner's face fading into the dark
	if (p.photo) { ctx.save(); ctx.beginPath(); ctx.arc(0, 0, r * 0.82, 0, TAU); ctx.clip(); ctx.globalAlpha = 0.45; ctx.drawImage(p.photo, -r * 0.82, -r * 0.82, r * 1.64, r * 1.64); ctx.restore(); }
	const fs = Math.max(r * 0.28, 30 / curZ);
	ctx.font = `900 ${fs}px Montserrat`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineWidth = fs * 0.16; ctx.strokeStyle = '#000'; ctx.fillStyle = '#fff';
	ctx.strokeText(p.name.slice(0, 14), 0, 0); ctx.fillText(p.name.slice(0, 14), 0, 0);
	ctx.restore();
}
function checkHole(now) {
	if (phase !== 'play') return;
	const alive = [...players.values()].filter((p) => p.alive);
	if (!alive.length) return;
	const top = alive.reduce((a, b) => (massOf(b) > massOf(a) ? b : a)), m = massOf(top), total = alive.reduce((s, p) => s + massOf(p), 0);
	if (m >= HOLE_MASS) startHole(top);
}

// ---------------------------------------------------------------- lobby
// The game waits for NEED viewers who comment (or like): their photos fill the slots, then 3-2-1 and it starts.
// A slot empties after 2 quiet minutes; a game where no viewer has done anything for 2.5 minutes goes back here.
const NEED = Number(params.get('need') || 4), IDLE_MS = 120000, GAME_IDLE_MS = 150000;
const lobby = new Set();
let lastLobby = '';
function lobbyJoin(p) {
	if (!lobby.has(p)) { lobby.add(p); p.joinPop = Date.now(); feed(p.name, 'oyuna katıldı! 🟢'); emit('ag_join', {user: p.name}); }
	renderLobby();
	if (lobby.size >= NEED && phase === 'lobby') countdown();
}
function renderLobby() {
	const box = $('lobby');
	box.classList.toggle('show', phase === 'lobby' || phase === 'count');
	if (phase !== 'lobby') return;
	const list = [...lobby];
	const slots = Array.from({length: Math.max(NEED, list.length)}, (_, i) => list[i]);
	const html = `<h2>OYUN <b>${NEED} KİŞİ</b> OLUNCA BAŞLIYOR</h2><div class="cnt">${list.length} / ${NEED}</div>
		<div class="slots">${slots.map((p) => p ? `<div class="s on">${avHtml(p.name)}<b>${esc(p.name.slice(0, 11))}</b>${p.said ? `<small>“${esc(p.said)}”</small>` : ''}</div>`
			: `<div class="s"><span class="av q">?</span><b>BOŞ</b></div>`).join('')}</div>
		<p>💬 NE YAZARSAN YAZ ya da ❤️ BEĞEN → KOLTUĞUNU AL</p>`;
	if (html !== lastLobby) { box.innerHTML = html; lastLobby = html; }
}
function countdown() {
	phase = 'count';
	const box = $('lobby');
	let n = 3;
	const tick = () => {
		box.innerHTML = `<h2>${lobby.size} OYUNCU HAZIR!</h2><div class="big">${n || 'BAŞLA!'}</div>`; lastLobby = '';
		if (n-- > 0) return setTimeout(tick, 900);
		setTimeout(() => {
			box.classList.remove('show');
			setupArena();
			phase = 'play'; leaderName = null; roundEnds = Date.now() + ROUND_S * 1000;
			for (const q of lobby) spawn(q, q.gold ? START_MASS + 80 : START_MASS);
			lobby.clear();
			balanceBots();
			emit('ag_round', {n: round});
		}, 700);
	};
	tick();
}
function toLobby() {
	phase = 'lobby'; lastLobby = '';
	const now = Date.now();
	for (const p of players.values()) {
		if (p.name === HOST) continue;
		p.alive = false; p.cells = []; p.swallowed = false;
		if (now - (p.lastSeen || 0) < IDLE_MS) lobby.add(p);   // last game's active players keep their seat
	}
	setupArena(); balanceBots();
	renderLobby();
	if (lobby.size >= NEED) countdown();
}
setInterval(() => {
	const now = Date.now();
	if (phase === 'lobby') { for (const p of lobby) if (now - (p.lastSeen || 0) > IDLE_MS) lobby.delete(p); renderLobby(); }
	if (phase === 'play') {
		const active = [...players.values()].some((p) => p.alive && p.name !== HOST && now - (p.lastSeen || 0) < GAME_IDLE_MS);
		if (!active) { feed(HOST, 'oyuncular gitti, yeni oyun bekleniyor'); toLobby(); }
	}
}, 1000);

// ---------------------------------------------------------------- rounds
function endRound() {
	phase = 'result';
	const top = [...players.values()].filter((p) => p.alive).sort((a, b) => massOf(b) - massOf(a)).slice(0, 3);
	const w = $('win');
	if (top.length) {
		const [first, ...rest] = top;
		lastWinner = first.name; lastWinnerLine = `KAZANAN ${esc(first.name.slice(0, 18))} SKOR ${score(massOf(first))}`;
		w.innerHTML = `<h3>👑 OYUNUN KRALI</h3><div class="first">${avHtml(first.name)}</div><h1>${esc(first.name.slice(0, 22))}</h1>
			<div class="rest">${rest.map((p, i) => `<div>${avHtml(p.name)}<span>${i + 2}. ${esc(p.name.slice(0, 14))}</span></div>`).join('')}</div>
			<div class="next">Yeni oyun başlıyor · yorum yaz, sen de gir!</div>`;
		w.classList.add('show'); confetti();
		emit('ag_win', {user: first.name, bot: first.bot});
	}
	setTimeout(() => {
		w.classList.remove('show');
		round++; leaderName = null;
		toLobby();
	}, RESULT_S * 1000);
}

// ---------------------------------------------------------------- drawing
const cv = $('cv'), ctx = cv.getContext('2d');
const shadeCache = new Map();
function shade(hex) {
	if (shadeCache.has(hex)) return shadeCache.get(hex);
	const n = parseInt(hex.slice(1), 16), f = 0.72, s = `rgb(${((n >> 16) & 255) * f | 0},${((n >> 8) & 255) * f | 0},${(n & 255) * f | 0})`;
	shadeCache.set(hex, s); return s;
}
function drawVirus(v) {
	const n = Math.max(20, Math.round(v.r / 3));
	ctx.beginPath();
	for (let i = 0; i <= n * 2; i++) { const a = v.rot + (i / (n * 2)) * TAU, rr = i % 2 ? v.r : v.r * 1.08; ctx.lineTo(v.x + Math.cos(a) * rr, v.y + Math.sin(a) * rr); }
	ctx.closePath(); ctx.fillStyle = '#33ff33'; ctx.globalAlpha = 0.75; ctx.fill(); ctx.globalAlpha = 1; ctx.lineWidth = 4 / curZ; ctx.strokeStyle = '#22bb22'; ctx.stroke();
}
function drawCell(c, t) {
	const p = c.p, {x, y} = c, pk = 1 - (Date.now() - (p.pulseAt || 0)) / 350, r = c.r * (pk > 0 ? 1 + 0.15 * Math.sin(pk * Math.PI) : 1);
	const n = clamp(Math.round(r * curZ * 0.8), 24, 120), amp = Math.min(r * 0.012, 3);
	ctx.beginPath();
	for (let i = 0; i <= n; i++) { const a = (i / n) * TAU, rr = r + (Math.sin(a * 7 + t * 0.005 + x * 0.01) + Math.sin(a * 11 - t * 0.003)) * amp * 0.5; ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); }
	ctx.closePath();
	ctx.fillStyle = p.color; ctx.fill();
	const photo = p.photo;
	if (photo) { ctx.save(); ctx.clip(); ctx.imageSmoothingQuality = 'high'; ctx.drawImage(photo, x - r, y - r, 2 * r, 2 * r); ctx.restore(); }
	ctx.lineWidth = p.gold ? Math.max(5 / curZ, r * 0.06) : photo ? Math.max(2.5 / curZ, r * 0.025) : Math.max(4 / curZ, r * 0.07);
	ctx.strokeStyle = p.gold ? '#ffc400' : photo ? '#fff' : shade(p.color); ctx.stroke();
	const sr = r * curZ;
	if (sr > 14) {
		const fs = clamp(r * 0.32, 12 / curZ, 400);
		ctx.font = `900 ${fs}px Montserrat`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
		ctx.lineWidth = fs * 0.16; ctx.strokeStyle = '#000'; ctx.fillStyle = '#fff';
		const label = (p.name === leaderName && c === biggest(p) ? '👑 ' : '') + p.name.slice(0, 14);
		ctx.strokeText(label, x, y); ctx.fillText(label, x, y);
		if (sr > 34) { ctx.font = `800 ${fs * 0.55}px Montserrat`; const m = score(c.mass); ctx.strokeText(m, x, y + fs * 0.85); ctx.fillText(m, x, y + fs * 0.85); }
	}
}
let curZ = 0.5;
function drawView(c, vx, vw, t, vy = 0, vh = VH, cy = 1050) {
	const cx = vx + vw / 2;
	curZ = c.z;
	ctx.save();
	ctx.beginPath(); ctx.rect(vx, vy, vw, vh); ctx.clip();
	const sh = hole ? Math.min(14, (Date.now() - hole.t0) / 400) : 0, ox = (Math.random() - 0.5) * sh, oy = (Math.random() - 0.5) * sh;
	ctx.setTransform(c.z, 0, 0, c.z, cx - c.x * c.z + ox, cy - c.y * c.z + oy);
	const x0 = c.x - (cx - vx) / c.z, x1 = c.x + (vx + vw - cx) / c.z, y0 = c.y - (cy - vy) / c.z, y1 = c.y + (vy + vh - cy) / c.z;
	const inView = (x, y, r) => x + r > x0 && x - r < x1 && y + r > y0 && y - r < y1;
	ctx.strokeStyle = 'rgba(255,255,255,.25)'; ctx.lineWidth = 6 / c.z; ctx.strokeRect(0, 0, WORLD, WORLD);
	for (const pl of pellets) if (inView(pl.x, pl.y, pl.r)) { ctx.fillStyle = pl.c; ctx.beginPath(); ctx.arc(pl.x, pl.y, pl.r, 0, TAU); ctx.fill(); }
	for (const b of blobs) if (inView(b.x, b.y, 40)) { ctx.fillStyle = b.c; ctx.beginPath(); ctx.arc(b.x, b.y, radius(b.mass), 0, TAU); ctx.fill(); }
	const cells = [];
	for (const p of players.values()) if (p.alive) for (const k of p.cells) if (inView(k.x, k.y, k.r)) cells.push(k);
	cells.sort((a, b) => a.mass - b.mass);
	if (hole) drawHole(t, false);
	for (const k of cells) if (k.mass <= VIRUS_MASS * 1.3) drawCell(k, t);
	for (const v of viruses) if (inView(v.x, v.y, v.r * 1.1)) drawVirus(v);
	for (const k of cells) if (k.mass > VIRUS_MASS * 1.3 && !(hole && k.p === hole.p)) drawCell(k, t);
	if (hole) drawHole(t, true);
	else drawOverlays(c);
	ctx.restore();
}
let flashAt = 0;
function draw(t) {
	ctx.setTransform(1, 0, 0, 1, 0, 0);
	ctx.fillStyle = '#000'; ctx.fillRect(0, 0, VW, VH);
	if (mode === 'single' || !camB.p) drawView(camA, 0, VW, t);
	else if (splitKind === 'v') {
		drawView(camA, 0, VW / 2, t); drawView(camB, VW / 2, VW / 2, t);
		ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillStyle = '#fff'; ctx.fillRect(VW / 2 - 3, 0, 6, VH);
	} else {
		drawView(camA, 0, VW, t, 0, 1000, 700); drawView(camB, 0, VW, t, 1000, 920, 1330);
		ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillStyle = '#fff'; ctx.fillRect(0, 997, VW, 6);
	}
	ctx.setTransform(1, 0, 0, 1, 0, 0);
	const fl = 1 - (Date.now() - flashAt) / 900;
	if (fl > 0) { ctx.globalAlpha = fl; ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, VW, VH); ctx.globalAlpha = 1; }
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
let last = performance.now(), frames = 0;
setInterval(() => { window.fps = frames / 5; frames = 0; }, 5000);
function frame(now) {
	requestAnimationFrame(frame); frames++;
	const dt = Math.min(0.05, (now - last) / 1000); last = now;
	if (phase === 'play' || phase === 'lobby' || phase === 'count') update(dt, Date.now());
	else if (phase === 'hole' && hole) holeStep(dt);
	updateCam(dt, Date.now());
	draw(now);
}
const stage = $('stage');
function fit() { stage.style.transform = `translate(-50%, -50%) scale(${Math.min(innerWidth / 1080, innerHeight / 1920)})`; }
addEventListener('resize', fit); fit();
setupArena(); balanceBots();
setInterval(hud, 250);
setInterval(() => checkHole(Date.now()), 250);
setInterval(() => { if (phase === 'play') emit('ag_cta'); }, 45000);
requestAnimationFrame(frame);
emit('ag_round', {n: round});
window.agState = () => ({phase, hole: hole && [hole.p.name, Math.round(hole.r)], mode, cam: [camA.p?.name, camB.p?.name], alive: [...players.values()].filter((p) => p.alive).map((p) => [p.name, Math.round(massOf(p)), p.cells.length])});
window.gameReady = true;

// ?demo=1: fake viewers for local screenshots only (never on the live stream)
if (params.get('demo')) {
	const names = ['ahmet_34', 'zeynep.06', 'kral35', 'elif', 'mert_16', 'bursalı', 'ece07', 'deniz'];
	names.forEach((n, i) => setTimeout(() => window.ttEvent({type: 'comment', name: n, text: 'selam'}), 300 + i * 300));
	setInterval(() => window.ttEvent({type: 'like', name: names[Math.floor(Math.random() * names.length)], count: 3}), 600);
	setTimeout(() => window.ttEvent({type: 'gift', name: 'kral35', gift: 'Gül', diamonds: 5}), Number(params.get('giftAt') || 12000));
}
// test hook: ?boostAt=ms grows the host until the black hole triggers
if (params.get('boostAt')) setTimeout(() => { const h = players.get(HOST); const iv = setInterval(() => { if (phase !== 'play') return clearInterval(iv); grow(h, HOLE_MASS / 40); }, 50); }, Number(params.get('boostAt')));
