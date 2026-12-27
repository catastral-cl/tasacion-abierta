#!/usr/bin/env python3
"""Tasación 1: ancla fiscal (DISENO §2.6, METODOS §1), una por tipo y cada una sobre SU dataset (datasets.py).

  Por segmento (económico = avalúo < 700 UF casas / < 800 deptos; general): parámetros propios y, en el económico, submercado = villa
  (AH × tipo, sm2) cuando junta ≥ 30 ventas. Clave en la columna sm_modelo del dataset.
  casa   (td_ancla_casa):  ln r = a_s + b_s·(ln Av − m) + c_s·(cuota_suelo − m_c)     cuota_suelo = valor AH × terreno / avalúo
  depto  (td_ancla_depto): ln r = a_s + b_s·(ln Av − m) + d_s·nueva                   nueva = primera venta de una unidad nueva
  r = venta / avalúo del semestre (del conjunto vendido en paquetes chicos de deptos). Huber por submercado sm1 (comuna × tipo) con
  las pendientes encogidas hacia las de región × tipo (k = n/(n+100)); con n < --min-n se usan las regionales y la mediana propia.
  --sin-correccion: solo la mediana del submercado (para medir qué aporta cada término).
Entrena con las ventas no de prueba del dataset (36 meses antes de la fecha de prueba) y se evalúa en el arnés sobre los sujetos
propios td_ancla_<tipo>_sujetos. Escribe tm_ancla_<tipo>, tm_ancla_<tipo>_diag y las filas ancla_<tipo> en bt_resultados/bt_metricas.
"""
import argparse, sys, time, pathlib, numpy as np, duckdb
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--tipo", choices=["casa", "depto"], required=True)
ap.add_argument("--min-n", type=int, default=30); ap.add_argument("--evaluar", action="store_true"); ap.add_argument("--sin-correccion", action="store_true")
a = ap.parse_args(); t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:6.1f}s] {m}", flush=True)
con = duckdb.connect(a.out)
T = f"td_ancla_{a.tipo}"; xcol = "sh_suelo" if a.tipo == "casa" else "es_primera_venta_nueva::int"; xname = "cuota_suelo" if a.tipo == "casa" else "nueva"
nombre = f"ancla_{a.tipo}" + ("_sin_correccion" if a.sin_correccion else "")
log(f"{T}: entrenamiento " + str(con.execute(f"select count(*), count(distinct sm1), min(fecha), max(fecha) from {T} where not es_prueba").fetchone()))

def huber(X, y, it=20, c=1.345):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    for _ in range(it):
        r = y - X @ b; s = 1.4826 * np.median(np.abs(r - np.median(r))) or 1e-6
        w = np.minimum(1, c * s / np.maximum(np.abs(r), 1e-9))
        b, *_ = np.linalg.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)
    return b, y - X @ b

q = f"select {{k}}, any_value(reg_modelo) region, list(lr) lr, list(lav) lav, list({xcol}) x from {T} where not es_prueba group by {{k}}"
reg = {}
for region, _, lr, lav, x in con.execute(q.format(k="reg_modelo")).fetchall():
    lr, lav, x = np.array(lr, float), np.array(lav, float), np.array(x, float)
    b, _ = huber(np.column_stack([np.ones(len(lr)), lav - lav.mean(), x - x.mean()]), lr); reg[region] = (float(b[1]), float(b[2]))
filas = []
for sm1, region, lr, lav, x in con.execute(q.format(k="sm_modelo")).fetchall():
    lr, lav, x = np.array(lr, float), np.array(lav, float), np.array(x, float); n = len(lr)
    if n < 6: continue
    b_reg, c_reg = reg.get(region, (0.0, 0.0)); m, mx = float(lav.mean()), float(x.mean())
    if a.sin_correccion:
        a0, b1, c1 = float(np.median(lr)), 0.0, 0.0; nivel = "mediana"
    elif n >= a.min_n:
        bb, _ = huber(np.column_stack([np.ones(n), lav - m, x - mx]), lr); k = n / (n + 100.0)
        b1, c1 = k * float(bb[1]) + (1 - k) * b_reg, k * float(bb[2]) + (1 - k) * c_reg; nivel = "propio"
        a0 = float(np.median(lr - b1 * (lav - m) - c1 * (x - mx)))
    else:
        b1, c1 = b_reg, c_reg; nivel = "regional"; a0 = float(np.median(lr - b1 * (lav - m) - c1 * (x - mx)))
    r = lr - (a0 + b1 * (lav - m) + c1 * (x - mx)); qq = np.quantile(r, [.10, .25, .75, .90])
    filas.append([sm1, region, n, nivel, a0, b1, c1, m, mx, *map(float, qq), float(np.exp(a0))])
con.execute(f"create or replace table tm_ancla_{a.tipo} (sm1 varchar, region varchar, n int, nivel varchar, a double, b double, c double, m_lav double, m_x double, q10 double, q25 double, q75 double, q90 double, ratio_mediano double)")
con.executemany(f"insert into tm_ancla_{a.tipo} values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", filas)
log(f"tm_ancla_{a.tipo}: {len(filas)} submercados · b mediano {np.median([f[5] for f in filas]):.3f} · {xname} mediano {np.median([f[6] for f in filas]):.3f} (c: ln-ratio por unidad de {xname})")
print("  pendientes regionales por segmento (b, " + xname + "):", {k: (round(v[0], 3), round(v[1], 3)) for k, v in sorted(reg.items()) if k.startswith(('RM', 'BIOBIO', 'VALPARAISO'))})

# ── diagnósticos METODOS §1 sobre el entrenamiento ──────────────────────────────────────────────────────────────────────
con.execute(f"""
create or replace table tm_ancla_{a.tipo}_diag as
with p as (select t.*, exp(m.a + m.b * (t.lav - m.m_lav) + m.c * ({xcol} - m.m_x)) r_hat, exp(t.lr) r from {T} t join tm_ancla_{a.tipo} m on m.sm1 = t.sm_modelo where not t.es_prueba),
x as (select *, r / r_hat ratio_est from p), y as (select *, median(ratio_est) over (partition by sm_modelo) med from x)
select sm_modelo sm1, count(*) n, round(avg(ratio_est) / (sum(r) / sum(r_hat)), 3) prd_train, round(100 * avg(abs(ratio_est - med)) / any_value(med), 1) cod_train,
       round(median(case when {xcol} > 0.5 then ratio_est end) / median(case when {xcol} <= 0.5 then ratio_est end), 3) residuo_x_alto_vs_bajo
from y group by 1""")
print("  COD de entrenamiento por submercado (n ≥ 200), cuantiles:", con.execute(f"select quantile_cont(cod_train, [0.1, 0.5, 0.9]) from tm_ancla_{a.tipo}_diag where n >= 200").fetchone())
print(f"  residuo {xname} alto vs bajo tras corregir (mediana entre submercados, 1 = sin sesgo):", con.execute(f"select round(median(residuo_x_alto_vs_bajo), 3), sum((abs(residuo_x_alto_vs_bajo - 1) > 0.10)::int), count(residuo_x_alto_vs_bajo) from tm_ancla_{a.tipo}_diag where n >= 200").fetchone())
print("  ratio mediano por semestre:", con.execute(f"select periodo_venta, round(exp(median(lr)), 3), count(*) from {T} where not es_prueba group by 1 order by 1").fetchall())

if a.evaluar:
    mod = {r[0]: r for r in con.execute(f"select sm1, a, b, c, m_lav, m_x, q10, q90, n from tm_ancla_{a.tipo}").fetchall()}
    def tasar(s):
        m = mod.get(s.sm_modelo)
        if not m or not s.av_uf or s.av_uf <= 0: return None
        _, a0, b1, c1, mlav, mx, q10, q90, n = m
        x = float(s.sh_suelo) if a.tipo == "casa" else float(bool(s.es_primera_venta_nueva))
        lr = a0 + b1 * (np.log(s.av_uf) - mlav) + c1 * (x - mx)
        return s.av_uf * np.exp(lr), s.av_uf * np.exp(lr + q10), s.av_uf * np.exp(lr + q90), n
    arnes.evaluar(con, nombre, tasar, log, sujetos=f"{T}_sujetos")
    for r in arnes.metricas(con, nombre): print(" ", r)
log("listo")
