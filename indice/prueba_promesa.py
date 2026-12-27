#!/usr/bin/env python3
"""Prueba de la hipótesis «precio de promesa» (RESULTADO.md): en los departamentos de la RM, la primera venta de un par sería la
inscripción de una unidad nueva a un precio pactado años antes, lo que deprime la apreciación medida por ventas repetidas.

Divide los pares de la RM en copropiedad según la edad del rol en la primera venta (año de la primera venta − año de construcción
del rol, de la ficha SII): «nuevo» (≤ 2 años) vs «reventa» (≥ 3 años), y recalcula el índice BMN/Case-Shiller para cada grupo.
La prueba vuelve a incluir los pares que el índice publicado excluye por esta misma regla. Solo lee; imprime la comparación con el IPV (ipv_rm e ipv_departamentos) rebasado a 2018Q1 = 100.
"""
import argparse, json, numpy as np, duckdb
ap = argparse.ArgumentParser()
ap.add_argument("--tasacion", required=True); ap.add_argument("--predios", required=True); ap.add_argument("--ipv", required=True)
ap.add_argument("--region", default="RM"); ap.add_argument("--segmento", default="H_copropiedad")
a = ap.parse_args()
con = duckdb.connect(a.tasacion, read_only=True)
T = 2026 * 4 - 2018 * 4 + 1  # hasta 2026Q1
def cs(t0, t1, dlog, dias):
    n = len(dlog); X = np.zeros((n, T)); X[np.arange(n), t1] += 1; X[np.arange(n), t0] -= 1; X = X[:, 1:]
    beta, *_ = np.linalg.lstsq(X, dlog, rcond=None); r = dlog - X @ beta
    A = np.column_stack([np.ones(n), dias / 365.0]); ab, *_ = np.linalg.lstsq(A, r**2, rcond=None)
    w = 1 / np.sqrt(np.maximum(A @ ab, 1e-4)); beta, *_ = np.linalg.lstsq(X * w[:, None], dlog * w, rcond=None)
    return np.concatenate([[0.0], beta]), np.bincount(t1, minlength=T) + np.bincount(t0, minlength=T)
rows = con.execute(f"""
select p.t0, p.t1, p.dlog, p.dias, year(p.f0) - q.anio_construccion_min as edad0, p.ratio, p.dias/365.0 as anios
from vr_pares p join read_parquet('{a.predios}') q using (comuna, manzana, predio)
where (p.excluido is null or p.excluido = 'primera_venta_nueva') and p.region = '{a.region}' and p.segmento = '{a.segmento}' and p.t1 < {T}
  and q.anio_construccion_min > 1900""").fetchnumpy()
edad = rows["edad0"].astype(float)
grupos = {"nuevo (≤2 años)": edad <= 2, "reventa (≥3 años)": edad >= 3}
ipv = json.load(open(a.ipv))
def serie(k):
    d = {}
    for o in ipv[k]:
        dd, m, y = o["indexDateString"].split("-"); d[f"{y}Q{(int(m)-1)//3+1}"] = float(o["value"])
    b = d["2018Q1"]; return {kk: 100 * v / b for kk, v in d.items()}
rm, dep = serie("ipv_rm"), serie("ipv_departamentos")
print(f"pares RM {a.segmento} con año de construcción: {len(edad):,}; nuevos {grupos['nuevo (≤2 años)'].sum():,}, reventas {grupos['reventa (≥3 años)'].sum():,}")
for g, m in grupos.items():
    r = rows["ratio"][m]; an = rows["anios"][m]
    print(f"  {g}: ratio mediano {np.median(r):.3f}, apreciación anualizada mediana {100*(np.median(r**(1/an))-1):+.1f} %/año, intervalo mediano {np.median(an):.1f} años")
print("\nÍndice (2018Q1 = 100) por grupo vs IPV, Q4 de cada año:")
idx = {}
for g, m in grupos.items():
    beta, npar = cs(rows["t0"][m].astype(int), rows["t1"][m].astype(int), rows["dlog"][m].astype(float), rows["dias"][m].astype(float))
    idx[g] = (100 * np.exp(beta), npar)
print(f"{'trim':8}" + "".join(f"{g:>22}" for g in grupos) + f"{'IPV RM':>10}{'IPV deptos':>12}")
for t in range(3, T, 4):
    tr = f"{2018 + t//4}Q{t%4+1}"
    print(f"{tr:8}" + "".join(f"{idx[g][0][t]:>14.1f} (n{idx[g][1][t]:>5})" for g in grupos) + f"{rm.get(tr, float('nan')):>10.1f}{dep.get(tr, float('nan')):>12.1f}")
