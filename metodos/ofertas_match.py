"""Oferta publicada como insumo de casas usadas: ¿cuántas ventas tienen un aviso emparejable y cuánto se parece el precio pedido al pagado?

Solo lectura. Avisos de casas en venta de `ofertas.duckdb` (`ofertas_limpias`, una fila por aviso con su última vista, último precio,
m² y coordenadas) emparejados con las ventas de prueba de casas de `td_hed_casa` por cercanía (≤ ~60 m), tamaño parecido (m² del
aviso entre 0,8 y 1,25 de la construcción fiscal) y tiempo (aviso visto entre 400 días antes y 30 después de la escritura).
Informa la tasa de emparejamiento y la diferencia pagado / pedido por zona y segmento; es el insumo para decidir si el precio pedido
entra como variable de la grilla de casas usadas.
"""
import argparse, duckdb, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument("--ofertas", required=True); ap.add_argument("--tasacion", required=True); a = ap.parse_args()
pd.set_option("display.width", 220)
con = duckdb.connect()
con.execute(f"attach '{a.ofertas}' as o (read_only); attach '{a.tasacion}' as t (read_only)")
print(con.execute("select tipo, operacion, count(*) n, min(first_seen) desde, max(last_seen) hasta, round(avg(dias_en_mercado)) dias_med from o.ofertas_vigencia group by 1,2 order by 3 desc").fetchdf().to_string(index=False))
con.execute("""create temp table av as
select id, max(fecha_snapshot) ult, min(fecha_snapshot) prim, arg_max(precio_uf, fecha_snapshot) precio_uf, arg_max(superficie_m2, fecha_snapshot) m2,
       arg_max(lat, fecha_snapshot) lat, arg_max(lon, fecha_snapshot) lon, bool_or(es_proyecto) es_proyecto,
       floor(arg_max(lat, fecha_snapshot) * 1000) gy, floor(arg_max(lon, fecha_snapshot) * 1000) gx
from o.ofertas_limpias where tipo ilike 'casa%' and operacion ilike 'venta%' and lat is not null and precio_uf > 0 and superficie_m2 > 0 group by id""")
print("avisos de casas en venta:", con.execute("select count(*), sum(es_proyecto::int) proyectos, round(median(m2)) m2_med, round(median(precio_uf)) uf_med, count(distinct gy||'|'||gx) celdas_100m from av").fetchone())
con.execute("""create temp table v as
select id, fecha, uf, con, ter, lat, lon, zona, segmento, es_primera_venta_nueva nueva, floor(lat * 1000) gy, floor(lon * 1000) gx
from t.td_hed_casa where es_prueba and fecha >= date '2025-04-01' and lat is not null""")
con.execute("""create temp table par as
select v.*, av.id aviso, av.precio_uf pedido, av.m2, av.ult, av.prim, av.es_proyecto,
       111000 * sqrt(power(av.lat - v.lat, 2) + power((av.lon - v.lon) * cos(radians(v.lat)), 2)) dist_m
from v join av on av.gy between v.gy - 1 and v.gy + 1 and av.gx between v.gx - 1 and v.gx + 1
where 111000 * sqrt(power(av.lat - v.lat, 2) + power((av.lon - v.lon) * cos(radians(v.lat)), 2)) <= 60
  and av.m2 between v.con * 0.8 and v.con * 1.25 and av.ult between v.fecha - interval 400 day and v.fecha + interval 30 day""")
n_v = con.execute("select count(*) from v").fetchone()[0]; n_p = con.execute("select count(distinct id) from par").fetchone()[0]
print(f"ventas de prueba de casas (desde 2025-04): {n_v:,} · con al menos un aviso emparejado: {n_p:,} ({100 * n_p / n_v:.1f} %)")
print(con.execute("""
with m as (select id, zona, segmento, nueva, uf, arg_min(pedido, dist_m) pedido, min(dist_m) dist_m, count(*) n_avisos from par group by 1,2,3,4,5)
select zona, segmento, case when nueva then 'nueva' else 'usada' end tipo, count(*) n_ventas, round(median(dist_m)) dist_med_m, round(median(n_avisos)) avisos_med,
       round(100 * median(uf / pedido - 1), 1) pagado_vs_pedido_med_pct, round(100 * median(abs(uf / pedido - 1)), 1) dif_abs_med_pct, round(100 * quantile_cont(abs(uf / pedido - 1), 0.75), 1) dif_abs_p75_pct,
       round(100 * avg((abs(uf / pedido - 1) <= 0.15)::int), 1) dentro_15_pct
from m group by 1, 2, 3 order by 1, 2, 3""").fetchdf().to_string(index=False))
print("\nmismo emparejamiento pero exigiendo también m² entre 0,9 y 1,1 y distancia ≤ 30 m (aviso casi seguro de la misma casa):")
print(con.execute("""
with m as (select id, zona, uf, arg_min(pedido, dist_m) pedido from par where dist_m <= 30 and m2 between con * 0.9 and con * 1.1 group by 1,2,3)
select zona, count(*) n_ventas, round(100 * median(uf / pedido - 1), 1) pagado_vs_pedido_med_pct, round(100 * median(abs(uf / pedido - 1)), 1) dif_abs_med_pct,
       round(100 * quantile_cont(abs(uf / pedido - 1), 0.75), 1) dif_abs_p75_pct from m group by 1 order by 1""").fetchdf().to_string(index=False))
print("\nprecisión de las coordenadas de los avisos (si muchos comparten el mismo punto, son centroides, no la casa):")
print(con.execute("select round(100 * count(*) filter (where n > 1) / count(*), 1) pct_avisos_en_punto_compartido, max(n) max_en_un_punto from (select lat, lon, count(*) n from av group by 1,2)").fetchdf().to_string(index=False))
