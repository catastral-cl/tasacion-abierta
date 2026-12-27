"""Arnés de medición común (DISENO §5). Una tasación es una función tasar(sujeto) -> (valor, lo, hi, n) o None. Se evalúa sobre
la tabla `sujetos` (bt_sujetos para la línea base; cada fórmula trae la suya, td_<formula>_sujetos, con columnas id, grupo, zona, uf) y escribe bt_resultados con el nombre del método; las métricas salen de bt_metricas()."""
import numpy as np

def evaluar(con, metodo, tasar, log=print, sujetos="bt_sujetos"):
    suj = con.execute(f"select * from {sujetos}").fetchdf()
    con.execute("delete from bt_resultados where metodo = ?", [metodo])
    filas = []
    for s in suj.itertuples(index=False):
        try: r = tasar(s)
        except Exception: r = None
        if r and not all(np.isfinite(x) for x in r[:3]): r = None
        filas.append([int(s.id), metodo, s.grupo, s.zona, float(s.uf)] + ([float(r[0]), float(r[1]), float(r[2]), int(r[3])] if r else [None, None, None, 0]))
    con.executemany("insert into bt_resultados (sujeto_id, metodo, grupo, zona, pagado_uf, est_uf, lo_uf, hi_uf, n_comps) values (?,?,?,?,?,?,?,?,?)", filas)
    log(f"{metodo}: {sum(1 for f in filas if f[5] is not None)}/{len(filas)} sujetos con estimación")

def metricas(con, metodo=None):
    w = f"where metodo = '{metodo}'" if metodo else ""
    con.execute(f"""
    create or replace table bt_metricas as
    with r0 as (select *, est_uf / pagado_uf ratio, abs(est_uf / pagado_uf - 1) err, pagado_uf between lo_uf and hi_uf en_rango from bt_resultados),
    r as (select r0.*, median(ratio) over (partition by metodo, grupo, zona) ratio_med_g from r0),
    m as (select metodo, grupo, zona, count(*) n, count(est_uf) n_est, median(err) err_med, quantile_cont(err, 0.75) err_p75,
                 avg(case when est_uf is not null then en_rango::int end) cobertura_rango, median(ratio) ratio_med,
                 avg(abs(ratio - ratio_med_g)) / median(ratio) * 100 cod,
                 avg(ratio) / (sum(est_uf) / sum(case when est_uf is not null then pagado_uf end)) prd,
                 regr_slope(ratio / ratio_med_g - 1, ln((est_uf / ratio_med_g + pagado_uf) / 2) / ln(2)) prb, median(n_comps) n_comps_med
          from r group by 1,2,3)
    select metodo, grupo, zona, n, round(100.0 * n_est / n, 1) cobertura_pct, round(100 * err_med, 1) err_mediano_pct, round(100 * err_p75, 1) err_p75_pct,
           round(100 * cobertura_rango, 1) en_rango_pct, round(ratio_med, 3) ratio_mediano, round(cod, 1) cod, round(prd, 3) prd, round(prb, 3) prb, n_comps_med
    from m order by grupo, zona, err_med""")
    return con.execute(f"select * from bt_metricas {w} order by grupo, zona, err_mediano_pct").fetchall()
