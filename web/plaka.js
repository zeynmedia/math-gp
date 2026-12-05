// Plaka Savaşı: TikTok LIVE viewers fight for their city. Comment your plate code to join; every comment, like,
// follow, share and gift scores for your city. One glance: the leader in the middle, YOU right under it, then rankings.
// Events come from stream/pc.py (TikTokLive) through window.ttEvent; window.chatMessage keeps YouTube chat working.
const params = new URLSearchParams(location.search);
const ROUND_S = Number(params.get('round') || 300);
const WIN_S = 12;
const PTS = {comment: 5, like: 1, follow: 50, share: 30, giftCoin: 100};  // a 1-coin rose = 100 points
const LIKE_CAP = 15;

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const pad = (n) => String(n).padStart(2, '0');
const up = (s) => s.toLocaleUpperCase('tr');
const norm = (s) => String(s).toLocaleLowerCase('tr').replace(/[çğıöşüâî]/g, (c) => ({ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', â: 'a', î: 'i'})[c]);

const geo = await (await fetch('plaka/tr.json')).json();
const CITY = new Map(geo.cities.map((c) => [c.code, c]));
const byName = new Map(geo.cities.map((c) => [norm(c.name), c.code]));
Object.entries({afyon: 3, antep: 27, urfa: 63, maras: 46, izmit: 41, adapazari: 54, icel: 33}).forEach(([k, v]) => byName.set(k, v));
const NS = 'http://www.w3.org/2000/svg', pathOf = new Map();
for (const c of geo.cities) { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', c.d); $('hmap').appendChild(p); pathOf.set(c.code, p); }

// ---------- state ----------
const users = new Map();      // name -> {city, avatar, pts}
let score = new Map();        // code -> points this round
const wins = new Map();
let round = 1, endsAt = Date.now() + ROUND_S * 1000, phase = 'play', leader = null, finalCalled = false;
const events = [];
function emit(kind, data = {}) { events.push({kind, at: Date.now(), ...data}); if (events.length > 50) events.shift(); }
window.drainEvents = () => events.splice(0);

function plateIn(text) {
	const t = norm(text);
	const m = t.match(/(?:^|[^\d])(0?[1-9]|[1-7]\d|8[01])(?!\d)/);
	if (m) return Number(m[1]);
	for (const w of t.split(/[^a-z]+/)) if (w.length >= 3 && byName.has(w)) return byName.get(w);
	return null;
}
function av(name) {
	const u = users.get(name), ini = esc((name || '?').replace(/^@/, '').slice(0, 1).toUpperCase());
	return u?.avatar ? `<img class="av" src="${esc(u.avatar)}" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=&quot;av&quot;>${ini}</span>'">` : `<span class="av">${ini}</span>`;
}
const cityLabel = (code) => `${pad(code)} ${up(CITY.get(code).name)}`;

// ---------- scoring ----------
function add(name, pts) {
	const u = users.get(name);
	if (phase !== 'play' || !u?.city) return;
	score.set(u.city, (score.get(u.city) || 0) + pts);
	u.pts += pts;
}
let meBusyUntil = 0;
function showMe(name, line, pts, force = false) {
	if (!force && Date.now() < meBusyUntil) return;  // a join/switch stays readable for a moment before likes overwrite it
	if (force) meBusyUntil = Date.now() + 1500;
	const m = $('me');
	m.className = '';
	m.innerHTML = `${av(name)}<div class="w"><b>${esc(name.slice(0, 22))}</b><span>${line}</span></div>${pts ? `<div class="g">+${pts.toLocaleString('tr')}</div>` : ''}`;
	void m.offsetWidth; m.classList.add('pop');
}
const nudged = new Map();

window.ttEvent = (e) => {
	const name = String(e.name || e.id || 'izleyici');
	let u = users.get(name);
	if (!u) { u = {city: null, avatar: '', pts: 0}; users.set(name, u); }
	if (e.avatar) u.avatar = e.avatar;
	if (e.type === 'comment') {
		const code = plateIn(e.text || '');
		if (code && code !== u.city) {
			const first = !u.city; u.city = code;
			add(name, PTS.comment);
			showMe(name, `${first ? 'katıldı' : 'geçti'} → ${cityLabel(code)}`, PTS.comment, true);
			if (first) emit('pk_join', {user: name, city: CITY.get(code).name});
		} else if (u.city) {
			add(name, PTS.comment);
			showMe(name, `→ ${cityLabel(u.city)}`, PTS.comment);
		} else if (Date.now() - (nudged.get(name) || 0) > 20000) {
			nudged.set(name, Date.now());
			showMe(name, 'plakanı yaz! örnek: <b style="color:#fff">06</b>', 0, true);
		}
	} else if (e.type === 'like') {
		const n = Math.min(LIKE_CAP, e.count || 1) * PTS.like;
		if (u.city) { add(name, n); showMe(name, `❤️ → ${cityLabel(u.city)}`, n); }
	} else if (e.type === 'follow') {
		spotlight(name, u.city, 'TAKİP ETTİ!', PTS.follow);
		emit('pk_follow', {user: name, city: u.city ? CITY.get(u.city).name : null});
		add(name, PTS.follow);
	} else if (e.type === 'share') {
		add(name, PTS.share);
		if (u.city) showMe(name, `paylaştı → ${cityLabel(u.city)}`, PTS.share, true);
	} else if (e.type === 'gift') {
		const pts = Math.max(1, e.diamonds || 1) * PTS.giftCoin;
		spotlight(name, u.city, `${esc(up(e.gift || 'hediye'))} ATTI!`, pts);
		emit('pk_gift', {user: name, gift: e.gift || 'hediye', pts, city: u.city ? CITY.get(u.city).name : null});
		add(name, pts);
	}
	render();
};
window.chatMessage = (user, text) => window.ttEvent({type: 'comment', name: user, text});
window.loadBoard = () => {}; window.exportBoard = () => null;

let spotTimer = 0;
function spotlight(name, code, title, pts) {
	const s = $('spot');
	s.innerHTML = `${av(name)}<h2>${esc(name.slice(0, 22))}<br>${title}</h2><p>${code ? `+${pts.toLocaleString('tr')} → ${cityLabel(code)}` : 'şimdi plakanı yaz!'}</p>`;
	s.classList.remove('show'); void s.offsetWidth; s.classList.add('show');
	clearTimeout(spotTimer); spotTimer = setTimeout(() => s.classList.remove('show'), 3500);
}

// ---------- render ----------
let lastHero = 'x';
function render() {
	const ranked = [...score.entries()].filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
	const max = ranked[0]?.[1] || 1;
	const top = ranked[0];
	// hero
	const heroKey = top ? `${top[0]}|${top[1]}` : '';
	if (heroKey !== lastHero) {
		const changed = lastHero.split('|')[0] !== heroKey.split('|')[0];
		lastHero = heroKey;
		$('hrow').innerHTML = top
			? `<div class="plate"><i>TR</i><b>${pad(top[0])}</b></div><div><div class="city">${esc(up(CITY.get(top[0]).name))}</div><div class="pts">${top[1].toLocaleString('tr')} PUAN ${wins.get(top[0]) ? '· 👑' + wins.get(top[0]) : ''}</div></div>`
			: `<div class="plate"><i>TR</i><b>??</b></div><div><div class="city">İLK SEN<br>OL!</div></div>`;
		for (const [code, p] of pathOf) p.classList.toggle('on', top?.[0] === code);
		if (changed) { const h = $('hero'); h.classList.remove('bump'); void h.offsetWidth; h.classList.add('bump'); }
	}
	// cities, with their players' photos
	const rows = ranked.slice(0, 4);
	while (rows.length < 4) rows.push(null);
	$('cities').innerHTML = rows.map((r, i) => {
		if (!r) return `<div class="c ghost"><div class="fill" style="width:0"></div><div class="n">${i + 1}</div><div class="p">--</div><div class="nm">${i ? '…' : 'ŞEHRİNİ YAZ!'}</div></div>`;
		const [code, v] = r;
		const members = [...users.entries()].filter(([, u]) => u.city === code).sort((a, b) => b[1].pts - a[1].pts).slice(0, 4);
		return `<div class="c"><div class="fill" style="width:${Math.max(20, (100 * v) / max)}%"></div><div class="n">${i + 1}</div><div class="p">${pad(code)}</div><div class="nm">${esc(up(CITY.get(code).name))}</div><div class="avs">${members.map(([n]) => av(n)).join('')}</div><div class="v">${v.toLocaleString('tr')}</div></div>`;
	}).join('');
	// players
	const pls = [...users.entries()].filter(([, u]) => u.city && u.pts > 0).sort((a, b) => b[1].pts - a[1].pts).slice(0, 5);
	$('players').innerHTML = Array.from({length: 5}, (_, i) => {
		const p = pls[i];
		if (!p) return `<div class="pl ghost"><span class="av">?</span><div class="rk">${i + 1}</div><div class="who">sen ol</div></div>`;
		const [n, u] = p;
		return `<div class="pl">${av(n)}<div class="rk">${i + 1}</div><div class="who">${esc(n.slice(0, 14))}</div><div class="s">${pad(u.city)} · ${u.pts.toLocaleString('tr')}</div></div>`;
	}).join('');
	if (phase === 'play' && top && top[0] !== leader) {
		if (leader && top[1] > 30) emit('pk_lead', {city: CITY.get(top[0]).name});
		leader = top[0];
	}
}
let renderQueued = false;
const _render = render;
render = () => { if (!renderQueued) { renderQueued = true; requestAnimationFrame(() => { renderQueued = false; _render(); }); } };

function idleMe() {
	if (users.size) return;
	const m = $('me'); m.className = 'idle';
	m.innerHTML = `<span class="av">👤</span><div class="w"><b>Yorum yaz, BURADA SEN ÇIK!</b><span>fotoğrafın ve adın ekrana gelir</span></div>`;
}

// ---------- rounds ----------
function tick() {
	if (phase !== 'play') return;
	const left = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
	$('clock').textContent = `${Math.floor(left / 60)}:${pad(left % 60)}`;
	$('clock').classList.toggle('hot', left <= 30);
	if (left <= 30 && !finalCalled) { finalCalled = true; if (leader) emit('pk_final', {city: CITY.get(leader).name}); }
	if (left === 0) endRound();
}
function endRound() {
	phase = 'win';
	const ranked = [...score.entries()].sort((a, b) => b[1] - a[1]);
	const w = $('win');
	if (ranked.length && ranked[0][1] > 0) {
		const [code, v] = ranked[0], c = CITY.get(code);
		wins.set(code, (wins.get(code) || 0) + 1);
		const mvps = [...users.entries()].filter(([, u]) => u.city === code && u.pts > 0).sort((a, b) => b[1].pts - a[1].pts).slice(0, 3);
		emit('pk_win', {city: c.name, mvp: mvps[0]?.[0] || null});
		w.innerHTML = `<h3>TUR ${round} KAZANANI</h3><div class="plate"><i>TR</i><b>${pad(code)}</b></div><h1>${esc(up(c.name))}</h1>
			<div class="mvps">${mvps.map(([n, u]) => `<div class="mvp">${av(n)}<span>${esc(n.slice(0, 16))}</span><b>+${u.pts.toLocaleString('tr')}</b></div>`).join('')}</div>
			<div class="next">${v.toLocaleString('tr')} puan · yeni tur başlıyor…</div>`;
		confetti();
	} else {
		w.innerHTML = `<h3>TUR ${round}</h3><h1>YORUMA<br>PLAKANI YAZ!</h1><div class="next">06 · 34 · 35 · 16 · 07 … yeni tur başlıyor</div>`;
	}
	w.classList.add('show');
	setTimeout(() => {
		w.classList.remove('show');
		round++; score = new Map(); leader = null; finalCalled = false; lastHero = 'x';
		for (const u of users.values()) u.pts = 0;
		endsAt = Date.now() + ROUND_S * 1000; phase = 'play';
		emit('pk_round', {n: round});
		render();
	}, WIN_S * 1000);
}

function confetti() {
	const cv = $('confetti'), x = cv.getContext('2d');
	const cols = ['#e21b3c', '#1368ce', '#ffa602', '#26890c', '#ffffff'];
	const bits = Array.from({length: 220}, () => ({x: Math.random() * 1080, y: -Math.random() * 600, vx: (Math.random() - 0.5) * 4, vy: 4 + Math.random() * 6, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.3, c: cols[Math.floor(Math.random() * cols.length)], s: 10 + Math.random() * 14}));
	const t0 = performance.now();
	(function step(now) {
		x.clearRect(0, 0, 1080, 1920);
		for (const b of bits) { b.x += b.vx; b.y += b.vy; b.r += b.vr; x.save(); x.translate(b.x, b.y); x.rotate(b.r); x.fillStyle = b.c; x.fillRect(-b.s / 2, -b.s / 4, b.s, b.s / 2); x.restore(); }
		if (now - t0 < 6000) requestAnimationFrame(step); else x.clearRect(0, 0, 1080, 1920);
	})(t0);
}

// ---------- loop ----------
let frames = 0;
setInterval(() => { window.fps = frames / 5; frames = 0; }, 5000);
(function loop() { frames++; requestAnimationFrame(loop); })();
setInterval(tick, 250);
setInterval(() => { if (phase === 'play') emit('pk_cta'); }, 40000);
const stage = $('stage');
function fit() { stage.style.transform = `translate(-50%, -50%) scale(${Math.min(innerWidth / 1080, innerHeight / 1920)})`; }
addEventListener('resize', fit); fit();
idleMe(); render();
emit('pk_round', {n: round});
window.gameReady = true;

// ?demo=1: fake traffic for local screenshots only (never on the live stream)
if (params.get('demo')) {
	const names = ['ahmet_34', 'zeynep.06', 'kral35', 'elif', 'mert_16', 'bursalı', 'ece07', 'deniz'];
	const codes = [34, 6, 35, 34, 16, 16, 7, 6];
	names.forEach((n, i) => setTimeout(() => window.ttEvent({type: 'comment', name: n, text: String(codes[i])}), i * 150));
	setInterval(() => { const i = Math.floor(Math.random() * names.length); window.ttEvent({type: Math.random() < 0.6 ? 'like' : 'comment', name: names[i], count: 5, text: 'hadi'}); }, 300);
}
