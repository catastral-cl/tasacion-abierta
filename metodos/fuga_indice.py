"""Fuga del índice en el arnés fijo (26-12). El índice de ventas repetidas con que la grilla lleva los comparables a la fecha del sujeto
(y con que el ancla de deptos construye P_int) se estimó con TODAS las ventas, incluidas las posteriores a cada sujeto. Un tasador en vivo
solo tiene el índice hasta el trimestre anterior. Aquí se tasan los mismos sujetos del arnés fijo de casas y de deptos con el índice
«vintage» (vr_indice_vintage: estimado solo con pares cerrados antes del trimestre del sujeto; nivel del sujeto = último trimestre
conocido) y con el índice completo, con el mismo código, y se compara el error. Escribe bt_fuga_indice."""
import argparse, time, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--lam-eco-regiones", type=int, default=30); a = ap.parse_args()
t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True); pd.set_option("display.width", 240)
con = duckdb.connect(a.out); R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
FULL = {(g, sg, t): v for g, sg, t, v in con.execute("select geo, segmento, t, indice from vr_indice where nivel in ('region','nacional') and confiable").fetchall()}
VIN = {(tc, g, sg, t): v for tc, g, sg, t, v in con.execute("select t_corte, geo, segmento, t, indice from vr_indice_vintage where confiable").fetchall()}
CORTES = sorted({k[0] for k in VIN}); log(f"vintages disponibles: cortes {CORTES[0]}..{CORTES[-1]}")
def ind_full(region, seg, t):
    for g in (region, "CL"):
        for tt in range(t, -1, -1):
            if (g, seg, tt) in FULL: return FULL[(g, seg, tt)]
    return 100.0
def ind_vin(tc, region, seg, t):
    t = min(t, tc - 1)
    for g in (region, "CL"):
        for tt in range(t, -1, -1):
            if (tc, g, seg, tt) in VIN: return VIN[(tc, g, seg, tt)]
    return 100.0
def err(x, y): return float(np.median(np.abs(np.exp(np.asarray(x) - np.asarray(y)) - 1)) * 100)
filas = []

# ── CASAS: grilla con índice completo vs vintage ────────────────────────────────────────────────────────────────────────
SEG = "H_sin_copropiedad"
COLS = ["lter", "lcon", "edad", "edad2", "cal", "mat_E", "mat_B", "mat_F", "mat_C", "mat_G", "nueva"]
def X_de(d):
    X = pd.DataFrame({"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10.0, "edad2": (d.edad / 10.0) ** 2, "cal": d.cal1.astype(float)}, index=d.index)
    for m in ["E", "B", "F", "C", "G"]: X[f"mat_{m}"] = (d.mat1 == m).astype(float)
    X["nueva"] = d.nueva.astype(float); return X[COLS]
bz = con.execute("select region, variable, beta from tm_sinav_casa_beta_limpio_lasso").fetchdf()
betas = {reg: np.array([g.set_index("variable").beta.get(c, 0.0) for c in COLS]) for reg, g in bz.groupby("region")}
Q = "select id, fecha, uf, lcon, lter, edad, cal1, mat1, es_primera_venta_nueva nueva, lat, lon, tq, region, zona, segmento from {} where lat is not null and lon is not null"
pool = con.execute(Q.format("td_hed_casa")).fetchdf(); suj = con.execute(Q.format("td_hed_casa_sujetos")).fetchdf()
tree = cKDTree(xyz(pool.lat.values, pool.lon.values))
def grilla(s, ratio):
    b = betas.get(s.region)
    if b is None: return None
    xs = X_de(pd.DataFrame([s._asdict()])).values[0]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]; c = pool.iloc[[]]
    for radio in (500.0, 1000.0, 2000.0):
        i = tree.query_ball_point(p0, r=radio)
        if not i: continue
        c = pool.iloc[i]; c = c[(c.fecha < s.fecha) & (c.fecha >= s.fecha - pd.Timedelta(days=30 * 36)) & ((c.lcon - s.lcon).abs() <= 0.5) & ((c.lter - s.lter).abs() <= 0.7)]
        if len(c) >= 8 or radio == 2000.0: break
    if len(c) < 3: return None
    aj = (xs - X_de(c).values) @ b; aj[np.abs(aj) > 1.5] = np.nan
    it = np.array([ratio(s, t) for t in c.tq]); padj = np.log(c.uf.values) + aj + np.log(it)
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
    w = np.exp(-0.5 * (d / 400.0) ** 2) * np.exp(-0.5 * (np.nan_to_num(aj, nan=9) / 0.25) ** 2); w[~np.isfinite(padj)] = 0
    if w.sum() <= 0: return None
    o = np.argsort(padj); cw = np.cumsum(w[o]) / w.sum(); return float(padj[o][np.searchsorted(cw, 0.5)])
r_full = lambda s, t: ind_full(s.region, SEG, s.tq) / ind_full(s.region, SEG, t)
r_vin = lambda s, t: ind_vin(s.tq, s.region, SEG, s.tq - 1) / ind_vin(s.tq, s.region, SEG, t)
suj = suj[suj.tq.isin(CORTES)].copy()
suj["lf"] = [grilla(s, r_full) for s in suj.itertuples(index=False)]; suj["lv"] = [grilla(s, r_vin) for s in suj.itertuples(index=False)]
suj["dind"] = [ind_vin(s.tq, s.region, SEG, s.tq - 1) / ind_full(s.region, SEG, s.tq) - 1 for s in suj.itertuples(index=False)]
suj["ly"] = np.log(suj.uf); ok = suj[suj.lf.notna() & suj.lv.notna()]
for cel, g in ok.groupby(["zona", "segmento"]):
    filas.append(("casa", *cel, len(g), round(err(g.lf, g.ly), 2), round(err(g.lv, g.ly), 2), round(err(g.lv, g.ly) - err(g.lf, g.ly), 2), round(100 * float(np.median(np.abs(g.dind))), 2), round(100 * float(np.median(g.dind)), 2)))
log(f"casas: {len(ok)} sujetos tasados con ambos índices")

# ── DEPTOS: P_int con índice completo vs vintage, luego la ancla publicada ──────────────────────────────────────────────
SEG = "H_copropiedad"
dd = con.execute("""select t.id, t.fecha, t.uf, t.con, t.av_uf, t.es_primera_venta_nueva::int nueva, t.region, t.zona, t.segmento, t.sm_modelo, t.reg_modelo, t.es_prueba,
                           t.comuna || '-' || t.manzana || '-' || t.predio rol, r.bc_comuna || '-' || r.bc_manzana || '-' || r.bc_predio edif, r.lat, r.lon
                    from td_ancla_depto t join tf_rol r using (comuna, manzana, predio)""").fetchdf()
dd["tq"] = (dd.fecha.dt.year - 2018) * 4 + dd.fecha.dt.quarter - 1; dd["lpm"] = np.log(dd.uf / dd.con); dd = dd.reset_index(drop=True)
sids = set(int(x) for (x,) in con.execute("select id from td_ancla_depto_sujetos").fetchall())
tr = ~dd.es_prueba.values; fecha = dd.fecha.values; tq = dd.tq.values; rol = dd.rol.values; lpm = dd.lpm.values
grupos = dd[dd.edif.notna()].groupby("edif").indices
geo = dd.lat.notna().values; P = np.zeros((len(dd), 3)); P[geo] = xyz(dd.lat.values[geo], dd.lon.values[geo])
poolg = np.where(tr & geo)[0]; treeg = cKDTree(P[poolg])
def modelo(t): return {k: v for k, *v in con.execute(f"select clave, a, b, c, m_lav, m_x, q10, q90, n from {t}").fetchall()}
m_tramo, m_pen, m_base = modelo("tm_ancla_depto_tramo"), modelo(f"tm_ancla_depto_tramo_pen{a.lam_eco_regiones}"), modelo("tm_ancla_depto_base")
cortes = {k: (c1, c2) for k, c1, c2 in con.execute("select reg_modelo, corte1, corte2 from tm_depto_tramo_cortes").fetchall()}
def ancla(s, ln_pint):
    tramo = None
    if ln_pint is not None and np.isfinite(ln_pint) and s.reg_modelo in cortes:
        x = ln_pint - np.log(s.con); c1, c2 = cortes[s.reg_modelo]; tramo = "t1_bajo" if x <= c1 else ("t2_medio" if x <= c2 else "t3_alto")
    m = ((m_pen if (s.zona == "regiones" and s.segmento == "economico") else m_tramo).get(str((s.sm_modelo, tramo))) if tramo else None) or m_base.get(s.sm_modelo)
    if m is None or not (s.av_uf > 0): return None
    a0, b1, c1_, mlav, mx, *_ = m; return float(np.log(s.av_uf) + a0 + b1 * (np.log(s.av_uf) - mlav) + c1_ * (float(s.nueva) - mx))
out = []
for i in np.where(dd.id.isin(sids).values)[0]:
    s = dd.iloc[i]
    if s.tq not in CORTES: continue
    j = np.array([], int)
    if isinstance(s.edif, str) and s.edif in grupos:
        g = np.asarray(grupos[s.edif]); j = g[(g != i) & tr[g] & (rol[g] != rol[i]) & (np.abs(tq[g] - tq[i]) <= 12) & (fecha[g] < fecha[i])]
        if len(j) < 3: j = np.array([], int)
    if len(j) == 0 and geo[i]:
        vs = treeg.query_ball_point(P[i], r=300.0); jj = poolg[np.array(vs, int)] if vs else np.array([], int)
        jj = jj[(rol[jj] != rol[i]) & (np.abs(tq[jj] - tq[i]) <= 12) & (fecha[jj] < fecha[i])]
        if len(jj) >= 5: j = jj
    pf = pv = None
    if len(j):
        pf = float(np.median(lpm[j] - np.log([ind_full(s.region, SEG, t) for t in tq[j]])) + np.log(ind_full(s.region, SEG, s.tq)) + np.log(s.con))
        pv = float(np.median(lpm[j] - np.log([ind_vin(s.tq, s.region, SEG, t) for t in tq[j]])) + np.log(ind_vin(s.tq, s.region, SEG, s.tq - 1)) + np.log(s.con))
    ef, ev = ancla(s, pf), ancla(s, pv)
    if ef is not None and ev is not None:
        out.append((s.zona, s.segmento, np.log(s.uf), ef, ev, ind_vin(s.tq, s.region, SEG, s.tq - 1) / ind_full(s.region, SEG, s.tq) - 1, pf is not None))
o = pd.DataFrame(out, columns=["zona", "segmento", "ly", "lf", "lv", "dind", "con_pint"])
for cel, g in o.groupby(["zona", "segmento"]):
    filas.append(("depto", *cel, len(g), round(err(g.lf, g.ly), 2), round(err(g.lv, g.ly), 2), round(err(g.lv, g.ly) - err(g.lf, g.ly), 2), round(100 * float(np.median(np.abs(g.dind))), 2), round(100 * float(np.median(g.dind)), 2)))
log(f"deptos: {len(o)} sujetos tasados con ambos índices ({int(o.con_pint.sum())} con P_int)")
res = pd.DataFrame(filas, columns=["tipo", "zona", "segmento", "n", "err_indice_completo", "err_indice_vintage", "dif_puntos", "indice_dif_abs_med_pct", "indice_dif_med_pct"])
print(res.to_string(index=False))
con.register("res", res); con.execute("create or replace table bt_fuga_indice as select *, current_date fecha from res"); log("listo")
