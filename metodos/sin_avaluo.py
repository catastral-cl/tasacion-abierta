"""Casas sin avalúo: ¿cambia algo si ninguna variable del SII sobre el valor entra en la fórmula ni en la limpieza del dataset?

Dataset `td_sinav_casa`: ventas de casas (un rol por escritura, ubicación verificable, terreno y construcción conocidos, material y
calidad legibles) SIN avalúo, SIN valor de área homogénea y SIN la ventana de ratio venta/avalúo. Limpieza solo con el precio pagado:
dentro de cada comuna se recortan las ventas con ln(precio / m² construido) bajo el p2 o sobre el p99. Las ventas escrituradas al avalúo
fiscal (12 % de las casas) no se pueden identificar sin avalúo y quedan dentro: es el costo de no usarlo.

Dos tasaciones sobre los MISMOS sujetos de las corridas anteriores (`td_hed_casa_sujetos`), para que el error sea comparable:
  grilla_casa_sin_av  vecinos vendidos (500 → 2.000 m, 36 meses, tamaño parecido) ajustados solo por ln terreno, ln construcción, edad y
                      edad², con pendientes estimadas dentro de la villa (efecto fijo AH) sobre precios pagados; traídos a la fecha con
                      el índice regional de casas; mediana ponderada por distancia y tamaño del ajuste; rango p25–p75 de los vecinos o, con
                      --calibrar-rango, predicción conforme escalada (cuantiles 10/90 del residuo / dispersión, calibrados por celda).
  gbm_casa_sin_av     gradient boosting con terreno, construcción, edad, calidad, material, nueva/usada, trimestre, lat/lon y región.
"""
import argparse, sys, time, pathlib, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
from sklearn.ensemble import HistGradientBoostingRegressor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--desde-prueba", default="2025-04-01"); ap.add_argument("--meses", type=int, default=36); ap.add_argument("--variables", default="tamano", choices=["tamano", "lasso"], help="tamano: ln terreno, ln construcción, edad, edad²; lasso: además calidad, material (E, B, F, C, G) y nueva/usada, las que el lasso dentro de la villa retiene"); ap.add_argument("--limpieza-avaluo", action="store_true", help="entrena sobre td_hed_casa (dataset limpiado con el avalúo) pero sin usar el avalúo como variable: separa el efecto de la limpieza del de la variable"); ap.add_argument("--comparables-hasta-la-venta", action="store_true", help="el pool de comparables de la grilla incluye TODAS las ventas (también las del periodo de prueba) anteriores a la fecha de cada venta tasada; las betas y la calibración siguen saliendo del entrenamiento")
ap.add_argument("--indice-vintage", action="store_true", help="lleva los comparables a la fecha del sujeto con el índice que existía en su trimestre (vr_indice_vintage), no con el estimado con todas las ventas; cierra la fuga medida en metodos/fuga_indice.py")
ap.add_argument("--calibrar-rango", action="store_true", help="rango de la grilla por predicción conforme escalada: cuantiles 10/90 del residuo / dispersión de los comparables, calibrados en el último año de entrenamiento por zona × segmento")
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)
con = duckdb.connect(a.out)
ini = f"date '{a.desde_prueba}' - interval '{a.meses} months'"
base = f"""select v.id, v.comuna, v.manzana, v.predio, v.fecha, v.uf, v.ter, v.con, v.edad_en_venta, v.es_primera_venta_nueva, v.av_uf, v.ratio_av,
       r.region, case when r.region = 'RM' then 'RM' else 'regiones' end zona, r.lat, r.lon, r.ah,
       split_part(v.material, '|', 1) mat1, try_cast(split_part(v.calidad, '|', 1) as int) cal1
from tf_ventas v join tf_rol r using (comuna, manzana, predio)
where r.tipo = 'casa' and v.fecha >= {ini} and v.n_roles_mismo_monto = 1 and v.ter > 0 and v.con > 0 and v.uf > 0 and r.ubicacion_verificable and r.lat is not null and r.lon is not null
  and split_part(v.material, '|', 1) in ('A','B','C','E','F','G','L') and try_cast(split_part(v.calidad, '|', 1) as int) between 1 and 5"""
if not a.limpieza_avaluo: con.execute(f"""create or replace table td_sinav_casa as
with b as ({base}), q as (select comuna, quantile_cont(ln(uf / con), 0.02) lo, quantile_cont(ln(uf / con), 0.99) hi from b group by 1)
select b.*, ln(ter) lter, ln(con) lcon, ln(uf) luf, least(edad_en_venta, 100) edad, (year(fecha) - 2018) * 4 + quarter(fecha) - 1 tq,
       fecha >= date '{a.desde_prueba}' es_prueba
from b join q using (comuna) where ln(uf / con) between q.lo and q.hi""")
n = con.execute("select count(*), sum(es_prueba::int), sum((abs(ratio_av - 1) < 0.05)::int), sum((ratio_av not between 0.4 and 6)::int) from td_sinav_casa").fetchone()
if not a.limpieza_avaluo: log(f"td_sinav_casa: {n[0]:,} casas (prueba {n[1]:,}); quedan dentro {n[2]:,} escrituradas al avalúo y {n[3]:,} fuera de la ventana 0,4–6 que la limpieza por avalúo sacaba")
SUF = ("_sin_av_limpio" if a.limpieza_avaluo else "_sin_av") + ("_lasso" if a.variables == "lasso" else "")
tr = con.execute(f"select * from {'td_hed_casa' if a.limpieza_avaluo else 'td_sinav_casa'} where not es_prueba and lat is not null and lon is not null").fetchdf()
log(f"entrenamiento: {len(tr):,} casas de {'td_hed_casa (limpieza con avalúo)' if a.limpieza_avaluo else 'td_sinav_casa (sin avalúo)'}")

def huber(X, y, it=15, c=1.345):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    for _ in range(it):
        r = y - X @ b; s = 1.4826 * np.median(np.abs(r - np.median(r))) or 1e-6
        w = np.minimum(1, c * s / np.maximum(np.abs(r), 1e-9))
        b, *_ = np.linalg.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)
    return b
COLS = ["lter", "lcon", "edad", "edad2"] + (["cal", "mat_E", "mat_B", "mat_F", "mat_C", "mat_G", "nueva"] if a.variables == "lasso" else [])
def X_de(d):
    X = pd.DataFrame({"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10.0, "edad2": (d.edad / 10.0) ** 2}, index=d.index)
    if a.variables == "lasso":
        X["cal"] = d.cal1.astype(float)
        for m in ["E", "B", "F", "C", "G"]: X[f"mat_{m}"] = (d.mat1 == m).astype(float)
        X["nueva"] = d.es_primera_venta_nueva.astype(float)
    return X[COLS]
nah = tr.groupby(["comuna", "ah"]).size()
tr["fe"] = [f"{c}|{h}" if nah.get((c, h), 0) >= 20 else str(c) for c, h in zip(tr.comuna, tr.ah)]
X = X_de(tr); y = tr.luf.values; betas = {}
for region, g in tr.groupby("region"):
    Xg = X.loc[g.index]; yg = y[g.index]
    Xw = Xg - Xg.groupby(g.fe).transform("mean"); yw = yg - pd.Series(yg, index=g.index).groupby(g.fe).transform("mean").values
    betas[region] = huber(Xw.values, yw)
bz = pd.DataFrame(betas, index=COLS); print("  β dentro de la villa (ln precio pagado) por región:"); print(bz.T.round(3).to_string()); print("  mediana:", bz.median(axis=1).round(3).to_dict())
con.execute(f"create or replace table tm_sinav_casa_beta{SUF.replace('_sin_av', '')} (region varchar, variable varchar, beta double)")
con.executemany(f"insert into tm_sinav_casa_beta{SUF.replace('_sin_av', '')} values (?,?,?)", [[r, c, float(v)] for r, b in betas.items() for c, v in zip(COLS, b)])

R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
# Pool de comparables: a libro cerrado respecto de CADA venta (c.fecha < s.fecha en grilla()), pero sin el corte artificial del
# entrenamiento: con --comparables-hasta-la-venta entran también las ventas del periodo de prueba anteriores a la fecha tasada,
# como las tendría un tasador en vivo. Betas, lasso y calibración del rango siguen saliendo solo del entrenamiento.
if a.comparables_hasta_la_venta:
    pool = con.execute(f"select * from {'td_hed_casa' if a.limpieza_avaluo else 'td_sinav_casa'} where lat is not null and lon is not null").fetchdf()
    pool["fe"] = [f"{c}|{h}" if nah.get((c, h), 0) >= 20 else str(c) for c, h in zip(pool.comuna, pool.ah)]
    log(f"pool de comparables hasta la venta: {len(pool):,} casas ({len(pool) - len(tr):,} del periodo de prueba)")
else: pool = tr
tree = cKDTree(xyz(pool.lat.values, pool.lon.values))
idx_t = {(r[0], r[1]): r[2] for r in con.execute("select geo, t, indice from vr_indice where nivel = 'region' and segmento = 'H_sin_copropiedad' and confiable").fetchall()}
nidx = {(r[0], r[1]): r[2] for r in con.execute("select geo, t, indice from vr_indice where nivel = 'nacional' and segmento = 'H_sin_copropiedad' and confiable").fetchall()}
VIN = {(tc, g, t): v for tc, g, t, v in con.execute("select t_corte, geo, t, indice from vr_indice_vintage where segmento = 'H_sin_copropiedad' and confiable").fetchall()} if a.indice_vintage else {}
CORTES = {k[0] for k in VIN}
def indice(region, t, tc=None):
    """Índice del trimestre t. Con tc (trimestre del sujeto) y --indice-vintage: el índice estimado solo con pares cerrados antes de tc, truncado en tc-1."""
    if tc in CORTES:
        t = min(t, tc - 1)
        for g in (region, "CL"):
            for tt in range(t, -1, -1):
                if (tc, g, tt) in VIN: return VIN[(tc, g, tt)]
        return 100.0
    return idx_t.get((region, t)) or nidx.get(("CL", t)) or 100.0

def grilla(s):
    b = betas.get(s.region)
    if b is None: return None
    xs = X_de(pd.DataFrame([s._asdict()])).values[0]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]
    for radio in (500.0, 1000.0, 2000.0):
        i = tree.query_ball_point(p0, r=radio)
        if not i: continue
        c = pool.iloc[i]; c = c[(c.fecha < s.fecha) & (c.fecha >= s.fecha - pd.Timedelta(days=30 * a.meses)) & ((c.lcon - s.lcon).abs() <= 0.5) & ((c.lter - s.lter).abs() <= 0.7)]
        if len(c) >= 8 or radio == 2000.0: break
    if len(c) < 3: return None
    aj = (xs - X_de(c).values) @ b; aj[np.abs(aj) > 1.5] = np.nan
    it = np.array([indice(s.region, s.tq, s.tq) / indice(s.region, t, s.tq) for t in c.tq]); padj = np.log(c.uf.values) + aj + np.log(it)
    d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
    w = np.exp(-0.5 * (d / 400.0) ** 2) * np.exp(-0.5 * (np.nan_to_num(aj, nan=9) / 0.25) ** 2); w[~np.isfinite(padj)] = 0
    if w.sum() <= 0: return None
    o = np.argsort(padj); cw = np.cumsum(w[o]) / w.sum(); med = padj[o][np.searchsorted(cw, 0.5)]; lo = padj[o][np.searchsorted(cw, 0.25)]; hi = padj[o][np.searchsorted(cw, 0.75)]
    return float(med), float(lo), float(hi), int((w > 0.05 * w.max()).sum())
def tasar_grilla(s):
    g = grilla(s)
    if g is None: return None
    med, lo, hi, n = g; return float(np.exp(med)), float(np.exp(lo)), float(np.exp(hi)), n
if a.calibrar_rango:
    # Predicción conforme escalada (METODOS §3): el rango publicado NO es la dispersión de los vecinos (p25–p75, cubre el 50 % por
    # construcción) sino cuantiles del residuo ln(pagado/estimación) dividido por la dispersión de los comparables (ln hi − ln lo,
    # con piso 0,05), calibrados en las ventas del último año de entrenamiento tasadas solo con ventas anteriores, por zona × segmento.
    cal = tr[(tr.fecha >= pd.Timestamp(a.desde_prueba) - pd.Timedelta(days=365)) & (tr.fecha < pd.Timestamp(a.desde_prueba))]
    cal = cal.groupby(["zona", "segmento"], group_keys=False).apply(lambda g: g.sample(min(len(g), 2500), random_state=20261226))
    log(f"calibración del rango: {len(cal):,} ventas del último año de entrenamiento " + str(cal.groupby(["zona", "segmento"]).size().to_dict()))
    filas = []
    for s in cal.itertuples(index=False):
        g = grilla(s)
        if g is None: continue
        med, lo, hi, n = g; filas.append((s.zona, s.segmento, np.log(s.uf) - med, max(hi - lo, 0.05), n))
    cal = pd.DataFrame(filas, columns=["zona", "segmento", "res", "disp", "n"]); cal["z"] = cal.res / cal.disp
    rango = {}
    for (z, sg), g in cal.groupby(["zona", "segmento"]):
        rango[(z, sg)] = dict(q10z=float(g.z.quantile(.10)), q90z=float(g.z.quantile(.90)), q10=float(g.res.quantile(.10)), q90=float(g.res.quantile(.90)), n=len(g), disp_med=float(g.disp.median()))
    con.execute(f"create or replace table tm_grilla_casa_rango{SUF.replace('_sin_av', '')} (zona varchar, segmento varchar, q10_escalado double, q90_escalado double, q10_fijo double, q90_fijo double, n_calibracion int, dispersion_mediana double)")
    con.executemany(f"insert into tm_grilla_casa_rango{SUF.replace('_sin_av', '')} values (?,?,?,?,?,?,?,?)", [(z, sg, v["q10z"], v["q90z"], v["q10"], v["q90"], v["n"], v["disp_med"]) for (z, sg), v in rango.items()])
    print("  cuantiles del residuo escalado (q10, q90) y fijo por celda:", {f"{z}|{sg}": (round(v["q10z"], 2), round(v["q90z"], 2), round(v["q10"], 2), round(v["q90"], 2), v["n"]) for (z, sg), v in rango.items()})
    def tasar_grilla(s):
        g = grilla(s)
        if g is None: return None
        med, lo, hi, n = g; r = rango.get((s.zona, s.segmento))
        if r is None: return float(np.exp(med)), float(np.exp(lo)), float(np.exp(hi)), n
        disp = max(hi - lo, 0.05); return float(np.exp(med)), float(np.exp(med + r["q10z"] * disp)), float(np.exp(med + r["q90z"] * disp)), n
    def tasar_grilla_fijo(s):
        g = grilla(s)
        if g is None: return None
        med, lo, hi, n = g; r = rango.get((s.zona, s.segmento))
        if r is None: return None
        return float(np.exp(med)), float(np.exp(med + r["q10"])), float(np.exp(med + r["q90"])), n
    arnes.evaluar(con, "grilla_casa" + SUF + "_rangofijo", tasar_grilla_fijo, log, sujetos="td_hed_casa_sujetos")
    for r in arnes.metricas(con, "grilla_casa" + SUF + "_rangofijo"): print(" ", r)
arnes.evaluar(con, "grilla_casa" + SUF, tasar_grilla, log, sujetos="td_hed_casa_sujetos")
for r in arnes.metricas(con, "grilla_casa" + SUF): print(" ", r)

# ── GBM sin avalúo ────────────────────────────────────────────────────────────────────────────────────────────────────
CAT = {c: {v: i for i, v in enumerate(sorted(tr[c].dropna().unique()))} for c in ["mat1", "region"]}
F = ["lter", "lcon", "edad", "cal1", "nueva", "tq", "lat", "lon", "mat1", "region"]
def F_de(d):
    f = pd.DataFrame(index=d.index)
    for c in F:
        if c == "nueva": f[c] = d.es_primera_venta_nueva.astype(float)
        elif c in CAT: f[c] = d[c].map(CAT[c]).fillna(-1).astype(int)
        else: f[c] = d[c].astype(float)
    return f
def ajustar(loss, q=None, it=800):
    m = HistGradientBoostingRegressor(loss=loss, quantile=q, max_iter=it, learning_rate=0.05, max_leaf_nodes=63, min_samples_leaf=40, l2_regularization=1.0,
                                      categorical_features=[c in CAT for c in F], early_stopping=True, validation_fraction=0.1, n_iter_no_change=30, random_state=20261225)
    m.fit(F_de(tr), tr.luf.values); return m
m = ajustar("absolute_error"); lo = ajustar("quantile", 0.10, 300); hi = ajustar("quantile", 0.90, 300); log(f"gbm_casa{SUF}: {m.n_iter_} iteraciones")
def tasar_gbm(s):
    x = F_de(pd.DataFrame([s._asdict()])); return float(np.exp(m.predict(x)[0])), float(np.exp(lo.predict(x)[0])), float(np.exp(hi.predict(x)[0])), 0
arnes.evaluar(con, "gbm_casa" + SUF, tasar_gbm, log, sujetos="td_hed_casa_sujetos")
for r in arnes.metricas(con, "gbm_casa" + SUF): print(" ", r)
log("listo")
