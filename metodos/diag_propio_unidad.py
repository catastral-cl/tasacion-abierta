#!/usr/bin/env python3
"""Diagnóstico (18.ª corrida, 26-12): ¿cuánto mejora el «aviso propio» en deptos si exigimos la unidad (piso SII vs piso del título)
y m² estrictos? Solo lectura; no escribe nada. Ventas de prueba de deptos de los últimos 12 meses (las del arnés móvil).
Resultado: la dispersión pedido/precio es ~10 % en todos los cortes; no se construye el emparejamiento por unidad (RESULTADO.md).
  python3 metodos/diag_propio_unidad.py --tasacion <tasacion.duckdb> --ofertas <ofertas.duckdb> --catastro <catastro.duckdb>"""
import argparse, re, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
ap = argparse.ArgumentParser(); ap.add_argument("--tasacion", required=True); ap.add_argument("--ofertas", required=True); ap.add_argument("--catastro", required=True)
a = ap.parse_args()
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la)*np.cos(lo), np.cos(la)*np.sin(lo), np.sin(la)]) * R
con = duckdb.connect()
con.execute(f"attach '{a.tasacion}' as t (read_only)")
con.execute(f"attach '{a.ofertas}' as o (read_only)")
con.execute(f"attach '{a.catastro}' as k (read_only)")
hasta = con.execute("select max(fecha) from t.td_ancla_depto where es_prueba").fetchone()[0]
v = con.execute(f"""select d.comuna, d.manzana, d.predio, d.fecha, d.uf, d.con, d.zona, d.segmento, r.lat, r.lon
  from t.td_ancla_depto d join t.tf_rol r using (comuna, manzana, predio)
  where d.es_prueba and d.fecha > date '{hasta}' - interval 365 day and r.lat is not null""").fetchdf()
# piso SII desde la dirección (número de unidad tras DP/DPTO/DEPTO): 4 dígitos → 2 primeros; 3 → el primero; 2 o menos → desconocido
u = con.execute("""select comuna::int comuna, manzana::int manzana, predio::int predio,
   any_value(regexp_extract(dc_direccion, ' (?:DP|DPTO|DEPTO) ?([0-9]+)', 1)) unidad, any_value(pisos_max) pisos_max
  from k.predios where dc_cod_destino='H' and regexp_matches(dc_direccion, ' (DP|DPTO|DEPTO) ?[0-9]+') group by 1,2,3""").fetchdf()
def piso_sii(s):
    s = str(s or "")
    if len(s) == 4: return int(s[:2])
    if len(s) == 3: return int(s[0])
    return np.nan
u["piso_sii"] = u.unidad.map(piso_sii)
v = v.merge(u[["comuna","manzana","predio","piso_sii","pisos_max"]], on=["comuna","manzana","predio"], how="left")
print(f"ventas depto 12 m: {len(v):,} · con piso SII: {v.piso_sii.notna().sum():,} ({v.piso_sii.notna().mean()*100:.0f} %)")
av = con.execute("""select id, min(fecha_snapshot) pri, max(fecha_snapshot) ult, arg_max(precio_uf, fecha_snapshot) p, arg_max(superficie_m2, fecha_snapshot) m2,
   arg_max(lat, fecha_snapshot) lat, arg_max(lon, fecha_snapshot) lon, arg_max(titulo, fecha_snapshot) titulo, arg_max(dormitorios, fecha_snapshot) dorm
  from o.ofertas_limpias where tipo='departamento' and operacion='venta' and not coalesce(es_proyecto,false) and lat is not null and superficie_m2 > 0 group by id""").fetchdf()
def piso_titulo(t):
    t = (t or "").lower()
    m = re.search(r"piso\s*(\d{1,2})\b", t) or re.search(r"(\d{1,2})\s*(?:°|º|er|do|to|vo|mo|no)?\s*piso", t)
    if m: return int(m.group(1))
    m = re.search(r"\b(?:depto|dpto|departamento|dep)\.?\s*(\d{3,4})\b", t)
    if m: return piso_sii(m.group(1))
    return np.nan
av["piso_av"] = av.titulo.map(piso_titulo)
print(f"avisos depto venta: {len(av):,} · con piso en el título: {av.piso_av.notna().sum():,} ({av.piso_av.notna().mean()*100:.1f} %)")
tree = cKDTree(xyz(av.lat.values, av.lon.values)); P = xyz(v.lat.values, v.lon.values)
rows = []
for i, s in enumerate(v.itertuples()):
    j = tree.query_ball_point(P[i], r=40.0)
    if not j: continue
    c = av.iloc[j]; c = c[(c.ult <= s.fecha) & (c.ult >= s.fecha - pd.Timedelta(days=400)) & (c.m2 >= 0.9*s.con) & (c.m2 <= 1.1*s.con)]
    if c.empty: continue
    r = (c.m2 / s.con - 1).abs(); c = c.assign(r=r)
    best = c.sort_values("r").iloc[0]
    piso_ok = (not np.isnan(s.piso_sii)) and (not np.isnan(best.piso_av))
    rows.append(dict(zona=s.zona, seg=s.segmento, n_cand=len(c), r=best.r, lr=np.log(best.p / s.uf),
                     piso=("igual" if piso_ok and best.piso_av == s.piso_sii else "distinto" if piso_ok else "desconocido"),
                     n_r3=int((c.r <= 0.03).sum()), unico_m2=int((c.r <= 0.03).sum()) == 1))
d = pd.DataFrame(rows)
print(f"ventas con candidato ≤40 m, m² ±10 %, visto ≤400 d antes: {len(d):,} ({len(d)/len(v)*100:.1f} %)")
def err(g):  # dispersión del ln(pedido/precio): mediana del |desvío| respecto a la mediana, en %
    return pd.Series(dict(n=len(g), desc_med=round((1 - np.exp(g.lr.median()))*100, 1), err=round((g.lr - g.lr.median()).abs().median()*100, 1)))
pd.set_option("display.width", 200)
print("\n== por n.º de candidatos =="); print(d.groupby(pd.cut(d.n_cand, [0,1,3,10,1000], labels=["1","2-3","4-10",">10"])).apply(err).to_string())
print("\n== por cercanía de m² del mejor candidato =="); print(d.groupby(pd.cut(d.r, [-0.001,0.01,0.03,0.06,0.11], labels=["≤1 %","1-3 %","3-6 %","6-10 %"])).apply(err).to_string())
print("\n== por piso (SII vs título) =="); print(d.groupby("piso").apply(err).to_string())
print("\n== m² ≤3 % y candidato único vs resto =="); print(d.groupby("unico_m2").apply(err).to_string())
print("\n== zona × candidato único m² ≤3 % =="); print(d.groupby(["zona","unico_m2"]).apply(err).to_string())
