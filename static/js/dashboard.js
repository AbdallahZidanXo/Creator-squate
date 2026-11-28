const $ = s => document.querySelector(s), fmt = n => n >= 1e6 ? (n / 1e6).toFixed(2) + 'M' : n >= 1e4 ? (n / 1e3).toFixed(1) + 'K' : Math.round(n).toLocaleString();
let state = { platform: 'all', days: 30 }, charts = {};

function applyChartTheme() {
  const light = document.documentElement.getAttribute('data-theme') === 'light';
  Chart.defaults.color = light ? '#5a6578' : '#8b97b0';
  Chart.defaults.borderColor = light ? 'rgba(0,0,0,.06)' : 'rgba(160,180,210,.08)';
  Chart.defaults.font.family = "'Space Grotesk',system-ui,sans-serif";
  Chart.defaults.font.size = 12;
  Object.assign(Chart.defaults.plugins.tooltip, {
    backgroundColor: light ? '#fff' : '#0d1514',
    borderColor: light ? 'rgba(0,0,0,.1)' : 'rgba(160,180,210,.25)',
    borderWidth: 1, padding: 10, cornerRadius: 8,
    titleColor: light ? '#12161f' : '#e9eef8',
    bodyColor: light ? '#5a6578' : '#c3cbe0',
    boxPadding: 4
  });
}
applyChartTheme();
window.addEventListener('cs-theme', () => { applyChartTheme(); if (Object.keys(charts).length) load(); });

function chart(id, cfg) {
  const sk = document.getElementById('sk-' + id);
  if (sk) sk.style.display = 'none';
  const cv = document.getElementById(id);
  if (cv) cv.style.display = 'block';
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart(cv, cfg);
}

const nm = k => (typeof NAMES !== 'undefined' && NAMES[k]) || k[0].toUpperCase() + k.slice(1);
const col = k => COLORS[k] || '#8b5cff';
const md = s => { const d = new Date(s); return isNaN(d) ? s : d.toLocaleDateString('en', { month: 'short', day: 'numeric' }); };
const scales = (st = false) => ({ x: { stacked: st, grid: { display: false }, ticks: { maxTicksLimit: 8, maxRotation: 0, autoSkip: true } }, y: { stacked: st, beginAtZero: true, ticks: { callback: v => fmt(v), maxTicksLimit: 6 } } });
const opts = (st) => ({ responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false }, plugins: { legend: { align: 'end', labels: { boxWidth: 10, boxHeight: 10, useBorderRadius: true, borderRadius: 3 } }, tooltip: { callbacks: { label: c => ` ${c.dataset.label}: ${fmt(c.parsed.y)}` } } }, scales: scales(st) });
const grad = (c, hex) => { const { ctx, chartArea } = c.chart; if (!chartArea) return hex + '22'; const g = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom); g.addColorStop(0, hex + '55'); g.addColorStop(1, hex + '00'); return g; };
const spark = (a, color) => {
  if (!a || a.length < 2) return '';
  const mn = Math.min(...a), mx = Math.max(...a), r = mx - mn || 1;
  const pts = a.map((v, i) => `${(i / (a.length - 1) * 100).toFixed(1)},${(26 - (v - mn) / r * 22).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 100 28" preserveAspectRatio="none"><polygon points="0,28 ${pts} 100,28" fill="${color}" opacity=".12"/><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>`;
};
const badge = (v, pp) => v == null ? '<span class="dl na">no prior data</span>' : `<span class="dl ${v >= 0 ? 'up' : 'dn'}">${v >= 0 ? '▲' : '▼'} ${Math.abs(v)}${pp ? ' pp' : '%'}</span>`;
const egc = v => v >= 8 ? 'h' : v >= 4 ? 'm' : 'l';

function countUp() {
  document.querySelectorAll('.kpi b').forEach(el => {
    const t = el.textContent, m = t.match(/^([\d.,]+)(.*)$/);
    if (!m) return;
    const end = parseFloat(m[1].replace(/,/g, '')), dec = (m[1].split('.')[1] || '').length, t0 = performance.now();
    (function f(n) {
      const p = Math.min(1, (n - t0) / 700), e = 1 - Math.pow(1 - p, 3);
      el.textContent = (end * e).toLocaleString('en', { minimumFractionDigits: dec, maximumFractionDigits: dec }) + m[2];
      if (p < 1) requestAnimationFrame(f); else el.textContent = t;
    })(t0);
  });
}

function emptyBlock(msg, actionHtml) {
  return `<div class="empty card glass" style="grid-column:1/-1">
    <div class="empty-icon">◇</div>
    <h3>Nothing here yet</h3>
    <p>${msg}</p>
    ${actionHtml || ''}
  </div>`;
}

async function load() {
  const d = await (await fetch(`/api/dashboard?platform=${state.platform}&days=${state.days}`)).json();
  const k = d.kpi, T = d.trend, ps = Object.keys(T.platforms || {}), D = d.delta || {}, S = d.spark || {};

  if (!ps.length) {
    $('#kpis').innerHTML = emptyBlock(
      'No data in this period. Try a longer range, connect a platform, or press Refresh data.',
      `<a class="btn sm" href="/connect">Connect platforms</a>`
    );
    ['cViews','cShare','cFol','cEng'].forEach(id => {
      const sk = document.getElementById('sk-' + id);
      if (sk) sk.style.display = 'none';
      const cv = document.getElementById(id);
      if (cv) { cv.style.display = 'none'; if (charts[id]) { charts[id].destroy(); delete charts[id]; } }
    });
    $('#ins').innerHTML = '<li class="mut">Insights will appear once you have data.</li>';
    $('#tPlat').innerHTML = '';
    $('#tTop').innerHTML = '';
    return;
  }

  const eng = (S.views || []).map((v, i) => v ? 100 * ((S.likes[i] || 0) + (S.comments[i] || 0)) / v : 0);
  const defs = [
    ['followers', 'Followers', fmt(k.followers), S.followers, '#7c5cff'],
    ['views', 'Views', fmt(k.views), S.views, '#22d3ee'],
    ['likes', 'Likes', fmt(k.likes), S.likes, '#ff4fa3'],
    ['comments', 'Comments', fmt(k.comments), S.comments, '#ffb84d'],
    ['engagement', 'Engagement', k.engagement + '%', eng, '#5bf0a8']
  ];
  $('#kpis').innerHTML = defs.map(c =>
    `<div class="kpi glass tilt"><small>${c[1]}</small><b>${c[2]}</b>${badge(D[c[0]], c[0] === 'engagement')}${spark(c[3], c[4])}</div>`
  ).join('');
  countUp();

  const lab = T.dates.map(md);
  const ds = (m, fill) => ps.map(p => ({
    label: nm(p), data: T.platforms[p][m], borderColor: col(p),
    backgroundColor: fill ? (c => grad(c, col(p))) : col(p),
    tension: .35, fill: !!fill, pointRadius: 0, pointHoverRadius: 5, borderWidth: 2.5, spanGaps: true
  }));
  chart('cViews', { type: 'line', data: { labels: lab, datasets: ds('views', true) }, options: opts() });
  chart('cFol', { type: 'line', data: { labels: lab, datasets: ds('followers', false) }, options: opts() });
  chart('cShare', {
    type: 'bar',
    data: { labels: d.platforms.map(p => p.name), datasets: [{ data: d.platforms.map(p => p.views), backgroundColor: d.platforms.map(p => col(p.platform)), borderRadius: 5, barThickness: 20 }] },
    options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => ` ${fmt(c.parsed.x)} views` } } }, scales: { x: { ticks: { callback: v => fmt(v), maxTicksLimit: 4 } }, y: { grid: { display: false } } } }
  });
  chart('cEng', { type: 'line', data: { labels: lab, datasets: [{ label: 'Engagement %', data: eng, borderColor: '#5bf0a8', backgroundColor: c => grad(c, '#5bf0a8'), tension: .35, fill: true, pointRadius: 0, borderWidth: 2 }] }, options: opts() });

  const ins = d.insights || [];
  $('#ins').innerHTML = ins.length
    ? ins.map(t => `<li>${t}</li>`).join('')
    : '<li class="mut">Not enough data yet for insights.</li>';

  const platRows = (d.platforms || []).map(p =>
    `<tr><td><span class="sh"><i style="--c:${col(p.platform)}"></i><span>${p.name}</span></span></td>
     <td class="num">${fmt(p.followers)}</td><td class="num">${fmt(p.views)}</td><td class="num">${fmt(p.likes)}</td>
     <td><span class="eg ${egc(p.engagement)}">${p.engagement}%</span></td></tr>`
  ).join('');
  $('#tPlat').innerHTML = platRows
    ? `<tr><th>Platform</th><th>Followers</th><th>Views</th><th>Likes</th><th>Engagement</th></tr>${platRows}`
    : '';

  const topRows = (d.top || []).map((c, i) =>
    `<tr><td><span class="rk ${i < 3 ? 't' : ''}">${i + 1}</span></td><td>${c.title || 'Untitled'}</td>
     <td>${nm(c.platform)}</td><td class="num">${fmt(c.views)}</td><td class="num">${fmt(c.likes)}</td></tr>`
  ).join('');
  $('#tTop').innerHTML = topRows
    ? `<tr><th>#</th><th>Title</th><th>Platform</th><th>Views</th><th>Likes</th></tr>${topRows}`
    : '';
}

document.getElementById('plat')?.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  document.querySelectorAll('#plat button').forEach(x => x.classList.toggle('on', x === b));
  state.platform = b.dataset.p; load();
});
$('#days')?.addEventListener('change', e => { state.days = +e.target.value; load(); });
load();
