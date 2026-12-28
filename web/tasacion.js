// Tasación abierta · lab.catastral.cl/tasacion. Archivo aparte para que la CSP no necesite 'unsafe-inline'.
// Busca el rol con la API de la ficha (misma máquina) y tasa con /api/tasacion.
const API = '/api/tasacion', FICHA = '/api/ficha';
const MATERIAL = {A:'acero',B:'hormigón armado',C:'albañilería',E:'madera',F:'adobe',G:'perfiles metálicos',K:'prefabricado'};
const CALIDAD = {1:'superior',2:'media superior',3:'media',4:'media inferior',5:'inferior'};
const ZONA = {RM:'Región Metropolitana', regiones:'regiones'}, SEG = {general:'general', economico:'económico (avalúo < 700 UF)'}, TIPO = {casa:'casa', depto:'departamento'};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sanea = o => typeof o === 'string' ? esc(o) : Array.isArray(o) ? o.map(sanea) : (o && typeof o === 'object') ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, sanea(v)])) : o;
const n0 = n => Number(n).toLocaleString('es-CL', {maximumFractionDigits: 0});
const uf = n => n == null ? '—' : 'UF ' + n0(n);
const clp = n => n == null ? '—' : '$' + n0(n);
const pct = n => n == null ? '—' : Number(n).toLocaleString('es-CL', {maximumFractionDigits: 1}) + ' %';
const m2 = n => n == null ? '—' : n0(n) + ' m²';
const titulo = s => (s || '').toLowerCase().replace(/(^|\s)\S/g, t => t.toUpperCase());
const norm = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
let COMUNAS = [], ACTUAL = null, META = null;
const svgI = d => `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICO = {pins: svgI('<path d="M12 21s-6-5.2-6-10a6 6 0 0 1 12 0c0 4.8-6 10-6 10z"/><circle cx="12" cy="11" r="2"/><circle cx="4" cy="6" r="1.5"/><circle cx="20" cy="5" r="1.5"/><circle cx="21" cy="16" r="1.5"/><circle cx="3" cy="18" r="1.5"/>'),
             tag: svgI('<path d="M20 13l-7 7-10-10V3h7l10 10z"/><circle cx="7.5" cy="7.5" r="1.5"/>')};
const barra = (v, max) => { const W = 96, w = Math.max(2, Math.min(W, W * (v || 0) / max)); const marcas = [10, 20].map(m => `<rect x="${(W * m / max).toFixed(1)}" y="0" width="1" height="8" fill="#fff"/>`).join('');
  return `<svg width="${W}" height="8" viewBox="0 0 ${W} 8" aria-hidden="true"><rect x="0" y="0" width="${W}" height="8" rx="4" fill="#e2e8f0"/><rect x="0" y="0" width="${w.toFixed(1)}" height="8" rx="4" fill="#0f172a"/>${marcas}</svg>`; };

// Comuna con autocompletado (misma mecánica que la ficha)
const cTxt = $('#comuna_txt'), cVal = $('#comuna'), cLista = $('#comuna_lista'); let cCand = [], cIdx = -1;
function setComuna(c){ cVal.value = c ? c.comuna : ''; cTxt.value = c ? titulo(c.nombre) : ''; cTxt.dataset.ok = cTxt.value; }
function candidatas(t){ const n = norm(t.trim()); if (!n) return COMUNAS;
  return COMUNAS.filter(c => norm(c.nombre).startsWith(n)).concat(COMUNAS.filter(c => !norm(c.nombre).startsWith(n) && (norm(c.nombre).includes(n) || norm(c.region).includes(n)))); }
function pintarLista(){ const n = norm(cTxt.value.trim()); cCand = candidatas(cTxt.value); cIdx = cCand.length ? 0 : -1;
  cLista.innerHTML = cCand.length ? cCand.slice(0, n ? 60 : cCand.length).map((c, i) => { const nom = titulo(c.nombre), k = norm(nom).indexOf(n);
      const html = n && k >= 0 ? nom.slice(0, k) + '<b>' + nom.slice(k, k + n.length) + '</b>' + nom.slice(k + n.length) : nom;
      return `<li data-i="${i}" class="${i === cIdx ? 'on' : ''}" role="option"><span>${html}</span><small>${c.region || ''}</small></li>`; }).join('') : '<li class="vacio">Sin comunas con ese nombre</li>';
  cLista.style.display = 'block'; cTxt.setAttribute('aria-expanded', 'true'); }
function cerrarLista(){ cLista.style.display = 'none'; cTxt.setAttribute('aria-expanded', 'false'); }
function elegir(i){ if (i >= 0 && cCand[i]) setComuna(cCand[i]); cerrarLista(); }
function resolverComuna(){ if (cVal.value && cTxt.value === cTxt.dataset.ok) return true;
  const n = norm(cTxt.value.trim()); if (!n) { cVal.value = ''; return false; }
  const exacta = COMUNAS.find(c => norm(c.nombre) === n), cand = candidatas(cTxt.value);
  if (exacta || cand.length === 1) { setComuna(exacta || cand[0]); return true; } cVal.value = ''; return false; }
cTxt.addEventListener('focus', () => { cTxt.select(); pintarLista(); });
cTxt.addEventListener('input', () => { cVal.value = ''; pintarLista(); });
cTxt.addEventListener('blur', () => { setTimeout(() => { cerrarLista(); resolverComuna(); }, 120); });
cTxt.addEventListener('keydown', e => { const abierta = cLista.style.display === 'block';
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!abierta) return pintarLista(); if (!cCand.length) return;
    const nLi = cLista.querySelectorAll('li[data-i]').length; cIdx = (cIdx + (e.key === 'ArrowDown' ? 1 : -1) + nLi) % nLi;
    cLista.querySelectorAll('li').forEach((li, i) => li.classList.toggle('on', i === cIdx)); const on = cLista.querySelector('li.on'); if (on) on.scrollIntoView({block: 'nearest'}); }
  else if (e.key === 'Enter') { if (abierta && cCand.length) { e.preventDefault(); elegir(cIdx); $('#q').focus(); } else if (!resolverComuna()) e.preventDefault(); }
  else if (e.key === 'Escape') cerrarLista(); });
cLista.addEventListener('mousedown', e => { const li = e.target.closest('li[data-i]'); if (!li) return; e.preventDefault(); elegir(+li.dataset.i); $('#q').focus(); });

fetch(FICHA + '/comunas').then(r => r.json()).then(cs => { COMUNAS = sanea(cs);
  const u = new URLSearchParams(location.search);
  if (u.get('c')) setComuna(COMUNAS.find(c => String(c.comuna) === u.get('c')));
  if (u.get('c') && u.get('r')) { const [m, p] = u.get('r').split('-').map(Number); tasar(+u.get('c'), m, p, false); } });
fetch(API + '/meta').then(r => r.json()).then(m => { META = m; const tb = $('#t_err tbody');
  tb.innerHTML = m.errores.map(e => `<tr><td>${TIPO[e.tipo] || e.tipo}</td><td>${ZONA[e.zona] || e.zona}</td><td>${e.segmento === 'economico' ? 'económico' : 'general'}</td><td class="n">${n0(e.n)}</td><td class="n"><span class="be">${barra(e.err_formula_pct, 25)}<b>${pct(e.err_formula_pct)}</b></span></td><td class="n"><span class="be">${barra(e.err_con_oferta_pct, 25)}<b>${pct(e.err_con_oferta_pct)}</b></span></td></tr>`).join('');
  const k = m.meta || {};
  $('#prospectivo').innerHTML = `<b>Registro prospectivo.</b> ${n0(k.registro_prospectivo || 0)} roles en venta fueron tasados a ciegas el 26 de diciembre de 2026 y quedaron anotados
    con fecha. Cuando el SII publique sus escrituras, el error se medirá sobre ellos sin que nadie haya visto el precio: es la prueba que no se puede trucar.`;
  $('#corte').textContent = `Datos al ${(k.fecha_corte || '').split('-').reverse().join('-')}: ${n0(k.ventas_casas_pool)} ventas de casas y ${n0(k.ventas_deptos)} de departamentos como comparables, ${n0(k.avisos)} avisos. UF ${n0(m.uf)}.`; });

function error(t){ $('#error').textContent = t; }
function limite(r){ r.json().then(d => { const x = d.detail || d; error(x.mensaje + ' ' + (x.alternativas || []).map(a => a.texto).join(' · ')); }); }

$('#form').addEventListener('submit', async e => {
  e.preventDefault(); resolverComuna(); const c = $('#comuna').value, q = $('#q').value.trim(); if (!c) { cTxt.focus(); return error('Elige una comuna de la lista.'); }
  error(''); const rol = q.match(/^(\d{1,5})\s*[-\/. ]\s*(\d{1,5})$/); if (rol) return tasar(+c, +rol[1], +rol[2], true);
  const ul = $('#resultados'); ul.innerHTML = '<li class="aviso">buscando…</li>'; ul.style.display = 'block';
  const r = await fetch(`${FICHA}/buscar?comuna=${c}&q=${encodeURIComponent(q)}`); if (r.status === 429) { ul.style.display = 'none'; return limite(r); }
  const d = sanea(await r.json()); if (!r.ok) { ul.style.display = 'none'; return error(d.detail || 'error'); }
  const ps = d.predios.filter(p => p.tipo === 'casa' || p.tipo === 'depto'); ul.innerHTML = '';
  if (!ps.length) return ul.innerHTML = `<li class="aviso">${d.n ? 'Hay predios con esa dirección, pero ninguno es casa ni departamento según el catastro.' : 'Sin resultados en esta comuna; prueba con menos palabras.'}</li>`;
  if (d.truncado) ul.innerHTML += `<li class="aviso">Más de ${d.n} resultados: se muestran los primeros. Agrega el número para afinar.</li>`;
  ps.slice(0, 200).forEach(p => { const li = document.createElement('li'); li.className = 'unidad';
    li.innerHTML = `<div>${p.direccion || p.rol}<small>${TIPO[p.tipo]}${p.m2_const_na ? ' · ' + m2(p.m2_const_na) : ''}${p.m2_terreno && p.tipo === 'casa' ? ' · terreno ' + m2(p.m2_terreno) : ''}${p.anio_const_min ? ' · ' + p.anio_const_min : ''}</small></div><span>${p.rol}</span>`;
    li.onclick = () => { ul.style.display = 'none'; tasar(p.comuna, p.manzana, p.predio, true); }; ul.appendChild(li); });
});

function cardCifra(el, tit, sub, que, est, lo, hi, err, nErr, detalle, motivo, lima){
  el.classList.toggle('lima', !!lima); const ico = lima ? ICO.tag : ICO.pins;
  if (!est) { el.innerHTML = `${ico}<h3>${tit}<small>${sub}</small></h3><p class="sin">Sin tasación</p><p>${esc(motivo || 'no hay insumo suficiente')}</p>`; return; }
  el.innerHTML = `${ico}<h3>${tit}<small>${sub}</small></h3><p class="que">${que}</p><div class="uf">${uf(est)}</div><div class="clp">${clp(est * ACTUAL.uf_clp)}</div>
    <span class="err${lima ? ' lima' : ''}">error mediano medido: ${pct(err)}</span>
    ${lo ? `<p>Rango: ${uf(lo)} a ${uf(hi)}.</p>` : ''}${detalle.map(t => `<p>${t}</p>`).join('')}`;
}
function escala(f, o, P){
  if (!f.est_uf) return '';
  const pts = [[f.est_uf, 'Fórmula pura', 'f'], o.est_uf ? [o.est_uf, 'Con oferta', 'o'] : null, P.avaluo_uf ? [P.avaluo_uf, 'Avalúo fiscal', 'a'] : null, o.pedido_propio_uf ? [o.pedido_propio_uf, 'Precio pedido', 'p'] : null].filter(Boolean);
  const vs = pts.map(x => x[0]).concat([f.lo_uf, f.hi_uf].filter(Boolean)); const mn = Math.min(...vs) * 0.9, mx = Math.max(...vs) * 1.08;
  const W = Math.max(300, Math.min(760, (document.querySelector('.wrap').clientWidth || 800) - 88)), L = 16, R = 16, Y = 64; /* ancho real: en el móvil los rótulos no se achican */ const x = v => L + (v - mn) / (mx - mn) * (W - L - R); const anc = px => px < 110 ? 'start' : (px > W - 110 ? 'end' : 'middle');
  let g = `<svg viewBox="0 0 ${W} 140" role="img" aria-label="Las cifras de esta tasación en una misma escala">`;
  g += `<line x1="${L}" y1="${Y}" x2="${W - R}" y2="${Y}" stroke="#e2e8f0" stroke-width="2"/>`;
  if (f.lo_uf && f.hi_uf) g += `<rect x="${x(f.lo_uf).toFixed(1)}" y="${Y - 9}" width="${(x(f.hi_uf) - x(f.lo_uf)).toFixed(1)}" height="18" rx="9" fill="#f1f5f9" stroke="#cbd5e1"/>
    <text x="${x(f.lo_uf).toFixed(1)}" y="${Y + 30}" font-size="11" fill="#94a3b8" text-anchor="${anc(x(f.lo_uf))}">rango ${uf(f.lo_uf)}</text><text x="${x(f.hi_uf).toFixed(1)}" y="${Y + 30}" font-size="11" fill="#94a3b8" text-anchor="${anc(x(f.hi_uf))}">${uf(f.hi_uf)}</text>`;
  for (const [v, lab, k] of pts) { const px = x(v).toFixed(1);
    if (k === 'f') g += `<line x1="${px}" y1="${Y - 18}" x2="${px}" y2="${Y + 18}" stroke="#0f172a" stroke-width="3"/><text x="${px}" y="${Y - 26}" font-size="12.5" font-weight="600" fill="#0f172a" text-anchor="${anc(x(v))}">${lab} ${uf(v)}</text>`;
    else if (k === 'o') g += `<circle cx="${px}" cy="${Y}" r="8" fill="#a3e635" stroke="#0f172a" stroke-width="1.5"/><text x="${px}" y="${Y + 48}" font-size="12.5" font-weight="600" fill="#0f172a" text-anchor="${anc(x(v))}">${lab} ${uf(v)}</text>`;
    else if (k === 'p') g += `<circle cx="${px}" cy="${Y}" r="6" fill="#fff" stroke="#0f172a" stroke-width="1.5" stroke-dasharray="2 2"/><text x="${px}" y="${Y - 44}" font-size="11" fill="#475569" text-anchor="${anc(x(v))}">${lab} ${uf(v)}</text>`;
    else g += `<path d="M${px} ${Y + 10} l-5 8 h10 z" fill="#94a3b8"/><text x="${px}" y="${Y + 66}" font-size="11" fill="#94a3b8" text-anchor="${anc(x(v))}">${lab} ${uf(v)}</text>`; }
  return `<h3>Las cifras en una misma escala</h3>${g}</svg>`;
}
const pesoBar = w => `<svg width="48" height="8" viewBox="0 0 48 8" aria-hidden="true"><rect width="48" height="8" rx="4" fill="#f1f5f9"/><rect width="${(48 * w).toFixed(1)}" height="8" rx="4" fill="#0f172a"/></svg>`;
function embudo(s, P){
  const E = s.comparables, O = s.oferta_detalle, el = $('#embudo'), c = $('#embudo_c'); let h = '';
  if (E && P.tipo === 'casa' && E.lista && E.lista.length) {
    const desc = [E.por_tamano ? `${n0(E.por_tamano)} por tamaño distinto (más de ±0,5 en ln de construcción o ±0,7 en ln de terreno)` : null, E.ventas_propias ? `${E.ventas_propias} del propio rol` : null,
      E.ajuste_excesivo ? `${E.ajuste_excesivo} por ajuste excesivo` : null, E.peso_bajo ? `${E.peso_bajo} por peso despreciable (lejos o muy distintas)` : null].filter(Boolean);
    h += `<p>En <b>${n0(E.radio_m)} m</b> había <b>${n0(E.en_radio)}</b> compraventas de casas de mercado en los últimos 36 meses. Quedaron <b>${E.usados}</b>${desc.length ? '; se descartaron ' + desc.join(', ') : ''}.
      Cada una se ajusta a esta casa con los coeficientes publicados y se lleva a hoy con el índice; la cifra es la mediana ponderada de la columna «a hoy».</p>
      <div class="tabla"><table><thead><tr><th>Fecha</th><th>Dirección</th><th>Const.</th><th>Terreno</th><th>Año</th><th>Inscrito</th><th>A hoy, ajustado</th><th>Dist.</th><th>Peso</th></tr></thead><tbody>${E.lista.map(x =>
      `<tr><td>${fechaC(x.fecha)}</td><td class="dir"><a href="/ficha?c=${x.comuna}&r=${x.rol}" target="_blank" rel="noopener">${titulo(x.direccion || 'rol ' + x.rol)}</a></td><td class="n">${m2(x.con)}</td><td class="n">${m2(x.ter)}</td><td class="n">${x.anio || '—'}</td><td class="n">${uf(x.uf)}</td><td class="n">${uf(x.uf_hoy)}</td><td class="n">${n0(x.dist_m)} m</td><td class="n">${pesoBar(x.peso)}</td></tr>`).join('')}</tbody></table></div>`;
  } else if (E && P.tipo === 'depto' && E.lista && E.lista.length) {
    h += `<p>El precio por m² del ${E.fuente === 'edificio' ? '<b>mismo edificio</b>' : '<b>entorno a 300 m</b> (el edificio no tenía 3 ventas)'} sale de <b>${n0(E.usados)}</b> ventas de mercado dentro de ±3 años, llevadas a hoy:
      mediana <b>${n0(E.uf_m2_mediano_hoy)} UF/m²</b>. Ese precio fija el tramo del modelo; la cifra es el avalúo fiscal corregido con los coeficientes de ese tramo, no una multiplicación directa por m².${E.usados > 40 ? ' Se muestran las 40 más recientes.' : ''}</p>
      <div class="tabla"><table><thead><tr><th>Fecha</th><th>Dirección</th><th>Const.</th><th>Inscrito</th><th>UF/m²</th><th>UF/m² a hoy</th></tr></thead><tbody>${E.lista.map(x =>
      `<tr><td>${fechaC(x.fecha)}</td><td class="dir"><a href="/ficha?c=${x.comuna}&r=${x.rol}" target="_blank" rel="noopener">${titulo(x.direccion || 'rol ' + x.rol)}</a></td><td class="n">${m2(x.con)}</td><td class="n">${uf(x.uf)}</td><td class="n">${n0(x.uf_m2)}</td><td class="n">${n0(x.uf_m2_hoy)}</td></tr>`).join('')}</tbody></table></div>`;
  } else if (E) {
    h += `<p>${P.tipo === 'casa' ? `En ${n0(E.radio_m || 2000)} m había ${n0(E.en_radio || 0)} compraventas de casas, pero ninguna quedó dentro de los filtros de tamaño: no hay cifra de fórmula.` : 'Ni el edificio ni los 300 m a la redonda tienen ventas suficientes: se usó el modelo base del submercado, sin tramo.'}</p>`;
  }
  if (O) {
    h += `<h4>Oferta publicada</h4><p>${O.n_avisos ? `<b>${O.n_avisos}</b> avisos de venta a 300 m, de ${m2(O.m2_min)} a ${m2(O.m2_max)}, vistos el último año: piden una mediana de <b>${n0(O.pedido_m2_mediano)} UF/m²</b>.
      Se descuenta el regateo medido en esta celda (<b>${pct(O.descuento_pct)}</b>) y entra con un peso de <b>${pct(O.peso * 100)}</b> frente a la fórmula pura.` : 'No hay avisos vecinos de tamaño parecido en el último año: la cifra con oferta queda igual a la fórmula.'}
      ${O.pedido_propio_uf ? ` Además, <b>este predio está publicado</b> en ${uf(O.pedido_propio_uf)}; su pedido, descontado un ${pct(O.descuento_propio_pct)}, entra con peso ${pct(O.peso_propio * 100)}.` : ''}
      Los avisos no se listan uno a uno: se usan como estadística de la zona.</p>`;
  }
  el.classList.toggle('lleno', !!h); c.innerHTML = h ? `<div class="cuerpo">${h}</div>` : '';
  $('#embudo_t').textContent = P.tipo === 'casa' ? `Comparables que usó la fórmula${E && E.usados ? ' · ' + E.usados + ' ventas' : ''}` : `Ventas que fijan el precio por m²${E && E.usados ? ' · ' + n0(E.usados) : ''}`;
}
const fechaC = f => (f || '').split('-').reverse().join('-');
document.querySelectorAll('.ejemplo a[data-q]').forEach(a => a.onclick = e => { e.preventDefault(); setComuna(COMUNAS.find(c => String(c.comuna) === a.dataset.c)); $('#q').value = a.dataset.q; $('#form').requestSubmit(); });
async function tasar(c, m, p, empujar){
  error(''); document.body.classList.add('ocupado'); $('#salida').classList.add('cargando');
  const r = await fetch(`${API}/rol/${c}/${m}/${p}`).finally(() => { document.body.classList.remove('ocupado'); $('#salida').classList.remove('cargando'); }); if (r.status === 429) return limite(r);
  const d = await r.json(); if (!r.ok) { error((d.detail && d.detail.mensaje) || d.detail || 'error');
    if (r.status === 404) $('#error').insertAdjacentHTML('beforeend', ` <a href="/ficha?c=${c}&r=${m}-${p}" target="_blank" rel="noopener">Ver la ficha del predio →</a>`); return; }
  $('#ejemplo').style.display = 'none';
  ACTUAL = d; const s = sanea(d), P = s.predio;
  if (window.medir) medir('tasacion_vista', {tipo: P.tipo, comuna: titulo(P.nombre_comuna || ''), con_oferta: !!(d.con_oferta && d.con_oferta.est_uf)});
  if (empujar) history.pushState(null, '', `?c=${c}&r=${m}-${p}`);
  $('#p_dir').textContent = `${titulo(P.direccion || '')}, ${titulo(P.nombre_comuna)}`;
  $('#p_meta').innerHTML = `Rol <b>${P.rol}</b> · ${TIPO[P.tipo]} · <b>${m2(P.m2_construidos)}</b> construidos${P.tipo === 'casa' ? ` · <b>${m2(P.m2_terreno)}</b> de terreno` : ''}${P.anio ? ` · año ${P.anio}` : ''}${P.material ? ` · ${MATERIAL[P.material] || P.material}` : ''}${P.calidad ? `, calidad ${CALIDAD[P.calidad] || P.calidad}` : ''} · avalúo fiscal <b>${uf(P.avaluo_uf)}</b>`;
  const f = s.formula, o = s.con_oferta;
  const detF = f.metodo === 'grilla_casa' ? [`${f.n_comparables} compraventas comparables a menos de 2 km, llevadas a hoy.`]
    : [f.n_ventas_edificio ? `Precio por m² tomado de ${f.n_ventas_edificio} ventas del edificio o de la cuadra (tramo ${{t1_bajo:'bajo', t2_medio:'medio', t3_alto:'alto'}[f.tramo] || '—'}).` : 'Sin ventas del edificio ni de la cuadra: ancla fiscal sin tramo.'];
  cardCifra($('#c_formula'), 'Fórmula pura', 'lo que se pagó', 'Lo que dicen las compraventas ya inscritas de ' + (P.tipo === 'casa' ? 'casas parecidas del barrio' : 'este edificio y su entorno') + ', llevadas a hoy.', f.est_uf, f.lo_uf, f.hi_uf, f.error_pct, s.celda.n_error, detF, f.motivo, false);
  const detO = [o.n_avisos_vecinos ? `${o.n_avisos_vecinos} avisos vecinos de tamaño parecido vistos el último año.` : 'Sin avisos vecinos de tamaño parecido: la cifra queda igual a la fórmula.'];
  if (o.pedido_propio_uf) detO.push(`El predio está publicado: piden ${uf(o.pedido_propio_uf)}.`);
  cardCifra($('#c_oferta'), 'Con oferta publicada', 'lo que se pide hoy, descontado el regateo', 'La misma cifra, corregida con lo que piden ahora los avisos de venta vecinos' + (o.pedido_propio_uf ? ' y con el aviso de este mismo predio.' : '.'), o.est_uf, null, null, o.error_pct, s.celda.n_error, detO, o.motivo, true);
  $('#escala').innerHTML = escala(f, o, P); embudo(s, P);
  $('#ir_ficha').href = `/ficha?c=${c}&r=${m}-${p}`;
  const dif = (f.est_uf && o.est_uf) ? (o.est_uf / f.est_uf - 1) * 100 : null;
  $('#porque').innerHTML = `<p><b>¿Por qué dos cifras?</b> No son dos tasaciones distintas: es la misma fórmula con un insumo más. La primera mira solo
    <b>lo que se pagó</b> en las compraventas inscritas, que llegan con meses de rezago. La segunda agrega <b>lo que se pide hoy</b> en los avisos vecinos, descontado el
    regateo medido entre pedido y cierre. Publicamos las dos porque el error de cada una está medido por separado y porque su diferencia dice algo del momento del mercado.</p>
    ${dif == null ? '' : `<p>Aquí la cifra con oferta queda <b>${Math.abs(dif) < 0.5 ? 'igual' : (dif > 0 ? 'un ' + pct(dif) + ' por encima' : 'un ' + pct(-dif) + ' por debajo')}</b> de la fórmula pura${Math.abs(dif) < 0.5 ? ': la oferta actual coincide con lo que se ha pagado.' : (dif > 0 ? ': hoy se pide más de lo que se ha cerrado; si vas a comprar, la primera es tu referencia de negociación; si vas a vender, la segunda es lo que el mercado está tolerando.' : ': hoy se pide menos de lo que se cerró; el precio puede estar ajustando a la baja.')}</p>`}`;
  $('#nota').innerHTML = `<ul>
    <li>Tasación al ${s.fecha_tasacion.split('-').reverse().join('-')} con UF ${n0(d.uf_clp)}.</li>
    <li>Error medido en ${n0(s.celda.n_error)} ventas inscritas de ${TIPO[s.celda.tipo]}s, ${ZONA[s.celda.zona]}, segmento ${s.celda.segmento === 'economico' ? 'económico' : 'general'}, últimos 12 meses. Es el error que puedes esperar, no el mejor caso.</li>
    <li>Las dos cifras se publican siempre, cada una con su error; ninguna usa el precio de este rol.</li>
    ${d.cuota ? `<li>Tasaciones usadas hoy desde esta conexión: ${d.cuota.usadas} de ${d.cuota.dia}.</li>` : ''}</ul>`;
  $('#salida').classList.remove('oculto'); $('#salida').scrollIntoView({behavior: 'smooth', block: 'start'});
}
$('#irrol').onclick = () => { resolverComuna(); const c = $('#comuna').value, v = $('#rolin').value.trim().match(/^(\d+)\s*[-\/. ]\s*(\d+)$/);
  if (!c) { cTxt.focus(); return error('Elige una comuna de la lista.'); } if (!v) return error('Escribe el rol como manzana-predio, por ejemplo 692-81.');
  error(''); $('#resultados').style.display = 'none'; tasar(+c, +v[1], +v[2], true); };
$('#rolin').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('#irrol').click(); } });
const dlg = $('#formulas'); let katexListo = null;
const cargaKatex = () => katexListo || (katexListo = new Promise((ok, mal) => {
  const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = '/lib/katex/katex.min.css'; document.head.appendChild(css);
  const js = document.createElement('script'); js.src = '/lib/katex/katex.min.js';
  js.onload = () => { const ar = document.createElement('script'); ar.src = '/lib/katex/auto-render.min.js'; ar.onload = ok; ar.onerror = mal; document.head.appendChild(ar); };
  js.onerror = mal; document.head.appendChild(js);
}).then(() => renderMathInElement(dlg, { delimiters: [{ left: '$$', right: '$$', display: true }, { left: '\\(', right: '\\)', display: false }], throwOnError: false })).catch(() => {}));
$('#abrir_formulas').onclick = () => { if (window.medir) medir('tasacion_formulas'); dlg.showModal(); cargaKatex(); }; $('#cerrar_formulas').onclick = () => dlg.close();
dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('#resultados').style.display = 'none'; });
document.addEventListener('click', e => { if (!e.target.closest('.buscador')) $('#resultados').style.display = 'none'; });
$('#q').addEventListener('focus', () => { if ($('#resultados').children.length && !$('#resultados').querySelector('.aviso')) $('#resultados').style.display = 'block'; });
$('#nueva').onclick = () => { $('#salida').classList.add('oculto'); history.pushState(null, '', location.pathname); $('#q').value = ''; $('#q').focus(); };
$('#compartir').onclick = async () => { if (window.medir) medir('tasacion_compartir'); try { await navigator.clipboard.writeText(location.href); $('#compartir').textContent = 'Enlace copiado'; setTimeout(() => $('#compartir').textContent = 'Copiar enlace', 1500); } catch (e) { prompt('Copia el enlace:', location.href); } };
$('#json').onclick = () => { if (!ACTUAL) return; if (window.medir) medir('tasacion_json'); const b = new Blob([JSON.stringify(ACTUAL, null, 2)], {type: 'application/json'}); const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `tasacion_${ACTUAL.predio.comuna}_${ACTUAL.predio.rol}.json`; a.click(); };
window.addEventListener('popstate', () => { const u = new URLSearchParams(location.search); if (u.get('c') && u.get('r')) { const [m, p] = u.get('r').split('-').map(Number); tasar(+u.get('c'), m, p, false); } else $('#salida').classList.add('oculto'); });
