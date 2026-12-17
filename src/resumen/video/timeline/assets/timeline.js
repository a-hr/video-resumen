const D = __DATA__;
const T = D.timeline, S = D.song, fps = T.format.fps;
const PX = 70;                       // píxeles por segundo
const css = n => getComputedStyle(document.querySelector('.viz-root')).getPropertyValue(n).trim();
const NS = 'http://www.w3.org/2000/svg';
function el(tag, attrs, parent) { const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
function txt(parent, x, y, s, attrs={}) { const t = el('text', {x, y, ...attrs}, parent); t.textContent = s; return t; }
const fmt = s => { const m = Math.floor(s / 60), r = (s - m * 60).toFixed(2).padStart(5, '0'); return `${m}:${r}`; };

// Cabecera
document.getElementById('subtitle').textContent =
  `«${T.audio.title}»${T.audio.artist ? ' · ' + T.audio.artist : ''} · plantilla ${T.template} · ${T.format.name} ${T.format.width}×${T.format.height} @ ${fps} fps`;
const chips = [
  ['Duración', `${T.duration.toFixed(2)} s`], ['Planos (N)', T.shots.length], ['Tempo', `${Math.round(T.audio.tempo)} BPM`],
  ['Desde', `${T.audio.start.toFixed(2)} s de la canción`], ['En movimiento', T.shots.filter(s => s.media.type === 'video').length],
  ['Fundidos', T.shots.filter(s => s.transition_in.type === 'crossfade').length],
];
const chipsEl = document.getElementById('chips');
for (const [k, v] of chips) { const c = document.createElement('span'); c.className = 'chip'; c.append(k + ' '); const b = document.createElement('b'); b.textContent = v; c.append(b); chipsEl.append(c); }
const chk = document.createElement('span'); chk.className = 'chip ' + (D.check.ok ? 'ok' : 'bad');
chk.textContent = `Cortes en beat: ${D.check.on_beat}/${D.check.cuts} · duración exacta: ${D.check.total_ok ? 'sí' : 'no'}`; chipsEl.append(chk);
document.getElementById('notes').textContent = T.notes.join(' · ');

// Vista general de la canción
(function overview() {
  const svg = document.getElementById('overview'); const W = Math.max(900, S.duration * 6); svg.setAttribute('width', W);
  const H = 96, top = 20, bottom = H - 16, sx = t => t / S.duration * (W - 20) + 10;
  el('rect', {x: sx(T.audio.start), y: top, width: sx(T.audio.start + T.duration) - sx(T.audio.start), height: bottom - top,
    fill: css('--series-1'), opacity: 0.14, rx: 4}, svg);
  txt(svg, sx(T.audio.start) + 4, top - 6, `tramo usado ${T.audio.start.toFixed(1)}–${(T.audio.start + T.duration).toFixed(1)} s`, {fill: css('--text-secondary'), 'font-size': 11});
  let d = ''; S.energy.forEach((e, i) => { const x = sx(i / S.energy_hz), y = bottom - e * (bottom - top - 4); d += (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1); });
  el('path', {d, fill: 'none', stroke: css('--text-secondary'), 'stroke-width': 1.5, 'stroke-linejoin': 'round'}, svg);
  el('line', {x1: sx(S.intro_end), x2: sx(S.intro_end), y1: top, y2: bottom, stroke: css('--title'), 'stroke-width': 2, 'stroke-dasharray': '3 3'}, svg);
  const labelX = Math.max(sx(S.intro_end) + 4, sx(T.audio.start + T.duration) + 8);
  txt(svg, sx(S.intro_end) > sx(T.audio.start) + 150 ? sx(S.intro_end) + 4 : labelX, top - 6, `fin de intro ${S.intro_end.toFixed(1)} s`, {fill: css('--title'), 'font-size': 11});
  for (let t = 0; t <= S.duration; t += 30) txt(svg, sx(t), H - 2, fmt(t).replace(/\.\d+$/, ''), {fill: css('--text-muted'), 'font-size': 10, 'text-anchor': 'middle'});
})();

// Montaje
const LANES = {shots: [8, 96], text: [110, 18], wave: [138, 90], energy: [242, 70], axis: [322, 16]};
const W = Math.ceil(T.duration * PX) + 40, H = 346, X0 = 20;
const sx = t => X0 + t * PX;
const svg = document.getElementById('main'); svg.setAttribute('width', W); svg.setAttribute('height', H);

// Beats, downbeats y cortes atraviesan forma de onda y energía
const [wy, wh] = LANES.wave, [ey, eh] = LANES.energy;
const downs = new Set(T.downbeats.map(b => b.toFixed(3)));
for (const b of T.beats) { const isD = downs.has(b.toFixed(3));
  el('line', {x1: sx(b), x2: sx(b), y1: wy, y2: ey + eh, stroke: css(isD ? '--down' : '--beat'), 'stroke-width': isD ? 1.5 : 1}, svg); }

// Forma de onda del tramo
const wmid = wy + wh / 2; let wd = '';
const i0 = Math.floor(T.audio.start * S.wave_hz), i1 = Math.ceil((T.audio.start + T.duration) * S.wave_hz);
for (let i = i0; i < Math.min(i1, S.wave.length); i++) { const t = i / S.wave_hz - T.audio.start; const [mn, mx] = S.wave[i];
  wd += `M${sx(t).toFixed(1)} ${(wmid - mx * wh / 2).toFixed(1)}V${(wmid - mn * wh / 2).toFixed(1)}`; }
el('path', {d: wd, stroke: css('--wave'), 'stroke-width': 2, fill: 'none'}, svg);
txt(svg, X0, wy - 2, 'Forma de onda', {fill: css('--text-muted'), 'font-size': 10});

// Energía (0–1) del tramo
let ed = ''; T.energy.forEach((e, i) => { const x = sx(i / T.energy_hz), y = ey + eh - e * eh; ed += (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1); });
el('path', {d: ed, fill: 'none', stroke: css('--text-secondary'), 'stroke-width': 2, 'stroke-linejoin': 'round'}, svg);
txt(svg, X0, ey - 2, 'Energía', {fill: css('--text-muted'), 'font-size': 10});

// Textos
const [ty, th] = LANES.text;
for (const t of T.texts) { el('rect', {x: sx(t.start), y: ty, width: Math.max(2, sx(t.end) - sx(t.start)), height: th, rx: 4, fill: css('--title'), opacity: 0.35}, svg);
  txt(svg, sx(t.start) + 6, ty + 13, (t.kind === 'title' ? 'Título: ' : 'Cierre: ') + t.text, {fill: css('--text-primary'), 'font-size': 11}); }

// Planos con miniatura
const [sy, sh] = LANES.shots;
for (const s of T.shots) {
  const x = sx(s.start), w = Math.max(4, sx(s.end) - sx(s.start) - 2), live = s.media.type === 'video';
  const g = el('g', {}, svg);
  const clipId = 'c' + s.index; const cp = el('clipPath', {id: clipId}, g); el('rect', {x, y: sy, width: w, height: sh - 16, rx: 4}, cp);
  el('image', {href: D.thumbs[s.photo_id], x, y: sy, width: w, height: sh - 16, preserveAspectRatio: 'xMidYMid slice', 'clip-path': `url(#${clipId})`}, g);
  el('rect', {x, y: sy + sh - 14, width: w, height: 4, rx: 2, fill: css(live ? '--series-2' : '--series-1')}, g);
  txt(g, x + 2, sy + sh - 1, `#${s.index + 1}${live ? ' ▶' : ''}${s.transition_in.type === 'crossfade' ? ' ⨯' : ''}`, {fill: css('--text-secondary'), 'font-size': 10});
  // Corte: línea de inicio de cada plano hasta el eje
  el('line', {x1: x, x2: x, y1: sy, y2: LANES.axis[0], stroke: css('--cut'), 'stroke-width': 1.5, opacity: 0.8}, svg);
}
el('line', {x1: sx(T.duration), x2: sx(T.duration), y1: sy, y2: LANES.axis[0], stroke: css('--cut'), 'stroke-width': 1.5}, svg);

// Eje de tiempo
const [ay] = LANES.axis;
for (let t = 0; t <= T.duration + 1e-6; t += 5) { el('line', {x1: sx(t), x2: sx(t), y1: ay, y2: ay + 4, stroke: css('--text-muted')}, svg);
  txt(svg, sx(t), ay + 14, `${t} s`, {fill: css('--text-muted'), 'font-size': 10, 'text-anchor': 'middle'}); }

// Cruceta + tooltip
const hair = el('line', {y1: 0, y2: H, stroke: css('--text-primary'), 'stroke-width': 1, opacity: 0, 'pointer-events': 'none'}, svg);
const hit = el('rect', {x: 0, y: 0, width: W, height: H, fill: 'transparent'}, svg);
const tip = document.getElementById('tip');
function row(label, value) { const r = document.createElement('div'); r.className = 'row'; const a = document.createElement('span'); a.textContent = label; const b = document.createElement('b'); b.textContent = value; r.append(a, b); return r; }
hit.addEventListener('pointermove', ev => {
  const rect = svg.getBoundingClientRect(); const t = Math.min(T.duration, Math.max(0, (ev.clientX - rect.left - X0) / PX));
  const nb = T.beats.reduce((a, b) => Math.abs(b - t) < Math.abs(a - t) ? b : a, T.beats[0]);
  const shot = T.shots.find(s => t >= s.start && t < s.end) || T.shots[T.shots.length - 1];
  const e = T.energy[Math.min(T.energy.length - 1, Math.round(t * T.energy_hz))];
  hair.setAttribute('x1', sx(t)); hair.setAttribute('x2', sx(t)); hair.setAttribute('opacity', 0.5);
  tip.replaceChildren();
  const st = document.createElement('strong'); st.textContent = `${t.toFixed(2)} s · fotograma ${Math.round(t * fps)}`; tip.append(st);
  tip.append(row('Plano', `#${shot.index + 1} · ${shot.photo_id}`), row('Duración', `${(shot.end - shot.start).toFixed(2)} s · ${shot.beats} beats`),
    row('Tipo', shot.media.type === 'video' ? `Live ▶ ${shot.media.clip_in}–${shot.media.clip_out} s ×${shot.media.speed}` : 'Foto · Ken Burns'),
    row('Encuadre', shot.fit === 'cover' ? 'recorte' : 'fondo desenfocado'), row('Energía', e.toFixed(2)),
    row('Beat más cercano', `${nb.toFixed(2)} s`));
  tip.style.display = 'block'; tip.style.left = Math.min(ev.clientX + 14, innerWidth - 220) + 'px'; tip.style.top = (ev.clientY + 14) + 'px';
});
hit.addEventListener('pointerleave', () => { tip.style.display = 'none'; hair.setAttribute('opacity', 0); });

// Tabla (vista accesible de todos los datos)
const table = document.getElementById('table');
const head = ['#', '', 'Foto', 'Inicio', 'Fin', 'Fotogramas', 'Beats', 'Duración', 'Energía', 'Tipo', 'Clip', 'Encuadre', 'Entrada', 'Papel'];
const trh = document.createElement('tr'); head.forEach(h => { const th = document.createElement('th'); th.textContent = h; trh.append(th); }); table.append(trh);
for (const s of T.shots) { const tr = document.createElement('tr'); const live = s.media.type === 'video';
  const vals = [s.index + 1, null, s.photo_id, s.start.toFixed(2), s.end.toFixed(2), `${s.start_frame}–${s.end_frame}`, s.beats,
    (s.end - s.start).toFixed(2) + ' s', s.energy.toFixed(2), live ? 'Live ▶' : 'Foto', live ? `${s.media.clip_in}–${s.media.clip_out} ×${s.media.speed}` : '—',
    s.fit === 'cover' ? 'recorte' : 'fondo desenf.', s.transition_in.type === 'crossfade' ? `fundido ${s.transition_in.duration}s` : 'corte',
    {opener: 'apertura', closer: 'cierre', body: ''}[s.role]];
  vals.forEach((v, i) => { const td = document.createElement('td');
    if (i === 1) { td.className = 'thumb'; const im = document.createElement('img'); im.src = D.thumbs[s.photo_id]; im.alt = s.photo_id; td.append(im); }
    else td.textContent = v; tr.append(td); });
  table.append(tr); }
