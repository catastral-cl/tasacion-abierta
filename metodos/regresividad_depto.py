#!/usr/bin/env python3
"""Corrección de regresividad del ancla fiscal de departamentos (METODOS §1b), para el segmento donde el sesgo es real
(diagnóstico 26-12: deptos económicos, PRB −0,11 a −0,16 medido contra otra venta del mismo rol). Dos variantes de la literatura,
ambas sobre el mismo dataset td_ancla_depto y el mismo arnés:

  Precio interpolado del vecindario (P_int): para cada venta, mediana del ln(UF/m²) de las OTRAS ventas de mercado del mismo
  edificio (bien común), traídas a la fecha con el índice regional; ≥ 3 ventas, si no deptos a ≤ 300 m (≥ 5); en los sujetos de
  prueba solo ventas anteriores a la fecha. Es un valor independiente del precio de la propia escritura (NYC Dept. of Finance).

  A. Penalización de regresividad (Acevedo et al. 2026, Cook County): ln r = a + b·(ln Av − m) + c·nueva se ajusta minimizando
     Σ residuo² + λ·(proyección del residuo sobre ln P_int)², con pesos Huber. λ = 0 reproduce el ancla; λ → ∞ impone
     cov(residuo, ln P_int) = 0 (equivale a variable instrumental). Se publican λ ∈ {3, 30}.
  C. Las dos juntas: tramos con penalización λ (ancla_depto_tramo_pen<λ>).
  B. Modelos por tramo asignados por precio interpolado (Quintos, NYC): cada venta va a un tercil de ln(P_int/m²) dentro de
     región × segmento, calculado en el entrenamiento; (a, b, c) propios por submercado × tramo, encogidos a región × segmento × tramo.
     Sin P_int, se usa el ancla base.

Escribe tm_ancla_depto_pen<λ>, tm_ancla_depto_tramo, tm_depto_pint (P_int por id) y las filas ancla_depto_pen<λ> / ancla_depto_tramo en
bt_resultados. Al final mide el PRB de cada variante y del ancla base contra el precio pagado Y contra otra venta del mismo rol.
"""
import argparse, sys, time, pathlib, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--lambdas", default="3,30"); ap.add_argument("--min-n", type=int, default=30)
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True)
con = duckdb.connect(a.out); pd.set_option("display.width", 220)
LAM = [float(x) for x in a.lambdas.split(",")]

# ── P_int ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
d = con.execute("""select t.id, t.comuna, t.manzana, t.predio, t.fecha, t.uf, t.con, t.av_uf, t.lav, t.lr, t.es_primera_venta_nueva::int nueva, t.region, t.segmento,
                          t.sm_modelo, t.reg_modelo, t.es_prueba, r.bc_comuna, r.bc_manzana, r.bc_predio, r.lat, r.lon
                   from td_ancla_depto t join tf_rol r using (comuna, manzana, predio)""").fetchdf()
d["tq"] = (d.fecha.dt.year - 2018) * 4 + d.fecha.dt.quarter - 1
idx = {(r[0], r[1]): r[2] for r in con.execute("select geo, t, indice from vr_indice where nivel = 'region' and segmento = 'H_copropiedad' and confiable").fetchall()}
nidx = {r[0]: r[1] for r in con.execute("select t, indice from vr_indice where nivel = 'nacional' and segmento = 'H_copropiedad' and confiable").fetchall()}
d["ind"] = [idx.get((r, t)) or nidx.get(t) or 100.0 for r, t in zip(d.region, d.tq)]
d["lpm"] = np.log(d.uf / d.con) - np.log(d.ind)          # ln UF/m² a precios base (se lleva a la fecha del sujeto multiplicando por su índice)
d["rol"] = pd.factorize(d.comuna.astype(str) + "-" + d.manzana.astype(str) + "-" + d.predio.astype(str))[0]
d["edif"] = d.bc_comuna.astype(str) + "-" + d.bc_manzana.astype(str) + "-" + d.bc_predio.astype(str)
d = d.reset_index(drop=True)
pint = np.full(len(d), np.nan); npint = np.zeros(len(d), int)
fecha = d.fecha.values; prueba = d.es_prueba.values; lpm = d.lpm.values; rol = d.rol.values; tq = d.tq.values
tr = ~prueba
for e, g in d[d.bc_comuna.notna()].groupby("edif").indices.items():
    g = np.array(g)
    if len(g) < 2: continue
    for i in g:
        j = g[(g != i) & tr[g] & (rol[g] != rol[i]) & (np.abs(tq[g] - tq[i]) <= 12)]
        if prueba[i]: j = j[fecha[j] < fecha[i]]
        if len(j) >= 3: pint[i] = np.median(lpm[j]); npint[i] = len(j)
falta = np.where(np.isnan(pint) & d.lat.notna().values)[0]
if len(falta):
    R = 6371000.0; la, lo = np.radians(d.lat.values), np.radians(d.lon.values)
    P = np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
    pool = np.where(tr & d.lat.notna().values)[0]; tree = cKDTree(P[pool])
    for i, vs in zip(falta, tree.query_ball_point(P[falta], r=300.0)):
        j = pool[np.array(vs, int)] if vs else np.array([], int)
        j = j[(rol[j] != rol[i]) & (np.abs(tq[j] - tq[i]) <= 12)]
        if prueba[i]: j = j[fecha[j] < fecha[i]]
        if len(j) >= 5: pint[i] = np.median(lpm[j]); npint[i] = len(j)
d["lpint"] = pint + np.log(d.ind.values) + np.log(d.con.values)   # ln precio interpolado del vecindario, en UF a la fecha
d["v"] = d.lpint
con.execute("create or replace table tm_depto_pint (id bigint, ln_pint double, n_pint int)")
con.executemany("insert into tm_depto_pint values (?,?,?)", [(int(i), float(v), int(n)) for i, v, n in zip(d.id, d.lpint, npint) if np.isfinite(v)])
log(f"P_int: {np.isfinite(pint).mean()*100:.1f} % de las ventas con precio interpolado (entrenamiento {np.isfinite(pint[tr]).mean()*100:.1f} %, prueba {np.isfinite(pint[prueba]).mean()*100:.1f} %)")
ok = np.isfinite(d.v.values) & tr
print("  correlación en entrenamiento: ln P_int vs ln precio pagado %.3f · ln Av vs ln precio %.3f" % (np.corrcoef(d.v.values[ok], np.log(d.uf.values[ok]))[0, 1], np.corrcoef(d.lav.values[ok], np.log(d.uf.values[ok]))[0, 1]))

# ── ajuste penalizado ───────────────────────────────────────────────────────────────────────────────────────────────────
def ajustar(X, y, v, lam, it=20, c=1.345):
    """mínimos cuadrados con pesos Huber y penalización λ·(ṽᵀr)²/(ṽᵀṽ) sobre las filas con v (ṽ = v centrado, 0 donde falta)."""
    vt = np.where(np.isfinite(v), v - np.nanmean(v), 0.0) if np.isfinite(v).sum() >= 10 else np.zeros(len(y))
    vv = float(vt @ vt) or 1.0
    w = np.ones(len(y))
    for _ in range(it + 1):
        u = X.T @ vt
        A = X.T @ (X * w[:, None]) + lam / vv * np.outer(u, u)
        bvec = X.T @ (w * y) + lam / vv * u * float(vt @ y)
        b = np.linalg.lstsq(A, bvec, rcond=None)[0]
        r = y - X @ b; s = 1.4826 * np.median(np.abs(r - np.median(r))) or 1e-6
        w = np.minimum(1, c * s / np.maximum(np.abs(r), 1e-9))
    return b, y - X @ b

def modelo(lam, clave, filtro=None):
    """ajusta (a, b, c) por grupo `clave` con encogimiento a reg_modelo (+ tramo si la clave lo lleva). Devuelve dict clave -> parámetros."""
    t = d[tr & (filtro if filtro is not None else True)]
    reg = {}
    for k, g in t.groupby("reg_modelo" if clave == "sm_modelo" else ["reg_modelo", "tramo"]):
        X = np.column_stack([np.ones(len(g)), g.lav.values - g.lav.mean(), g.nueva.values - g.nueva.mean()])
        b, _ = ajustar(X, g.lr.values, g.v.values, lam); reg[k] = (float(b[1]), float(b[2]))
    out = {}
    for k, g in t.groupby(clave if clave == "sm_modelo" else ["sm_modelo", "tramo"]):
        n = len(g)
        if n < 6: continue
        rk = g.reg_modelo.iloc[0] if clave == "sm_modelo" else (g.reg_modelo.iloc[0], g.tramo.iloc[0])
        b_reg, c_reg = reg.get(rk, (0.0, 0.0)); m, mx = float(g.lav.mean()), float(g.nueva.mean())
        if n >= a.min_n:
            X = np.column_stack([np.ones(n), g.lav.values - m, g.nueva.values - mx]); bb, _ = ajustar(X, g.lr.values, g.v.values, lam); kk = n / (n + 100.0)
            b1, c1 = kk * float(bb[1]) + (1 - kk) * b_reg, kk * float(bb[2]) + (1 - kk) * c_reg; nivel = "propio"
        else:
            b1, c1 = b_reg, c_reg; nivel = "regional"
        res = g.lr.values - b1 * (g.lav.values - m) - c1 * (g.nueva.values - mx); a0 = float(np.median(res)); r = res - a0
        q10, q90 = map(float, np.quantile(r, [.10, .90]))
        out[k] = (a0, b1, c1, m, mx, q10, q90, n, nivel)
    return out, reg

def guardar(nombre, mod):
    con.execute(f"create or replace table tm_{nombre} (clave varchar, a double, b double, c double, m_lav double, m_x double, q10 double, q90 double, n int, nivel varchar)")
    con.executemany(f"insert into tm_{nombre} values (?,?,?,?,?,?,?,?,?,?)", [(str(k), *v) for k, v in mod.items()])

def tasador(mod, clave_de):
    def tasar(s):
        m = mod.get(clave_de(s))
        if not m or not s.av_uf or s.av_uf <= 0: return None
        a0, b1, c1, mlav, mx, q10, q90, n, _ = m
        lr = a0 + b1 * (np.log(s.av_uf) - mlav) + c1 * (float(bool(s.es_primera_venta_nueva)) - mx)
        return s.av_uf * np.exp(lr), s.av_uf * np.exp(lr + q10), s.av_uf * np.exp(lr + q90), n
    return tasar

base, reg0 = modelo(0.0, "sm_modelo"); guardar("ancla_depto_base", base)   # λ=0 por submercado: respaldo del tasador en vivo (tasar_rol.py)
print("  λ=0 reproduce el ancla: pendientes regionales", {k: round(v[0], 3) for k, v in reg0.items() if k.startswith("RM")})
nombres = []
for lam in LAM:
    mod, reg = modelo(lam, "sm_modelo"); nombre = f"ancla_depto_pen{int(lam)}"; guardar(nombre, mod); nombres.append(nombre)
    print(f"  λ={lam:g}: pendiente b regional RM económico {reg.get('RM|economico', (np.nan,))[0]:.3f} (λ=0: {reg0.get('RM|economico', (np.nan,))[0]:.3f}) · RM general {reg.get('RM|general', (np.nan,))[0]:.3f} (λ=0: {reg0.get('RM|general', (np.nan,))[0]:.3f})")
    arnes.evaluar(con, nombre, tasador(mod, lambda s: s.sm_modelo), log, sujetos="td_ancla_depto_sujetos")

# ── tramos por precio interpolado ───────────────────────────────────────────────────────────────────────────────────────
d["lpm_int"] = d.lpint - np.log(d.con)     # ln UF/m² interpolado a la fecha
cortes = {}
for k, g in d[tr & np.isfinite(d.lpm_int.values)].groupby("reg_modelo"): cortes[k] = np.quantile(g.lpm_int.values, [1 / 3, 2 / 3])
def tramo_de(regm, x):
    if not np.isfinite(x) or regm not in cortes: return None
    c = cortes[regm]; return "t1_bajo" if x <= c[0] else ("t2_medio" if x <= c[1] else "t3_alto")
d["tramo"] = [tramo_de(r, x) for r, x in zip(d.reg_modelo, d.lpm_int.values)]
con.execute("create or replace table tm_depto_tramo_cortes (reg_modelo varchar, corte1 double, corte2 double)")   # para tasar_rol.py
con.executemany("insert into tm_depto_tramo_cortes values (?,?,?)", [(k, float(v[0]), float(v[1])) for k, v in cortes.items()])
modt, regt = modelo(0.0, "sm_modelo_tramo", filtro=d.tramo.notna().values)
guardar("ancla_depto_tramo", modt)
print("  tramos: pendientes b regionales RM económico por tercil", {k[1]: round(v[0], 3) for k, v in regt.items() if k[0] == "RM|economico"})
tr_suj = {int(i): t for i, t in zip(d.id, d.tramo) if t}
def tasar_tramo(s):
    t = tr_suj.get(int(s.id)); m = modt.get((s.sm_modelo, t)) if t else None
    if m is None: m = base.get(s.sm_modelo)
    if not m or not s.av_uf or s.av_uf <= 0: return None
    a0, b1, c1, mlav, mx, q10, q90, n, _ = m
    lr = a0 + b1 * (np.log(s.av_uf) - mlav) + c1 * (float(bool(s.es_primera_venta_nueva)) - mx)
    return s.av_uf * np.exp(lr), s.av_uf * np.exp(lr + q10), s.av_uf * np.exp(lr + q90), n
arnes.evaluar(con, "ancla_depto_tramo", tasar_tramo, log, sujetos="td_ancla_depto_sujetos"); nombres.append("ancla_depto_tramo")
# C. tramos + penalización (las dos técnicas juntas)
lamt = LAM[-1]; modt, regt = modelo(lamt, "sm_modelo_tramo", filtro=d.tramo.notna().values); guardar(f"ancla_depto_tramo_pen{int(lamt)}", modt)
print(f"  tramos + λ={lamt:g}: pendientes b regionales RM económico por tercil", {k[1]: round(v[0], 3) for k, v in regt.items() if k[0] == "RM|economico"})
arnes.evaluar(con, f"ancla_depto_tramo_pen{int(lamt)}", tasar_tramo, log, sujetos="td_ancla_depto_sujetos"); nombres.append(f"ancla_depto_tramo_pen{int(lamt)}")
print(f"  sujetos con tramo: {sum(1 for i in con.execute('select id from td_ancla_depto_sujetos').fetchall() if int(i[0]) in tr_suj)} de {con.execute('select count(*) from td_ancla_depto_sujetos').fetchone()[0]}")

# ── variante publicada (decisión de Cris 26-12): tramos en todas las celdas + penalización λ solo en económico de regiones ────
modt0, _ = modelo(0.0, "sm_modelo_tramo", filtro=d.tramo.notna().values)
def tasar_pub(s):
    t = tr_suj.get(int(s.id)); usa_pen = (s.zona == "regiones" and s.segmento == "economico")
    m = (modt if usa_pen else modt0).get((s.sm_modelo, t)) if t else None
    if m is None: m = base.get(s.sm_modelo)
    if not m or not s.av_uf or s.av_uf <= 0: return None
    a0, b1, c1, mlav, mx, q10, q90, n, _ = m
    lr = a0 + b1 * (np.log(s.av_uf) - mlav) + c1 * (float(bool(s.es_primera_venta_nueva)) - mx)
    return s.av_uf * np.exp(lr), s.av_uf * np.exp(lr + q10), s.av_uf * np.exp(lr + q90), n
con.execute("create or replace table tm_ancla_depto_publicado as select 'tramos en todas las celdas; penalización λ=%g solo en económico de regiones (decisión 26-12)' regla, current_date fecha" % lamt)
arnes.evaluar(con, "ancla_depto_pub", tasar_pub, log, sujetos="td_ancla_depto_sujetos"); nombres.append("ancla_depto_pub")

# ── métricas: arnés + PRB contra otra venta del mismo rol ──────────────────────────────────────────────────────────────
for r in arnes.metricas(con):
    if r[0] in ["ancla_depto"] + nombres: print(" ", r)
def prb(ratio, valor):
    m = np.isfinite(ratio) & np.isfinite(valor) & (valor > 0)
    if m.sum() < 30: return np.nan
    y = ratio[m] / np.median(ratio[m]) - 1; x = np.log(valor[m]) / np.log(2); return float(np.polyfit(x, y, 1)[0])
s = con.execute("select id, fecha, uf, zona, segmento, region from td_ancla_depto_sujetos").fetchdf(); s["tq"] = (s.fecha.dt.year - 2018) * 4 + s.fecha.dt.quarter - 1
o = con.execute("""select s.id, v.fecha fecha_o, v.uf uf_o from td_ancla_depto_sujetos s join tf_ventas v using (comuna, manzana, predio)
                   where v.fecha <> s.fecha and v.n_roles_mismo_monto = 1 and v.uf > 0 and v.ratio_av_paq >= 1.5 and abs(datediff('day', v.fecha, s.fecha)) <= 365 * 6""").fetchdf()
o["tq_o"] = (o.fecha_o.dt.year - 2018) * 4 + o.fecha_o.dt.quarter - 1; o = o.merge(s[["id", "region", "tq"]], on="id")
o["proxy"] = o.uf_o * np.array([(idx.get((r, t)) or nidx.get(t) or 100.0) / (idx.get((r, to)) or nidx.get(to) or 100.0) for r, t, to in zip(o.region, o.tq, o.tq_o)])
o = o.sort_values("fecha_o").groupby("id").last().reset_index()[["id", "proxy"]]
pi = con.execute("select id, exp(ln_pint) pint from tm_depto_pint").fetchdf()
s = s.merge(o, on="id", how="left").merge(pi, on="id", how="left")
r = con.execute("select sujeto_id id, metodo, est_uf from bt_resultados where est_uf is not null and metodo in (" + ",".join("'%s'" % m for m in ["ancla_depto"] + nombres) + ")").fetchdf()
est = r.pivot_table(index="id", columns="metodo", values="est_uf"); dd = s.merge(est, left_on="id", right_index=True, how="left")
filas = []
for m in ["ancla_depto"] + nombres:
    for (zona, seg), g in dd.groupby(["zona", "segmento"]):
        ratio = g[m].values / g.uf.values; err = np.abs(ratio - 1)
        filas.append(dict(metodo=m, zona=zona, segmento=seg, n=int(np.isfinite(ratio).sum()), err_med=round(100 * np.nanmedian(err), 1),
                          COD=round(100 * np.nanmean(np.abs(ratio - np.nanmedian(ratio))) / np.nanmedian(ratio), 1),
                          PRB_vs_precio=round(prb(ratio, g.uf.values), 3), PRB_vs_otra_venta=round(prb(ratio, g.proxy.values), 3), n_otra=int(np.isfinite(g.proxy.values).sum()),
                          PRB_vs_pint=round(prb(ratio, g.pint.values), 3)))
print("\nPRB por variante (IAAO |PRB| ≤ 0,05 ok; > 0,10 inequidad). «otra venta» = proxy independiente del precio; «pint» = precio interpolado del edificio:")
print(pd.DataFrame(filas).sort_values(["zona", "segmento", "metodo"]).to_string(index=False))
log("listo")
