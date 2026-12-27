#!/usr/bin/env python3
"""Tasaciones 2 y 3 para CASAS, sobre su dataset td_hed_casa (datasets.py): hedónico por villa y grilla de comparables.

Hedónico (DISENO §2.2, METODOS §2):  ln P = α_villa + β·x + γ_trimestre + ε
  x = ln terreno, ln construcción, edad, edad², calidad (1–5 como escalones), material (dummies), ln valor AH del suelo, ln avalúo.
  Efectos fijos por villa (AH) con ≥ 20 ventas; si no, por comuna; estimación por región × segmento (económico / general) con Huber
  sobre datos centrados por grupo (within), pendientes publicadas en tm_hed_casa_beta. Corrección espacial del residuo: media de los
  residuos de las 10 ventas más cercanas (≤ 1 km, mismo segmento), ponderada por distancia y encogida por n/(n+5).
Grilla (DISENO §2.1, METODOS §3):  V = mediana ponderada de P_i · exp(β·(x_s − x_i)) · índice(t_s)/índice(t_i)
  comparables = ventas del mismo segmento en 36 meses dentro de 500 → 2.000 m (hasta juntar 8), ajustadas con las β del hedónico; peso
  gaussiano en distancia (σ = 400 m) y en tamaño de ajuste (σ = 0,25 en ln); rango = p25–p75 de los ajustados.
Ambas se miden en el arnés sobre td_hed_casa_sujetos (hed_casa, grilla_casa).
"""
import argparse, sys, time, pathlib, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--evaluar", action="store_true"); ap.add_argument("--meses", type=int, default=36)
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True)
con = duckdb.connect(a.out)
tr = con.execute("select * from td_hed_casa where not es_prueba").fetchdf()
log(f"entrenamiento: {len(tr):,} casas, {tr.ah.nunique():,} AH, {tr.sm1.nunique()} comunas")
MATS = ["B", "C", "E", "F", "G", "L"]  # A = base

def X_de(d):
    cols = {"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10.0, "edad2": (d.edad / 10.0) ** 2, "cal": d.cal1.astype(float), "lah": d.lah, "lav": d.lav}
    for m in MATS: cols[f"mat_{m}"] = (d.mat1 == m).astype(float)
    for q in range(1, 4): cols[f"tq_{q}"] = ((d.tq % 4) == q).astype(float)  # estacionalidad; el nivel temporal va en el índice
    cols["t"] = d.tq / 4.0
    return pd.DataFrame(cols, index=d.index)

def huber(X, y, it=15, c=1.345):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    for _ in range(it):
        r = y - X @ b; s = 1.4826 * np.median(np.abs(r - np.median(r))) or 1e-6
        w = np.minimum(1, c * s / np.maximum(np.abs(r), 1e-9))
        b, *_ = np.linalg.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)
    return b

# grupo de efecto fijo: villa (AH) con ≥ 20 ventas, si no la comuna
nah = tr.groupby(["sm1", "ah"]).size()
tr["fe"] = [f"{s}|{h}" if nah.get((s, h), 0) >= 20 else s for s, h in zip(tr.sm1, tr.ah)]
X = X_de(tr); y = tr.luf.values
betas = {}; r2cell = {}; tr["res"] = np.nan
for (region, seg), g in tr.groupby(["region", "segmento"]):
    idx = g.index; Xg = X.loc[idx]; yg = y[tr.index.get_indexer(idx)]
    key = (region, seg)
    if len(g) < 1500:  # pocas ventas: pendientes de la zona
        zona = g.zona.iloc[0]; big = tr[(tr.zona == zona) & (tr.segmento == seg)]; Xg2 = X.loc[big.index]; yg2 = y[tr.index.get_indexer(big.index)]
        Xw = Xg2 - Xg2.groupby(big.fe).transform("mean"); yw = yg2 - pd.Series(yg2, index=big.index).groupby(big.fe).transform("mean").values
        b = huber(Xw.values, yw)
    else:
        Xw = Xg - Xg.groupby(g.fe).transform("mean"); yw = yg - pd.Series(yg, index=idx).groupby(g.fe).transform("mean").values
        b = huber(Xw.values, yw)
    betas[key] = b
    tr.loc[idx, "res"] = yg - Xg.values @ b  # residuo sin el efecto fijo todavía
    Xw1 = Xg - Xg.groupby(g.fe).transform("mean"); yw1 = yg - pd.Series(yg, index=idx).groupby(g.fe).transform("mean").values
    r1 = yw1 - Xw1.values @ b; b0, *_ = np.linalg.lstsq(Xw1[["lav"]].values, yw1, rcond=None); r0 = yw1 - Xw1[["lav"]].values @ b0
    r2cell[key] = (len(g), 1 - r1.var() / yw1.var(), 1 - r0.var() / yw1.var(), 1.4826 * np.median(np.abs(r1 - np.median(r1))))
tr["alpha_fe"] = tr.groupby("fe").res.transform("median"); tr["alpha_sm1"] = tr.groupby("sm1").res.transform("median")
tr["res2"] = tr.res - tr.alpha_fe
cols = list(X.columns)
con.execute("create or replace table tm_hed_casa_beta (region varchar, segmento varchar, variable varchar, beta double)")
con.executemany("insert into tm_hed_casa_beta values (?,?,?,?)", [[r, s, c, float(v)] for (r, s), b in betas.items() for c, v in zip(cols, b)])
alphas = tr.groupby(["fe", "sm1"]).agg(alpha=("alpha_fe", "first"), n=("res", "size")).reset_index()
con.execute("create or replace table tm_hed_casa_alpha (fe varchar, sm1 varchar, alpha double, n int)"); con.executemany("insert into tm_hed_casa_alpha values (?,?,?,?)", alphas.values.tolist())
bz = pd.DataFrame({k: v for k, v in betas.items()}, index=cols)
print("  β medianas entre regiones (general | económico):"); 
for c in ["lter", "lcon", "edad", "edad2", "cal", "lah", "lav", "t"]:
    g = bz.loc[c, [k for k in bz.columns if k[1] == "general"]].median(); e = bz.loc[c, [k for k in bz.columns if k[1] == "economico"]].median()
    print(f"    {c:6s} {g:+.3f} | {e:+.3f}")
sd = tr.groupby("segmento").res2.agg(lambda r: 1.4826 * np.median(np.abs(r - np.median(r))))
print("  dispersión robusta del residuo (ln) por segmento:", sd.round(3).to_dict())
d = pd.DataFrame(r2cell, index=["n", "r2_within", "r2_solo_lav", "mad"]).T.reset_index().rename(columns={"level_0": "region", "level_1": "segmento"})
print("  R² within por celda (todas las variables vs solo ln avalúo) y dispersión robusta del residuo:")
print(d.round(3).to_string(index=False))
con.execute("create or replace table tm_hed_casa_diag as select * from d")

# ── vecinos: árbol de las ventas de entrenamiento con residuo, por segmento ────────────────────────────────────────────
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
arb = {seg: (cKDTree(xyz(g.lat.values, g.lon.values)), g) for seg, g in tr.groupby("segmento")}
qres = tr.groupby("fe").res2.quantile([.10, .25, .75, .90]).unstack(); qseg = tr.groupby("segmento").res2.quantile([.10, .25, .75, .90]).unstack()
idx_t = {(r[0], r[1]): r[2] for r in con.execute("select geo, t, indice from vr_indice where nivel = 'region' and segmento = 'H_sin_copropiedad' and confiable").fetchall()}
nidx = {(r[0], r[1]): r[2] for r in con.execute("select geo, t, indice from vr_indice where nivel = 'nacional' and segmento = 'H_sin_copropiedad' and confiable").fetchall()}
def indice(region, t): return idx_t.get((region, t)) or nidx.get(("CL", t)) or 100.0

def hed_base(s):
    key = (s.region, s.segmento); b = betas.get(key)
    if b is None: return None
    x = X_de(pd.DataFrame([s._asdict()])).values[0]
    fe = f"{s.sm1}|{s.ah}"; al = alphas_fe.get(fe); 
    if al is None: al = alphas_sm1.get(s.sm1, 0.0)
    return float(x @ b + al), fe
alphas_fe = dict(zip(alphas.fe, alphas.alpha)); alphas_sm1 = tr.groupby("sm1").alpha_sm1.first().to_dict()

def tasar_hed(s):
    hb = hed_base(s)
    if hb is None: return None
    lp, fe = hb; tree, g = arb[s.segmento]
    d, i = tree.query(xyz(np.array([s.lat]), np.array([s.lon]))[0], k=10, distance_upper_bound=1000.0)
    ok = np.isfinite(d); corr = 0.0; n = int(ok.sum())
    if n:
        w = 1.0 / (d[ok] + 50.0); corr = float(np.sum(w * g.res2.values[i[ok]]) / w.sum()) * n / (n + 5.0)
    q = qres.loc[fe] if fe in qres.index else qseg.loc[s.segmento]
    v = np.exp(lp + corr); return v, v * np.exp(q[.10]), v * np.exp(q[.90]), n

def tasar_grilla(s):
    key = (s.region, s.segmento); b = betas.get(key)
    if b is None: return None
    tree, g = arb[s.segmento]; xs = X_de(pd.DataFrame([s._asdict()])).values[0]
    for radio in (500.0, 1000.0, 2000.0):
        i = tree.query_ball_point(xyz(np.array([s.lat]), np.array([s.lon]))[0], r=radio)
        if not i: continue
        c = g.iloc[i]; c = c[(c.fecha < s.fecha) & (c.fecha >= s.fecha - pd.Timedelta(days=30 * a.meses))]
        if len(c) >= 8 or radio == 2000.0: break
    if len(c) < 3: return None
    Xc = X_de(c).values; Xc[:, cols.index("t")] = xs[cols.index("t")]  # el tiempo lo pone el índice, no β_t
    aj = (xs - Xc) @ b; aj[np.abs(aj) > 1.5] = np.nan
    it = np.array([indice(s.region, s.tq) / indice(s.region, t) for t in c.tq]); padj = np.log(c.uf.values) + aj + np.log(it)
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - xyz(np.array([s.lat]), np.array([s.lon]))[0], axis=1)
    w = np.exp(-0.5 * (d / 400.0) ** 2) * np.exp(-0.5 * (np.nan_to_num(aj, nan=9) / 0.25) ** 2); w[~np.isfinite(padj)] = 0
    if w.sum() <= 0: return None
    o = np.argsort(padj); cw = np.cumsum(w[o]) / w.sum(); med = padj[o][np.searchsorted(cw, 0.5)]; lo = padj[o][np.searchsorted(cw, 0.25)]; hi = padj[o][np.searchsorted(cw, 0.75)]
    return float(np.exp(med)), float(np.exp(lo)), float(np.exp(hi)), int((w > 0.05 * w.max()).sum())

if a.evaluar:
    arnes.evaluar(con, "hed_casa", tasar_hed, log, sujetos="td_hed_casa_sujetos")
    for r in arnes.metricas(con, "hed_casa"): print(" ", r)
    arnes.evaluar(con, "grilla_casa", tasar_grilla, log, sujetos="td_hed_casa_sujetos")
    for r in arnes.metricas(con, "grilla_casa"): print(" ", r)
log("listo")
