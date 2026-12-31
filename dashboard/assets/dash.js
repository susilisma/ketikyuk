/* 全平台内容看板 · ketikyuk.com/dashboard/
   纯前端：读 ../data/*.json，手写 SVG 图表，不依赖任何库。时间一律 WIB（UTC+7）。 */
(() => {
'use strict';

/* ====================== 工具 ====================== */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => (n == null || n === '' || Number.isNaN(+n)) ? '—'
  : Math.abs(n) >= 10000 ? (n / 10000).toFixed(Math.abs(n) >= 100000 ? 0 : 1) + '万' : (+n).toLocaleString('zh-CN');
const fmtFull = n => (n == null || n === '') ? '—' : (+n).toLocaleString('zh-CN');
const pad2 = n => String(n).padStart(2, '0');
const sum = (arr, f = x => x) => arr.reduce((a, x) => a + (+f(x) || 0), 0);
const WD = ['日', '一', '二', '三', '四', '五', '六'];

const nowWIB = () => new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 16).replace('T', ' ');
let NOW = nowWIB(), TODAY = NOW.slice(0, 10);
const toDate = iso => new Date(iso + 'T00:00:00Z');
const toISO = d => d.toISOString().slice(0, 10);
const addDays = (iso, n) => { const d = toDate(iso); d.setUTCDate(d.getUTCDate() + n); return toISO(d); };
const weekday = iso => toDate(iso).getUTCDay();
const monday = iso => addDays(iso, -((weekday(iso) + 6) % 7));
const md = iso => iso ? `${+iso.slice(5, 7)}-${+iso.slice(8, 10)}` : '—';
const mdw = iso => iso ? `${md(iso)} 周${WD[weekday(iso)]}` : '—';
const daysBetween = (a, b) => Math.round((toDate(b) - toDate(a)) / 864e5);

const ST = {
  published: ['已发布', 'pub'], scheduled: ['已定时', 'sch'], queued: ['排队中', 'que'], draft: ['草稿', 'dra'],
  paused: ['暂停', 'pau'], skipped: ['不发', 'skp'], rejected: ['未过审', 'rej'], missed: ['漏发', 'rej'], other: ['其他', 'oth'],
};
const ST_ORDER = ['published', 'scheduled', 'queued', 'draft', 'paused', 'skipped', 'rejected', 'missed', 'other'];
const ST_COLOR = { published: '#22c55e', scheduled: '#3b82f6', queued: '#94a3b8', draft: '#f59e0b', paused: '#64748b', skipped: '#ef4444', rejected: '#ef4444', missed: '#ef4444', other: '#a3a3a3' };
const PENDING = new Set(['scheduled', 'queued', 'draft']);
const stName = st => (ST[st] || ST.other)[0];
const pill = (st, due) => `<span class="pill st-${(ST[st] || ST.other)[1]}">${stName(st)}</span>${due
  ? '<span class="pill st-due" title="定时的时间已经过了，排期表还没改成已发；去后台看一眼，发出去了就把表改成已发">到时间·待确认</span>' : ''}`;
const ppill = pid => { const pl = PL[pid]; return pl ? `<span class="ppill" style="color:${pl.color};border-color:${pl.color}66;background:${pl.color}1a">${esc(pl.short)}</span>` : esc(pid); };

/* ====================== 数据 ====================== */
const D = {}; let PL = {}, PLIST = [], P = [], ACTIVE = [], SERIES = {}, GROUPS = [];
async function load() {
  const v = new Date().toISOString().slice(0, 13);
  const names = ['meta', 'platforms', 'series', 'posts', 'snapshots', 'plan', 'activity', 'collections'];
  // 先走网络；没网（印尼、大陆的手机经常打不开 GitHub Pages）就用上次成功读到的缓存
  const cache = ('caches' in window) ? await caches.open('dash-data-v1').catch(() => null) : null;
  // 八个文件要么全用新的、要么全用缓存，不混（混了会出现帖子指向不存在的系列、平台）
  const fresh = await Promise.allSettled(names.map(async n => {
    const r = await fetch(`data/${n}.json?v=${v}`, { cache: 'no-cache' });
    if (!r.ok) throw new Error(`data/${n}.json ${r.status}`);
    return r;
  }));
  let res, fromCache = false;
  if (fresh.every(r => r.status === 'fulfilled')) {
    res = await Promise.all(fresh.map((r, i) => { if (cache) cache.put(`data/${names[i]}.json`, r.value.clone()).catch(() => { /* 存不进去就算了 */ }); return r.value.json(); }));
  } else {
    const reason = fresh.find(r => r.status === 'rejected').reason;
    if (!(reason instanceof TypeError)) throw reason;  // 404/500 不是「没网」：照常报错，别拿旧缓存冒充
    const cached = cache ? await Promise.all(names.map(n => cache.match(`data/${n}.json`).catch(() => null))) : [];
    if (cached.length !== names.length || cached.some(c => !c)) throw reason;
    res = await Promise.all(cached.map(c => c.json()));
    fromCache = true;
  }
  names.forEach((n, i) => { D[n] = res[i]; });
  D.fromCache = fromCache;
  PLIST = D.platforms; PL = Object.fromEntries(PLIST.map(p => [p.id, p]));
  SERIES = Object.fromEntries(D.series.map(s => [s.id, s]));
  P = D.posts.filter(p => PL[p.platform]);
  P.forEach(p => { p.pl = PL[p.platform]; p.dtc = p.dt ? p.dt.replace('T', ' ') : null; p.sr = SERIES[p.series] || null; });
  refreshDue();
  const has = new Set(P.map(p => p.platform));
  ACTIVE = PLIST.filter(p => !p.task && has.has(p.id));
  GROUPS = [...new Set(PLIST.filter(p => !p.task).map(p => p.group))];
}
function refreshDue() {
  NOW = nowWIB(); TODAY = NOW.slice(0, 10);
  P.forEach(p => { p.due = !!(p.dtc && p.dtc < NOW && PENDING.has(p.status)); });
}
const snapsFor = g => D.snapshots.account.filter(s => s.platform === g).sort((a, b) => a.asof.localeCompare(b.asof));
function followers(g) {
  const s = snapsFor(g).filter(x => x.followers != null);
  if (!s.length) return null;
  const cur = s[s.length - 1], prev = s[s.length - 2] || null;
  return { cur, prev, delta: prev ? cur.followers - prev.followers : null };
}
function seriesOrdered() {
  const by = k => D.series.filter(s => s.kind === k);
  return { base: by('base'), cards: by('cards'), hooks: by('hooks'), y27: by('2027').sort((a, b) => +a.id.slice(1) - +b.id.slice(1)) };
}
function pstats(pid) {
  const ps = P.filter(p => p.platform === pid);
  const pub = ps.filter(p => p.status === 'published');
  const lastPub = pub.reduce((m, p) => (p.date && p.date > m ? p.date : m), '');
  const upcoming = ps.filter(p => PENDING.has(p.status) && !p.due && p.dtc).sort((a, b) => a.dtc.localeCompare(b.dtc));
  const mon = TODAY.slice(0, 7);
  const n = st => ps.filter(p => p.status === st).length;
  return { ps, pub: pub.length, month: pub.filter(p => (p.date || '').slice(0, 7) === mon).length, sched: n('scheduled'), queued: n('queued'),
    draft: n('draft'), paused: n('paused'), due: ps.filter(p => p.due).length, lastPub, days: lastPub ? daysBetween(lastPub, TODAY) : null, next: upcoming[0] || null };
}
function health(pl, s) {
  if (pl.schedule === 'blocked') return ['h-none', pl.window];
  if (s.days == null) return ['h-none', '还没发过'];
  if (s.days <= 0) return ['h-ok', '今天有发'];
  if (s.days <= 2) return ['h-ok', `${s.days} 天前有发`];
  if (s.days <= 6) return ['h-warn', `${s.days} 天没发`];
  if (s.due) return ['h-warn', `${s.days} 天没记已发`];  // 有定时已过没确认的：多半是表没改，不是真没发
  return ['h-bad', `${s.days} 天没发`];
}
const byTime = (a, b) => (a.dtc || '').localeCompare(b.dtc || '') || a.platform.localeCompare(b.platform);
/* 各平台最多能提前几天建定时（公众号 6、头条文章 7、小红书/rednote 14、知乎 2）——和 platforms.json 的「窗口」一致 */
const WIN = { wechat_article: 6, wechat_image: 6, toutiao_article: 7, xhs: 14, rednote: 14, zhihu: 2 };
/* 按钟点算的窗口（小时）：头条 7 天、小红书/rednote 14 天、知乎 48 小时都是从建定时那一刻起算；公众号的选择器按天，不在这里 */
const WIN_H = { toutiao_article: 168, xhs: 336, rednote: 336, zhihu: 48 };
const WIN_MIN_H = { toutiao_article: 2 };  // 头条文章只能定「2 小时后」的
const tsOf = s => Date.parse(s.replace(' ', 'T') + ':00Z');
const hoursAhead = p => p.dtc ? (tsOf(p.dtc) - tsOf(NOW)) / 36e5 : null;
const winOpenNow = p => WIN_H[p.platform] ? (p.dtc != null && hoursAhead(p) <= WIN_H[p.platform] && hoursAhead(p) >= (WIN_MIN_H[p.platform] || 0)) : p.date <= addDays(TODAY, WIN[p.platform]);
const IS_WECHAT_UA = /MicroMessenger/i.test(navigator.userAgent);
let SUMMARY_TEXT = '';
function toast(msg) {
  let t = $('#toast'); if (!t) { t = document.createElement('div'); t.id = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
  t.textContent = msg; t.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('on'), 2800);
}
async function copyText(text, okMsg) {
  try { await navigator.clipboard.writeText(text); toast(okMsg || '已复制'); return true; } catch (e) { /* 退回到 execCommand */ }
  const ta = document.createElement('textarea'); ta.value = text; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;left:-9999px;top:0'; document.body.appendChild(ta); ta.select();
  let ok = false; try { ok = document.execCommand('copy'); } catch (e) { ok = false; } ta.remove();
  toast(ok ? (okMsg || '已复制') : '复制失败，请长按文字手动复制'); return ok;
}
/* 公众号扫码批次：按发布时间排，批次日 = 这批里最晚才能定的那篇的「发布日 − 6 天」，最晚 = 这批里最早要发的那篇 */
function qrBatches(real) {
  const items = real.filter(p => p.pl.needs_qr && (p.status === 'draft' || p.status === 'queued') && p.date && !p.due).sort(byTime);
  const out = [];
  items.forEach(p => {
    const earliest = addDays(p.date, -(WIN[p.platform] || 6)), b = out[out.length - 1];
    if (b && earliest <= b.deadlineDate) { b.items.push(p); if (earliest > b.day) b.day = earliest; }
    else out.push({ day: earliest, deadlineDate: p.date, deadline: p.dtc, items: [p] });
  });
  return out;
}

/* ====================== SVG 图表 ====================== */
function svgStackBars(cols, opt = {}) {
  const W = opt.w || 760, H = opt.h || 190, padL = 30, padB = 22, padT = 8;
  const max = Math.max(1, ...cols.map(c => sum(c.segs, s => s.v)));
  const bw = (W - padL) / Math.max(1, cols.length);
  const y = v => padT + (H - padT - padB) * (1 - v / max);
  let out = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opt.label || '')}">`;
  [0, 0.5, 1].forEach(f => { const yy = y(max * f); out += `<line x1="${padL}" x2="${W}" y1="${yy}" y2="${yy}" class="grid"/><text x="${padL - 4}" y="${yy + 4}" class="ax" text-anchor="end">${Math.round(max * f)}</text>`; });
  cols.forEach((c, i) => {
    let acc = 0; const x = padL + i * bw + bw * 0.15, w = Math.max(2, bw * 0.7);
    c.segs.forEach(s => {
      if (!s.v) return; const y1 = y(acc + s.v), y0 = y(acc);
      out += `<rect x="${x.toFixed(1)}" y="${y1.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(0, y0 - y1).toFixed(1)}" fill="${s.color}" opacity="${c.future ? .45 : 1}"><title>${esc(s.title)}</title></rect>`;
      acc += s.v;
    });
    if (c.today) out += `<line x1="${(x + w / 2).toFixed(1)}" x2="${(x + w / 2).toFixed(1)}" y1="${padT}" y2="${H - padB}" class="today"/>`;
    if (i % (opt.every || 1) === 0) out += `<text x="${(x + w / 2).toFixed(1)}" y="${H - 6}" class="ax" text-anchor="middle">${esc(c.label)}</text>`;
  });
  return out + '</svg>';
}
function svgDonut(segs, center) {
  const R = 44, r = 30, C = 50; let a = -Math.PI / 2;
  const total = sum(segs, s => s.v) || 1;
  let out = '<svg class="donut" viewBox="0 0 100 100" role="img">';
  segs.forEach(s => {
    if (!s.v) return; const f = s.v / total, a2 = a + f * 2 * Math.PI;
    if (f >= 0.999) out += `<circle cx="50" cy="50" r="${(R + r) / 2}" fill="none" stroke="${s.color}" stroke-width="${R - r}"><title>${esc(s.title)}</title></circle>`;
    else {
      const pt = (ang, rad) => [(C + rad * Math.cos(ang)).toFixed(2), (C + rad * Math.sin(ang)).toFixed(2)];
      const [x0, y0] = pt(a, R), [x1, y1] = pt(a2, R), [x2, y2] = pt(a2, r), [x3, y3] = pt(a, r), L = f > 0.5 ? 1 : 0;
      out += `<path d="M${x0} ${y0} A${R} ${R} 0 ${L} 1 ${x1} ${y1} L${x2} ${y2} A${r} ${r} 0 ${L} 0 ${x3} ${y3} Z" fill="${s.color}"><title>${esc(s.title)}</title></path>`;
    }
    a = a2;
  });
  out += `<text x="50" y="48" class="dn-v" text-anchor="middle">${esc(center[0])}</text><text x="50" y="60" class="dn-l" text-anchor="middle">${esc(center[1])}</text></svg>`;
  return out;
}
function svgHeatmap(byDay, from, to) {
  const start = monday(from), days = daysBetween(start, to) + 1, weeks = Math.ceil(days / 7), cell = 12, gap = 2, padT = 14, padL = 18;
  const W = padL + weeks * (cell + gap), H = padT + 7 * (cell + gap);
  const max = Math.max(1, ...[...byDay.values()].map(c => c.n));
  let out = `<svg class="heat" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="每天条数热力图">`;
  ['一', '', '三', '', '五', '', '日'].forEach((t, i) => { if (t) out += `<text x="0" y="${padT + i * (cell + gap) + 10}" class="ax">${t}</text>`; });
  let lastMonth = '';
  for (let w = 0; w < weeks; w++) for (let d = 0; d < 7; d++) {
    const iso = addDays(start, w * 7 + d); if (iso > to) break;
    const c = byDay.get(iso), n = c ? c.n : 0, lvl = n ? Math.min(4, Math.ceil(n / max * 4)) : 0;
    const x = padL + w * (cell + gap), y = padT + d * (cell + gap), m = iso.slice(5, 7);
    if (d === 0 && m !== lastMonth) { out += `<text x="${x}" y="9" class="ax">${+m}月</text>`; lastMonth = m; }
    out += `<rect x="${x}" y="${y}" width="${cell}" height="${cell}" rx="2" class="hc l${lvl}${iso === TODAY ? ' hc-today' : ''}${iso > TODAY ? ' hc-fut' : ''}" data-day="${iso}"><title>${mdw(iso)}：${n} 条${c && c.pub ? `，已发 ${c.pub}` : ''}${c && c.due ? `，${c.due} 条待确认` : ''}</title></rect>`;
  }
  return out + '</svg>';
}
function hbars(rows) {
  const max = Math.max(1, ...rows.map(r => r.v || 0));
  return `<div class="hb">${rows.map(r => `<div class="hb-row" title="${esc(r.title || '')}"><div class="hb-l">${r.label}</div><div class="hb-bar"><i style="width:${((r.v || 0) / max * 100).toFixed(1)}%;background:${r.color || 'var(--acc)'}"></i></div><div class="hb-v num">${fmt(r.v)}${r.sub ? `<small>${esc(r.sub)}</small>` : ''}</div></div>`).join('')}</div>`;
}
function svgLines(series, xs) {
  const W = 760, H = 200, padL = 44, padR = 14, padT = 10, padB = 24;
  const allY = series.flatMap(s => s.points.map(p => p.y)); const max = Math.max(1, ...allY);
  const X = i => padL + (xs.length > 1 ? i / (xs.length - 1) : 0.5) * (W - padL - padR);
  const Y = v => padT + (H - padT - padB) * (1 - v / max);
  let out = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img">`;
  [0, .5, 1].forEach(f => { const yy = Y(max * f); out += `<line x1="${padL}" x2="${W - padR}" y1="${yy}" y2="${yy}" class="grid"/><text x="${padL - 4}" y="${yy + 4}" class="ax" text-anchor="end">${fmt(Math.round(max * f))}</text>`; });
  xs.forEach((d, i) => { out += `<text x="${X(i)}" y="${H - 6}" class="ax" text-anchor="middle">${md(d)}</text>`; });
  series.forEach(s => {
    const pts = s.points.map(p => [X(xs.indexOf(p.x)).toFixed(1), Y(p.y).toFixed(1)]);
    if (pts.length > 1) out += `<polyline points="${pts.map(p => p.join(',')).join(' ')}" fill="none" stroke="${s.color}" stroke-width="2.5" stroke-linejoin="round"/>`;
    pts.forEach((p, i) => { out += `<circle cx="${p[0]}" cy="${p[1]}" r="4.5" fill="${s.color}"><title>${esc(s.name)} ${md(s.points[i].x)}：${fmtFull(s.points[i].y)}</title></circle>`; });
  });
  return out + '</svg>';
}

/* ====================== 公共片段 ====================== */
function itemRow(p, extra) {
  return `<div class="item" data-id="${esc(p.id)}"><div class="t">${p.time ? esc(p.time) : '—'}${p.time_approx ? '<span class="approx">约</span>' : ''}<small>${md(p.date)}</small></div><div class="b"><span class="ti" title="${esc(p.title)}">${esc(p.title)}${p.hook ? '<span class="hookmark">钩子</span>' : ''}</span><div class="me">${ppill(p.platform)}${p.code ? `<code>${esc(p.code)}</code>` : ''}${pill(p.status, p.due)}${p.review ? '<span class="tagr" title="表里写着后台还在审核">审核中</span>' : ''}${p.sr ? `<span>${esc(p.sr.short || p.sr.name)}</span>` : ''}${extra ? `<span>${extra}</span>` : ''}</div></div></div>`;
}
const tile = t => `<div class="kpi kpi-${t.cls}"${t.go ? ` data-go="${t.go}" role="link" tabindex="0"` : ''}><div class="kpi-k">${esc(t.k)}</div><div class="kpi-v num">${fmt(t.v)}${t.delta != null ? `<span class="delta ${t.delta > 0 ? 'up' : t.delta < 0 ? 'down' : 'flat'}">${t.delta > 0 ? '▲' : t.delta < 0 ? '▼' : '•'} ${fmt(Math.abs(t.delta))}</span>` : ''}</div><div class="kpi-s" title="${esc(t.sub)}">${esc(t.sub)}</div></div>`;

/* ====================== 总览 ====================== */
function cadence() {
  const real = P.filter(p => !p.pl.task && p.date && p.status !== 'skipped' && p.status !== 'rejected');
  const dates = real.map(p => p.date).sort(); if (!dates.length) return '<div class="empty">没有数据</div>';
  const from = monday(dates[0]), to = dates[dates.length - 1];
  const weeks = []; for (let d = from; d <= to; d = addDays(d, 7)) weeks.push(d);
  const idx = new Map(weeks.map((w, i) => [w, i]));
  const cnt = weeks.map(() => ({}));
  real.forEach(p => { const i = idx.get(monday(p.date)); if (i != null) cnt[i][p.platform] = (cnt[i][p.platform] || 0) + 1; });
  const cols = weeks.map((w, i) => ({ label: md(w), future: w > TODAY, today: monday(TODAY) === w,
    segs: ACTIVE.map(pl => ({ v: cnt[i][pl.id] || 0, color: pl.color, title: `${md(w)} 当周 · ${pl.name}：${cnt[i][pl.id] || 0} 条` })) }));
  return svgStackBars(cols, { every: Math.max(1, Math.ceil(weeks.length / 9)), label: '每周条数' });
}
function donutStatus(real) {
  const total = real.length || 1;
  const segs = ST_ORDER.map(st => { const v = real.filter(p => p.status === st).length; return { st, v, color: ST_COLOR[st], title: `${stName(st)} ${v}` }; }).filter(s => s.v);
  return `<div class="donut-wrap">${svgDonut(segs, [fmtFull(real.length), '条'])}<div class="dlist">${segs.map(s => `<div><span data-go="posts?status=${s.st}" style="cursor:pointer">${pill(s.st)}</span><span class="num">${s.v} <small>${Math.round(s.v / total * 100)}%</small></span></div>`).join('')}</div></div>`;
}
function attention(real, stats) {
  const chips = [];
  const due = real.filter(p => p.due).length;
  if (due) chips.push({ t: `${due} 条到时间·待确认`, go: 'posts?due=1', cls: 'warn', title: '定时时间已过、表里还没改成已发' });
  const over = real.filter(p => p.status === 'scheduled' && WIN[p.platform] && p.date > addDays(TODAY, WIN[p.platform]));
  if (over.length) chips.push({ t: `${over.length} 条写着已定时但超出平台定时窗口`, go: 'posts?status=scheduled', cls: 'bad', title: '平台不允许提前这么久定时，多半是表写错了：' + over.slice(0, 6).map(p => `${p.pl.short} ${p.code || p.title.slice(0, 12)} ${md(p.date)}`).join('；') });
  // 知乎：滚动 24 小时最多 4 篇（昨天起已发的也算进去）
  const zs = real.filter(p => p.platform === 'zhihu' && p.dtc && p.date >= addDays(TODAY, -1) && (PENDING.has(p.status) || p.status === 'published')).map(p => p.dtc).sort();
  let zbad = null;
  for (let i = 4; i < zs.length; i++) { if (tsOf(zs[i]) - tsOf(zs[i - 4]) < 864e5) { zbad = zs[i]; break; } }
  if (zbad) chips.push({ t: '知乎 24 小时内排了超过 4 篇', go: 'calendar', cls: 'bad', title: `知乎滚动 24 小时最多 4 篇：${md(zbad.slice(0, 10))} ${zbad.slice(11)} 那篇之前 24 小时里已经有 4 篇` });
  const rd = {}; real.filter(p => p.platform === 'rednote' && p.date >= TODAY && PENDING.has(p.status)).forEach(p => { rd[p.date] = (rd[p.date] || 0) + 1; });
  const rover = Object.entries(rd).filter(([, n]) => n > 4);
  if (rover.length) chips.push({ t: `rednote ${rover.length} 天排了超过 4 条`, go: 'calendar', cls: 'bad', title: 'rednote 每天最多 4 条：' + rover.map(([d, n]) => `${md(d)} ${n} 条`).join('，') });
  const mt = real.filter(p => p.platform === 'toutiao_micro' && p.status === 'queued' && p.date && p.date <= TODAY);
  const microToday = mt.filter(p => p.date === TODAY).length, microMissed = mt.length - microToday;
  if (microToday) chips.push({ t: `微头条今天 ${microToday} 条要手发`, go: 'ops', cls: 'warn', title: '微头条没有定时，只能当天从草稿箱发' });
  if (microMissed) chips.push({ t: `微头条 ${microMissed} 条错过了没发`, go: 'ops', cls: 'bad', title: '排的日子已经过了、表里还写着排队：补发或把表改掉' });
  const qb = qrBatches(real);
  if (qb.length) { const b = qb[0]; chips.push({ t: `公众号${b.day <= TODAY ? '今天可以扫码' : `下次扫码 ${md(b.day)}`}：${b.items.length} 篇`, go: 'ops', cls: b.deadlineDate <= addDays(TODAY, 2) ? 'bad' : 'warn', title: `这一批最晚 ${md(b.deadlineDate)} ${b.deadline ? b.deadline.slice(11) : ''} 前要扫：` + b.items.map(p => `${p.pl.short} ${p.code || p.title.slice(0, 10)}`).join('、') }); }
  const collReady = P.filter(p => p.pl.task && p.status !== 'published' && p.date && p.date <= TODAY).length;
  if (collReady) chips.push({ t: `头条 ${collReady} 个合集到日子可以建了`, go: 'ops', cls: 'muted', title: '5 篇都发出后才能建' });
  const stale = GROUPS.filter(g => PLIST.some(p => p.group === g && !p.task && p.schedule !== 'blocked')).filter(g => { const s = snapsFor(g); return s.length && daysBetween(s[s.length - 1].asof.slice(0, 10), TODAY) >= 7; });
  if (stale.length) chips.push({ t: `${stale.length} 个账号的快照超过 7 天`, go: 'analytics', cls: 'muted', title: stale.map(g => PLIST.find(p => p.group === g).short).join('、') });
  const quiet = ACTIVE.filter(pl => stats[pl.id].days != null && stats[pl.id].days >= 7);
  const silent = quiet.filter(pl => !stats[pl.id].due), lagging = quiet.filter(pl => stats[pl.id].due);
  if (silent.length) chips.push({ t: `${silent.map(pl => pl.short).join('、')} 7 天以上没发`, go: 'ops', cls: 'warn', title: '表里没有这几个平台 7 天内的已发记录，也没有到时间待确认的' });
  if (lagging.length) chips.push({ t: `${lagging.map(pl => pl.short).join('、')} 表里 7 天没记已发`, go: 'posts?due=1', cls: 'muted', title: '有定时已过的条目还没确认，不一定是没发：' + lagging.map(pl => `${pl.short} ${stats[pl.id].due} 条`).join('，') });
  const paused = real.filter(p => p.status === 'paused').length;
  if (paused) chips.push({ t: `${paused} 条暂停中`, go: 'posts?status=paused', cls: 'muted', title: '排期表写了「停」' });
  return chips.length ? `<div class="attn"><span class="attn-l">需要注意</span>${chips.map(c => `<span class="attn-chip a-${c.cls}" data-go="${c.go}" role="link" tabindex="0" title="${esc(c.title || '')}">${esc(c.t)}</span>`).join('')}</div>` : '';
}
function viewOverview() {
  const real = P.filter(p => !p.pl.task);
  const cnt = st => real.filter(p => p.status === st).length;
  const due = real.filter(p => p.due).length;
  const wk0 = monday(TODAY), wk1 = addDays(wk0, 6), lw0 = addDays(wk0, -7), lw1 = addDays(wk0, -1), n7 = addDays(TODAY, 7);
  const pubIn = (a, b) => real.filter(p => p.status === 'published' && p.date >= a && p.date <= b).length;
  const thisW = pubIn(wk0, wk1), lastW = pubIn(lw0, lw1);
  const next7 = real.filter(p => PENDING.has(p.status) && !p.due && p.date > TODAY && p.date <= n7).length;
  const todayN = real.filter(p => p.date === TODAY && p.status !== 'skipped').length;
  let fTotal = 0, fDelta = 0, fAsof = '', fAny = false;
  GROUPS.forEach(g => { const f = followers(g); if (f) { fAny = true; fTotal += f.cur.followers; if (f.delta != null) fDelta += f.delta; if (f.cur.asof > fAsof) fAsof = f.cur.asof; } });
  const tiles = [
    { k: '已发布', v: cnt('published'), sub: `${ACTIVE.length} 个平台合计`, cls: 'pub', go: 'posts?status=published' },
    { k: '已定时', v: cnt('scheduled'), sub: `未来 7 天还有 ${next7} 条要出`, cls: 'sch', go: 'posts?status=scheduled' },
    { k: '排队中', v: cnt('queued'), sub: '等定时窗口到了再建', cls: 'que', go: 'posts?status=queued' },
    { k: '到时间·待确认', v: due, sub: due ? '定时已过，表里没改成已发' : '后台和排期表一致', cls: due ? 'due' : 'ok', go: 'posts?due=1' },
    { k: '本周已发', v: thisW, delta: thisW - lastW, sub: `上周整周 ${lastW} 条`, cls: 'pub', go: `posts?status=published&from=${wk0}&to=${wk1}` },
    { k: '粉丝合计', v: fAny ? fTotal : null, delta: fAny ? fDelta : null, sub: fAsof ? `截至 ${md(fAsof)} 的复盘快照` : '还没有快照', cls: 'fans', go: 'analytics' },
  ];
  const stats = Object.fromEntries(ACTIVE.map(pl => [pl.id, pstats(pl.id)]));
  const d = thisW - lastW, cmp = d === 0 ? '和上周持平' : d > 0 ? `比上周多 ${d} 条` : `比上周少 ${-d} 条`;
  const quiet = ACTIVE.filter(pl => stats[pl.id].days != null && stats[pl.id].days >= 7);
  const silent = quiet.filter(pl => !stats[pl.id].due).map(pl => pl.short), lagging = quiet.filter(pl => stats[pl.id].due).map(pl => pl.short);
  const dueBy = ACTIVE.map(pl => [pl.short, stats[pl.id].due]).filter(x => x[1]).sort((a, b) => b[1] - a[1]);
  const summary = `<b>本周小结</b>（${md(wk0)}–${md(wk1)}）：已发 <b>${thisW}</b> 条，${cmp}；今天排了 <b>${todayN}</b> 条；未来 7 天还有 <b>${next7}</b> 条已定时或排队。`
    + (due ? ` 有 <b>${due}</b> 条定时时间已过、排期表还没改成已发（${dueBy.map(x => `${x[0]} ${x[1]}`).join('、')}），要去后台确认。` : ' 后台和排期表一致。')
    + (silent.length ? ` <b>${silent.join('、')}</b> 已经 7 天以上没有新发布。` : '')
    + (lagging.length ? ` <b>${lagging.join('、')}</b> 表里 7 天以上没记已发，多半是定时已过还没确认。` : '')
    + (!silent.length && !lagging.length ? ' 每个平台 7 天内都有发布。' : '');
  const cards = ACTIVE.map(pl => {
    const s = stats[pl.id], [hc, ht] = health(pl, s), f = followers(pl.group);
    return `<div class="pcard" style="--c:${pl.color}" data-go="posts?platform=${pl.id}" role="link" tabindex="0">
      <div class="pcard-h"><div style="min-width:0"><div class="pcard-n">${esc(pl.name)}</div><div class="pcard-a" title="${esc(pl.account)}">${esc(pl.account)}</div></div><span class="health ${hc}">${esc(ht)}</span></div>
      <div class="pcard-m num"><div><b>${s.pub}</b>已发布</div><div><b>${s.sched}</b>已定时</div><div><b>${s.queued + s.draft}</b>排队/草稿</div></div>
      <div class="pcard-f">
        <span class="fans">${f ? `<b class="num">${fmtFull(f.cur.followers)}</b> 粉丝${f.delta != null ? ` <span class="delta ${f.delta > 0 ? 'up' : f.delta < 0 ? 'down' : 'flat'}">${f.delta > 0 ? '+' : ''}${f.delta}</span>` : ''} <small>截至 ${md(f.cur.asof)}</small>` : '<small>没有粉丝快照</small>'}</span>
        <span class="nx" title="${esc(s.next ? s.next.title : '')}">下一条：${s.next ? `${md(s.next.date)} ${s.next.time || ''}${s.next.time_approx ? '<span class="approx">约</span>' : ''} · ${esc(s.next.title)}` : '没有排期'}</span>
        <span>${s.due ? `<span class="pill st-due">${s.due} 条到时间·待确认</span>` : `本月已发 ${s.month} 条`}${s.paused ? ` · 暂停 ${s.paused}` : ''}</span>
      </div></div>`;
  });
  const inactive = PLIST.filter(pl => !pl.task && !ACTIVE.includes(pl)).map(pl => `<div class="pcard" style="--c:${pl.color};opacity:.8"><div class="pcard-h"><div><div class="pcard-n">${esc(pl.name)}</div><div class="pcard-a">${esc(pl.account)}</div></div><span class="health h-none">${esc(pl.window)}</span></div><div class="pcard-f" style="margin-top:10px"><span style="white-space:normal">${esc(pl.limits)}</span></div></div>`);
  SUMMARY_TEXT = summary.replace(/<[^>]+>/g, '');
  return `<section class="sec"><div class="kpis">${tiles.map(tile).join('')}</div>${attention(real, stats)}<div class="summary">${summary} <button type="button" class="linkbtn" id="copysum" title="复制成一段纯文字，可以直接发到微信或 Lark 当周报">复制小结</button></div></section>
  <section class="sec"><div class="sec-h"><h2>各平台状态</h2><span class="sub">点卡片看该平台明细 · 粉丝数来自复盘快照，不是实时</span></div><div class="pcards">${cards.join('')}${inactive.join('')}</div></section>
  <section class="sec grid2"><div class="card"><h3>每周发布节奏</h3><div class="mut" style="font-size:12.5px;margin-bottom:6px">按周（周一起）数每个平台的条数；红虚线是本周，浅色是未来的排期</div>${cadence()}<div class="legend">${ACTIVE.map(pl => `<span><i style="background:${pl.color}"></i>${esc(pl.short)}</span>`).join('')}</div></div>
  <div class="card"><h3>全部条目状态 <small>不含头条合集任务</small></h3>${donutStatus(real)}</div></section>`;
}

/* ====================== 今天要做 ====================== */
function windowsTable() {
  const lab = { yes: '能', no: '不能', blocked: '还不能', task: '任务' };
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>平台</th><th>能定时</th><th>窗口</th><th>说明</th></tr></thead><tbody>${PLIST.filter(pl => !pl.task).map(pl => `<tr><td>${ppill(pl.id)}</td><td>${lab[pl.schedule] || esc(pl.schedule)}${pl.needs_qr ? ' <small>要扫码</small>' : ''}</td><td class="num" style="white-space:nowrap">${esc(pl.window)}</td><td class="mut" style="font-size:12.5px;min-width:200px">${esc(pl.limits)}</td></tr>`).join('')}</tbody></table></div>`;
}
function viewOps() {
  const real = P.filter(p => !p.pl.task);
  const today = real.filter(p => p.date === TODAY && p.status !== 'skipped').sort(byTime);
  const due = real.filter(p => p.due).sort((a, b) => b.dtc.localeCompare(a.dtc));
  const days = []; for (let i = 1; i <= 7; i++) { const d = addDays(TODAY, i); days.push({ d, items: real.filter(p => p.date === d && p.status !== 'skipped').sort(byTime) }); }
  const paused = real.filter(p => p.status === 'paused').sort(byTime);
  const tasks = P.filter(p => p.pl.task && p.status !== 'published').sort(byTime);
  const dueGroups = ACTIVE.map(pl => ({ pl, items: due.filter(p => p.platform === pl.id) })).filter(g => g.items.length).sort((a, b) => b.items.length - a.items.length);
  // 今天要动手的：不是「已定时」就能自动发出去的那些
  const qb = qrBatches(real);
  const acts = [];
  const micro = real.filter(p => p.platform === 'toutiao_micro' && p.status === 'queued' && p.date && p.date <= TODAY).sort(byTime);
  const microNow = micro.filter(p => p.date === TODAY), microMiss = micro.filter(p => p.date < TODAY);
  if (microNow.length) acts.push({ k: '微头条今天手发', note: '微头条没有定时，只能当天从草稿箱发；发前重勾「个人观点」', cls: 'warn', items: microNow.map(p => [p, `今天 ${p.dtc ? p.dtc.slice(11) : ''}${p.due ? '（已到手发时间，表里还没记已发）' : ''}`]) });
  if (microMiss.length) acts.push({ k: '微头条错过的', note: '排的日子过了、表里还写着排队：补发，或者把表改成不发', cls: 'bad', items: microMiss.map(p => [p, `${md(p.date)} 的，错过了`]) });
  if (qb.length && qb[0].day <= TODAY) acts.push({ k: '公众号今天可以扫码', note: `这一批 ${qb[0].items.length} 篇一次扫完，最晚 ${md(qb[0].deadlineDate)} ${qb[0].deadline ? qb[0].deadline.slice(11) : ''} 前`, cls: 'warn', items: qb[0].items.map(p => [p, `${md(p.date)} 发`]) });
  const tooClose = real.filter(p => p.platform === 'toutiao_article' && p.status === 'queued' && !p.due && p.dtc && hoursAhead(p) >= 0 && hoursAhead(p) < (WIN_MIN_H.toutiao_article || 0)).sort(byTime);
  if (tooClose.length) acts.push({ k: '头条文章来不及定时', note: '头条只能定 2 小时后的时间：直接发，或者把表里的时间改晚', cls: 'bad', items: tooClose.map(p => [p, `${p.dtc.slice(11)} 发，离现在不到 2 小时`]) });
  const collReady = tasks.filter(p => p.date && p.date <= TODAY);
  if (collReady.length) acts.push({ k: '头条建合集', note: '5 篇都发出后才能建；不算发布量', cls: 'muted', items: collReady.map(p => [p, '']) });
  const winOpen = real.filter(p => p.status === 'queued' && !p.due && WIN[p.platform] && !p.pl.needs_qr && p.platform !== 'toutiao_micro' && p.date && p.date >= TODAY && winOpenNow(p)).sort(byTime);
  if (winOpen.length) acts.push({ k: '窗口已开，可以建定时', note: '还在排队、但离发布时间已经进了平台允许提前的范围（头条 7 天、小红书 14 天、知乎 48 小时，按钟点算）', cls: 'muted', items: winOpen.map(p => [p, `${md(p.date)} ${p.dtc ? p.dtc.slice(11) : ''} 发 · 最多提前 ${p.platform === 'zhihu' ? '48 小时' : `${WIN[p.platform]} 天`}`]) });
  const actHtml = acts.length ? acts.map(g => `<div class="card act act-${g.cls}"><h3>${esc(g.k)} <small>${g.items.length}</small></h3><div class="mut" style="font-size:12.5px;margin-bottom:8px">${esc(g.note)}</div><div class="day-list">${g.items.map(([p, x]) => itemRow(p, esc(x))).join('')}</div></div>`).join('') : '<div class="empty">今天没有要动手的：已定时的会自动发</div>';
  const qrCard = `<div class="card"><h3>公众号扫码计划 <small>${qb.reduce((a, b) => a + b.items.length, 0)} 篇待定</small></h3><div class="mut" style="font-size:12.5px;margin-bottom:8px">公众号定时最多提前 6 天、每次都要她本人扫码，所以把能一起定的凑成一批：批次日 = 这批里最晚才能定的那篇的「发布日 − 6 天」，最晚 = 这批里最早要发的那篇</div>${qb.length ? qb.map((b, i) => `<div class="batch"><div class="batch-h"><b>${i === 0 ? '下次扫码' : `第 ${i + 1} 批`}：${b.day <= TODAY ? '今天就能扫' : `${md(b.day)} 起`}</b> · 一次定 ${b.items.length} 篇 · <span class="${b.deadlineDate <= addDays(TODAY, 2) ? 'bad' : ''}">最晚 ${md(b.deadlineDate)} ${b.deadline ? b.deadline.slice(11) : ''} 前</span></div><div class="day-list">${b.items.map(p => itemRow(p, `${md(p.date)} 发 · ${addDays(p.date, -(WIN[p.platform] || 6)) <= TODAY ? '现在就能定' : `${md(addDays(p.date, -(WIN[p.platform] || 6)))} 起可定`}`)).join('')}</div></div>`).join('') : '<div class="empty">公众号没有等扫码的草稿</div>'}</div>`;
  const icsUrl = new URL('data/schedule.ics', location.href).href;
  const icsCard = `<div class="card"><h3>订阅到手机日历 <small>${fmtFull(D.meta.ics_events)} 条</small></h3><div class="mut" style="font-size:12.5px;margin-bottom:8px">未来 60 天的已定时、草稿和两周内的排队条目，加上扫码日、微头条手发日、建合集日（这三种在 iPhone 日历里带提醒；Google 日历对订阅日历用它自己的通知设置）。iPhone：设置 → 日历 → 账户 → 添加订阅日历，贴这个地址；Google 日历：其他日历 → 通过网址添加。日历每隔几小时自动刷新。</div><div class="icsrow"><code id="icsurl">${esc(icsUrl)}</code><button type="button" class="btn" id="icscopy">复制地址</button><a class="btn" href="${esc(icsUrl.replace(/^https?:/, 'webcal:'))}" style="text-decoration:none">在日历里打开</a></div></div>`;
  const lastRun = {}; D.activity.forEach(a => { if (!lastRun[a.log] || a.ts > lastRun[a.log]) lastRun[a.log] = a.ts; });
  const runLine = Object.entries(lastRun).map(([k, v]) => `${esc(k)} ${esc(v.slice(5))}`).join(' · ');
  return `<section class="sec"><div class="sec-h"><h2>今天 · ${mdw(TODAY)}</h2><span class="sub">现在 ${NOW.slice(11)} WIB · ${today.length} 条</span></div>${today.length ? `<div class="day-list">${today.map(p => itemRow(p)).join('')}</div>` : '<div class="empty">今天没有排任何内容</div>'}</section>
  <section class="sec"><div class="sec-h"><h2>今天要动手的</h2><span class="sub">不是「已定时」就能自动发出去的那些</span></div><div class="grid2">${actHtml}</div></section>
  <section class="sec"><div class="sec-h"><h2>到时间·待后台确认 <span class="pill st-due">${due.length}</span></h2><span class="sub">定时时间已过、排期表还写着已定时/排队：后台看一眼，发出去了就把表改成已发，没发的补发</span></div>${due.length ? dueGroups.map(g => `<details class="fold"${g.items.length <= 12 ? ' open' : ''}><summary><span>${ppill(g.pl.id)} ${g.items.length} 条</span><small>${md(g.items[g.items.length - 1].date)} – ${md(g.items[0].date)}</small></summary><div class="day-list">${g.items.map(p => itemRow(p)).join('')}</div></details>`).join('') : '<div class="empty">没有过期未确认的</div>'}</section>
  <section class="sec grid2">
    ${qrCard}
    <div class="card"><h3>各平台定时窗口</h3>${windowsTable()}</div>
  </section>
  <section class="sec"><div class="sec-h"><h2>未来 7 天</h2><span class="sub">${sum(days, d => d.items.length)} 条</span></div>${days.map(d => `<div class="group-h"><b style="color:var(--ink)">${mdw(d.d)}</b><span>${d.items.length} 条</span></div>${d.items.length ? `<div class="day-list">${d.items.map(p => itemRow(p)).join('')}</div>` : '<div class="empty" style="padding:8px">空</div>'}`).join('')}</section>
  <section class="sec grid2">
    <div class="card"><h3>暂停中 <small>${paused.length}</small></h3><div class="mut" style="font-size:12.5px;margin-bottom:8px">排期表写了「停」，多数在等新规出来再改</div>${paused.length ? `<details class="fold"><summary><span>展开</span></summary><div class="day-list">${paused.map(p => itemRow(p)).join('')}</div></details>` : '<div class="empty">没有暂停的</div>'}</div>
    <div class="card"><h3>头条合集任务 <small>${tasks.length}</small></h3><div class="mut" style="font-size:12.5px;margin-bottom:8px">头条的合集要等 5 篇都发出后才能建，不算发布量</div>${tasks.length ? `<details class="fold"><summary><span>展开</span></summary><div class="day-list">${tasks.map(p => itemRow(p)).join('')}</div></details>` : '<div class="empty">没有待建的合集</div>'}</div>
  </section>
  <section class="sec">${icsCard}</section>
  <section class="sec"><div class="sec-h"><h2>最近操作记录</h2><span class="sub">最近一次：${runLine || '没有记录'} · 下面是最新 12 条</span></div><div class="feed">${D.activity.slice(0, 12).map(a => `<div class="f"><b>${esc(a.title)}</b><span>${esc(a.summary)}</span><small>${esc(a.log)} · ${esc(a.ts)}</small></div>`).join('')}</div></section>`;
}

/* ====================== 排期日历 ====================== */
const state = { tab: 'overview', calMonth: TODAY.slice(0, 7), selDay: TODAY, metric: 'views', fMetric: 'followers' };
function viewCalendar() {
  const real = P.filter(p => !p.pl.task && p.date && p.status !== 'skipped');
  const byDay = new Map();
  real.forEach(p => { const e = byDay.get(p.date) || { n: 0, pub: 0, due: 0, pls: new Set(), items: [] }; e.n++; if (p.status === 'published') e.pub++; if (p.due) e.due++; e.pls.add(p.platform); e.items.push(p); byDay.set(p.date, e); });
  const [y, m] = state.calMonth.split('-').map(Number);
  const start = monday(`${state.calMonth}-01`), dim = new Date(Date.UTC(y, m, 0)).getUTCDate(), last = `${state.calMonth}-${pad2(dim)}`;
  let cells = '';
  for (let d = start, i = 0; i < 42; d = addDays(d, 1), i++) {
    if (i >= 35 && d > last) break;
    const e = byDay.get(d), out = d.slice(0, 7) !== state.calMonth;
    cells += `<div class="d${out ? ' out' : ''}${d === TODAY ? ' today' : ''}${d === state.selDay ? ' sel' : ''}" data-day="${d}"><span class="n">${+d.slice(8)}</span><span class="c${e ? ' has' : ''}">${e ? e.n : ''}</span>${e ? `<div class="dots">${[...e.pls].slice(0, 8).map(id => `<i style="background:${PL[id].color}" title="${esc(PL[id].short)}"></i>`).join('')}</div>` : ''}${e && e.due ? `<span class="due-n">${e.due} 待确认</span>` : ''}</div>`;
  }
  const sel = byDay.get(state.selDay), selItems = sel ? sel.items.slice().sort(byTime) : [];
  const dates = real.map(p => p.date).sort(), from = dates[0], to = dates[dates.length - 1];
  const curW = monday(TODAY);
  const weeks = D.plan.weeks.map(w => `<div class="wk${w.start === curW ? ' cur' : w.end < TODAY ? ' past' : ''}"><b>${esc(w.week || '')}${w.series ? ` · ${esc(w.series)}` : ''} ${esc(w.name)}</b><small>${md(w.start)} – ${md(w.end)}${w.items ? ` · 日历里 ${w.items.length} 项` : ''}</small></div>`).join('');
  return `<section class="sec cal-grid"><div class="card"><div class="cal-h"><button class="btn" data-cal="-1" aria-label="上个月">‹</button><b>${y} 年 ${m} 月</b><button class="btn" data-cal="1" aria-label="下个月">›</button><button class="btn" data-cal="0" style="margin-left:auto">回到本月</button></div><div class="cal">${WD.slice(1).concat(WD[0]).map(w => `<div class="wd">周${w}</div>`).join('')}${cells}</div><div class="legend">${ACTIVE.map(pl => `<span><i style="background:${pl.color};border-radius:50%"></i>${esc(pl.short)}</span>`).join('')}</div></div>
  <div class="card"><h3>${mdw(state.selDay)} <small>${selItems.length} 条</small></h3>${selItems.length ? `<div class="day-list">${selItems.map(p => itemRow(p)).join('')}</div>` : '<div class="empty">这天没有排期</div>'}</div></section>
  <section class="sec"><div class="card"><h3>全程热力图 <small>${md(from)} → ${md(to)} · 颜色越深当天条数越多，点格子看那天</small></h3><div class="heat-wrap">${svgHeatmap(byDay, from, to)}</div></div></section>
  <section class="sec"><div class="sec-h"><h2>内容日历 · 每周主题</h2><span class="sub">来自两份内容日历（12-24 → 6-30）</span></div><div class="weeks">${weeks}</div></section>`;
}

/* ====================== 合集进度 ====================== */
function viewSeries() {
  const { base, cards, hooks, y27 } = seriesOrdered(), cols = ACTIVE;
  const row = s => {
    const ps = P.filter(p => p.series === s.id && !p.pl.task);
    if (!ps.length && !s.start) return '';
    const cells = cols.map(pl => {
      const q = ps.filter(p => p.platform === pl.id && p.status !== 'skipped' && p.status !== 'rejected');
      if (!q.length) return '<td><span class="cell c-none">·</span></td>';
      const pub = q.filter(p => p.status === 'published').length, sch = q.filter(p => p.status === 'scheduled').length, pau = q.filter(p => p.status === 'paused').length, due = q.filter(p => p.due).length;
      const cls = pub === q.length ? 'c-done' : pub ? 'c-part' : pau === q.length ? 'c-pau' : sch ? 'c-sch' : 'c-que';
      return `<td><span class="cell ${cls}" data-go="posts?series=${s.id}&platform=${pl.id}" title="${esc(pl.name)} · ${esc(s.name)}：已发 ${pub}，已定时 ${sch}，共 ${q.length}${due ? `，${due} 条待确认` : ''}">${pub}/${q.length}${due ? '<sup>!</sup>' : ''}<small><i style="width:${(pub / q.length * 100).toFixed(0)}%"></i></small></span></td>`;
    });
    const total = ps.filter(p => p.status !== 'skipped').length, pubAll = ps.filter(p => p.status === 'published').length;
    return `<tr class="srow"><td><b title="${esc(s.name)}">${esc(s.name)}</b><small>${esc(s.id)}${s.week ? ` · ${esc(s.week)} ${md(s.start)}–${md(s.end)}` : s.start ? ` · ${md(s.start)}–${md(s.end)}` : s.year ? ` · ${s.year}` : ''} · 已发 ${pubAll}/${total}</small></td>${cells.join('')}</tr>`;
  };
  const sep = t => `<tr class="sep"><td colspan="${cols.length + 1}">${t}</td></tr>`;
  const head = `<tr><th>系列</th>${cols.map(pl => `<th>${ppill(pl.id)}</th>`).join('')}</tr>`;
  const body = sep('2026 年 · 八个基础系列') + base.map(row).join('') + sep('速查卡 · 合集钩子') + cards.concat(hooks).map(row).join('') + sep('2027 年 · 每周一个主题（S1–S25）') + y27.map(row).join('');
  const colls = D.collections.slice().sort((a, b) => a.platform.localeCompare(b.platform) || String(a.name).localeCompare(String(b.name), 'zh'));
  return `<section class="sec"><div class="sec-h"><h2>系列 × 平台 完成度</h2><span class="sub">格子 = 已发/应发。绿 全发完 · 黄 发了一部分 · 蓝 都已定时 · 灰 还在排队 · ! 有到时间待确认的 · 点格子看明细</span></div><div class="card" style="padding:0"><div class="tbl-wrap"><table class="matrix"><thead>${head}</thead><tbody>${body}</tbody></table></div></div></section>
  <section class="sec"><div class="sec-h"><h2>各平台合集</h2><span class="sub">${colls.length} 个 · 来自总表「合集」页和排期表里的合集列</span></div><div class="card" style="padding:0"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>平台</th><th>合集</th><th>对应系列</th><th>状态</th><th>条目</th><th>备注</th></tr></thead><tbody>${colls.map(c => { const cnt = Object.entries(c.counts || {}); return `<tr><td>${ppill(c.platform)}</td><td>${esc(c.name)}</td><td>${c.series && SERIES[c.series] ? esc(SERIES[c.series].name) : esc(c.series || '')}</td><td style="white-space:nowrap">${esc(c.status || '')}</td><td style="white-space:nowrap">${cnt.length ? cnt.map(([k, v]) => `${stName(k)} ${v}`).join('，') : '<span class="mut">—</span>'}</td><td class="mut" style="font-size:12.5px">${esc(c.note || '')}</td></tr>`; }).join('')}</tbody></table></div></div></section>`;
}

/* ====================== 数据分析 ====================== */
function viewAnalytics() {
  const rows = GROUPS.map(g => { const pls = PLIST.filter(p => p.group === g && !p.task), snaps = snapsFor(g); return { g, pls, snaps, latest: snaps[snaps.length - 1] || null, f: followers(g) }; });
  const xs = [...new Set(D.snapshots.account.map(s => s.asof.slice(0, 10)))].sort();
  const METRICS = { followers: '粉丝总数', views: '阅读/观看', exposure: '曝光/展现', likes: '点赞', net: '本期净增' };
  const fm = state.fMetric;
  const lines = rows.map(r => ({ name: r.pls[0].name, color: r.pls[0].color, points: r.snaps.filter(s => s[fm] != null).map(s => ({ x: s.asof.slice(0, 10), y: s[fm] })) })).filter(l => l.points.length);
  const inter = l => { if (!l) return null; const vs = [l.likes, l.favorites, l.comments, l.shares, l.wow].filter(v => v != null); return vs.length ? sum(vs) : null; };
  const tbl = `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>平台</th><th class="r">粉丝</th><th class="r">变化</th><th class="r">阅读/观看</th><th class="r">曝光</th><th class="r">互动</th><th>统计区间</th><th>快照</th></tr></thead><tbody>${rows.map(r => { const l = r.latest; return `<tr><td style="white-space:nowrap">${ppill(r.pls[0].id)}${r.pls.length > 1 ? ` <small>+${r.pls.slice(1).map(p => esc(p.short)).join('+')}</small>` : ''}</td><td class="r num"><b>${r.f ? fmtFull(r.f.cur.followers) : '—'}</b></td><td class="r num">${r.f && r.f.delta != null ? `<span class="delta ${r.f.delta > 0 ? 'up' : r.f.delta < 0 ? 'down' : 'flat'}">${r.f.delta > 0 ? '+' : ''}${r.f.delta}</span><br><small>较 ${md(r.f.prev.asof)}</small>` : '—'}</td><td class="r num">${l ? fmt(l.views) : '—'}</td><td class="r num"${l && l.approx ? ' title="后台给的是约数（如 2.4万）"' : ''}>${l ? (l.approx ? '≈' : '') + fmt(l.exposure) : '—'}</td><td class="r num">${l ? fmt(inter(l)) : '—'}</td><td class="mut" style="font-size:12px;min-width:160px">${l ? esc(l.window || '') : ''}</td><td class="mut num" style="font-size:12px;white-space:nowrap">${l ? md(l.asof) + (l.status && l.status !== '正常' ? `<br>${esc(l.status)}` : '') : '没有'}</td></tr>`; }).join('')}</tbody></table></div>`;
  const funnels = rows.filter(r => r.latest && (r.latest.exposure != null || r.latest.views != null)).map(r => {
    const l = r.latest, steps = [['曝光/展现', l.exposure], ['阅读/观看', l.views], ['互动（赞+藏+评+转）', inter(l)], ['净增粉丝', l.net]].filter(s => s[1] != null);
    return `<div class="card"><h3>${ppill(r.pls[0].id)} <small>${esc(l.window || '')} · 截至 ${md(l.asof)}</small></h3>${hbars(steps.map(s => ({ label: s[0], v: s[1], color: r.pls[0].color })))}${l.views && l.exposure ? `<div class="mut" style="font-size:12.5px;margin-top:6px">点击率 ${(l.views / l.exposure * 100).toFixed(1)}%</div>` : ''}</div>`;
  });
  const MK = { views: '阅读/观看', likes: '点赞', favorites: '收藏', comments: '评论', exposure: '曝光' }, mk = state.metric;
  const withM = P.filter(p => p.metrics && p.metrics[mk] != null).sort((a, b) => b.metrics[mk] - a.metrics[mk]), top = withM.slice(0, 15);
  const topHtml = top.length ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>标题</th><th>平台</th><th>系列</th><th>发布</th><th class="r">${MK[mk]}</th><th class="r">点赞</th><th class="r">收藏</th><th class="r">评论</th><th>截至</th></tr></thead><tbody>${top.map((p, i) => `<tr class="row" data-id="${esc(p.id)}"><td class="num">${i + 1}</td><td class="title-cell"><div class="ell" title="${esc(p.title)}">${esc(p.title)}</div></td><td>${ppill(p.platform)}</td><td style="white-space:nowrap">${p.sr ? esc(p.sr.short || p.sr.name) : ''}</td><td class="num">${md(p.date)}</td><td class="r num"><b>${fmtFull(p.metrics[mk])}</b></td><td class="r num">${fmt(p.metrics.likes)}</td><td class="r num">${fmt(p.metrics.favorites)}</td><td class="r num">${fmt(p.metrics.comments)}</td><td class="mut num" style="font-size:12px">${md(p.metrics.asof)}</td></tr>`).join('')}</tbody></table></div>` : '<div class="empty">还没有单篇数据</div>';
  const agg = key => { const o = {}; P.filter(p => p.metrics && p.metrics.views != null && p[key]).forEach(p => { const e = o[p[key]] || (o[p[key]] = { n: 0, v: 0 }); e.n++; e.v += p.metrics.views; }); return o; };
  const svRows = Object.entries(agg('series')).map(([sid, e]) => ({ label: esc(SERIES[sid] ? (SERIES[sid].short || SERIES[sid].name) : sid), v: Math.round(e.v / e.n), sub: `${e.n} 篇` })).sort((a, b) => b.v - a.v);
  const pvRows = Object.entries(agg('platform')).map(([pid, e]) => ({ label: ppill(pid), v: Math.round(e.v / e.n), sub: `${e.n} 篇`, color: PL[pid].color })).sort((a, b) => b.v - a.v);
  const MKEYS = [['followers', '粉丝'], ['exposure', '曝光'], ['views', '阅读'], ['ctr', '点击率'], ['likes', '点赞'], ['wow', '在看'], ['favorites', '收藏'], ['comments', '评论'], ['shares', '分享'], ['fans_from_post', '涨粉'], ['dm', '私信']];
  const avail = Object.fromEntries(GROUPS.map(g => [g, new Set()]));
  D.snapshots.account.forEach(s => { if (avail[s.platform]) MKEYS.forEach(([k]) => { if (s[k] != null) avail[s.platform].add(k); }); });
  D.snapshots.posts.forEach(s => { const g = PL[s.platform] && PL[s.platform].group; if (g && avail[g]) MKEYS.forEach(([k]) => { if (s[k] != null) avail[g].add(k); }); });
  const availTbl = `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>平台</th>${MKEYS.map(([, l]) => `<th style="text-align:center">${l}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr><td style="white-space:nowrap">${ppill(r.pls[0].id)}</td>${MKEYS.map(([k]) => `<td style="text-align:center">${avail[r.g].has(k) ? '<span style="color:var(--ok);font-weight:700">✓</span>' : '<span class="mut">—</span>'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const fresh = rows.map(r => `<div><span>${ppill(r.pls[0].id)}</span>${r.latest ? `<span class="num">${daysBetween(r.latest.asof.slice(0, 10), TODAY)} 天前 <small>${md(r.latest.asof)}</small></span>` : '<span class="mut">没有快照</span>'}</div>`).join('');
  return `<section class="sec"><div class="sec-h"><h2>账号总览</h2><span class="sub">数字来自复盘底表的账号快照（人工从各后台抄的），不是实时</span></div><div class="card" style="padding:0">${tbl}</div></section>
  <section class="sec"><div class="card"><div class="sec-h" style="margin:0 0 8px"><h3 style="margin:0">走势 · ${METRICS[fm]}</h3><div class="seg">${Object.entries(METRICS).map(([k, v]) => `<button type="button" data-fm="${k}" class="${k === fm ? 'on' : ''}">${v}</button>`).join('')}</div></div>${lines.length ? svgLines(lines, xs) + `<div class="legend">${lines.map(l => `<span><i style="background:${l.color}"></i>${esc(l.name)}</span>`).join('')}</div>` : '<div class="empty">这项还没有数据</div>'}<div class="mut" style="font-size:12.5px;margin-top:6px">目前只有 ${xs.length} 次快照（${xs.map(md).join('、')}）。每次复盘往复盘底表加一行，这里就多一个点。</div></div></section>
  <section class="sec"><div class="sec-h"><h2>漏斗 · 曝光 → 阅读 → 互动 → 涨粉</h2><span class="sub">按最新一次账号快照</span></div><div class="grid3">${funnels.join('') || '<div class="empty">没有带曝光或阅读的快照</div>'}</div></section>
  <section class="sec"><div class="card"><div class="sec-h" style="margin:0 0 8px"><h3 style="margin:0">内容排行 <small>${withM.length} 篇有数据</small></h3><div class="seg">${Object.entries(MK).map(([k, v]) => `<button type="button" data-metric="${k}" class="${k === mk ? 'on' : ''}">${v}</button>`).join('')}</div></div>${topHtml}</div></section>
  <section class="sec grid3"><div class="card"><h3>各系列篇均阅读</h3>${svRows.length ? hbars(svRows) : '<div class="empty">没有数据</div>'}</div><div class="card"><h3>各平台篇均阅读</h3>${pvRows.length ? hbars(pvRows) : '<div class="empty">没有数据</div>'}</div><div class="card"><h3>快照新鲜度</h3><div class="dlist">${fresh}</div><div class="mut" style="font-size:12.5px;margin-top:10px">补数据：往 <code>dashboard/pipeline/metrics_manual.csv</code> 加一行（日期、平台、粉丝总数、阅读…），重跑脚本即可。</div></div></section>
  <section class="sec"><div class="sec-h"><h2>各平台后台给过哪些数</h2><span class="sub">按已有快照统计：✓ 抄到过，— 没抄到过或后台不给；没有的数在表里是空，不是 0</span></div><div class="card" style="padding:0">${availTbl}</div></section>`;
}

/* ====================== 全部明细 ====================== */
const F = { platform: new Set(), status: new Set(), series: '', q: '', from: '', to: '', hook: false, due: false, limit: 150, sort: 'date', dir: 1 };
function sorter() {
  const k = F.sort, dir = F.dir, pi = Object.fromEntries(PLIST.map((p, i) => [p.id, i]));
  const key = p => k === 'date' ? (p.dtc || '9999') : k === 'platform' ? pi[p.platform] : k === 'status' ? ST_ORDER.indexOf(p.status) : k === 'series' ? (p.sr ? p.sr.name : '') : k === 'code' ? (p.code || '') : (p.title || '');
  return (a, b) => { const x = key(a), y = key(b); return ((x < y ? -1 : x > y ? 1 : 0) * dir) || byTime(a, b); };
}
function applyQS(qs) {
  F.platform = new Set((qs.get('platform') || '').split(',').filter(Boolean)); F.status = new Set((qs.get('status') || '').split(',').filter(Boolean));
  F.series = qs.get('series') || ''; F.q = qs.get('q') || ''; F.from = qs.get('from') || ''; F.to = qs.get('to') || ''; F.hook = qs.get('hook') === '1'; F.due = qs.get('due') === '1'; F.limit = 150;
}
function filtered() {
  const q = F.q.trim().toLowerCase();
  return P.filter(p => (!F.platform.size || F.platform.has(p.platform)) && (!F.status.size || F.status.has(p.status)) && (!F.series || p.series === F.series)
    && (!F.hook || p.hook) && (!F.due || p.due) && (!F.from || (p.date || '') >= F.from) && (!F.to || (p.date || '9999') <= F.to)
    && (!q || [p.title, p.code, p.collection, p.status_raw].some(s => (s || '').toLowerCase().includes(q)))).sort(sorter());
}
function viewPosts() {
  const rows = filtered(), shown = rows.slice(0, F.limit), { base, cards, hooks, y27 } = seriesOrdered();
  const sopts = [...base, ...cards, ...hooks, ...y27].map(s => `<option value="${s.id}"${F.series === s.id ? ' selected' : ''}>${esc(s.name)}</option>`).join('');
  const pchips = PLIST.filter(pl => ACTIVE.includes(pl) || pl.task).map(pl => `<button type="button" class="fchip${F.platform.has(pl.id) ? ' on' : ''}" style="--c:${pl.color}" data-fp="${pl.id}">${esc(pl.short)}</button>`).join('');
  const schips = ST_ORDER.filter(st => P.some(p => p.status === st)).map(st => `<button type="button" class="fchip${F.status.has(st) ? ' on' : ''}" data-fs="${st}">${stName(st)}</button>`).join('')
    + `<button type="button" class="fchip${F.due ? ' on' : ''}" data-fdue="1" style="--c:var(--warn)">到时间·待确认</button><button type="button" class="fchip${F.hook ? ' on' : ''}" data-fhook="1" style="--c:var(--red)">只看钩子</button>`;
  const stats = ST_ORDER.map(st => [st, rows.filter(p => p.status === st).length]).filter(x => x[1]);
  return `<section class="sec"><div class="filters"><input type="search" id="fq" placeholder="搜标题 / 编号 / 合集 / 表里原话" value="${esc(F.q)}"><select id="fseries"><option value="">全部系列</option>${sopts}</select><input type="date" id="ffrom" value="${F.from}" title="起"><input type="date" id="fto" value="${F.to}" title="止"><button type="button" class="btn" id="fclear">清除</button><button type="button" class="btn" id="fcsv">导出 CSV</button></div><div class="fchips">${pchips}</div><div class="fchips">${schips}</div>
  <div class="count">共 <b>${rows.length}</b> 条${stats.length ? ' · ' + stats.map(([st, n]) => `${stName(st)} ${n}`).join('，') : ''}${rows.length > shown.length ? `，先显示 ${shown.length} 条` : ''}</div>
  <div class="card" style="padding:0"><div class="tbl-wrap"><table class="tbl"><thead><tr>${[['date', '日期'], ['', '时间'], ['platform', '平台'], ['code', '编号'], ['title', '标题'], ['series', '系列'], ['status', '状态'], ['', '合集'], ['', '来源']].map(([k, l]) => k ? `<th><button type="button" class="sortbtn${F.sort === k ? ' on' : ''}" data-sort="${k}">${l}${F.sort === k ? (F.dir > 0 ? ' ▲' : ' ▼') : ''}</button></th>` : `<th>${l}</th>`).join('')}</tr></thead><tbody>${shown.map(p => `<tr class="row" data-id="${esc(p.id)}"><td class="num" style="white-space:nowrap">${p.date ? mdw(p.date) : '—'}</td><td class="num">${p.time ? esc(p.time) : '—'}${p.time_approx ? '<span class="approx">约</span>' : ''}</td><td>${ppill(p.platform)}</td><td>${p.code ? `<code>${esc(p.code)}</code>` : ''}</td><td class="title-cell"><div class="ell" title="${esc(p.title)}">${esc(p.title)}${p.hook ? '<span class="hookmark">钩子</span>' : ''}</div></td><td style="white-space:nowrap">${p.sr ? esc(p.sr.short || p.sr.name) : ''}</td><td style="white-space:nowrap">${pill(p.status, p.due)}</td><td class="mut coll" title="${esc(p.collection || '')}">${esc(p.collection || '')}</td><td class="mut" style="font-size:12px;white-space:nowrap">${esc(p.source || '')}</td></tr>`).join('')}</tbody></table></div></div>${rows.length > shown.length ? `<button type="button" class="btn btn-more" id="fmore">再显示 150 条（还有 ${rows.length - shown.length} 条）</button>` : ''}</section>`;
}
function exportCSV(rows) {
  const cols = [['日期', p => p.date], ['时间', p => p.time], ['平台', p => p.pl.name], ['编号', p => p.code], ['标题', p => p.title], ['系列', p => p.sr ? p.sr.name : p.series],
    ['状态', p => stName(p.status) + (p.due ? '（到时间待确认）' : '')], ['表里原话', p => p.status_raw], ['合集', p => p.collection], ['钩子', p => p.hook ? '是' : ''], ['来源', p => p.source],
    ['阅读', p => p.metrics && p.metrics.views], ['点赞', p => p.metrics && p.metrics.likes], ['收藏', p => p.metrics && p.metrics.favorites], ['评论', p => p.metrics && p.metrics.comments], ['数据截至', p => p.metrics && p.metrics.asof], ['链接', p => p.url]];
  const cell = (v, sep) => { const s = v == null ? '' : String(v); if (sep === '\t') return s.replace(/[\t\r\n]+/g, ' '); return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const table = sep => [cols.map(c => c[0]).join(sep)].concat(rows.map(p => cols.map(c => cell(c[1](p), sep)).join(sep))).join('\r\n');
  if (IS_WECHAT_UA || !('download' in document.createElement('a'))) {
    // 微信内置浏览器不让下载文件：复制成制表符分隔的文本，贴到 Excel、WPS 或备忘录都成表
    copyText(table('\t'), `微信里不能下载文件，已把 ${rows.length} 行复制成文本；要文件请点右上角「在浏览器打开」`);
    return;
  }
  const csv = '\ufeff' + table(',');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' })); a.download = `看板明细_${TODAY}.csv`;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 800);
}

/* ====================== 数据说明 ====================== */
function viewAbout() {
  const m = D.meta;
  return `<section class="sec about"><div class="grid2"><div class="card"><h3>这些数字从哪来</h3><p>脚本 <code>dashboard/pipeline/build_dashboard.py</code> 读「印尼法规出海系列」文件夹里最新版的这几份文件，合成 JSON 放到 <code>dashboard/data/</code>；网页只读 JSON，不连任何平台后台。</p><div class="tbl-wrap"><table class="tbl"><thead><tr><th>文件</th><th>版本</th><th>改动时间</th></tr></thead><tbody>${m.sources.map(s => `<tr><td>${esc(s.label)}<br><small>${esc(s.file)}</small></td><td class="num">v${esc(s.version)}</td><td class="num" style="white-space:nowrap">${esc(s.mtime)}</td></tr>`).join('')}</tbody></table></div><p style="margin-top:10px">本次生成：<b>${esc(m.built_at)}</b>（${esc(m.tz)}）。${m.warnings && m.warnings.length ? `<br>脚本提醒 ${m.warnings.length} 条：<ul>${m.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '脚本没有提醒，所有条目都对上了。'}</p></div>
  <div class="card"><h3>怎么更新</h3><ol style="padding-left:20px;margin:6px 0"><li>排期表、知乎排队表、rednote 排期、复盘底表照常改（文件名 _vN 往上加，脚本自动取最新的）。</li><li>在仓库里跑：<pre>python dashboard/pipeline/build_dashboard.py</pre></li><li>提交 <code>dashboard/data/</code> 并推到 master，几分钟后网页就是新的。</li></ol><p>粉丝、阅读这些后台数字脚本抓不到，要人从后台抄进复盘底表（每周复盘）或 <code>dashboard/pipeline/metrics_manual.csv</code>（随手补一行）。</p>
  <h3 style="margin-top:14px">状态怎么读</h3><ul><li>${pill('published')} 排期表写了已发/发表时间，或复盘底表有这篇的发布记录。</li><li>${pill('scheduled')} 后台已经建好定时。</li><li>${pill('queued')} 在排期队列里，窗口到了再建定时。</li><li>${pill('draft')} 在平台草稿箱，还没定时（公众号的要她扫码）。</li><li>${pill('paused')} 排期表写了「停」，多数在等新规出来。</li><li>${pill('scheduled', true)} 定时时间已过、表里还没改成已发：后台看一眼再改表。</li><li>时间带「约」的，是表里没写时间、按平台惯常时段估的。</li></ul></div></div>
  <div class="card" style="margin-top:14px"><h3>口径</h3><ul><li>时间一律 WIB（雅加达，UTC+7）。小红书、头条后台选择器显示北京时间，表里已换算。</li><li>「发布量」只数七个发内容的平台；头条合集是任务，不算。</li><li>「本周」从周一到周日，比较的是上周整周。</li><li>粉丝合计 = 每个账号最新一次快照相加（公众号文章和贴图是同一个号，头条文章和微头条也是）。</li><li>同一篇在不同平台各算一条；同一平台里按「编号」合并几份表的记录，最新改动的表说了算。</li><li>「已到时间·待确认」是网页按现在的 WIB 时间现算的，不是脚本生成时算的。</li></ul></div></section>`;
}

/* ====================== 抽屉 ====================== */
function openPost(id) {
  const p = P.find(x => x.id === id); if (!p) return;
  const m = p.metrics;
  const mrows = m ? [['曝光', m.exposure], ['阅读/观看', m.views], ['点赞', m.likes], ['收藏', m.favorites], ['评论', m.comments], ['分享', m.shares], ['在看/喜欢', m.wow], ['涨粉', m.fans_from_post]].filter(x => x[1] != null) : [];
  $('.drawer-in', $('#drawer')).innerHTML = `<div class="drawer-h"><h3>${esc(p.title)}${p.hook ? '<span class="hookmark">钩子</span>' : ''}</h3><button type="button" class="icon-btn" data-close aria-label="关闭">✕</button></div>
  <div>${ppill(p.platform)} ${pill(p.status, p.due)}${p.code ? ` <code>${esc(p.code)}</code>` : ''}</div>
  <dl class="kv"><dt>时间</dt><dd class="num">${p.date ? mdw(p.date) : '—'} ${p.time ? esc(p.time) : ''}${p.time_approx ? '<span class="approx">（估）</span>' : ''} WIB</dd>
  <dt>系列</dt><dd>${p.sr ? esc(p.sr.name) : esc(p.series || '—')}</dd>${p.collection ? `<dt>合集</dt><dd>${esc(p.collection)}</dd>` : ''}
  <dt>表里原话</dt><dd>${esc(p.status_raw || '—')}</dd><dt>来源</dt><dd>${esc(p.source || '—')}${p.srcs > 1 ? `（${p.srcs} 份表都有）` : ''}</dd>${p.note ? `<dt>备注</dt><dd>${esc(p.note)}</dd>` : ''}
  ${p.url ? `<dt>链接</dt><dd><a href="${esc(p.url)}" target="_blank" rel="noopener">打开 ↗</a></dd>` : ''}<dt>账号</dt><dd>${esc(p.pl.account)}</dd></dl>
  ${m ? `<h3 style="font-size:14px;margin:10px 0 4px">单篇数据 <small>截至 ${esc(m.asof)}</small></h3><div class="mgrid">${mrows.map(x => `<div>${x[0]}<b class="num">${fmtFull(x[1])}</b></div>`).join('')}${m.ctr != null ? `<div>点击率<b class="num">${m.ctr}%</b></div>` : ''}</div>` : '<p class="mut" style="font-size:13px">还没有这篇的后台数据</p>'}
  <p style="margin-top:14px"><a class="btn" href="#posts?platform=${p.platform}${p.series ? `&series=${p.series}` : ''}" data-close style="text-decoration:none;display:inline-block">看同平台同系列的其他条</a></p>`;
  $('#drawer').hidden = false; document.body.style.overflow = 'hidden';
}
function closeDrawer() { $('#drawer').hidden = true; document.body.style.overflow = ''; }

/* ====================== 路由与事件 ====================== */
const TABS = ['overview', 'ops', 'calendar', 'series', 'analytics', 'posts', 'about'];
const VIEWS = { overview: viewOverview, ops: viewOps, calendar: viewCalendar, series: viewSeries, analytics: viewAnalytics, posts: viewPosts, about: viewAbout };
function render() {
  refreshDue();
  $$('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === state.tab));
  const app = $('#app');
  try { app.innerHTML = VIEWS[state.tab](); } catch (e) { app.innerHTML = `<div class="err">页面出错：${esc(e.message)}</div>`; console.error(e); }
}
function route() {
  const h = location.hash.slice(1) || 'overview', i = h.indexOf('?'), tab = i < 0 ? h : h.slice(0, i), qs = new URLSearchParams(i < 0 ? '' : h.slice(i + 1));
  const prev = state.tab; state.tab = TABS.includes(tab) ? tab : 'overview';
  if (state.tab === 'posts') applyQS(qs);
  render();
  if (prev !== state.tab) window.scrollTo(0, 0);
}
function pushF(focusId) {
  const qs = new URLSearchParams();
  if (F.platform.size) qs.set('platform', [...F.platform].join(',')); if (F.status.size) qs.set('status', [...F.status].join(','));
  if (F.series) qs.set('series', F.series); if (F.q) qs.set('q', F.q); if (F.from) qs.set('from', F.from); if (F.to) qs.set('to', F.to); if (F.hook) qs.set('hook', '1'); if (F.due) qs.set('due', '1');
  const s = qs.toString(); history.replaceState(null, '', '#posts' + (s ? '?' + s : '')); render();
  if (focusId) { const el = $('#' + focusId); if (el) { el.focus(); if (el.type === 'search') { const n = el.value.length; try { el.setSelectionRange(n, n); } catch (e) { /* 忽略 */ } } } }
}
const toggle = (set, v) => { if (set.has(v)) set.delete(v); else set.add(v); };
let qt = 0;
function bind() {
  $('#app').addEventListener('click', e => {
    const sb = e.target.closest('[data-sort]'); if (sb) { if (F.sort === sb.dataset.sort) F.dir = -F.dir; else { F.sort = sb.dataset.sort; F.dir = 1; } render(); return; }
    const go = e.target.closest('[data-go]'); if (go) { location.hash = go.dataset.go; return; }
    const row = e.target.closest('[data-id]'); if (row) { openPost(row.dataset.id); return; }
    const cal = e.target.closest('[data-cal]'); if (cal) { const n = +cal.dataset.cal; if (n === 0) state.calMonth = TODAY.slice(0, 7); else { const [y, m] = state.calMonth.split('-').map(Number); state.calMonth = new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 7); } render(); return; }
    const day = e.target.closest('[data-day]'); if (day) { state.selDay = day.dataset.day; state.calMonth = state.selDay.slice(0, 7); render(); return; }
    const fm = e.target.closest('[data-fm]'); if (fm) { state.fMetric = fm.dataset.fm; render(); return; }
    const mt = e.target.closest('[data-metric]'); if (mt) { state.metric = mt.dataset.metric; render(); return; }
    const fp = e.target.closest('[data-fp]'); if (fp) { toggle(F.platform, fp.dataset.fp); F.limit = 150; pushF(); return; }
    const fs = e.target.closest('[data-fs]'); if (fs) { toggle(F.status, fs.dataset.fs); F.limit = 150; pushF(); return; }
    if (e.target.closest('[data-fdue]')) { F.due = !F.due; pushF(); return; }
    if (e.target.closest('[data-fhook]')) { F.hook = !F.hook; pushF(); return; }
    if (e.target.id === 'fclear') { F.platform.clear(); F.status.clear(); F.series = ''; F.q = ''; F.from = ''; F.to = ''; F.hook = false; F.due = false; pushF(); return; }
    if (e.target.id === 'fcsv') { exportCSV(filtered()); return; }
    if (e.target.id === 'copysum') { copyText(`${SUMMARY_TEXT}\n（${TODAY} ${NOW.slice(11)} WIB 看板，数据截至 ${D.meta.built_at}）`, '本周小结已复制成文字'); return; }
    if (e.target.id === 'icscopy') { copyText($('#icsurl').textContent, '日历地址已复制'); return; }
    if (e.target.id === 'fmore') { F.limit += 150; render(); }
  });
  $('#app').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-go],[data-id]')) { e.preventDefault(); e.target.click(); } });
  $('#app').addEventListener('input', e => { if (e.target.id === 'fq') { clearTimeout(qt); qt = setTimeout(() => { F.q = e.target.value; F.limit = 150; pushF('fq'); }, 220); } });
  $('#app').addEventListener('change', e => {
    if (e.target.id === 'fseries') { F.series = e.target.value; pushF(); }
    else if (e.target.id === 'ffrom') { F.from = e.target.value; pushF(); }
    else if (e.target.id === 'fto') { F.to = e.target.value; pushF(); }
  });
  const dr = $('#drawer');
  dr.addEventListener('click', e => { if (e.target === dr || e.target.closest('[data-close]')) closeDrawer(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !dr.hidden) closeDrawer(); });
  $('#theme').addEventListener('click', () => {
    const cur = document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'), next = cur === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next; try { localStorage.setItem('dash-theme', next); } catch (e) { /* 隐私模式 */ }
  });
  window.addEventListener('hashchange', route);
}

/* ====================== 启动 ====================== */
(async () => {
  try { const t = localStorage.getItem('dash-theme'); if (t) document.documentElement.dataset.theme = t; } catch (e) { /* 忽略 */ }
  bind();
  try { await load(); } catch (e) {
    $('#app').innerHTML = `<div class="err">数据没读到：${esc(e.message)}<br><small>如果是本地双击打开的，要用 http 服务来看；浏览器不让 file:// 读 JSON。</small></div>`; return;
  }
  const chip = $('#asof'); chip.textContent = `数据截至 ${D.meta.built_at.slice(5)} WIB`; chip.title = D.meta.sources.map(s => `${s.label} v${s.version}（${s.mtime}）`).join('\n');
  const ageH = (Date.parse(NOW.replace(' ', 'T') + ':00Z') - Date.parse(D.meta.built_at.replace(' ', 'T') + ':00Z')) / 36e5;
  if (ageH > 36) { chip.classList.add('stale'); chip.title = `看板数据 ${Math.floor(ageH / 24)} 天没重新生成了（在仓库里跑 build_dashboard.py 并推送）\n` + chip.title; }
  if (D.fromCache) $('#app').insertAdjacentHTML('beforebegin', `<div class="offline" role="alert">现在没连上网，显示的是上次打开时存下的数据（生成于 ${esc(D.meta.built_at)} WIB）。</div>`);
  route();
})();
})();
