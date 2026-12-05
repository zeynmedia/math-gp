// YUTARIM: a cell-eating arena for TikTok LIVE. Every viewer who comments gets a cell with their profile photo.
// Cells steer themselves (hunt smaller cells, flee bigger ones, graze pellets); viewers can steer theirs by commenting
// sol / sağ / yukarı / aşağı. Likes feed your cell, a follow gives mass and a gold rim, a gift splits your cell and
// launches half of it at the nearest prey. Spiky mines burst big cells into pieces; pieces merge back after a while.
// Events come from stream/pc.py through window.ttEvent; window.chatMessage keeps YouTube chat working.
const params = new URLSearchParams(location.search);
const WORLD = 1600, SX = 1080 / WORLD, OY = 490;            // arena is a 1080px square starting at y=490
const ROUND_S = Number(params.get('round') || 480), RESULT_S = 10;
const START_MASS = 60, MAX_MASS = 5000, PELLETS = 360, MINES = 9, MINE_R = 46, MAX_PIECES = 8, BOTS_MIN = 8;
const TAU = Math.PI * 2;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const rand = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const radius = (m) => Math.sqrt(m) * 7;
const speedOf = (m) => clamp(560 * Math.pow(m, -0.36), 38, 260);   // world units per second: big = slow

const events = [];
function emit(kind, data = {}) { events.push({kind, at: Date.now(), ...data}); if (events.length > 60) events.shift(); }
window.drainEvents = () => events.splice(0);

// ---------------------------------------------------------------- state
const COLORS = ['#e5484d', '#3e8cff', '#2fbf71', '#ff9f1a', '#a463f2', '#12b3c9', '#f25ca8', '#8bc34a', '#ffd23f', '#ff6b35'];
const BOT_NAMES = ['Kırmızı', 'Mavi', 'Yeşil', 'Turuncu', 'Mor', 'Turkuaz', 'Pembe', 'Fıstık', 'Sarı', 'Mercan'];
const players = new Map();   // name -> {name, bot, color, avatar, img, gold, cells: [], target, steerUntil, best, alive}
let pellets = [], mines = [];
let round = 1, roundEnds = Date.now() + ROUND_S * 1000, phase = 'play', king = null;

function colorOf(name) { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0; return COLORS[h % COLORS.length]; }
function newPellet() { return {x: rand(10, WORLD - 10), y: rand(10, WORLD - 10), c: COLORS[Math.floor(Math.random() * COLORS.length)]}; }
function freeSpot(r) {
	for (let k = 0; k < 30; k++) {
		const x = rand(r + 20, WORLD - r - 20), y = rand(r + 20, WORLD - r - 20);
		let ok = true;
		for (const p of players.values()) for (const c of p.cells) if (Math.hypot(c.x - x, c.y - y) < c.r + r + 80) ok = false;
		for (const m of mines) if (Math.hypot(m.x - x, m.y - y) < MINE_R + r + 30) ok = false;
		if (ok) return {x, y};
	}
	return {x: rand(100, WORLD - 100), y: rand(100, WORLD - 100)};
}
function cell(p, x, y, mass) { return {p, x, y, mass, r: radius(mass), vx: 0, vy: 0, mergeAt: 0}; }
function spawn(p, mass = START_MASS) {
	const s = freeSpot(radius(mass));
	p.cells = [cell(p, s.x, s.y, mass)]; p.alive = true; p.target = {x: s.x, y: s.y};
}
function player(name, bot = false) {
	let p = players.get(name);
	if (!p) { p = {name, bot, color: colorOf(name), avatar: '', img: null, gold: false, cells: [], target: {x: 800, y: 800}, steerUntil: 0, alive: false, best: 0, nextThink: 0, wander: rand(0, TAU)}; players.set(name, p); }
	return p;
}
function setAvatar(p, url) { if (url && url !== p.avatar) { p.avatar = url; p.img = new Image(); p.img.referrerPolicy = 'no-referrer'; p.img.src = url; } }
const massOf = (p) => p.cells.reduce((s, c) => s + c.mass, 0);
function balanceBots() {
	const humans = [...players.values()].filter((p) => !p.bot && p.alive).length;
	const bots = [...players.values()].filter((p) => p.bot);
	const want = Math.max(0, BOTS_MIN - humans);
	for (let i = 0; bots.filter((b) => b.alive).length < want && i < BOT_NAMES.length; i++) {
		const b = player('🤖 ' + BOT_NAMES[i], true);
		if (!b.alive) spawn(b, rand(40, 120));
	}
	// a real player arriving retires the smallest bot
	let alive = bots.filter((b) => b.alive);
	while (alive.length > want) { alive.sort((a, b) => massOf(a) - massOf(b)); const b = alive.shift(); b.alive = false; b.cells = []; }
}
function setupArena() {
	pellets = Array.from({length: PELLETS}, newPellet);
	mines = [];
	for (let i = 0; i < MINES; i++) { const s = freeSpot(MINE_R); mines.push({x: s.x, y: s.y, rot: rand(0, TAU)}); }
}

// ---------------------------------------------------------------- viewers
const DIRS = [[['sol', 'left', '⬅', '◀'], -1, 0], [['sağ', 'sag', 'right', '➡', '▶'], 1, 0], [['yukarı', 'yukari', 'up', '⬆', '🔼'], 0, -1], [['aşağı', 'asagi', 'aşagı', 'down', '⬇', '🔽'], 0, 1]];
const words = (t) => String(t).toLocaleLowerCase('tr').split(/[\s,.!?]+/);
window.ttEvent = (e) => {
	if (phase !== 'play') return;
	const name = String(e.name || e.id || 'izleyici');
	const p = player(name); setAvatar(p, e.avatar);
	if (!p.alive) {
		if (e.type === 'comment' || e.type === 'share' || e.type === 'follow' || e.type === 'gift' || e.type === 'like') {
			spawn(p, p.gold ? START_MASS + 60 : START_MASS);
			feed(name, p.best ? 'geri döndü! 🔁' : 'arenaya girdi! 🟢');
			emit('ag_join', {user: name});
			balanceBots();
		}
	}
	if (e.type === 'comment') {
		const t = String(e.text || '');
		const ws = words(t);
		for (const [keys, dx, dy] of DIRS) if (keys.some((k) => ws.includes(k) || (k.length === 1 && t.includes(k)))) {
			const c = biggest(p); if (!c) break;
			p.target = {x: clamp(c.x + dx * 600, 0, WORLD), y: clamp(c.y + dy * 600, 0, WORLD)}; p.steerUntil = Date.now() + 3500;
		}
		grow(p, 2);
	} else if (e.type === 'like') grow(p, Math.min(12, 1 + (e.count || 1)));
	else if (e.type === 'follow') {
		p.gold = true; grow(p, 120);
		spotlight(name, 'TAKİP ETTİ!', '+120 kütle · ALTIN hücre 🥇');
		emit('ag_follow', {user: name});
	} else if (e.type === 'gift') {
		const coins = Math.max(1, e.diamonds || 1);
		grow(p, Math.min(1500, coins * 120));
		splitAttack(p);
		spotlight(name, `${esc((e.gift || 'HEDİYE').toLocaleUpperCase('tr'))} ATTI!`, `+${Math.min(1500, coins * 120)} kütle · SALDIRI! ⚔️`);
		emit('ag_gift', {user: name, gift: e.gift || 'hediye'});
	}
};
window.chatMessage = (user, text) => window.ttEvent({type: 'comment', name: user, text});
window.loadBoard = () => {}; window.exportBoard = () => null;

function biggest(p) { return p.cells.reduce((a, c) => (!a || c.mass > a.mass ? c : a), null); }
function grow(p, m) { const c = biggest(p); if (c) { c.mass = Math.min(MAX_MASS, c.mass + m); } }
function splitCell(c, dirX, dirY, power = 780) {
	const p = c.p;
	if (p.cells.length >= MAX_PIECES || c.mass < 36) return null;
	c.mass /= 2;
	const n = cell(p, c.x + dirX * c.r * 0.5, c.y + dirY * c.r * 0.5, c.mass);
	n.vx = dirX * power; n.vy = dirY * power;
	const now = Date.now(), wait = 12000 + c.mass * 8;
	c.mergeAt = n.mergeAt = now + wait;
	p.cells.push(n);
	return n;
}
function splitAttack(p) {
	// launch toward the closest edible cell, or straight at the target
	const c = biggest(p); if (!c) return;
	let best = null, bd = 1e9;
	for (const q of players.values()) if (q !== p) for (const o of q.cells) {
		const d = Math.hypot(o.x - c.x, o.y - c.y);
		if (o.mass * 1.25 < c.mass / 2 && d < bd) { bd = d; best = o; }
	}
	const tx = best ? best.x : p.target.x, ty = best ? best.y : p.target.y;
	const d = Math.hypot(tx - c.x, ty - c.y) || 1;
	for (const piece of [...p.cells]) splitCell(piece, (tx - piece.x) / d, (ty - piece.y) / d);
}

// ---------------------------------------------------------------- brains
function think(p, now) {
	if (!p.alive || now < p.nextThink) return;
	p.nextThink = now + 220 + Math.random() * 120;
	if (now < p.steerUntil) return;
	const me = biggest(p); if (!me) return;
	const smallest = p.cells.reduce((a, c) => Math.min(a, c.mass), Infinity);
	let fx = 0, fy = 0, prey = null, preyScore = 0;
	for (const q of players.values()) {
		if (q === p || !q.alive) continue;
		for (const o of q.cells) {
			const dx = o.x - me.x, dy = o.y - me.y, d = Math.hypot(dx, dy) || 1;
			if (o.mass > smallest * 1.25 && d < o.r + 420) { const w = (o.mass / smallest) / (d * d) * 1e5; fx -= (dx / d) * w; fy -= (dy / d) * w; }
			else if (o.mass * 1.25 < me.mass && d < 520) { const s = o.mass / d; if (s > preyScore) { preyScore = s; prey = o; } }
		}
	}
	if (me.mass > 160) for (const m of mines) {
		const dx = m.x - me.x, dy = m.y - me.y, d = Math.hypot(dx, dy) || 1;
		if (d < me.r + 160) { fx -= (dx / d) * 40; fy -= (dy / d) * 40; }
	}
	let tx, ty;
	if (Math.hypot(fx, fy) > 3) { tx = me.x + fx * 50; ty = me.y + fy * 50; }
	else if (prey) { tx = prey.x; ty = prey.y; }
	else {
		// graze: densest nearby pellet, with a drifting wander so cells don't freeze
		let bp = null, bd = 1e9;
		for (const pl of pellets) { const d = Math.hypot(pl.x - me.x, pl.y - me.y); if (d < bd) { bd = d; bp = pl; } }
		p.wander += rand(-0.6, 0.6);
		tx = bp ? bp.x + Math.cos(p.wander) * 60 : me.x + Math.cos(p.wander) * 300;
		ty = bp ? bp.y + Math.sin(p.wander) * 60 : me.y + Math.sin(p.wander) * 300;
	}
	// walls push the target back in
	p.target = {x: clamp(tx, me.r, WORLD - me.r), y: clamp(ty, me.r, WORLD - me.r)};
}

// ---------------------------------------------------------------- physics
function update(dt, now) {
	for (const p of players.values()) {
		if (!p.alive) continue;
		think(p, now);
		for (const c of p.cells) {
			const dx = p.target.x - c.x, dy = p.target.y - c.y, d = Math.hypot(dx, dy);
			const sp = speedOf(c.mass) * Math.min(1, d / 60);
			if (d > 1) { c.x += (dx / d) * sp * dt; c.y += (dy / d) * sp * dt; }
			c.x += c.vx * dt; c.y += c.vy * dt; c.vx *= Math.pow(0.02, dt); c.vy *= Math.pow(0.02, dt);
			if (c.mass > 200) c.mass -= c.mass * 0.0016 * dt;   // big cells slowly shrink
			c.r += (radius(c.mass) - c.r) * Math.min(1, dt * 10);
			c.x = clamp(c.x, c.r * 0.5, WORLD - c.r * 0.5); c.y = clamp(c.y, c.r * 0.5, WORLD - c.r * 0.5);
		}
		// own pieces: push apart until they may merge, then merge on overlap
		for (let i = 0; i < p.cells.length; i++) for (let j = i + 1; j < p.cells.length; j++) {
			const a = p.cells[i], b = p.cells[j], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01, min = a.r + b.r;
			if (now > a.mergeAt && now > b.mergeAt) {
				if (d < Math.max(a.r, b.r)) { a.mass += b.mass; a.x = (a.x * a.mass + b.x * b.mass) / (a.mass + b.mass); b.mass = 0; }
			} else if (d < min) { const push = (min - d) / 2; a.x -= (dx / d) * push; a.y -= (dy / d) * push; b.x += (dx / d) * push; b.y += (dy / d) * push; }
		}
		p.cells = p.cells.filter((c) => c.mass > 0);
	}
	const all = [];
	for (const p of players.values()) if (p.alive) for (const c of p.cells) all.push(c);
	// pellets
	for (const c of all) for (let i = pellets.length - 1; i >= 0; i--) {
		const pl = pellets[i];
		if (Math.abs(pl.x - c.x) < c.r && Math.abs(pl.y - c.y) < c.r && Math.hypot(pl.x - c.x, pl.y - c.y) < c.r) { c.mass += 1; pellets.splice(i, 1); }
	}
	while (pellets.length < PELLETS) pellets.push(newPellet());
	// eating: 25% bigger and covering the centre
	all.sort((a, b) => b.mass - a.mass);
	for (const a of all) {
		if (a.mass <= 0) continue;
		for (const b of all) {
			if (b === a || b.mass <= 0 || b.p === a.p || a.mass < b.mass * 1.25) continue;
			if (Math.hypot(a.x - b.x, a.y - b.y) < a.r - b.r * 0.4) {
				a.mass = Math.min(MAX_MASS, a.mass + b.mass); b.mass = 0;
				const victim = b.p;
				victim.cells = victim.cells.filter((c) => c.mass > 0);
				if (!victim.cells.length) died(victim, a.p);
			}
		}
	}
	for (const p of players.values()) p.cells = p.cells.filter((c) => c.mass > 0);
	// mines burst big cells
	for (const m of mines) {
		m.rot += dt * 0.4;
		for (const c of all) {
			if (c.mass <= 160 || c.mass <= 0) continue;
			if (Math.hypot(c.x - m.x, c.y - m.y) < c.r - MINE_R * 0.3) {
				const n = Math.min(MAX_PIECES - c.p.cells.length + 1, 6);
				if (n < 2) continue;
				const each = c.mass / n; c.mass = each;
				const now2 = Date.now();
				for (let k = 1; k < n; k++) {
					const a = (k / n) * TAU + rand(-0.3, 0.3);
					const piece = cell(c.p, c.x, c.y, each); piece.vx = Math.cos(a) * 700; piece.vy = Math.sin(a) * 700; piece.mergeAt = now2 + 15000;
					c.p.cells.push(piece);
				}
				c.mergeAt = now2 + 15000;
				Object.assign(m, freeSpot(MINE_R));   // the mine pops and reappears elsewhere
				feed(c.p.name, 'dikene çarptı, PARÇALANDI! 💥', false);
				break;
			}
		}
	}
	for (const p of players.values()) if (p.alive) p.best = Math.max(p.best, massOf(p));
}
function died(victim, eater) {
	victim.alive = false; victim.cells = [];
	if (!victim.bot || !eater.bot) eatFeed(eater.name, victim.name);
	if (!victim.bot || !eater.bot) emit('ag_eat', {eater: eater.name, eaten: victim.name, eaterBot: eater.bot, eatenBot: victim.bot});
	if (victim.bot) setTimeout(balanceBots, 4000);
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
}
let lastBoard = '';
function board() {
	const top = [...players.values()].filter((p) => p.alive).sort((a, b) => massOf(b) - massOf(a)).slice(0, 5);
	const html = top.map((p, i) => `<div class="b">${avHtml(p.name)}<div class="n">${i === 0 ? '👑 ' : ''}${esc(p.name.slice(0, 12))}</div><div class="m">${Math.round(massOf(p))}</div></div>`).join('');
	if (html !== lastBoard) { $('board').innerHTML = html; lastBoard = html; }
	const k = top[0];
	if (k && k.name !== king && !k.bot && massOf(k) > 150) { king = k.name; emit('ag_king', {user: k.name}); }
	if (k) king = k.name;
	const left = Math.max(0, Math.ceil((roundEnds - Date.now()) / 1000));
	if (left <= 60 && phase === 'play') $('status').textContent = `⏱ ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')} · en büyük olan KAZANIR!`;
}

// ---------------------------------------------------------------- rounds
function endRound() {
	phase = 'result';
	const top = [...players.values()].filter((p) => p.alive).sort((a, b) => massOf(b) - massOf(a)).slice(0, 3);
	const w = $('win');
	if (top.length) {
		const [first, ...rest] = top;
		w.innerHTML = `<h3>👑 ARENA KRALI</h3><div class="first">${avHtml(first.name)}</div><h1>${esc(first.name.slice(0, 22))}</h1>
			<div class="rest">${rest.map((p, i) => `<div>${avHtml(p.name)}<span>${i + 2}. ${esc(p.name.slice(0, 14))}</span></div>`).join('')}</div>
			<div class="next">Yeni arena başlıyor · yorum yaz, sen de gir!</div>`;
		w.classList.add('show'); confetti();
		emit('ag_win', {user: first.name, bot: first.bot});
	}
	setTimeout(() => {
		w.classList.remove('show');
		round++; roundEnds = Date.now() + ROUND_S * 1000; phase = 'play'; king = null;
		$('status').textContent = 'küçükleri YUT, büyüklerden KAÇ · yön yaz: sol sağ yukarı aşağı';
		setupArena();
		for (const p of players.values()) if (p.alive) spawn(p, START_MASS);   // everyone alive restarts small
		balanceBots();
		emit('ag_round', {n: round});
	}, RESULT_S * 1000);
}

// ---------------------------------------------------------------- drawing
const cv = $('cv'), ctx = cv.getContext('2d');
const W2S = (v) => v * SX;
function drawMine(m) {
	const x = W2S(m.x), y = OY + W2S(m.y), r = W2S(MINE_R), n = 18;
	ctx.beginPath();
	for (let i = 0; i <= n * 2; i++) { const a = m.rot + (i / (n * 2)) * TAU, rr = i % 2 ? r : r * 1.18; ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); }
	ctx.closePath(); ctx.fillStyle = 'rgba(229,72,77,.85)'; ctx.fill(); ctx.lineWidth = 4; ctx.strokeStyle = '#ff9aa0'; ctx.stroke();
}
function drawCell(c, t) {
	const p = c.p, x = W2S(c.x), y = OY + W2S(c.y), r = W2S(c.r);
	// soft jelly rim
	const n = Math.max(24, Math.min(90, Math.round(r * 1.5))), amp = Math.min(2, r * 0.02);
	ctx.beginPath();
	for (let i = 0; i <= n; i++) { const a = (i / n) * TAU, rr = r + (Math.sin(a * 7 + t * 0.005 + c.x * 0.01) + Math.sin(a * 11 - t * 0.003)) * amp * 0.5; ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); }
	ctx.closePath();
	ctx.fillStyle = p.color; ctx.fill();
	if (p.img?.complete && p.img.naturalWidth) { ctx.save(); ctx.clip(); ctx.drawImage(p.img, x - r, y - r, 2 * r, 2 * r); ctx.restore(); }
	ctx.lineWidth = Math.max(3, r * 0.08); ctx.strokeStyle = p.gold ? '#ffc400' : shade(p.color); ctx.stroke();
	if (r > 16) {
		const fs = clamp(r * 0.36, 13, 44);
		ctx.font = `900 ${fs}px Montserrat`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
		ctx.lineWidth = Math.max(3, fs * 0.18); ctx.strokeStyle = '#000'; ctx.fillStyle = '#fff';
		const label = (p.name === king ? '👑 ' : '') + p.name.slice(0, 14);
		ctx.strokeText(label, x, y); ctx.fillText(label, x, y);
		if (r > 34) { ctx.font = `800 ${fs * 0.6}px Montserrat`; const m = String(Math.round(c.mass)); ctx.strokeText(m, x, y + fs * 0.85); ctx.fillText(m, x, y + fs * 0.85); }
	}
}
const shadeCache = new Map();
function shade(hex) {
	if (shadeCache.has(hex)) return shadeCache.get(hex);
	const n = parseInt(hex.slice(1), 16), f = 0.7, s = `rgb(${((n >> 16) & 255) * f | 0},${((n >> 8) & 255) * f | 0},${(n & 255) * f | 0})`;
	shadeCache.set(hex, s); return s;
}
function draw(t) {
	ctx.setTransform(1, 0, 0, 1, 0, 0);
	ctx.fillStyle = '#0b0d16'; ctx.fillRect(0, 0, 1080, 1920);
	// arena floor: dark with a faint dot lattice
	ctx.fillStyle = '#121626'; ctx.fillRect(0, OY, 1080, 1080);
	ctx.fillStyle = 'rgba(255,255,255,.06)';
	for (let gx = 27; gx < 1080; gx += 54) for (let gy = 27; gy < 1080; gy += 54) ctx.fillRect(gx - 1.5, OY + gy - 1.5, 3, 3);
	ctx.strokeStyle = 'rgba(255,255,255,.18)'; ctx.lineWidth = 4; ctx.strokeRect(2, OY + 2, 1076, 1076);
	for (const pl of pellets) { ctx.fillStyle = pl.c; ctx.beginPath(); ctx.arc(W2S(pl.x), OY + W2S(pl.y), 5, 0, TAU); ctx.fill(); }
	const cells = [];
	for (const p of players.values()) if (p.alive) for (const c of p.cells) cells.push(c);
	cells.sort((a, b) => a.mass - b.mass);
	// small cells hide under mines, big ones are drawn over them
	for (const c of cells) if (c.mass <= 160) drawCell(c, t);
	for (const m of mines) drawMine(m);
	for (const c of cells) if (c.mass > 160) drawCell(c, t);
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
	if (phase === 'play') update(dt, Date.now());
	draw(now);
}
const stage = $('stage');
function fit() { stage.style.transform = `translate(-50%, -50%) scale(${Math.min(innerWidth / 1080, innerHeight / 1920)})`; }
addEventListener('resize', fit); fit();
setupArena(); balanceBots();
setInterval(board, 300);
setInterval(() => { if (phase === 'play' && Date.now() >= roundEnds) endRound(); }, 250);
setInterval(() => { if (phase === 'play') emit('ag_cta'); }, 45000);
requestAnimationFrame(frame);
emit('ag_round', {n: round});
window.agState = () => ({phase, alive: [...players.values()].filter((p) => p.alive).map((p) => [p.name, Math.round(massOf(p)), p.cells.length])});
window.gameReady = true;

// ?demo=1: fake viewers for local screenshots only (never on the live stream)
if (params.get('demo')) {
	const names = ['ahmet_34', 'zeynep.06', 'kral35', 'elif', 'mert_16', 'bursalı', 'ece07', 'deniz', 'can.10', 'aslı', 'efe', 'burak_61'];
	names.forEach((n, i) => setTimeout(() => window.ttEvent({type: 'comment', name: n, text: 'selam'}), 300 + i * 200));
	setInterval(() => window.ttEvent({type: 'like', name: names[Math.floor(Math.random() * names.length)], count: 3}), 500);
	setTimeout(() => window.ttEvent({type: 'follow', name: 'zeynep.06'}), 4000);
	setTimeout(() => window.ttEvent({type: 'gift', name: 'kral35', gift: 'Gül', diamonds: 5}), Number(params.get('giftAt') || 12000));
}
