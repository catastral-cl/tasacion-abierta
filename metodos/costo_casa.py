#!/usr/bin/env python3
"""Tasación 4 (casas): costo de reposición llevado a mercado (DISENO §2.4, METODOS §4), sobre SU dataset td_costo_casa.

  V = k_s · Suelo + k_c · Construcción
  Suelo = valor unitario del área homogénea SII × m² de terreno (en UF del semestre de la venta);
  Construcción = Σ líneas VUC·SC·CE·DP·FC (Res. 143/2021, res143.py), en UF del día de la venta.
  k_s y k_c (mercado / fiscal) por submercado sm1, ajuste de Huber en términos relativos al avalúo (V/Av = k_s·S/Av + k_c·C/Av),
  encogidos hacia los de la región (k = n/(n+100)); con n < --min-n se usan los regionales. Rango = cuantiles p10–p90 del residuo
  logarítmico. --fiscal-puro: k_s = k_c = 1 (el avalúo reconstruido, sin mercado), para medir qué aporta la calibración.
Escribe tm_costo_casa, tm_costo_casa_diag y las filas costo_casa / costo_fiscal_puro en bt_resultados/bt_metricas.
"""
import argparse, sys, time, pathlib, numpy as np, duckdb
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--min-n", type=int, default=30); ap.add_argument("--evaluar", action="store_true")
ap.add_argument("--fiscal-puro", action="store_true")
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True)
con = duckdb.connect(a.out); nombre = "costo_fiscal_puro" if a.fiscal_puro else "costo_casa"
log("td_costo_casa: entrenamiento " + str(con.execute("select count(*), count(distinct sm1), min(fecha), max(fecha) from td_costo_casa where not es_prueba").fetchone()))

def huber(X, y, it=20, c=1.345):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    for _ in range(it):
        r = y - X @ b; s = 1.4826 * np.median(np.abs(r - np.median(r))) or 1e-6
        w = np.minimum(1, c * s / np.maximum(np.abs(r), 1e-9))
        b, *_ = np.linalg.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)
    return b

q = "select {k}, list(uf / av_uf) y, list(suelo_uf / av_uf) s, list(const_uf / av_uf) c, list(uf) uf, list(suelo_uf) su, list(const_uf) co from td_costo_casa where not es_prueba group by {k}"
reg = {}
for region, y, s, c, *_ in con.execute(q.format(k="region")).fetchall():
    b = huber(np.column_stack([np.array(s, float), np.array(c, float)]), np.array(y, float)); reg[region] = (float(b[0]), float(b[1]))
filas = []
for sm1, y, s, c, uf, su, co in con.execute(q.format(k="sm1")).fetchall():
    y, s, c, uf, su, co = (np.array(v, float) for v in (y, s, c, uf, su, co)); n = len(y)
    if n < 6: continue
    region = con.execute("select any_value(region) from td_costo_casa where sm1 = ?", [sm1]).fetchone()[0]
    ks_r, kc_r = reg.get(region, (1.0, 1.0))
    if a.fiscal_puro: ks, kc, nivel = 1.0, 1.0, "fiscal"
    elif n >= a.min_n:
        b = huber(np.column_stack([s, c]), y); k = n / (n + 100.0); ks, kc = k * float(b[0]) + (1 - k) * ks_r, k * float(b[1]) + (1 - k) * kc_r; nivel = "propio"
    else: ks, kc, nivel = ks_r, kc_r, "regional"
    ks, kc = max(ks, 0.05), max(kc, 0.05)
    r = np.log(uf / (ks * su + kc * co)); qq = np.quantile(r, [.10, .25, .75, .90])
    filas.append([sm1, region, n, nivel, ks, kc, *map(float, qq), float(np.median(uf / (su + co)))])
con.execute("create or replace table tm_costo_casa (sm1 varchar, region varchar, n int, nivel varchar, k_suelo double, k_const double, q10 double, q25 double, q75 double, q90 double, mercado_sobre_costo_fiscal double)")
con.executemany("insert into tm_costo_casa values (?,?,?,?,?,?,?,?,?,?,?)", filas)
log(f"tm_costo_casa: {len(filas)} submercados · k_suelo mediano {np.median([f[4] for f in filas]):.2f} · k_const mediano {np.median([f[5] for f in filas]):.2f} · mercado/costo fiscal {np.median([f[10] for f in filas]):.2f}")
print("  k regionales (suelo, construcción):", {k: (round(v[0], 2), round(v[1], 2)) for k, v in sorted(reg.items())})
print("  k fuera de 0,5–3,0 (submercados n ≥ 100):", con.execute("select count(*), sum((k_suelo not between 0.5 and 3)::int), sum((k_const not between 0.5 and 3)::int) from tm_costo_casa where n >= 100").fetchone())
con.execute("""create or replace table tm_costo_casa_diag as
select case when edad_en_venta < 5 then 'a 0-4' when edad_en_venta < 15 then 'b 5-14' when edad_en_venta < 30 then 'c 15-29' when edad_en_venta < 50 then 'd 30-49' else 'e 50+' end tramo_edad,
       count(*) n, round(median(uf / (m.k_suelo * suelo_uf + m.k_const * const_uf)), 3) venta_sobre_estimacion, round(median(const_uf / uf), 3) peso_construccion_fiscal
from td_costo_casa t join tm_costo_casa m using (sm1) where not es_prueba group by 1 order by 1""")
print("  depreciación de mercado (venta / estimación por tramo de edad; 1 = la depreciación fiscal basta):", con.execute("select * from tm_costo_casa_diag").fetchall())
print("  paridad suelo + construcción reconstruidos vs avalúo (mediana, p10, p90):", con.execute("select round(median(paridad),3), round(quantile_cont(paridad,0.1),3), round(quantile_cont(paridad,0.9),3) from td_costo_casa").fetchone())

if a.evaluar:
    mod = {r[0]: r for r in con.execute("select sm1, k_suelo, k_const, q10, q90, n from tm_costo_casa").fetchall()}
    def tasar(s):
        m = mod.get(s.sm1)
        if not m or not s.suelo_uf or not s.const_uf: return None
        _, ks, kc, q10, q90, n = m; v = ks * s.suelo_uf + kc * s.const_uf
        return v, v * np.exp(q10), v * np.exp(q90), n
    arnes.evaluar(con, nombre, tasar, log, sujetos="td_costo_casa_sujetos")
    for r in arnes.metricas(con, nombre): print(" ", r)
log("listo")
