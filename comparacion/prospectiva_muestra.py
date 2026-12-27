#!/usr/bin/env python3
"""Muestra para el registro prospectivo: avisos VIVOS del Portal Inmobiliario (venta, casa o depto, con coordenada, sin proyectos)
asignados a UN rol del catastro (candidato único a ≤ dmax m, mismo tipo, superficie construida compatible), con pedido entre 1,3 y 8
veces el avalúo, y tope de casas y deptos por comuna. Misma regla que la muestra de la RM del 26-12 (RESULTADO.md, «Registro
prospectivo»). Solo lee; escribe dos CSV: la muestra con sus atributos y la lista de roles para `metodos/tasar_rol.py`.
  python3 comparacion/prospectiva_muestra.py --ofertas … --tasacion … --predios … --zona regiones --salida comparacion/prospectiva_muestra_regiones_<fecha>.csv
"""
import argparse, datetime as dt, duckdb, pandas as pd
ap = argparse.ArgumentParser()
ap.add_argument("--ofertas", required=True); ap.add_argument("--tasacion", required=True); ap.add_argument("--predios", required=True)
ap.add_argument("--zona", choices=["RM", "regiones", "todas"], default="todas"); ap.add_argument("--salida", required=True)
ap.add_argument("--dmax", type=float, default=45.0); ap.add_argument("--vivo-desde", default=str(dt.date.today() - dt.timedelta(days=6)), help="last_seen mínimo del aviso")
ap.add_argument("--tope-casa", type=int, default=16); ap.add_argument("--tope-depto", type=int, default=12); ap.add_argument("--semilla", type=int, default=20261226)
a = ap.parse_args()
c = duckdb.connect(); c.execute("install spatial; load spatial")
c.execute(f"attach '{a.ofertas}' as o (read_only)"); c.execute(f"attach '{a.tasacion}' as t (read_only)")
c.execute(f"""create view av as
  with ult as (select id, max(fecha_snapshot) f from o.ofertas_limpias where operacion = 'venta' and tipo in ('casa','departamento') group by id)
  select v.id, v.tipo, v.comuna_slug, v.first_seen, v.last_seen, v.precio_uf_actual, l.lat, l.lon, l.superficie_m2
  from o.ofertas_vigencia v join ult using (id) join o.ofertas_limpias l on l.id = v.id and l.fecha_snapshot = ult.f
  where v.vivo and v.last_seen >= date '{a.vivo_desde}' and l.lat is not null and not coalesce(l.es_proyecto, false) and l.precio_uf > 0 and l.superficie_m2 > 0""")
print("avisos vivos venta casa/depto con coordenada:", c.execute("select tipo, count(*) from av group by 1 order by 1").fetchall())
c.execute(f"""create view roles as select r.comuna, r.manzana, r.predio, r.bc_comuna, r.bc_manzana, r.bc_predio, r.lat, r.lon, r.tipo, r.region,
   p.sup_construida_total con, p.dc_sup_terreno ter, p.dc_avaluo_fiscal av, p.direccion_sii, p.nombre_comuna
   from t.tf_rol r join read_parquet('{a.predios}') p on p.comuna = r.comuna and p.manzana = r.manzana and p.predio = r.predio
   where r.lat is not null and r.tipo in ('casa','depto')""")
c.execute("create table av_g as select *, cast(floor(lat / 0.0005) as int) gy, cast(floor(lon / 0.0007) as int) gx from av")
c.execute("create table roles_g as select *, cast(floor(lat / 0.0005) as int) gy, cast(floor(lon / 0.0007) as int) gx from roles")
d = c.execute(f"""with cand as (
  select a.id aviso, a.tipo, a.comuna_slug, a.first_seen, a.precio_uf_actual, a.superficie_m2 sup_pi, r.* exclude (gy, gx, lat, lon),
         ST_Distance_Sphere(ST_Point(a.lon, a.lat), ST_Point(r.lon, r.lat)) d
  from av_g a join roles_g r on r.tipo = (case a.tipo when 'casa' then 'casa' else 'depto' end)
   and r.gy between a.gy - 1 and a.gy + 1 and r.gx between a.gx - 1 and a.gx + 1
  where ST_Distance_Sphere(ST_Point(a.lon, a.lat), ST_Point(r.lon, r.lat)) <= {a.dmax}
    and r.con between a.superficie_m2 * (case a.tipo when 'casa' then 0.92 else 0.85 end) and a.superficie_m2 * (case a.tipo when 'casa' then 1.08 else 1.15 end)),
 n as (select aviso, count(*) n_cand from cand group by 1)
select c.*, n.n_cand from cand c join n using (aviso) where n.n_cand = 1""").fetchdf()
d["zona"] = d.region.map(lambda r: "RM" if r == "RM" else "regiones")
if a.zona != "todas": d = d[d.zona == a.zona]
# un rol, un aviso (si dos avisos caen al mismo rol, el más reciente); pedido plausible frente al avalúo
d = d.sort_values("first_seen", ascending=False).drop_duplicates(["comuna", "manzana", "predio"])
d = d[(d.av > 0) & (d.precio_uf_actual / (d.av / c.execute("select uf_clp from t.tf_uf_dia order by fecha desc limit 1").fetchone()[0])).between(1.3, 8)]
print(f"candidatos únicos a ≤{a.dmax:.0f} m con pedido plausible ({a.zona}):", d.groupby("tipo").size().to_dict())
tope = {"casa": a.tope_casa, "departamento": a.tope_depto}
m = (d.sample(frac=1, random_state=a.semilla).groupby(["comuna", "tipo"], group_keys=False).apply(lambda g: g.head(tope[g.name[1]]))).sort_values(["region", "nombre_comuna", "tipo"])
print(f"muestra: {len(m)} roles en {m.comuna.nunique()} comunas · {m.groupby('tipo').size().to_dict()} · por región: {m.groupby('region').size().to_dict()}")
m.to_csv(a.salida, index=False); roles = a.salida.replace("muestra", "roles"); m[["comuna", "manzana", "predio"]].to_csv(roles, index=False)
print("→", a.salida, "·", roles)
