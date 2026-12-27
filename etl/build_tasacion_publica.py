#!/usr/bin/env python3
"""Arma la base compacta que usa el tasador público (lab.catastral.cl/tasacion): solo lo que `metodos/tasador.py` necesita para tasar
un rol a hoy, sin personas y sin redistribuir bases ajenas. Se corre donde viven las bases de investigación y el archivo resultante
se copia al servidor web. Solo lee las bases de origen.
  python3 etl/build_tasacion_publica.py --tasacion <tasacion.duckdb> --ofertas <ofertas.duckdb> --predios <predios.parquet> --out <salida.duckdb>
"""
import argparse, datetime as dt, os, time, duckdb
ap = argparse.ArgumentParser()
ap.add_argument("--tasacion", required=True); ap.add_argument("--ofertas", required=True); ap.add_argument("--predios", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--meses-pool", type=int, default=48, help="meses de ventas de casas que se conservan (el tasador usa 36 a la fecha de consulta)")
ap.add_argument("--registro", default="", help="CSV opcional con los registros prospectivos (para el contador de tp_meta): ruta1,ruta2")
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True)
if os.path.exists(a.out): os.remove(a.out)
c = duckdb.connect(a.out); c.execute(f"attach '{a.tasacion}' as t (read_only)"); c.execute(f"attach '{a.ofertas}' as o (read_only)")
hoy = dt.date.today()
# roles tasables (casas y deptos) con los atributos del catastro que usan las fórmulas
c.execute(f"""create table tp_rol as
  select r.comuna, r.manzana, r.predio, r.tipo, r.region, r.lat, r.lon, r.ah, r.bc_comuna, r.bc_manzana, r.bc_predio, s.sm1, s.sm2,
         p.direccion_sii, p.nombre_comuna, p.sup_construida_total con, p.dc_sup_terreno ter, p.dc_avaluo_fiscal av_clp,
         p.anio_construccion_min anio, split_part(p.materiales, '|', 1) mat1, try_cast(split_part(p.calidades, '|', 1) as int) cal1
  from t.tf_rol r left join t.tf_submercado s using (comuna, manzana, predio)
  join read_parquet('{a.predios}') p using (comuna, manzana, predio) where r.tipo in ('casa', 'depto')""")
c.execute("create index tp_rol_k on tp_rol (comuna, manzana, predio)")
log(f"tp_rol: {c.execute('select count(*) from tp_rol').fetchone()[0]:,} roles")
c.execute("create table tf_uf_dia as select fecha, uf_clp from t.tf_uf_dia")
c.execute("create table vr_indice as select geo, t, segmento, indice from t.vr_indice where nivel in ('region', 'nacional') and confiable")
for tb in ["tm_sinav_casa_beta_limpio_lasso", "tm_grilla_casa_rango_limpio_lasso", "tm_ancla_depto_tramo", "tm_ancla_depto_tramo_pen30",
           "tm_ancla_depto_base", "tm_depto_tramo_cortes", "tm_oferta_insumo"]:
    c.execute(f"create table {tb} as select * from t.{tb}")
c.execute(f"""create table td_hed_casa as select fecha, uf, lcon, lter, edad, cal1, mat1, es_primera_venta_nueva nueva, lat, lon, tq, region, comuna, manzana, predio
              from t.td_hed_casa where lat is not null and lon is not null and fecha >= date '{hoy}' - interval '{a.meses_pool} months'""")
c.execute("""create table td_ancla_depto as select d.comuna, d.manzana, d.predio, d.fecha, d.uf, d.con, d.region, d.segmento, d.es_prueba, d.sm2,
              r.bc_comuna, r.bc_manzana, r.bc_predio, r.lat, r.lon from t.td_ancla_depto d join t.tf_rol r using (comuna, manzana, predio) where d.con > 0""")
# avisos de venta (casa/depto) agregados por aviso: lo mínimo para el método con oferta; nunca se sirven uno a uno
c.execute("""create table tp_avisos as
  select id, tipo, min(fecha_snapshot) prim, max(fecha_snapshot) ult, arg_max(precio_uf, fecha_snapshot) pedido, arg_max(superficie_m2, fecha_snapshot) m2,
         arg_max(lat, fecha_snapshot) lat, arg_max(lon, fecha_snapshot) lon from o.ofertas_limpias
  where operacion = 'venta' and tipo in ('casa','departamento') and lat is not null and precio_uf > 0 and superficie_m2 > 10
  group by 1, 2 having not bool_or(coalesce(es_proyecto, false))""")
# error medido por celda (arnés móvil, ventana de 12 meses, última corrida)
c.execute("""create table tm_error_celda as select tipo, zona, segmento, ventana, n, err_formula, err_con_oferta, fecha_corrida from t.bt_movil
              where ventana = '12m' and fecha_corrida = (select max(fecha_corrida) from t.bt_movil)""")
n_reg = 0
if a.registro:
    for p in a.registro.split(","): n_reg += c.execute(f"select count(*) from read_csv_auto('{p}')").fetchone()[0]
meta = dict(fecha_corte=str(hoy), ventas_casas_pool=c.execute("select count(*) from td_hed_casa").fetchone()[0], ventas_deptos=c.execute("select count(*) from td_ancla_depto").fetchone()[0],
            avisos=c.execute("select count(*) from tp_avisos").fetchone()[0], ultima_venta=str(c.execute("select max(fecha) from td_hed_casa").fetchone()[0]),
            ultimo_aviso=str(c.execute("select max(ult) from tp_avisos").fetchone()[0]), registro_prospectivo=n_reg, roles=c.execute("select count(*) from tp_rol").fetchone()[0])
c.execute("create table tp_meta (clave varchar, valor varchar)"); c.executemany("insert into tp_meta values (?, ?)", [(k, str(v)) for k, v in meta.items()])
for tb in ["td_hed_casa", "td_ancla_depto", "tp_avisos", "tm_error_celda"]: log(f"{tb}: {c.execute(f'select count(*) from {tb}').fetchone()[0]:,}")
c.close(); log(f"→ {a.out} ({os.path.getsize(a.out)/1e6:,.0f} MB) · {meta}")
