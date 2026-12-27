#!/usr/bin/env python3
"""Índice de precios por ventas repetidas (Bailey-Muth-Nourse 1963 con ponderación de Case-Shiller 1989) sobre las
compraventas F2890 del SII. Proyecto «Tasación abierta» del espacio abierto de catastral.cl.

Lee escrituras.duckdb (solo lectura) y el parquet nacional de predios; escribe UNA base nueva (--out) con:
  vr_ventas     ventas limpias usadas (una fila por venta, con sus banderas)
  vr_pares      pares consecutivos del mismo rol, con intervalo, ratio y bandera de anómalo
  vr_indice     índice por (nivel, geo, segmento, trimestre): valor base 2018Q1 = 100, error estándar, n de pares
  vr_resumen    por serie: pares usados, excluidos por motivo, cambio acumulado
  vr_validacion comparación con el IPV del Banco Central (mismo trimestre, ambas series rebasadas a 2018Q1)

Modelo: para cada par (venta en t0 a precio p0, venta en t1 a precio p1):  ln(p1/p0) = Σ_t β_t·D_t + ε,
con D = +1 en t1, −1 en t0. Índice_t = 100·exp(β_t − β_base). Ponderación de Case-Shiller: los residuos al cuadrado se
regresan contra el intervalo (a + b·Δt) y la segunda etapa es mínimos cuadrados ponderados con peso 1/(a + b·Δt).

Reglas de datos (DISENO.md §3): ventas desde 2018, 30–200.000 UF, sin duplicados exactos, un paquete (mismo comuna+fecha+monto en más de un rol) solo forma par
si se vendió con el mismo número de roles las dos veces; pares con intervalo ≥ 180 días; un par con ratio > 3 o < 1/3 se marca anómalo y no entra al índice.
"""
import argparse, json, time, datetime as dt
import numpy as np, duckdb

ap = argparse.ArgumentParser()
ap.add_argument("--escrituras", required=True, help="escrituras.duckdb (F2890), se abre en solo lectura")
ap.add_argument("--predios", required=True, help="parquet nacional de predios (dc_cod_destino, dc_bc1_*)")
ap.add_argument("--comunas", default=str(__import__("pathlib").Path(__file__).with_name("comunas_region.csv")), help="CSV comuna SII → región (incluido en el repo)")
ap.add_argument("--ipv", default="", help="JSON del IPV del Banco Central (API BDE); vacío = sin validación")
ap.add_argument("--out", required=True, help="base DuckDB nueva de salida")
ap.add_argument("--desde", default="2018-01-01")
ap.add_argument("--paquete", default="chico", choices=["estricto","chico","ninguno"], help="estricto: par válido solo con igual n de roles; chico: igual n o algún lado con n>3 (lote de unidades iguales de un proyecto, no paquete); ninguno: sin regla")
ap.add_argument("--primera-nueva", default="excluir", choices=["excluir","incluir"], help="excluir: en copropiedad (departamentos), un par cuya primera venta es la de una unidad nueva (≤ 2 años desde la construcción) no entra: precio de promesa, probado contra el IPV (RESULTADO.md); en casas la regla empeora el ajuste y no se aplica")
ap.add_argument("--min-pares", type=int, default=600, help="mínimo de pares para publicar una serie (comuna)")
ap.add_argument("--vintages", default="", help="cortes t (p. ej. 29-35, o auto = desde 2025Q2 hasta el penúltimo trimestre): re-estima las series H_* solo con pares cerrados antes de cada corte → vr_indice_vintage, para medir la fuga del índice en el arnés")
ap.add_argument("--min-por-periodo", type=int, default=15, help="trimestres con menos pares se marcan poco confiables")
a = ap.parse_args()
t0 = time.time()
log = lambda m: print(f"[{time.time()-t0:7.1f}s] {m}", flush=True)

con = duckdb.connect(a.out)
con.execute(f"attach '{a.escrituras}' as esc (read_only)")

# ── 1. ventas limpias ────────────────────────────────────────────────────────────────────────────────
con.execute(f"""
create or replace table vr_ventas as
with e as (
  select distinct comuna::int comuna, manzana::int manzana, predio::int predio, fecha, monto_pesos, monto_uf_norm, uf_imputada
  from esc.escrituras where fecha >= date '{a.desde}' and monto_uf_norm is not null
), f as (
  select *, count(*) over (partition by comuna, fecha, round(monto_uf_norm, 2)) as n_roles_mismo_monto from e  -- en UF: el 52 % de las escrituras no trae pesos
), p as (
  select comuna::int comuna, manzana::int manzana, predio::int predio, dc_cod_destino, anio_construccion_min as anio_const,
         (coalesce(dc_bc1_manzana,0) > 0 or coalesce(dc_bc1_predio,0) > 0) as copropiedad
  from read_parquet('{a.predios}')
), reg as (  -- región por tabla: los códigos SII de la RM van de 13000 a 16999, así que comuna//1000 NO es la región
  select comuna::int comuna, region from read_csv('{a.comunas}', header = true)
)
select f.*, coalesce(reg.region, 'SIN_REGION') as region, f.n_roles_mismo_monto > 1 as es_paquete,
       f.monto_uf_norm between 30 and 200000 as rango_ok,
       p.dc_cod_destino, p.copropiedad, p.anio_const,
       case when p.dc_cod_destino = 'H' and p.copropiedad then 'H_copropiedad'
            when p.dc_cod_destino = 'H' then 'H_sin_copropiedad'
            when p.dc_cod_destino is null then 'sin_ficha' else 'otros' end as segmento
from f left join p using (comuna, manzana, predio) left join reg using (comuna)
""")
tot = con.execute("select count(*) from vr_ventas").fetchone()[0]
brut, sinuf = con.execute("select count(*), sum(monto_uf_norm is null) from esc.escrituras where fecha >= ?", [a.desde]).fetchone()
log(f"ventas desde {a.desde}: {brut:,} filas, {sinuf:,} sin monto en UF, {brut-sinuf-tot:,} duplicados exactos → {tot:,} ventas")

# ── 2. pares consecutivos del mismo rol ──────────────────────────────────────────────────────────────
nueva = "segmento = 'H_copropiedad' and anio_const > 1900 and year(f0) - anio_const <= 2" if a.primera_nueva == "excluir" else "false"
regla = {"estricto": "n0 <> n1", "chico": "n0 <> n1 and greatest(n0, n1) <= 3", "ninguno": "false"}[a.paquete]
con.execute(f"""
create or replace table vr_pares as
with v as (select * from vr_ventas where rango_ok),
w as (select comuna, region, manzana, predio, segmento, anio_const, fecha f1, monto_uf_norm p1, n_roles_mismo_monto n1,
             lag(fecha) over s f0, lag(monto_uf_norm) over s p0, lag(n_roles_mismo_monto) over s n0
      from v window s as (partition by comuna, manzana, predio order by fecha, monto_uf_norm))
select comuna, region, manzana, predio, segmento, f0, f1, p0, p1, n0, n1, year(f0) - anio_const as edad0,
       date_diff('day', f0, f1) as dias, p1/p0 as ratio, ln(p1/p0) as dlog,
       (year(f0)-2018)*4 + quarter(f0) - 1 as t0, (year(f1)-2018)*4 + quarter(f1) - 1 as t1,
       case when date_diff('day', f0, f1) < 180 then 'intervalo<180d'
            when {regla} then 'paquete_distinto'
            when {nueva} then 'primera_venta_nueva'
            when p1/p0 > 3 or p1/p0 < 1.0/3 then 'ratio_anomalo' end as excluido
from w where f0 is not null
""")
log("pares (total, usados, <180d, paquete distinto, primera venta nueva, ratio anómalo): " + str(con.execute("select count(*), sum(excluido is null), sum(excluido='intervalo<180d'), sum(excluido='paquete_distinto'), sum(excluido='primera_venta_nueva'), sum(excluido='ratio_anomalo') from vr_pares").fetchone()))

# ── 3. regresión BMN + ponderación Case-Shiller ──────────────────────────────────────────────────────
T = con.execute("select max(t1) + 1 from vr_pares").fetchone()[0]  # hasta el último trimestre con datos
def bmn(t0, t1, dlog):
    n = len(dlog); X = np.zeros((n, T)); X[np.arange(n), t1] += 1; X[np.arange(n), t0] -= 1
    X = X[:, 1:]                                    # el trimestre base (2018Q1) queda en 0
    dias = None
    beta, *_ = np.linalg.lstsq(X, dlog, rcond=None); r = dlog - X @ beta
    return X, beta, r
def cs(t0, t1, dlog, dias):
    X, beta, r = bmn(t0, t1, dlog)
    A = np.column_stack([np.ones(len(dias)), dias / 365.0]); ab, *_ = np.linalg.lstsq(A, r**2, rcond=None)
    var = np.maximum(A @ ab, 1e-4); w = 1 / np.sqrt(var)
    Xw, yw = X * w[:, None], dlog * w
    beta, *_ = np.linalg.lstsq(Xw, yw, rcond=None); rw = yw - Xw @ beta
    dof = max(len(dlog) - X.shape[1], 1); s2 = (rw @ rw) / dof
    try: cov = s2 * np.linalg.pinv(Xw.T @ Xw); se = np.sqrt(np.diag(cov))
    except Exception: se = np.full(X.shape[1], np.nan)
    npar = np.bincount(t1, minlength=T) + np.bincount(t0, minlength=T)
    return np.concatenate([[0.0], beta]), np.concatenate([[0.0], se]), npar, (ab[0], ab[1])

con.execute("create or replace table vr_indice (nivel varchar, geo varchar, segmento varchar, trimestre varchar, t int, indice double, se double, n_pares int, confiable boolean)")
con.execute("create or replace table vr_resumen (nivel varchar, geo varchar, segmento varchar, pares_usados int, exc_intervalo int, exc_ratio int, trimestres_confiables int, cambio_acum_pct double, cs_a double, cs_b double)")
series = [("nacional", "CL", None), ("nacional", "CL", "H_copropiedad"), ("nacional", "CL", "H_sin_copropiedad")]
series += [("region", r, s) for (r,) in con.execute("select distinct region from vr_pares order by 1").fetchall() for s in (None, "H_copropiedad", "H_sin_copropiedad")]
series += [("comuna", str(c), None) for (c,) in con.execute(f"select comuna from vr_pares where excluido is null group by 1 having count(*) >= {a.min_pares} order by 1").fetchall()]
trim = lambda t: f"{2018 + t//4}Q{t%4+1}"
for nivel, geo, seg in series:
    where = {"nacional": "true", "region": f"region = '{geo}'", "comuna": f"comuna = {geo}"}[nivel] + (f" and segmento = '{seg}'" if seg else "")
    rows = con.execute(f"select t0, t1, dlog, dias from vr_pares where excluido is null and {where}").fetchnumpy()
    exc = con.execute(f"select sum(excluido='intervalo<180d') + sum(excluido='paquete_distinto') + sum(excluido='primera_venta_nueva'), sum(excluido='ratio_anomalo') from vr_pares where {where}").fetchone()
    n = len(rows["dlog"])
    if n < a.min_pares: continue
    beta, se, npar, (ca, cb) = cs(rows["t0"].astype(int), rows["t1"].astype(int), rows["dlog"].astype(float), rows["dias"].astype(float))
    segn = seg or "todos"; conf = 0
    for t in range(T):
        ok = bool(npar[t] >= a.min_por_periodo); conf += ok
        con.execute("insert into vr_indice values (?,?,?,?,?,?,?,?,?)", [nivel, geo, segn, trim(t), t, 100*np.exp(beta[t]), float(se[t]), int(npar[t]), ok])
    ult = max(t for t in range(T) if npar[t] >= a.min_por_periodo)
    con.execute("insert into vr_resumen values (?,?,?,?,?,?,?,?,?,?)", [nivel, geo, segn, n, int(exc[0] or 0), int(exc[1] or 0), conf, 100*(np.exp(beta[ult])-1), float(ca), float(cb)])
log(f"series calculadas: {len(series)} candidatas, {con.execute('select count(*) from vr_resumen').fetchone()[0]} publicadas")
if a.vintages:
    lo_, hi_ = (29, T - 1) if a.vintages == "auto" else (int(x) for x in a.vintages.split("-"))
    con.execute("create or replace table vr_indice_vintage (t_corte int, nivel varchar, geo varchar, segmento varchar, t int, indice double, confiable boolean)")
    for nivel, geo, seg in series:
        if nivel == "comuna" or seg is None: continue
        where = {"nacional": "true", "region": f"region = '{geo}'"}[nivel] + f" and segmento = '{seg}'"
        for tc in range(lo_, hi_ + 1):
            rows = con.execute(f"select t0, t1, dlog, dias from vr_pares where excluido is null and {where} and t1 < {tc}").fetchnumpy()
            if len(rows["dlog"]) < a.min_pares: continue
            beta, se, npar, _ = cs(rows["t0"].astype(int), rows["t1"].astype(int), rows["dlog"].astype(float), rows["dias"].astype(float))
            con.executemany("insert into vr_indice_vintage values (?,?,?,?,?,?,?)", [(tc, nivel, geo, seg, t, 100 * np.exp(beta[t]), bool(npar[t] >= a.min_por_periodo)) for t in range(tc)])
    log(f"vintages del índice (cortes, filas): {con.execute('select count(distinct t_corte), count(*) from vr_indice_vintage').fetchone()}")

# ── 4. validación contra el IPV del Banco Central ───────────────────────────────────────────────────
try:
    if not a.ipv: raise FileNotFoundError
    ipv = json.load(open(a.ipv))
    con.execute("create or replace table vr_validacion (serie_propia varchar, serie_ipv varchar, trimestre varchar, propio double, ipv double, dif_pct double)")
    pares = [("nacional|CL|todos", "ipv_general"), ("nacional|CL|H_copropiedad", "ipv_departamentos"), ("nacional|CL|H_sin_copropiedad", "ipv_casas"), ("region|RM|todos", "ipv_rm")]
    for propia, k in pares:
        nivel, geo, seg = propia.split("|")
        mio = {r[0]: r[1] for r in con.execute("select trimestre, indice from vr_indice where nivel=? and geo=? and segmento=? and confiable", [nivel, geo, seg]).fetchall()}
        ser = {}
        for o in ipv.get(k, []):
            d, m, y = o["indexDateString"].split("-"); ser[f"{y}Q{(int(m)-1)//3+1}"] = float(o["value"])
        if "2018Q1" not in ser or not mio: continue
        base = ser["2018Q1"]
        for tr, v in sorted(mio.items()):
            if tr in ser:
                i = 100 * ser[tr] / base
                con.execute("insert into vr_validacion values (?,?,?,?,?,?)", [propia, k, tr, v, i, 100*(v/i-1)])
    log("validación IPV: " + str(con.execute("select serie_propia, count(*), round(avg(abs(dif_pct)),2), round(max(abs(dif_pct)),2) from vr_validacion group by 1").fetchall()))
except FileNotFoundError:
    log("sin archivo IPV: validación omitida")
con.execute("detach esc"); con.close()
log("listo → " + a.out)
