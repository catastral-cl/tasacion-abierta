"""ARNÉS MÓVIL del producto (26-12): la cifra que se publica. Sobre TODAS las ventas de prueba de los últimos 12 meses (ventana que se
redibuja en cada refresco; el arnés fijo de 1.600 queda para comparar versiones del método entre sí) mide la fórmula pura y la fórmula
con la oferta publicada, y guarda la serie en bt_movil (una fila por celda y ventana: 12m y cada semestre).

La oferta publicada como insumo declarado. Para cada venta de prueba desde agosto de 2026 (las únicas con avisos anteriores a la
escritura: la captura del Portal Inmobiliario empieza en julio de 2026) se calcula:
  · la estimación de la fórmula (grilla de casas / ancla publicada de deptos), a libro cerrado;
  · la estimación por oferta: mediana ponderada del UF/m² pedido en avisos vecinos vistos ANTES de la venta (≤ 300 m, m² 0,8–1,25×,
    sin proyectos), por los m² del sujeto, menos el descuento pedido→pagado δ de su celda;
  · la combinación ln est = (1−w) ln fórmula + w ln oferta, con w = n_avisos / (n_avisos + k).
δ y k se calibran por celda con validación cruzada (5 pliegues sobre las mismas ventas) y se guardan en tm_oferta_insumo para el tasador
en vivo. Se informa el error de fórmula, oferta y combinación sobre las ventas que tienen avisos, y sobre todas."""
import os
import argparse, time, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--ofertas", default=os.environ.get("OFERTAS_DB", "data/ofertas.duckdb"))
ap.add_argument("--desde", default="", help="inicio de la ventana; vacío = 12 meses hacia atrás desde la última venta de prueba"); ap.add_argument("--radio", type=float, default=300.0); ap.add_argument("--lam-eco-regiones", type=int, default=30)
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True); pd.set_option("display.width", 240)
con = duckdb.connect(a.out); con.execute(f"attach '{a.ofertas}' as o (read_only)")
HASTA = con.execute("select greatest((select max(fecha) from td_hed_casa where es_prueba), (select max(fecha) from td_ancla_depto where es_prueba))").fetchone()[0]
if not a.desde: a.desde = str((pd.Timestamp(HASTA) - pd.Timedelta(days=365)).date())
log(f"ARNÉS MÓVIL: ventas de prueba {a.desde} → {HASTA}")
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
IDX = {(g, s, t): v for g, t, s, v in con.execute("select geo, t, segmento, indice from vr_indice where nivel in ('region','nacional') and confiable").fetchall()}
def indice(region, t, seg):
    for g in (region, "CL"):
        for tt in range(t, -1, -1):
            if (g, seg, tt) in IDX: return IDX[(g, seg, tt)]
    return 100.0

# ── avisos ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
av = con.execute("""select id, tipo, min(fecha_snapshot) prim, max(fecha_snapshot) ult, arg_max(precio_uf, fecha_snapshot) pedido, arg_max(superficie_m2, fecha_snapshot) m2,
       arg_max(lat, fecha_snapshot) lat, arg_max(lon, fecha_snapshot) lon
  from o.ofertas_limpias where operacion = 'venta' and tipo in ('casa','departamento') and lat is not null and precio_uf > 0 and superficie_m2 > 10
  group by 1, 2 having not bool_or(coalesce(es_proyecto, false))""").fetchdf()
av["lpm"] = np.log(av.pedido / av.m2); av["tipo"] = av.tipo.map({"casa": "casa", "departamento": "depto"})
log(f"avisos de venta sin proyectos: {len(av):,} ({av.tipo.value_counts().to_dict()}), vistos {av.prim.min()} → {av.ult.max()}")
AV = {t: g.reset_index(drop=True) for t, g in av.groupby("tipo")}; TREE = {t: cKDTree(xyz(g.lat.values, g.lon.values)) for t, g in AV.items()}
def propio(s, tipo):
    g = AV[tipo]; j = TREE[tipo].query_ball_point(xyz(np.array([s.lat]), np.array([s.lon]))[0], r=40.0)
    if not j: return None
    c = g.iloc[j]; c = c[(c.ult <= s.fecha) & (c.ult >= s.fecha - pd.Timedelta(days=400)) & (c.m2 >= 0.9 * s.con) & (c.m2 <= 1.1 * s.con)]
    if len(c) == 0: return None
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - xyz(np.array([s.lat]), np.array([s.lon]))[0], axis=1)
    return float(np.log(c.pedido.values[np.argmin(d)]))
def oferta(s, tipo):
    g = AV[tipo]; j = TREE[tipo].query_ball_point(xyz(np.array([s.lat]), np.array([s.lon]))[0], r=a.radio)
    if not j: return None
    c = g.iloc[j]; c = c[(c.ult <= s.fecha) & (c.ult >= s.fecha - pd.Timedelta(days=365)) & (c.m2 >= 0.8 * s.con) & (c.m2 <= 1.25 * s.con)]
    if len(c) == 0: return None
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - xyz(np.array([s.lat]), np.array([s.lon]))[0], axis=1)
    w = np.exp(-0.5 * (d / 150.0) ** 2) * np.exp(-0.5 * (np.log(c.m2.values / s.con) / 0.15) ** 2)
    o = np.argsort(c.lpm.values); cw = np.cumsum(w[o]) / w.sum(); med = c.lpm.values[o][np.searchsorted(cw, 0.5)]
    return float(med + np.log(s.con)), len(c), float(w.sum())

# ── CASAS: grilla (réplica de sin_avaluo.py con --comparables-hasta-la-venta) ──────────────────────────────────────────
COLS = ["lter", "lcon", "edad", "edad2", "cal", "mat_E", "mat_B", "mat_F", "mat_C", "mat_G", "nueva"]
def X_de(d):
    X = pd.DataFrame({"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10.0, "edad2": (d.edad / 10.0) ** 2, "cal": d.cal1.astype(float)}, index=d.index)
    for m in ["E", "B", "F", "C", "G"]: X[f"mat_{m}"] = (d.mat1 == m).astype(float)
    X["nueva"] = d.nueva.astype(float); return X[COLS]
bz = con.execute("select region, variable, beta from tm_sinav_casa_beta_limpio_lasso").fetchdf()
betas = {reg: np.array([g.set_index("variable").beta.get(c, 0.0) for c in COLS]) for reg, g in bz.groupby("region")}
pool = con.execute("select id, fecha, uf, lcon, lter, edad, cal1, mat1, es_primera_venta_nueva nueva, lat, lon, tq, region, comuna, manzana, predio, zona, segmento, con from td_hed_casa where lat is not null and lon is not null").fetchdf()
tree = cKDTree(xyz(pool.lat.values, pool.lon.values))
def grilla(s):
    b = betas.get(s.region)
    if b is None: return None
    xs = X_de(pd.DataFrame([s._asdict()])).values[0]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]
    for radio in (500.0, 1000.0, 2000.0):
        i = tree.query_ball_point(p0, r=radio)
        if not i: c = pool.iloc[[]]; continue
        c = pool.iloc[i]; c = c[(c.fecha < s.fecha) & (c.fecha >= s.fecha - pd.Timedelta(days=30 * 36)) & ((c.lcon - s.lcon).abs() <= 0.5) & ((c.lter - s.lter).abs() <= 0.7)]
        if len(c) >= 8 or radio == 2000.0: break
    if len(c) < 3: return None
    aj = (xs - X_de(c).values) @ b; aj[np.abs(aj) > 1.5] = np.nan
    it = np.array([indice(s.region, s.tq, "H_sin_copropiedad") / indice(s.region, t, "H_sin_copropiedad") for t in c.tq]); padj = np.log(c.uf.values) + aj + np.log(it)
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
    w = np.exp(-0.5 * (d / 400.0) ** 2) * np.exp(-0.5 * (np.nan_to_num(aj, nan=9) / 0.25) ** 2); w[~np.isfinite(padj)] = 0
    if w.sum() <= 0: return None
    o = np.argsort(padj); cw = np.cumsum(w[o]) / w.sum(); return float(padj[o][np.searchsorted(cw, 0.5)])
casas = pool[pool.fecha >= pd.Timestamp(a.desde)].copy(); casas["tipo"] = "casa"
casas["lf"] = [grilla(s) for s in casas.itertuples(index=False)]
log(f"casas de prueba desde {a.desde}: {len(casas):,}, con grilla {int(casas.lf.notna().sum()):,}")

# ── DEPTOS: ancla publicada (tramos; λ solo económico regiones) con P_int ya calculado ────────────────────────────────
def modelo(t): return {k: v for k, *v in con.execute(f"select clave, a, b, c, m_lav, m_x, q10, q90, n from {t}").fetchall()}
m_tramo, m_pen, m_base = modelo("tm_ancla_depto_tramo"), modelo(f"tm_ancla_depto_tramo_pen{a.lam_eco_regiones}"), modelo("tm_ancla_depto_base")
cortes = {k: (c1, c2) for k, c1, c2 in con.execute("select reg_modelo, corte1, corte2 from tm_depto_tramo_cortes").fetchall()}
deptos = con.execute(f"""select t.id, t.fecha, t.uf, t.con, t.av_uf, t.es_primera_venta_nueva nueva, t.region, t.zona, t.segmento, t.sm_modelo, t.reg_modelo, r.lat, r.lon, p.ln_pint
  from td_ancla_depto t join tf_rol r using (comuna, manzana, predio) left join tm_depto_pint p on p.id = t.id
  where t.es_prueba and t.fecha >= date '{a.desde}' and r.lat is not null and t.con > 0""").fetchdf(); deptos["tipo"] = "depto"
def ancla(s):
    tramo = None
    if np.isfinite(s.ln_pint) and s.reg_modelo in cortes:
        x = s.ln_pint - np.log(s.con); c1, c2 = cortes[s.reg_modelo]; tramo = "t1_bajo" if x <= c1 else ("t2_medio" if x <= c2 else "t3_alto")
    m = ((m_pen if (s.zona == "regiones" and s.segmento == "economico") else m_tramo).get(str((s.sm_modelo, tramo))) if tramo else None) or m_base.get(s.sm_modelo)
    if m is None or not (s.av_uf > 0): return None
    a0, b1, c1_, mlav, mx, *_ = m; return float(np.log(s.av_uf) + a0 + b1 * (np.log(s.av_uf) - mlav) + c1_ * (float(s.nueva) - mx))
deptos["lf"] = [ancla(s) for s in deptos.itertuples(index=False)]
log(f"deptos de prueba desde {a.desde}: {len(deptos):,}, con ancla {int(deptos.lf.notna().sum()):,}")

# ── oferta y combinación con validación cruzada ───────────────────────────────────────────────────────────────────────
cols = ["id", "tipo", "zona", "segmento", "fecha", "uf", "con", "lat", "lon", "lf"]
d = pd.concat([casas[cols], deptos[cols]]).reset_index(drop=True); d["ly"] = np.log(d.uf)
d["fecha"] = pd.to_datetime(d.fecha); d["semestre"] = d.fecha.dt.year.astype(str) + np.where(d.fecha.dt.month <= 6, "S1", "S2")
of = [oferta(s, s.tipo) for s in d.itertuples(index=False)]
d["lo_raw"] = [o[0] if o else np.nan for o in of]; d["n_av"] = [o[1] if o else 0 for o in of]; d["w_av"] = [o[2] if o else 0.0 for o in of]
d["lp_raw"] = [propio(s, s.tipo) for s in d.itertuples(index=False)]
d = d[d.lf.notna()].reset_index(drop=True)
log(f"ventas con aviso PROPIO anterior a la venta: {int(d.lp_raw.notna().sum()):,} ({100 * d.lp_raw.notna().mean():.1f} %)")
log(f"ventas con fórmula: {len(d):,} · con avisos vecinos anteriores a la venta: {int((d.n_av > 0).sum()):,} ({100 * (d.n_av > 0).mean():.1f} %)")
K = [0.5, 1, 2, 4, 8, 16]
rng = np.random.default_rng(20261226); d["fold"] = rng.integers(0, 5, len(d))
d["delta"] = np.nan; d["k"] = np.nan; d["lc"] = d.lf
params = {}
for cel, g in d.groupby(["tipo", "zona", "segmento"]):
    gi = g.index; conav = g[g.n_av > 0]
    for f in range(5):
        cal = conav[conav.fold != f]
        if len(cal) < 20: continue
        delta = float(np.median(cal.lo_raw - cal.ly))             # ln pedido − ln pagado (descuento de la oferta)
        mejor, mk = None, None
        for k in K:
            w = cal.w_av / (cal.w_av + k); lc = (1 - w) * cal.lf + w * (cal.lo_raw - delta); e = np.median(np.abs(lc - cal.ly))
            if mejor is None or e < mejor: mejor, mk = e, k
        ii = gi[(d.loc[gi, "fold"] == f) & (d.loc[gi, "n_av"] > 0)]
        w = d.loc[ii, "w_av"] / (d.loc[ii, "w_av"] + mk); d.loc[ii, "lc"] = (1 - w) * d.loc[ii, "lf"] + w * (d.loc[ii, "lo_raw"] - delta)
        d.loc[ii, "delta"] = delta; d.loc[ii, "k"] = mk
    if len(conav) >= 20:
        delta = float(np.median(conav.lo_raw - conav.ly)); errs = {}
        for k in K:
            w = conav.w_av / (conav.w_av + k); errs[k] = float(np.median(np.abs((1 - w) * conav.lf + w * (conav.lo_raw - delta) - conav.ly)))
        mk = min(errs, key=errs.get); params[cel] = (delta, mk, len(conav))
V = [0.0, 0.3, 0.5, 0.7, 0.85, 1.0]
d["lcc"] = d.lc; d["dp"] = np.nan; d["v"] = np.nan; params_p = {}
for cel, g in d.groupby(["tipo", "zona", "segmento"]):
    gi = g.index; conp = g[g.lp_raw.notna()]
    for f in range(5):
        cal = conp[conp.fold != f]
        if len(cal) < 20: continue
        dp = float(np.median(cal.lp_raw - cal.ly)); errs = {v: float(np.median(np.abs((1 - v) * cal.lc + v * (cal.lp_raw - dp) - cal.ly))) for v in V}; mv = min(errs, key=errs.get)
        ii = gi[(d.loc[gi, "fold"] == f) & d.loc[gi, "lp_raw"].notna()]
        d.loc[ii, "lcc"] = (1 - mv) * d.loc[ii, "lc"] + mv * (d.loc[ii, "lp_raw"] - dp); d.loc[ii, "dp"] = dp; d.loc[ii, "v"] = mv
    if len(conp) >= 20:
        dp = float(np.median(conp.lp_raw - conp.ly)); errs = {v: float(np.median(np.abs((1 - v) * conp.lc + v * (conp.lp_raw - dp) - conp.ly))) for v in V}
        params_p[cel] = (dp, min(errs, key=errs.get), len(conp))
d["lo"] = d.lo_raw - d.delta; d["lp"] = d.lp_raw - d.dp
def err(x, y): return float(np.median(np.abs(np.exp(x - y) - 1)) * 100)
def prb(ratio, valor):
    m = np.isfinite(ratio) & np.isfinite(valor); y = ratio[m] / np.median(ratio[m]) - 1; x = np.log(valor[m]) / np.log(2); return float(np.polyfit(x, y, 1)[0]) if m.sum() >= 30 else np.nan
filas = []
for cel, g in d.groupby(["tipo", "zona", "segmento"]):
    c = g[g.n_av > 0]
    filas.append((*cel, len(g), len(c), round(100 * len(c) / len(g), 1), round(c.n_av.median()) if len(c) else None,
                  round(err(c.lf, c.ly), 1) if len(c) else None, round(err(c.lo, c.ly), 1) if len(c) else None, round(err(c.lc, c.ly), 1) if len(c) else None,
                  round(err(g.lf, g.ly), 1), round(err(g.lc, g.ly), 1), round(prb(np.exp(g.lf - g.ly), np.exp(g.ly)), 3), round(prb(np.exp(g.lc - g.ly), np.exp(g.ly)), 3),
                  params.get(cel, (np.nan, np.nan, 0))[0] and round(100 * (np.exp(params[cel][0]) - 1), 1), params.get(cel, (None, None))[1]))
filas_p = []
for cel, g in d.groupby(["tipo", "zona", "segmento"]):
    c = g[g.lp_raw.notna()]
    if len(c) < 20: continue
    filas_p.append((*cel, len(g), len(c), round(100 * len(c) / len(g), 1), round(err(c.lf, c.ly), 1), round(err(c.lc, c.ly), 1), round(err(c.lp, c.ly), 1), round(err(c.lcc, c.ly), 1),
                    round(err(g.lc, g.ly), 1), round(err(g.lcc, g.ly), 1), round(100 * (np.exp(params_p[cel][0]) - 1), 1), params_p[cel][1]))
print("\n== aviso PROPIO (la misma propiedad publicada antes de venderse) ==")
print(pd.DataFrame(filas_p, columns=["tipo", "zona", "segmento", "n", "n_con_propio", "pct", "err_formula", "err_formula+vecinos", "err_propio", "err_todo", "err_todas_fv", "err_todas_todo", "descuento_propio_pct", "v"]).to_string(index=False))
res = pd.DataFrame(filas, columns=["tipo", "zona", "segmento", "n", "n_con_avisos", "pct_avisos", "avisos_med", "err_formula_conav", "err_oferta_conav", "err_combinada_conav", "err_formula_todas", "err_combinada_todas", "prb_formula", "prb_combinada", "descuento_pct", "k"])
print(res.to_string(index=False))
def cod(ratio): r = ratio[np.isfinite(ratio)]; m = np.median(r); return float(np.mean(np.abs(r - m)) / m * 100)
def prd(est, pag): m = np.isfinite(est) & np.isfinite(pag); return float(np.mean(est[m] / pag[m]) / (est[m].sum() / pag[m].sum()))
movil = []
for ventana, sub in [("12m", d)] + [(sm, g) for sm, g in d.groupby("semestre")]:
    for cel, g in sub.groupby(["tipo", "zona", "segmento"]):
        if len(g) < 30: continue
        ef, ec, y = np.exp(g.lf.values), np.exp(g.lcc.values), np.exp(g.ly.values)
        movil.append((str(pd.Timestamp.today().date()), a.desde, str(HASTA), *cel, ventana, len(g), int(g.lp_raw.notna().sum()), round(100 * g.lp_raw.notna().mean(), 1),
                      round(err(g.lf, g.ly), 1), round(err(g.lcc, g.ly), 1), round(cod(ef / y), 1), round(cod(ec / y), 1), round(prd(ef, y), 3), round(prd(ec, y), 3),
                      round(prb(ef / y, y), 3), round(prb(ec / y, y), 3)))
COLS_M = ["fecha_corrida", "desde", "hasta", "tipo", "zona", "segmento", "ventana", "n", "n_propio", "pct_propio", "err_formula", "err_con_oferta", "cod_formula", "cod_con_oferta", "prd_formula", "prd_con_oferta", "prb_formula", "prb_con_oferta"]
con.execute("create table if not exists bt_movil (fecha_corrida date, desde date, hasta date, tipo varchar, zona varchar, segmento varchar, ventana varchar, n int, n_propio int, pct_propio double, err_formula double, err_con_oferta double, cod_formula double, cod_con_oferta double, prd_formula double, prd_con_oferta double, prb_formula double, prb_con_oferta double)")
con.execute("delete from bt_movil where fecha_corrida = current_date"); con.executemany("insert into bt_movil values (" + ",".join("?" * len(COLS_M)) + ")", movil)
print("\n== ARNÉS MÓVIL (bt_movil) ==")
print(pd.DataFrame(movil, columns=COLS_M).drop(columns=["fecha_corrida", "desde", "hasta"]).to_string(index=False))
con.execute("create or replace table tm_oferta_insumo (tipo varchar, zona varchar, segmento varchar, delta_ln double, k double, n_calibracion int, delta_propio_ln double, v_propio double, n_propio int, radio_m double, fecha date)")
con.executemany("insert into tm_oferta_insumo values (?,?,?,?,?,?,?,?,?,?,current_date)", [(*cel, v[0], v[1], v[2], *params_p.get(cel, (None, None, 0)), a.radio) for cel, v in params.items()])
con.register("d_tmp", d[["id", "tipo", "zona", "segmento", "fecha", "uf", "lf", "lo_raw", "n_av", "w_av", "delta", "k", "lc", "lp_raw", "dp", "v", "lcc", "fold"]]); con.execute("create or replace table bt_oferta_ventas as select * from d_tmp")
log("listo")
