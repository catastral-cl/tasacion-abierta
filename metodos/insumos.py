#!/usr/bin/env python3
"""Insumos comunes de las cinco tasaciones (METODOS.md §0): tf_ventas, tf_rol, tf_submercado. Solo lee las bases existentes;
escribe en --out (la base del proyecto). Cada tabla lleva `corte` (máxima fecha de venta) y `version`.

tf_ventas    una fila por venta F2890 desde 2018 (todos los destinos), con UF del día, banderas de paquete/lote, atributos del rol
             EN EL SEMESTRE DE LA VENTA (avalúo, terreno, construido, año, material, calidad, destino) con su origen, ratio venta/avalúo,
             edad en la venta y si es la primera venta de una unidad nueva.
tf_rol       atributos vigentes del rol (base 2026S2): punto, ubicación verificable, copropiedad, AH, tipo.
tf_submercado  tres niveles por rol: comuna × tipo; AH × tipo (si el AH junta ≥ 200 ventas en 36 meses); edificio (bien común) en deptos.
"""
import argparse, time, subprocess, duckdb, pathlib
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--escrituras", required=True); ap.add_argument("--predios", required=True)
ap.add_argument("--catastro", required=True)
ap.add_argument("--comunas", default=str(pathlib.Path(__file__).resolve().parent.parent / "indice" / "comunas_region.csv"))
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:7.1f}s] {m}", flush=True)
try: version = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=pathlib.Path(__file__).parent, text=True, stderr=subprocess.DEVNULL).strip()
except Exception: version = "sin-git"
con = duckdb.connect(a.out)
con.execute(f"attach '{a.escrituras}' as esc (read_only)"); con.execute(f"attach '{a.catastro}' as cat (read_only)")

# ── tf_rol: lo vigente del rol ───────────────────────────────────────────────────────────────────────────────────────────
con.execute(f"""
create or replace table tf_rol as
with r as (select comuna::int comuna, region from read_csv('{a.comunas}', header = true))
select p.comuna::int comuna, p.manzana::int manzana, p.predio::int predio, p.lat, p.lon,
       (p.match_method is distinct from 'csa_utm_pip') as ubicacion_verificable,
       (coalesce(p.dc_bc1_manzana,0) > 0 or coalesce(p.dc_bc1_predio,0) > 0) as copropiedad,
       p.dc_bc1_comuna::int bc_comuna, p.dc_bc1_manzana::int bc_manzana, p.dc_bc1_predio::int bc_predio,
       p.dc_cod_destino destino, p.ah, p.roles_en_predio, r.region,
       case when p.dc_cod_destino = 'H' and (coalesce(p.dc_bc1_manzana,0) > 0 or coalesce(p.dc_bc1_predio,0) > 0) then 'depto'
            when p.dc_cod_destino = 'H' then 'casa'
            when p.dc_cod_destino in ('Z','W') then 'sitio' else 'otros' end as tipo,
       '{version}' as version
from read_parquet('{a.predios}') p left join r on r.comuna = p.comuna::int
where p.dc_cod_destino is not null""")
log(f"tf_rol: {con.execute('select count(*) from tf_rol').fetchone()[0]:,} roles con ficha")

# ── tf_uf_dia: UF del día desde las propias escrituras (mediana de pesos/UF por fecha; el 52 % de las escrituras no trae pesos)
con.execute("""
create or replace table tf_uf_dia as
with d as (select fecha, median(monto_pesos / monto_uf_norm) uf_clp, count(*) n from esc.escrituras
           where monto_pesos is not null and monto_uf is not null and monto_pesos / monto_uf between 20000 and 60000 group by 1),
cal as (select unnest(generate_series(date '2018-01-01', (select max(fecha) from esc.escrituras), interval 1 day))::date fecha)
select cal.fecha, d.uf_clp, d.n from cal asof join d on cal.fecha >= d.fecha""")
log(f"tf_uf_dia: {con.execute('select count(*), min(uf_clp), max(uf_clp) from tf_uf_dia').fetchone()}")

# ── tf_ventas: la venta con el rol tal como estaba en su semestre ────────────────────────────────────────────────────────
con.execute("""
create or replace table tf_ventas as
with e as (
  select distinct comuna::int comuna, manzana::int manzana, predio::int predio, fecha, monto_pesos, monto_uf_norm uf, uf_imputada
  from esc.escrituras where fecha >= date '2018-01-01' and monto_uf_norm is not null),
f as (select *, count(*) over (partition by comuna, fecha, round(uf, 2)) n_roles_mismo_monto,
             year(fecha)::varchar || case when month(fecha) <= 6 then 'S1' else 'S2' end periodo_venta,
             row_number() over () id from e),
s as (select comuna::int comuna, manzana::int manzana, predio::int predio, periodo, dc_avaluo_fiscal av_clp, dc_sup_terreno ter,
             sup_construida_total con, anio_construccion_min anio, materiales material, calidades calidad, dc_cod_destino destino_sem
      from cat.predios where dc_avaluo_fiscal > 0),
sem as (select f.id, s.periodo periodo_av, s.av_clp, s.ter, s.con, s.anio, s.material, s.calidad, s.destino_sem
        from f asof join s on f.comuna = s.comuna and f.manzana = s.manzana and f.predio = s.predio and f.periodo_venta >= s.periodo),
post as (select f.id, min(s.periodo) periodo_av, arg_min(s.av_clp, s.periodo) av_clp, arg_min(s.ter, s.periodo) ter, arg_min(s.con, s.periodo) con,
                arg_min(s.anio, s.periodo) anio, arg_min(s.material, s.periodo) material, arg_min(s.calidad, s.periodo) calidad, arg_min(s.destino_sem, s.periodo) destino_sem
         from f join s using (comuna, manzana, predio) where f.id not in (select id from sem) group by f.id)
select f.id, f.comuna, f.manzana, f.predio, f.fecha, f.periodo_venta, f.monto_pesos, f.uf, f.uf_imputada, d.uf_clp as uf_dia,
       f.n_roles_mismo_monto, f.n_roles_mismo_monto > 1 as es_paquete, f.n_roles_mismo_monto > 3 as es_lote_proyecto,
       coalesce(sem.periodo_av, post.periodo_av) periodo_av,
       case when sem.id is not null then 'semestre_venta' when post.id is not null then 'primer_semestre_enrolado' else 'sin_avaluo' end av_origen,
       coalesce(sem.av_clp, post.av_clp) av_clp, coalesce(sem.av_clp, post.av_clp) / d.uf_clp av_uf,
       f.uf / (coalesce(sem.av_clp, post.av_clp) / d.uf_clp) ratio_av,
       coalesce(sem.ter, post.ter)::double ter, coalesce(sem.con, post.con)::double con, coalesce(sem.anio, post.anio) anio,
       coalesce(sem.material, post.material) material, coalesce(sem.calidad, post.calidad) calidad, coalesce(sem.destino_sem, post.destino_sem) destino_sem,
       year(f.fecha) - nullif(coalesce(sem.anio, post.anio), 0) edad_en_venta,
       (post.id is not null) or (year(f.fecha) - nullif(coalesce(sem.anio, post.anio), 0) <= 2) as es_primera_venta_nueva
from f left join sem using (id) left join post using (id) left join tf_uf_dia d on d.fecha = f.fecha""")
# paquete chico (2–3 roles: depto + estacionamiento + bodega): el precio es del conjunto → avalúo y superficies del conjunto
con.execute("""
create or replace table tf_paquetes as
select comuna, fecha, round(uf, 2) uf_r, count(*) n, sum(av_clp) paq_av_clp, sum(con) paq_con, sum(ter) paq_ter,
       sum((destino_sem = 'H')::int) n_h, bool_or(av_origen = 'sin_avaluo') paq_sin_avaluo
from tf_ventas where n_roles_mismo_monto between 2 and 3 group by 1,2,3""")
con.execute("alter table tf_ventas add column es_paquete_chico boolean"); con.execute("alter table tf_ventas add column paq_av_clp double")
con.execute("alter table tf_ventas add column paq_con double"); con.execute("alter table tf_ventas add column paq_ter double")
con.execute("alter table tf_ventas add column ratio_av_paq double")
con.execute("update tf_ventas set es_paquete_chico = n_roles_mismo_monto between 2 and 3")
con.execute("""update tf_ventas set paq_av_clp = q.paq_av_clp, paq_con = q.paq_con, paq_ter = q.paq_ter,
              ratio_av_paq = case when not q.paq_sin_avaluo then uf / (q.paq_av_clp / uf_dia) end
              from tf_paquetes q where q.comuna = tf_ventas.comuna and q.fecha = tf_ventas.fecha and q.uf_r = round(tf_ventas.uf, 2)""")
con.execute("update tf_ventas set ratio_av_paq = ratio_av where ratio_av_paq is null and not es_paquete_chico")
con.execute("alter table tf_ventas add column corte date"); con.execute("update tf_ventas set corte = (select max(fecha) from tf_ventas)")
log("paquetes chicos: " + str(con.execute("select count(*), sum(n_h = 1), sum(n_h = 0), sum(n_h >= 2) from tf_paquetes").fetchone()) + " (paquetes; con 1 vivienda; sin vivienda; con 2+ viviendas)")
log("tf_ventas: " + str(con.execute("select count(*), sum(av_origen='semestre_venta'), sum(av_origen='primer_semestre_enrolado'), sum(av_origen='sin_avaluo'), max(fecha) from tf_ventas").fetchone()))

# ── tf_submercado ───────────────────────────────────────────────────────────────────────────────────────────────────────
con.execute("""
create or replace table tf_submercado as
with v36 as (select v.comuna, r.ah, r.tipo, count(*) n from tf_ventas v join tf_rol r using (comuna, manzana, predio)
             where v.fecha >= v.corte - interval '36 months' and v.ratio_av between 0.6 and 3.0 group by 1,2,3)
select r.comuna, r.manzana, r.predio, r.tipo,
       r.comuna::varchar || '|' || r.tipo as sm1,
       case when v36.n >= 200 then r.comuna::varchar || '|' || r.ah || '|' || r.tipo end as sm2,
       case when r.tipo = 'depto' and r.bc_manzana > 0 then r.comuna::varchar || '|' || r.bc_manzana || '-' || r.bc_predio end as sm3
from tf_rol r left join v36 on v36.comuna = r.comuna and v36.ah is not distinct from r.ah and v36.tipo = r.tipo""")
log("tf_submercado: " + str(con.execute("select count(*), count(distinct sm1), count(distinct sm2), count(distinct sm3) from tf_submercado").fetchone()))

# ── diagnóstico de embudo por comuna ───────────────────────────────────────────────────────────────────────────────────
con.execute("""
create or replace table tf_embudo as
select v.comuna, r.tipo, count(*) ventas, sum(es_paquete_chico::int) paquetes_chicos, sum(es_lote_proyecto::int) lotes_proyecto, sum((av_origen='sin_avaluo')::int) sin_avaluo,
       sum((ratio_av_paq < 0.6)::int) ratio_bajo, sum((ratio_av_paq > 3.0)::int) ratio_alto, sum((not r.ubicacion_verificable)::int) ubicacion_imputada,
       round(100.0 * sum((not es_lote_proyecto and av_origen <> 'sin_avaluo' and ratio_av_paq between 0.6 and 3.0)::int) / count(*), 1) pct_usable
from tf_ventas v join tf_rol r using (comuna, manzana, predio)
where v.fecha >= '2019-01-01' and r.tipo in ('casa', 'depto') group by 1, 2""")  # solo lo que tasan los métodos; la ubicación no es filtro del ancla
alerta = con.execute("select count(*), min(pct_usable) from tf_embudo where ventas >= 200 and pct_usable < 70").fetchone()
log(f"embudo (casa/depto desde 2019): {alerta[0]} celdas comuna×tipo con ≥ 200 ventas y menos del 70 % usable (mín. {alerta[1]} %) → revisar reglas antes de seguir")
print(con.execute("select * from tf_embudo where ventas >= 200 order by pct_usable limit 6").fetchall())
con.execute("detach esc"); con.execute("detach cat"); log("listo")
