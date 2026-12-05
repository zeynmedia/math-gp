// Plaka Savaşı: TikTok LIVE viewers fight for their city. Comment your plate code to join, likes/follows/shares score.
// Events come from stream/pc.py (TikTokLive) through window.ttEvent; window.chatMessage keeps YouTube chat working.
const params = new URLSearchParams(location.search);
const ROUND_S = Number(params.get('round') || 300);
const WIN_S = 12;
const PTS = {comment: 5, like: 1, follow: 50, share: 30, giftCoin: 100};  // a 1-coin rose = 100 points, bigger gifts scale up
const COMMENT_GAP_MS = 250;    // spam is the game: every comment scores (this only drops exact double-sends)
const LIKE_CAP = 15;           // per like burst

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
const pad = (n) => String(n).padStart(2, '0');
const norm = (s) => String(s).toLocaleLowerCase('tr').replace(/[çğıöşüâî]/g, (c) => ({ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', â: 'a', î: 'i'})[c]);

// ---------- map ----------
const geo = await (await fetch('plaka/tr.json')).json();
const CITY = new Map(geo.cities.map((c) => [c.code, c]));
const byName = new Map();
for (const c of geo.cities) { byName.set(norm(c.name), c.code); }
byName.set('afyon', 3); byName.set('antep', 27); byName.set('urfa', 63); byName.set('maras', 46); byName.set('izmit', 41); byName.set('adapazari', 54); byName.set('icel', 33); byName.set('istanbul', 34);
const svg = $('map'), NS = 'http://www.w3.org/2000/svg';
const pathOf = new Map();
for (const c of geo.cities) {
	const p = document.createElementNS(NS, 'path'); p.setAttribute('d', c.d); svg.appendChild(p); pathOf.set(c.code, p);
}
const tags = document.createElementNS(NS, 'g'); svg.appendChild(tags);

// ---------- state ----------
const users = new Map();      // name -> {city, avatar, pts, lastComment}
let score = new Map();        // code -> points this round
const wins = new Map();       // code -> rounds won tonight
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
function avatarHtml(u, cls = '') {
	const info = users.get(u);
	const ini = esc((u || '?').replace(/^@/, '').slice(0, 1).toUpperCase());
	return info?.avatar ? `<img class="${cls}" src="${esc(info.avatar)}" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=&quot;ini ${cls}&quot;>${ini}</span>'">` : `<span class="ini ${cls}">${ini}</span>`;
}

// ---------- scoring ----------
function add(user, code, pts, why) {
	if (phase !== 'play' || !code) return;
	score.set(code, (score.get(code) || 0) + pts);
	const u = users.get(user); if (u) u.pts += pts;
	flyTo(user, code, pts);
	if (why) card(user, why, pts, why.includes('TAKİP'));
}
function join(user, avatar) {
	let u = users.get(user);
	if (!u) { u = {city: null, avatar: avatar || '', pts: 0, lastComment: 0}; users.set(user, u); }
	if (avatar) u.avatar = avatar;
	return u;
}

window.ttEvent = (e) => {
	const name = e.name || e.id || 'izleyici';
	const u = join(name, e.avatar);
	if (e.type === 'comment') {
		const code = plateIn(e.text || '');
		if (code && code !== u.city) {
			const first = !u.city; u.city = code;
			card(name, `${first ? 'katıldı' : 'geçti'} → <b>${pad(code)} ${esc(CITY.get(code).name)}</b>`, PTS.comment);
			if (first) emit('pk_join', {user: name, city: CITY.get(code).name});
			add(name, code, PTS.comment); u.lastComment = Date.now();
		} else if (u.city && Date.now() - u.lastComment > COMMENT_GAP_MS) {
			add(name, u.city, PTS.comment); u.lastComment = Date.now();
		} else if (!u.city) nudge(name);
	} else if (e.type === 'like') {
		if (u.city) add(name, u.city, Math.min(LIKE_CAP, e.count || 1) * PTS.like); else nudge(name);
	} else if (e.type === 'follow') {
		spotlight(name, u.city);
		emit('pk_follow', {user: name, city: u.city ? CITY.get(u.city).name : null});
		if (u.city) add(name, u.city, PTS.follow, `<b>TAKİP ETTİ</b> → ${esc(CITY.get(u.city).name)}`); else card(name, '<b>TAKİP ETTİ</b> · plakanı yaz!', 0, true);
	} else if (e.type === 'share') {
		if (u.city) add(name, u.city, PTS.share, `<b>paylaştı</b> → ${esc(CITY.get(u.city).name)}`);
	} else if (e.type === 'gift') {
		const coins = Math.max(1, e.diamonds || 1), pts = coins * PTS.giftCoin;
		spotlight(name, u.city, `${esc(e.gift || 'HEDİYE')} ATTI! ×${pts}`, pts);
		emit('pk_gift', {user: name, gift: e.gift || 'hediye', pts, city: u.city ? CITY.get(u.city).name : null});
		if (u.city) add(name, u.city, pts, `<b>${esc(e.gift || 'hediye')}</b> → ×${pts}`); else card(name, `<b>${esc(e.gift || 'hediye')}</b> · plakanı yaz, puan şehrine gitsin!`, 0, true);
	}
};
window.chatMessage = (user, text) => window.ttEvent({type: 'comment', name: user, text});
window.loadBoard = () => {}; window.exportBoard = () => null;

const nudged = new Map();
function nudge(name) {
	if (Date.now() - (nudged.get(name) || 0) < 60000) return;
	nudged.set(name, Date.now());
	card(name, 'plakanı yaz, puanın şehrine gitsin! <b>örn. 06</b>', 0);
}

// ---------- UI ----------
function card(user, html, pts, follow = false) {
	const el = $('events'), d = document.createElement('div');
	d.className = 'ev' + (follow ? ' follow' : '');
	d.innerHTML = `${avatarHtml(user)}<div><b>${esc(user.slice(0, 18))}</b><br>${html}</div>${pts ? `<span class="pts">+${pts}</span>` : ''}`;
	el.prepend(d);
	while (el.children.length > 4) el.lastChild.remove();
	setTimeout(() => d.classList.add('out'), 4200); setTimeout(() => d.remove(), 4700);
}
const stage = $('stage');
let flying = 0;
function flyTo(user, code, pts) {
	const c = CITY.get(code), card = $('mapcard');
	if (flying >= 14) { const p = pathOf.get(code); p.classList.remove('hit'); void p.getBBox(); p.classList.add('hit'); return; }
	flying++; setTimeout(() => flying--, 1000);
	const tx = card.offsetLeft + c.cx, ty = card.offsetTop + 20 + c.cy;
	const info = users.get(user);
	const f = document.createElement(info?.avatar ? 'img' : 'div'); f.className = 'fly';
	if (info?.avatar) { f.src = info.avatar; f.referrerPolicy = 'no-referrer'; f.onerror = () => { f.removeAttribute('src'); }; } else f.textContent = user.slice(0, 1).toUpperCase();
	Object.assign(f.style, {left: '700px', top: '1300px', transform: 'scale(1.2)'});
	stage.appendChild(f);
	requestAnimationFrame(() => requestAnimationFrame(() => Object.assign(f.style, {left: tx + 'px', top: ty + 'px', transform: 'scale(0.55)'})));
	setTimeout(() => {
		f.style.opacity = 0; setTimeout(() => f.remove(), 300);
		const p = pathOf.get(code); p.classList.remove('hit'); void p.getBBox(); p.classList.add('hit');
		const t = document.createElement('div'); t.className = 'pop'; t.textContent = `+${pts}`; Object.assign(t.style, {left: tx + 'px', top: ty + 'px'}); stage.appendChild(t); setTimeout(() => t.remove(), 1200);
	}, 900);
}
let spotTimer = 0;
function spotlight(user, code, title = 'TAKİP ETTİ!', pts = PTS.follow) {
	const s = $('spot');
	s.innerHTML = `${avatarHtml(user)}<h2>${esc(user.slice(0, 22))}<br>${title}</h2><p>${code ? `+${pts.toLocaleString('tr')} · ${pad(code)} ${esc(CITY.get(code).name)}` : 'plakanı yaz, puan kazan!'}</p>`;
	s.classList.remove('show'); void s.offsetWidth; s.classList.add('show');
	clearTimeout(spotTimer); spotTimer = setTimeout(() => s.classList.remove('show'), 3200);
}

function heat(v, max) {
	// land purple -> warm: low scores lilac, high scores towards the answer-tile yellow
	if (!v) return null;
	const t = Math.min(1, Math.sqrt(v / max));
	const a = [140, 90, 220], b = [255, 166, 2];
	return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * t)).join(',')})`;
}
function render() {
	const ranked = [...score.entries()].filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
	const max = ranked[0]?.[1] || 1;
	for (const [code, p] of pathOf) {
		const v = score.get(code) || 0;
		p.style.fill = heat(v, max) || '';
		p.classList.toggle('lead', ranked[0]?.[0] === code);
	}
	// plate tags on the top 8
	tags.innerHTML = ranked.slice(0, 8).map(([code], i) => {
		const c = CITY.get(code);
		return `<g class="tag${i === 0 ? ' gold' : ''}" transform="translate(${c.cx},${c.cy})"><circle r="${i === 0 ? 22 : 17}"/><text>${pad(code)}</text></g>`;
	}).join('');
	$('empty').style.display = ranked.length ? 'none' : 'block';
	// top 3
	const rows = ranked.slice(0, 3);
	while (rows.length < 3) rows.push(null);
	$('board').innerHTML = rows.map((r, i) => {
		if (!r) return `<div class="row ghost"><div class="fill" style="width:0"></div><div class="pl">--</div><div class="nm">${['ŞEHRİNİ YAZ', 'İKİNCİ KİM?', 'ÜÇÜNCÜ KİM?'][i]}</div></div>`;
		const [code, v] = r, c = CITY.get(code);
		const top = [...users.entries()].filter(([, u]) => u.city === code).sort((a, b) => b[1].pts - a[1].pts).slice(0, 3);
		const crowns = wins.get(code) ? `<span class="cr">👑${wins.get(code)}</span>` : '';
		return `<div class="row"><div class="fill" style="width:${Math.max(18, (100 * v) / max)}%"></div><div class="pl">${pad(code)}</div><div class="nm">${esc(c.name.toLocaleUpperCase('tr'))} ${crowns}</div><div class="av">${top.map(([n]) => avatarHtml(n)).join('')}</div><div class="pt">${v.toLocaleString('tr')}</div></div>`;
	}).join('');
	if (phase === 'play' && ranked[0] && ranked[0][0] !== leader) {
		if (leader && ranked[0][1] > 30) emit('pk_lead', {city: CITY.get(ranked[0][0]).name});
		leader = ranked[0][0];
	}
}

// ---------- rounds ----------
function tick() {
	const left = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
	if (phase === 'play') {
		$('time').textContent = `${Math.floor(left / 60)}:${pad(left % 60)}`;
		$('clock').classList.toggle('hot', left <= 30);
		if (left <= 30 && !finalCalled) { finalCalled = true; if (leader) emit('pk_final', {city: CITY.get(leader).name}); }
		if (left === 0) endRound();
	}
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
		w.innerHTML = `<h3>TUR ${round} KAZANANI</h3><div class="big"><i>TR</i><b>${pad(code)}</b></div><h1>${esc(c.name.toLocaleUpperCase('tr'))}</h1>
			<div class="mvps">${mvps.map(([n, u]) => `<div class="mvp">${avatarHtml(n)}<span>${esc(n.slice(0, 16))}</span><b>+${u.pts}</b></div>`).join('')}</div>
			<div class="next">${v.toLocaleString('tr')} puan · yeni tur başlıyor…</div>`;
		confetti();
	} else {
		w.innerHTML = `<h3>TUR ${round}</h3><h1>YORUMA<br>PLAKANI YAZ!</h1><div class="next">06 · 34 · 35 · 16 · 07 … yeni tur başlıyor</div>`;
	}
	w.classList.add('show');
	setTimeout(() => {
		w.classList.remove('show');
		round++; score = new Map(); leader = null; finalCalled = false;
		for (const u of users.values()) u.pts = 0;
		$('round').textContent = `TUR ${round}`;
		endsAt = Date.now() + ROUND_S * 1000; phase = 'play';
		emit('pk_round', {n: round});
		render();
	}, WIN_S * 1000);
}

// ---------- confetti in the four answer colours ----------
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
// follow call-to-action: the TAKİP tile bounces and the commentator asks, every 40 s
setInterval(() => {
	if (phase !== 'play') return;
	const t = document.querySelector('.r3'); t.classList.remove('cta'); void t.offsetWidth; t.classList.add('cta');
	emit('pk_cta');
}, 40000);
setInterval(render, 400);
function fit() { stage.style.transform = `translate(-50%, -50%) scale(${Math.min(innerWidth / 1080, innerHeight / 1920)})`; }
addEventListener('resize', fit); fit();
render();
emit('pk_round', {n: round});
window.gameReady = true;

// ?demo=1: fake traffic for local screenshots only (never on the live stream)
if (params.get('demo')) {
	const names = ['ahmet_34', 'zeynep.06', 'kral35', 'elif', 'mert_16', 'bursalı', 'ece07', 'deniz'];
	const codes = [6, 34, 35, 16, 7, 1, 61, 42];
	names.forEach((n, i) => window.ttEvent({type: 'comment', name: n, text: String(codes[i])}));
	setInterval(() => { const i = Math.floor(Math.random() * names.length); window.ttEvent({type: Math.random() < 0.6 ? 'like' : 'comment', name: names[i], count: 5, text: 'hadi'}); }, 300);
	setTimeout(() => window.ttEvent({type: 'follow', name: 'zeynep.06'}), 1500);
}
