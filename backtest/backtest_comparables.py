#!/usr/bin/env python3
"""Backtest de los métodos de tasación por comparables que ya existen en la casa, sobre LA MISMA muestra de ventas reales
(DISENO.md §5). Para cada venta de prueba se tasa el predio usando solo ventas ANTERIORES a su fecha (nunca la propia), y se
compara la estimación con el precio pagado.

Métodos reproducidos (reglas copiadas de su código fuente, sin «mejorarlas»):
  gt        método de un proyecto anterior: radio 500 m ampliado hasta 2.000 m hasta juntar 6 comparables del mismo grupo
            (casa / departamento), 36 meses, ratio venta/avalúo 0,6–3,0, monto 300–60.000 UF (depto) o 300–200.000 (casa),
            sin paquetes; valor = mediana(UF/m² construido) × m² del sujeto; rango p25–p75.
  casa      `casa/etl/tasacion.py`: comparables con terreno, construido y avalúo entre 0,55× y 1,8× los del sujeto, en 1 km
            (proxy del «barrio»), si no llegan a 6 se amplía a 2,5 km (proxy de «4 barrios»), 5 años, ratio 0,6–3,0;
            valor = mediana de ½·(precio implícito por m² terreno y construido) + ½·(precio implícito por ratio venta/avalúo); rango p10–p90.
  hedonico  `fichaPropiedad/recolecta_33.py`: ventas a < 1 km, 4 años, mismo tipo, tamaños acotados (casa: terreno 0,5–2,2×,
            construido 0,5–2,2×; depto: construido 0,6–1,6×), recorte IQR del unitario, OLS de ln(UF) sobre ln(construido)
            [+ ln(terreno)], año − 1950, tiempo y distancia; ≥ 12 comparables; rango ± 0,674 σ.
  fiscal    ancla fiscal (§2.6): valor = avalúo fiscal × mediana del ratio venta/avalúo de las ventas del mismo grupo en la
            comuna, 36 meses; rango p25–p75 del ratio.
  gt_idx    gt + ajuste por tiempo de cada comparable con el índice de ventas repetidas propio (§2.3, tabla vr_indice).

Métricas por método × grupo × zona: cobertura (% de sujetos con estimación), error mediano y p75 de |estimación/pagado − 1|,
% de ventas dentro del rango publicado, COD y PRD de la IAAO sobre el ratio estimación/pagado.
Solo lee las bases existentes; escribe tablas bt_* en --out (la misma base del índice).
"""
import argparse, math, time, random, warnings, numpy as np, duckdb, pathlib
warnings.filterwarnings('ignore')
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True, help="tasacion.duckdb (con vr_indice ya construido)")
ap.add_argument("--predios", required=True)
ap.add_argument("--comunas", default=str(pathlib.Path(__file__).resolve().parent.parent / "indice" / "comunas_region.csv"))
ap.add_argument("--catastro", default="", help="catastro.duckdb con la serie predios por semestre: el avalúo de cada venta es el del semestre de su fecha (DISENO §3.1); vacío = avalúo vigente 2026S2 para todas")
ap.add_argument("--por-celda", type=int, default=400, help="sujetos por grupo × zona")
ap.add_argument("--semilla", type=int, default=20261225)
a = ap.parse_args()
t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:7.1f}s] {m}", flush=True)
con = duckdb.connect(a.out)

# ── 1. pool: ventas habitacionales limpias con atributos del rol ─────────────────────────────────────────────────────────
con.execute(f"""
create or replace table bt_pool as
with p as (
  select comuna::int comuna, manzana::int manzana, predio::int predio, lat, lon, match_method,
         dc_sup_terreno::double ter, sup_construida_total::double con, anio_construccion_min anio, avaluo_total::double av_clp,
         (coalesce(dc_bc1_manzana,0) > 0 or coalesce(dc_bc1_predio,0) > 0) as copropiedad, roles_en_predio, dc_cod_destino, ah
  from read_parquet('{a.predios}') where dc_cod_destino = 'H' and lat is not null and match_method is distinct from 'csa_utm_pip'
), r as (select comuna::int comuna, region from read_csv('{a.comunas}', header = true))
select row_number() over () as id, v.comuna, v.manzana, v.predio, v.fecha, v.monto_uf_norm uf, v.monto_pesos, v.n_roles_mismo_monto,
       p.lat, p.lon, p.ter, p.con, p.anio, p.av_clp as av_clp_2026s2, p.copropiedad, p.roles_en_predio, p.ah,
       case when p.copropiedad then 'departamento' else 'casa' end grupo,
       case when r.region = 'RM' then 'RM' else 'regiones' end zona,
       year(v.fecha)::varchar || case when month(v.fecha) <= 6 then 'S1' else 'S2' end as periodo_venta
from vr_ventas v join p using (comuna, manzana, predio) left join r using (comuna)
where v.rango_ok and v.monto_uf_norm between 300 and 200000 and p.con > 0 and v.fecha >= date '2019-01-01'
""")
if a.catastro:
    # avalúo del semestre de la venta (serie SII 2018S1→2026S2); si el rol no existe en ese semestre, el semestre anterior más cercano
    con.execute(f"attach '{a.catastro}' as cat (read_only)")
    con.execute("""
    create or replace table bt_av_sem as
    select b.id, s.dc_avaluo_fiscal as av_clp
    from bt_pool b asof join (select comuna::int comuna, manzana::int manzana, predio::int predio, periodo, dc_avaluo_fiscal from cat.predios where dc_avaluo_fiscal > 0) s
      on b.comuna = s.comuna and b.manzana = s.manzana and b.predio = s.predio and b.periodo_venta >= s.periodo""")
    # el rol que aún no estaba enrolado en el semestre de la venta (unidad nueva) toma el primer semestre en que aparece
    con.execute("""
    create or replace table bt_av_post as
    select b.id, arg_min(s.dc_avaluo_fiscal, s.periodo) as av_clp, min(s.periodo) as periodo_av
    from bt_pool b join (select comuna::int comuna, manzana::int manzana, predio::int predio, periodo, dc_avaluo_fiscal from cat.predios where dc_avaluo_fiscal > 0) s
      using (comuna, manzana, predio) where b.id not in (select id from bt_av_sem) group by b.id""")
    con.execute("alter table bt_pool add column av_clp double"); con.execute("alter table bt_pool add column av_origen varchar")
    con.execute("update bt_pool set av_clp = x.av_clp, av_origen = 'semestre_venta' from bt_av_sem x where x.id = bt_pool.id")
    con.execute("update bt_pool set av_clp = x.av_clp, av_origen = 'primer_semestre_enrolado' from bt_av_post x where x.id = bt_pool.id and bt_pool.av_clp is null")
    con.execute("detach cat")
    log("avalúo por origen: " + str(con.execute("select coalesce(av_origen,'sin_avaluo'), count(*) from bt_pool group by 1 order by 2 desc").fetchall()))
    log("sin avalúo por grupo: " + str(con.execute("select grupo, count(*) from bt_pool where av_clp is null group by 1").fetchall()))
else:
    con.execute("alter table bt_pool add column av_clp double"); con.execute("update bt_pool set av_clp = av_clp_2026s2")
# ratio y avalúo en UF con la UF del día de cada venta (monto_pesos / monto_uf de la propia escritura)
con.execute("alter table bt_pool add column ratio_av double"); con.execute("alter table bt_pool add column av_uf double")
con.execute("""create or replace temp table uf_dia as
  select fecha, median(monto_pesos / monto_uf_norm) uf_clp from vr_ventas where monto_pesos is not null and not uf_imputada group by 1""")
con.execute("""update bt_pool set av_uf = av_clp / u.uf_clp from (select b.id, (select uf_clp from uf_dia d where d.fecha <= b.fecha order by d.fecha desc limit 1) uf_clp from bt_pool b) u where u.id = bt_pool.id""")
con.execute("update bt_pool set ratio_av = uf / nullif(av_uf, 0)")
log(f"pool: {con.execute('select count(*) from bt_pool').fetchone()[0]:,} ventas H con atributos; avalúo {'del semestre de la venta' if a.catastro else 'vigente 2026S2'}")

# ── 2. muestra de prueba: último año de datos, estratificada ─────────────────────────────────────────────────────────────
random.seed(a.semilla)
con.execute(f"""
create or replace table bt_sujetos as
select * from (select *, row_number() over (partition by grupo, zona order by hash(id + {a.semilla})) rn from bt_pool
               where fecha >= date '2025-04-01' and ratio_av between 0.6 and 3.0 and n_roles_mismo_monto = 1
                 and (grupo = 'departamento' or ter > 0))
where rn <= {a.por_celda}""")
suj = con.execute("select * from bt_sujetos").fetchdf()
log(f"sujetos: {len(suj)} ({suj.groupby(['grupo','zona']).size().to_dict()})")

# ── 3. comparables por sujeto (una consulta por sujeto: caja + Haversine, solo ventas anteriores) ─────────────────────────
HAV = "6371000*2*asin(sqrt(pow(sin(radians(lat-({lat}))/2),2)+cos(radians({lat}))*cos(radians(lat))*pow(sin(radians(lon-({lon}))/2),2)))"
def comps(s, radio_m, meses):
    dlat = radio_m / 111320.0; dlon = radio_m / (111320.0 * max(math.cos(math.radians(s.lat)), 0.2))
    return con.execute(f"""
      select *, {HAV.format(lat=s.lat, lon=s.lon)} as dist from bt_pool
      where lat between {s.lat-dlat} and {s.lat+dlat} and lon between {s.lon-dlon} and {s.lon+dlon}
        and fecha < date '{s.fecha}' and fecha >= date '{s.fecha}' - interval '{meses} months'
        and not (comuna = {s.comuna} and manzana = {s.manzana} and predio = {s.predio})
        and grupo = '{s.grupo}' and {HAV.format(lat=s.lat, lon=s.lon)} <= {radio_m}""").fetchdf()

idx = {(r[0], r[1], r[2]): r[3] for r in con.execute("select geo, segmento, t, indice from vr_indice where nivel = 'region' and confiable").fetchall()}
reg_de = dict(con.execute(f"select comuna::int, region from read_csv('{a.comunas}', header = true)").fetchall())
def tq(d): return (d.year - 2018) * 4 + (d.month - 1) // 3
def ajuste_idx(s, c_fecha):
    seg = "H_copropiedad" if s.grupo == "departamento" else "H_sin_copropiedad"; g = reg_de.get(s.comuna)
    i1, i0 = idx.get((g, seg, tq(s.fecha))), idx.get((g, seg, tq(c_fecha)))
    return (i1 / i0) if (i1 and i0) else None

def m_gt(s, con_idx=False):
    monto = (300, 60000) if s.grupo == "departamento" else (300, 200000)
    for radio in (500, 1000, 1500, 2000):
        c = comps(s, radio, 36)
        c = c[(c.ratio_av.isna() | c.ratio_av.between(0.6, 3.0)) & c.uf.between(*monto) & (c.n_roles_mismo_monto == 1)]
        if len(c) >= 6:
            u = (c.uf / c.con).to_numpy()
            if con_idx:
                f = np.array([ajuste_idx(s, d) or 1.0 for d in c.fecha]); u = u * f
            q = np.quantile(u, [.25, .5, .75]); return q[1] * s.con, q[0] * s.con, q[2] * s.con, len(c)
    return None
def m_casa(s):
    for radio in (1000, 2500):
        c = comps(s, radio, 60); c = c[c.ratio_av.between(0.6, 3.0) & (c.av_uf > 0)]
        c = c[c.con.between(0.55 * s.con, 1.8 * s.con) & c.av_uf.between(0.55 * s.av_uf, 1.8 * s.av_uf)]
        if s.grupo == "casa": c = c[c.ter.between(0.55 * s.ter, 1.8 * s.ter)]
        if len(c) >= 6:
            if s.grupo == "casa": unit = (c.uf / c.ter * s.ter + c.uf / c.con * s.con) / 2
            else: unit = c.uf / c.con * s.con
            impl = np.sort(((unit + c.uf / c.av_uf * s.av_uf) / 2).to_numpy()); n = len(impl)
            return impl[n // 2], impl[int(n * .10)], impl[min(int(n * .90), n - 1)], n
    return None
def m_hed(s):
    c = comps(s, 1000, 48); c = c[c.uf > 500]
    if s.grupo == "casa": c = c[(c.roles_en_predio.fillna(1) == 1) & c.ter.between(0.5 * s.ter, 2.2 * s.ter) & c.con.between(max(0.5 * s.con, 40), 2.2 * s.con)]
    else: c = c[(c.roles_en_predio.fillna(1) > 1) & c.con.between(0.6 * s.con, 1.6 * s.con)]
    if len(c) < 12: return None
    m = (c.uf / c.ter) if s.grupo == "casa" else (c.uf / c.con); q1, q3 = m.quantile([.25, .75]); iqr = q3 - q1
    f = c[(m >= q1 - iqr) & (m <= q3 + iqr)].copy()
    if len(f) < 12: return None
    t = (f.fecha.astype("datetime64[ns]") - np.datetime64("2022-01-01")).dt.days / 365.25
    anio = f.anio.fillna(f.anio.median()).fillna(1990)
    cols = [np.ones(len(f)), np.log(f.con), anio - 1950, t, f.dist / 1000]
    if s.grupo == "casa": cols.insert(1, np.log(f.ter))
    X = np.column_stack(cols); y = np.log(f.uf)
    b = np.linalg.lstsq(X, y, rcond=None)[0]; res = y - X @ b; sig = float(res.std(ddof=min(X.shape[1], len(f) - 1)))
    tnow = (np.datetime64(s.fecha, "D") - np.datetime64("2022-01-01", "D")).astype(int) / 365.25   # en días, no en ns
    xv = [1, math.log(s.con), (s.anio if s.anio and s.anio > 1900 else float(anio.median())) - 1950, tnow, 0.0]
    if s.grupo == "casa": xv.insert(1, math.log(s.ter))
    lp = float(np.array(xv) @ b)
    if not (np.isfinite(lp) and np.isfinite(sig) and -5 < lp < 15): return None   # regresión degenerada (colinealidad, pocos datos)
    pred = math.exp(lp); return pred, pred * math.exp(-0.674 * sig), pred * math.exp(0.674 * sig), len(f)
def m_fiscal(s):
    r = con.execute(f"""select ratio_av from bt_pool where comuna = {s.comuna} and grupo = '{s.grupo}' and ratio_av between 0.6 and 3.0
                        and fecha < date '{s.fecha}' and fecha >= date '{s.fecha}' - interval '36 months'
                        and not (manzana = {s.manzana} and predio = {s.predio})""").fetchnumpy()["ratio_av"]
    if len(r) < 6 or not s.av_clp or not np.isfinite(s.av_clp): return None
    q = np.quantile(r, [.25, .5, .75]); av_uf = s.av_uf
    if not av_uf or not np.isfinite(av_uf): return None
    return q[1] * av_uf, q[0] * av_uf, q[2] * av_uf, len(r)

METODOS = {"gt": m_gt, "casa": m_casa, "hedonico": m_hed, "fiscal": m_fiscal, "gt_idx": lambda s: m_gt(s, True)}
con.execute("create or replace table bt_resultados (sujeto_id bigint, metodo varchar, grupo varchar, zona varchar, pagado_uf double, est_uf double, lo_uf double, hi_uf double, n_comps int)")
for k, s in enumerate(suj.itertuples(index=False)):
    for nombre, fn in METODOS.items():
        try: r = fn(s)
        except Exception as e: r = None
        if r and not all(np.isfinite(x) for x in r[:3]): r = None
        if r: con.execute("insert into bt_resultados values (?,?,?,?,?,?,?,?,?)", [int(s.id), nombre, s.grupo, s.zona, float(s.uf), float(r[0]), float(r[1]), float(r[2]), int(r[3])])
        else: con.execute("insert into bt_resultados values (?,?,?,?,?,NULL,NULL,NULL,0)", [int(s.id), nombre, s.grupo, s.zona, float(s.uf)])
    if (k + 1) % 200 == 0: log(f"{k+1}/{len(suj)} sujetos")

# ── 4. métricas ─────────────────────────────────────────────────────────────────────────────────────────────────────────
con.execute("""
create or replace table bt_metricas as
with r0 as (select *, est_uf / pagado_uf as ratio, abs(est_uf / pagado_uf - 1) as err, pagado_uf between lo_uf and hi_uf as en_rango from bt_resultados),
r as (select r0.*, median(ratio) over (partition by metodo, grupo, zona) as ratio_med_g from r0),
m as (select metodo, grupo, zona, count(*) n, count(est_uf) n_est, median(err) err_med, quantile_cont(err, 0.75) err_p75,
             avg(case when est_uf is not null then en_rango::int end) cobertura_rango, median(ratio) ratio_med,
             avg(abs(ratio - ratio_med_g)) / median(ratio) * 100 as cod,
             avg(ratio) / (sum(est_uf) / sum(case when est_uf is not null then pagado_uf end)) as prd,
             median(n_comps) n_comps_med
      from r group by metodo, grupo, zona)
select metodo, grupo, zona, n, round(100.0 * n_est / n, 1) cobertura_pct, round(100 * err_med, 1) err_mediano_pct, round(100 * err_p75, 1) err_p75_pct,
       round(100 * cobertura_rango, 1) en_rango_pct, round(ratio_med, 3) ratio_mediano, round(cod, 1) cod, round(prd, 3) prd, n_comps_med
from m order by grupo, zona, err_med""")
for row in con.execute("select * from bt_metricas").fetchall(): print(row)
log("listo")
