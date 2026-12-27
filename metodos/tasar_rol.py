"""Tasador en vivo por rol, «a hoy»: la misma fórmula del arnés aplicada a roles sin venta (comparación prospectiva, ficha pública).
Casas: grilla de comparables (todas las ventas de mercado anteriores a hoy, 36 meses, betas y rango calibrados en tasacion.duckdb).
Deptos: ancla fiscal publicada (tramos por precio interpolado del edificio; penalización λ solo en económico de regiones).
Solo lee la base; escribe un CSV. Nada posterior a la fecha de tasación entra, y el rol tasado nunca es su propio comparable."""
import os
import argparse, time, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--roles", required=True, help="CSV con comuna, manzana, predio (código SII)")
ap.add_argument("--salida", required=True); ap.add_argument("--fecha", default=str(pd.Timestamp.today().date())); ap.add_argument("--meses", type=int, default=36)
ap.add_argument("--ofertas", default=os.environ.get("OFERTAS_DB", "data/ofertas.duckdb"), help="avisos del Portal Inmobiliario; '' = sin oferta"); ap.add_argument("--v-max", type=float, default=1.0, help="tope al peso del aviso propio")
ap.add_argument("--predios", default=os.environ.get("PREDIOS_PARQUET", "data/predios.parquet")); ap.add_argument("--lam-eco-regiones", type=int, default=30)
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True)
con = duckdb.connect(a.out, read_only=True); hoy = pd.Timestamp(a.fecha); tq_hoy = (hoy.year - 2018) * 4 + hoy.quarter - 1
uf_clp, uf_fecha = con.execute(f"select uf_clp, fecha from tf_uf_dia where fecha <= date '{hoy.date()}' order by fecha desc limit 1").fetchone()  # la tabla se rellena hacia adelante; nada posterior a hoy
log(f"tasación al {hoy.date()} · UF {uf_clp:,.0f} (última conocida, {uf_fecha})")

# ── roles con sus atributos del catastro ────────────────────────────────────────────────────────────────────────────────
r = con.execute(f"""select q.comuna, q.manzana, q.predio, r.tipo, r.region, case when r.region = 'RM' then 'RM' else 'regiones' end zona, r.lat, r.lon, r.ah,
       r.bc_comuna, r.bc_manzana, r.bc_predio, s.sm1, s.sm2, p.direccion_sii, p.nombre_comuna, p.sup_construida_total con, p.dc_sup_terreno ter,
       p.dc_avaluo_fiscal av_clp, p.anio_construccion_min anio, split_part(p.materiales, '|', 1) mat1, try_cast(split_part(p.calidades, '|', 1) as int) cal1
  from read_csv_auto('{a.roles}') q join tf_rol r using (comuna, manzana, predio) left join tf_submercado s using (comuna, manzana, predio)
  left join read_parquet('{a.predios}') p using (comuna, manzana, predio)""").fetchdf()
r["av_uf"] = r.av_clp / uf_clp; r["segmento"] = np.where(r.av_uf < 700, "economico", "general"); r["reg_modelo"] = r.region + "|" + r.segmento
r["edad"] = np.minimum(hoy.year - r.anio.fillna(hoy.year), 100).astype(float); r["nueva"] = (r.edad <= 2)
r["lcon"] = np.log(r.con.where(r.con > 0)); r["lter"] = np.log(r.ter.where(r.ter > 0)); r["tq"] = tq_hoy; r["fecha"] = hoy
log(f"roles: {len(r)} ({r.tipo.value_counts().to_dict()}); sin atributos: {int(r.con.isna().sum())}")

# ── índices (último trimestre conocido si el actual no existe) ─────────────────────────────────────────────────────────
IDX = {}
for geo, t, seg, v in con.execute("select geo, t, segmento, indice from vr_indice where nivel in ('region', 'nacional') and confiable").fetchall(): IDX[(geo, seg, t)] = v
def indice(region, t, seg):
    for g in (region, "CL"):
        for tt in range(t, -1, -1):
            if (g, seg, tt) in IDX: return IDX[(g, seg, tt)]
    return 100.0

# ── CASAS: grilla de comparables (réplica de sin_avaluo.py, variables lasso, limpieza con avalúo) ─────────────────────
COLS = ["lter", "lcon", "edad", "edad2", "cal", "mat_E", "mat_B", "mat_F", "mat_C", "mat_G", "nueva"]
def X_de(d):
    X = pd.DataFrame({"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10.0, "edad2": (d.edad / 10.0) ** 2, "cal": d.cal1.astype(float)}, index=d.index)
    for m in ["E", "B", "F", "C", "G"]: X[f"mat_{m}"] = (d.mat1 == m).astype(float)
    X["nueva"] = d.nueva.astype(float); return X[COLS]
bz = con.execute("select region, variable, beta from tm_sinav_casa_beta_limpio_lasso").fetchdf()
betas = {reg: np.array([g.set_index("variable").beta.get(c, 0.0) for c in COLS]) for reg, g in bz.groupby("region")}
rango = {(z, s): (q10, q90) for z, s, q10, q90 in con.execute("select zona, segmento, q10_escalado, q90_escalado from tm_grilla_casa_rango_limpio_lasso").fetchall()}
pool = con.execute(f"""select fecha, uf, lcon, lter, edad, cal1, mat1, es_primera_venta_nueva nueva, lat, lon, tq, region, comuna, manzana, predio from td_hed_casa
                       where lat is not null and lon is not null and fecha < date '{hoy.date()}' and fecha >= date '{hoy.date()}' - interval '{a.meses} months'""").fetchdf()
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
tree = cKDTree(xyz(pool.lat.values, pool.lon.values)); log(f"pool de comparables de casas: {len(pool):,} ventas de mercado hasta el {pool.fecha.max().date()}")
def grilla(s):
    b = betas.get(s.region)
    if b is None or not np.isfinite(s.lcon) or not np.isfinite(s.lter) or pd.isna(s.lat): return None
    xs = X_de(pd.DataFrame([s._asdict()])).values[0]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]; c = pool.iloc[[]]  # sin vecinos en ningún radio (regiones ralas) → None
    for radio in (500.0, 1000.0, 2000.0):
        i = tree.query_ball_point(p0, r=radio)
        if not i: continue
        c = pool.iloc[i]; c = c[~((c.comuna == s.comuna) & (c.manzana == s.manzana) & (c.predio == s.predio)) & ((c.lcon - s.lcon).abs() <= 0.5) & ((c.lter - s.lter).abs() <= 0.7)]
        if len(c) >= 8 or radio == 2000.0: break
    if len(c) < 3: return None
    aj = (xs - X_de(c).values) @ b; aj[np.abs(aj) > 1.5] = np.nan
    it = np.array([indice(s.region, tq_hoy, "H_sin_copropiedad") / indice(s.region, t, "H_sin_copropiedad") for t in c.tq]); padj = np.log(c.uf.values) + aj + np.log(it)
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
    w = np.exp(-0.5 * (d / 400.0) ** 2) * np.exp(-0.5 * (np.nan_to_num(aj, nan=9) / 0.25) ** 2); w[~np.isfinite(padj)] = 0
    if w.sum() <= 0: return None
    o = np.argsort(padj); cw = np.cumsum(w[o]) / w.sum(); med = padj[o][np.searchsorted(cw, 0.5)]; lo = padj[o][np.searchsorted(cw, 0.25)]; hi = padj[o][np.searchsorted(cw, 0.75)]
    q = rango.get((s.zona, s.segmento), (lo - med, hi - med)); disp = max(hi - lo, 0.05)
    if (s.zona, s.segmento) in rango: lo, hi = med + q[0] * disp, med + q[1] * disp
    return float(np.exp(med)), float(np.exp(lo)), float(np.exp(hi)), int((w > 0.05 * w.max()).sum())

# ── DEPTOS: ancla publicada (tramos; λ solo en económico de regiones) ──────────────────────────────────────────────────
def modelo(t):
    return {k: v for k, *v in con.execute(f"select clave, a, b, c, m_lav, m_x, q10, q90, n from {t}").fetchall()}
m_tramo, m_pen, m_base = modelo("tm_ancla_depto_tramo"), modelo(f"tm_ancla_depto_tramo_pen{a.lam_eco_regiones}"), modelo("tm_ancla_depto_base")
cortes = {k: (c1, c2) for k, c1, c2 in con.execute("select reg_modelo, corte1, corte2 from tm_depto_tramo_cortes").fetchall()}
sm2_ok = {x[0] for x in con.execute("select sm2 from td_ancla_depto where segmento = 'economico' and not es_prueba and sm2 is not null group by 1 having count(*) >= 30").fetchall()}
dv = con.execute(f"""select t.comuna, t.manzana, t.predio, t.fecha, t.uf, t.con, t.region, r.bc_comuna, r.bc_manzana, r.bc_predio, r.lat, r.lon
                     from td_ancla_depto t join tf_rol r using (comuna, manzana, predio) where t.fecha < date '{hoy.date()}' and t.con > 0""").fetchdf()
dv["tq"] = (dv.fecha.dt.year - 2018) * 4 + dv.fecha.dt.quarter - 1
dv["lpm"] = np.log(dv.uf / dv.con) - np.log([indice(g, t, "H_copropiedad") for g, t in zip(dv.region, dv.tq)])
dv["rol"] = dv.comuna.astype(str) + "-" + dv.manzana.astype(str) + "-" + dv.predio.astype(str); dv["edif"] = dv.bc_comuna.astype(str) + "-" + dv.bc_manzana.astype(str) + "-" + dv.bc_predio.astype(str)
por_edif = dv.groupby("edif").indices; dvg = dv[dv.lat.notna()].reset_index(drop=True); tree_d = cKDTree(xyz(dvg.lat.values, dvg.lon.values))
log(f"ventas de deptos para el precio interpolado: {len(dv):,}")
def p_int(s):
    rol = f"{s.comuna}-{s.manzana}-{s.predio}"; edif = f"{s.bc_comuna}-{s.bc_manzana}-{s.bc_predio}"
    g = dv.iloc[por_edif.get(edif, [])] if pd.notna(s.bc_comuna) else dv.iloc[[]]
    g = g[(g.rol != rol) & ((g.tq - tq_hoy).abs() <= 12)]
    if len(g) >= 3: return float(np.median(g.lpm)), len(g)
    if pd.isna(s.lat): return None, 0
    j = tree_d.query_ball_point(xyz(np.array([s.lat]), np.array([s.lon]))[0], r=300.0)
    g = dvg.iloc[j]; g = g[(g.rol != rol) & ((g.tq - tq_hoy).abs() <= 12)]
    return (float(np.median(g.lpm)), len(g)) if len(g) >= 5 else (None, 0)
def ancla(s):
    if not (s.av_uf > 0): return None
    sm = s.segmento + "|" + (s.sm2 if s.segmento == "economico" and s.sm2 in sm2_ok else (s.sm1 or ""))
    lp, n_int = p_int(s); tramo = None
    if lp is not None and s.reg_modelo in cortes:
        x = lp + np.log(indice(s.region, tq_hoy, "H_copropiedad")); c1, c2 = cortes[s.reg_modelo]; tramo = "t1_bajo" if x <= c1 else ("t2_medio" if x <= c2 else "t3_alto")
    usa_pen = (s.zona == "regiones" and s.segmento == "economico")
    m = (m_pen if usa_pen else m_tramo).get(str((sm, tramo))) if tramo else None
    if m is None: m = m_base.get(sm)
    if m is None: return None
    a0, b1, c1_, mlav, mx, q10, q90, n = m
    lr = a0 + b1 * (np.log(s.av_uf) - mlav) + c1_ * (float(s.nueva) - mx)
    return float(s.av_uf * np.exp(lr)), float(s.av_uf * np.exp(lr + q10)), float(s.av_uf * np.exp(lr + q90)), int(n), tramo, n_int

# ── OFERTA PUBLICADA como insumo declarado (metodos/oferta_insumo.py): avisos vecinos vistos el último año y aviso propio vigente ──
OF = {}
if a.ofertas:
    con.execute(f"attach '{a.ofertas}' as o (read_only)")
    av = con.execute(f"""select id, tipo, min(fecha_snapshot) prim, max(fecha_snapshot) ult, arg_max(precio_uf, fecha_snapshot) pedido, arg_max(superficie_m2, fecha_snapshot) m2,
           arg_max(lat, fecha_snapshot) lat, arg_max(lon, fecha_snapshot) lon from o.ofertas_limpias
           where operacion = 'venta' and tipo in ('casa','departamento') and lat is not null and precio_uf > 0 and superficie_m2 > 10 and fecha_snapshot <= date '{hoy.date()}'
           group by 1, 2 having not bool_or(coalesce(es_proyecto, false))""").fetchdf()
    av["lpm"] = np.log(av.pedido / av.m2); av["tipo"] = av.tipo.map({"casa": "casa", "departamento": "depto"})
    AV = {t: g.reset_index(drop=True) for t, g in av.groupby("tipo")}; TREE = {t: cKDTree(xyz(g.lat.values, g.lon.values)) for t, g in AV.items()}
    OF = {(t, z, sg): (dl, k, dp, v) for t, z, sg, dl, k, dp, v in con.execute("select tipo, zona, segmento, delta_ln, k, delta_propio_ln, v_propio from tm_oferta_insumo").fetchall()}
    log(f"oferta publicada: {len(av):,} avisos de venta hasta hoy; parámetros para {len(OF)} celdas")
def con_oferta(s, lf):
    """Devuelve (ln est con oferta, n vecinos, pedido propio) o None. lf = ln de la estimación de la fórmula."""
    prm = OF.get((s.tipo, s.zona, s.segmento))
    if prm is None or s.tipo not in AV or pd.isna(s.lat) or not (s.con > 0): return None
    dl, k, dp, v = prm; g = AV[s.tipo]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]
    j = TREE[s.tipo].query_ball_point(p0, r=300.0); lc = lf; n_av = 0; pedido = None
    if j:
        c = g.iloc[j]; d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
        vec = (c.ult >= hoy - pd.Timedelta(days=365)) & (c.m2 >= 0.8 * s.con) & (c.m2 <= 1.25 * s.con)
        if vec.any():
            cc = c[vec]; dd = d[vec.values]; w = np.exp(-0.5 * (dd / 150.0) ** 2) * np.exp(-0.5 * (np.log(cc.m2.values / s.con) / 0.15) ** 2)
            o = np.argsort(cc.lpm.values); cw = np.cumsum(w[o]) / w.sum(); med = cc.lpm.values[o][np.searchsorted(cw, 0.5)]
            lo = med + np.log(s.con) - dl; ww = w.sum() / (w.sum() + k); lc = (1 - ww) * lf + ww * lo; n_av = len(cc)
        prop = (d <= 40.0) & (c.ult >= hoy - pd.Timedelta(days=120)).values & (c.m2 >= 0.9 * s.con).values & (c.m2 <= 1.1 * s.con).values
        if prop.any() and dp is not None and v is not None:
            i = np.argmin(np.where(prop, d, np.inf)); pedido = float(c.pedido.values[i]); vv = min(v, a.v_max)
            lc = (1 - vv) * lc + vv * (np.log(pedido) - dp)
    return float(lc), n_av, pedido
filas = []
for s in r.itertuples(index=False):
    if s.tipo == "casa":
        g = grilla(s); filas.append((*g[:4], "grilla_casa", None, None) if g else (None, None, None, None, "grilla_casa", None, None))
    elif s.tipo == "depto":
        g = ancla(s); filas.append((*g[:4], "ancla_depto_pub", g[4], g[5]) if g else (None, None, None, None, "ancla_depto_pub", None, None))
    else: filas.append((None, None, None, None, "sin_formula", None, None))
out = pd.concat([r[["comuna", "manzana", "predio", "tipo", "zona", "segmento", "direccion_sii", "nombre_comuna", "con", "ter", "anio", "mat1", "cal1", "av_uf", "sm1"]].reset_index(drop=True),
                 pd.DataFrame(filas, columns=["est_uf", "lo_uf", "hi_uf", "n_comparables", "metodo", "tramo", "n_pint"])], axis=1)
ofs = []
for s, f in zip(r.itertuples(index=False), filas):
    o = con_oferta(s, np.log(f[0])) if (OF and f[0]) else None
    ofs.append((float(np.exp(o[0])), o[1], o[2]) if o else (None, 0, None))
out[["est_con_oferta_uf", "n_avisos_vecinos", "pedido_propio_uf"]] = pd.DataFrame(ofs)
out["fecha_tasacion"] = str(hoy.date()); out["uf_clp"] = uf_clp
out.to_csv(a.salida, index=False); log(f"tasados {int(out.est_uf.notna().sum())} de {len(out)} → {a.salida}")
print(out.groupby("tipo").agg(n=("est_uf", "size"), con_estimacion=("est_uf", "count"), con_oferta=("est_con_oferta_uf", "count"), con_aviso_propio=("pedido_propio_uf", "count"), mediana_uf=("est_uf", "median")).to_string())
