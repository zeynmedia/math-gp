// Profile review overlay. Viewers send gifts; whoever reaches the minimum gets in the queue, biggest total first.
// The minimum scales with the live viewer count: TL_PER_VIEWER lira per viewer (100 viewers -> 50 TL),
// shown in TikTok coins at TL_PER_COIN (~0.6 TL per coin in late 2026; app prices are higher than the website).
const params = new URLSearchParams(location.search);
const TL_PER_VIEWER = +params.get('tl') || 0.5;
const TL_PER_COIN = +params.get('k') || 0.6;
const FLOOR = +params.get('min') || 30; // coins, when the viewer count is unknown or tiny
const $ = (id) => document.getElementById(id);
const stage = $('stage');

// totals survive a page switch (game <-> profile) for the same day
const day = new Date().toISOString().slice(0, 10);
const saved = JSON.parse(localStorage.getItem('profil') || '{}');
const st = saved.day === day ? saved : { day, users: {}, done: [], now: null };
const save = () => localStorage.setItem('profil', JSON.stringify(st));
let viewers = +params.get('viewers') || 0;

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function av(u) {
	return u.avatar ? `<img class="av" src="${esc(u.avatar)}" referrerpolicy="no-referrer">` : `<span class="av">${esc((u.name || '?')[0].toUpperCase())}</span>`;
}
function minCoins() {
	const c = Math.ceil((viewers * TL_PER_VIEWER) / TL_PER_COIN / 10) * 10;
	return Math.max(FLOOR, c);
}
const tl = (coins) => Math.round(coins * TL_PER_COIN);

function render() {
	const m = minCoins();
	$('rule').innerHTML = `<b>🎁 PROFİLİNE BAKALIM</b><span>en az <i>${m} jeton</i> hediye at</span><small>${viewers ? `👥 ${viewers} izleyici → ` : ''}≈ ${tl(m)} TL · izleyici arttıkça limit artar · en çok atan önce</small>`;
	const users = Object.values(st.users).filter((u) => !st.done.includes(u.key) && u.key !== st.now?.key);
	const inQ = users.filter((u) => u.coins >= m).sort((a, b) => b.coins - a.coins);
	const near = users.filter((u) => u.coins < m).sort((a, b) => b.coins - a.coins).slice(0, 3);
	const n = st.now;
	$('now').innerHTML = n
		? `<h3>👀 ŞU AN İNCELENİYOR</h3>${av(n)}<b>${esc(n.name)}</b><em>🎁 ${n.coins} jeton</em>`
		: `<h3>👀 ŞU AN İNCELENİYOR</h3><div id="empty">kimse yok<br>ilk hediye atan<br>ilk sırada! 🎁</div>`;
	$('q').innerHTML = inQ.length ? `<h3>📋 SIRA (${inQ.length})</h3>` + inQ.slice(0, 6).map((u, i) => `<div class="r"><b>${i + 1}</b>${av(u)}<span class="n">${esc(u.name)}</span><span class="c">${u.coins}</span></div>`).join('') : '';
	$('near').innerHTML = near.length ? `<h3>⏳ AZ KALDI</h3>` + near.map((u) => `<div class="r">${av(u)}<span class="n">${esc(u.name)}</span><span class="c">${u.coins}/${m}</span></div>`).join('') : '';
}

let spotT;
function spot(u, title, sub) {
	$('spot').innerHTML = `${av(u)}<h2>${esc(u.name)}</h2><p>${title}</p>${sub ? `<h2 style="font-size:30px">${sub}</h2>` : ''}`;
	$('spot').classList.add('show');
	clearTimeout(spotT);
	spotT = setTimeout(() => $('spot').classList.remove('show'), 3500);
}

function next() {
	const m = minCoins();
	const q = Object.values(st.users).filter((u) => !st.done.includes(u.key) && u.key !== st.now?.key && u.coins >= m).sort((a, b) => b.coins - a.coins);
	if (st.now) st.done.push(st.now.key);
	st.now = q[0] || null;
	save(); render();
	if (st.now) { $('now').classList.remove('pop'); void $('now').offsetWidth; $('now').classList.add('pop'); }
}

window.ttEvent = (e) => {
	if (e.type === 'viewers') { const was = minCoins(); viewers = e.count; if (minCoins() !== was) { $('rule').classList.remove('flip'); void $('rule').offsetWidth; $('rule').classList.add('flip'); } render(); return; }
	if (e.type !== 'gift') return;
	const key = String(e.id || e.name || '?');
	const u = st.users[key] || (st.users[key] = { key, name: e.name || key, coins: 0 });
	if (e.avatar) u.avatar = e.avatar;
	const before = u.coins;
	u.coins += Math.max(1, +e.diamonds || 1);
	const m = minCoins();
	if (st.done.includes(key)) spot(u, `🎁 +${u.coins - before} jeton`, 'teşekkürler! 💛');
	else if (before < m && u.coins >= m) spot(u, '✅ SIRAYA GİRDİ!', 'profiline bakacağız 👀');
	else if (u.coins < m) spot(u, `🎁 ${u.coins}/${m} jeton`, `${m - u.coins} jeton kaldı`);
	else spot(u, `🎁 +${u.coins - before} jeton`, 'sırada yükseldi ⬆️');
	save(); render();
};

addEventListener('keydown', (ev) => {
	if (ev.code === 'Space' || ev.code === 'ArrowRight' || ev.code === 'Enter') { ev.preventDefault(); next(); }
	if (ev.code === 'KeyR') { st.users = {}; st.done = []; st.now = null; save(); render(); }
});

function fit() { stage.style.transform = `translate(-50%, -50%) scale(${Math.min(innerWidth / 1080, innerHeight / 1920)})`; }
addEventListener('resize', fit); fit();
render();

// ?demo=1: fake gifts for local screenshots only (never on the live stream)
if (params.get('demo')) {
	window.ttEvent({ type: 'viewers', count: 140 });
	[['ayse', 'Ayşe', 300], ['mert', 'Mert', 90], ['can', 'Can', 40], ['zey', 'Zeynep', 150], ['ali', 'Ali', 10]].forEach(([id, name, d], i) => setTimeout(() => window.ttEvent({ type: 'gift', id, name, diamonds: d }), 200 * i));
	setTimeout(next, 1500);
}
window.gameReady = true;
