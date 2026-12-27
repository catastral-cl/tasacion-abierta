"""Dos diagnósticos de solo lectura (26-12-2026), tras la revisión de literatura (docs/LITERATURA_2026-12.md):

1. ¿Cuánto del PRB es real? El PRB medido contra el precio pagado está inflado por el ruido del propio precio (Amornsiripanitch;
   borrador IAAO 2025). Se recalcula el sesgo vertical de cada método con tres «valores verdaderos» alternativos:
     precio pagado (como hasta ahora) · la propia estimación · un proxy INDEPENDIENTE del precio de esa escritura:
     otra venta de mercado del mismo rol traída a la fecha con el índice regional; y la estimación de OTRO método.
   Si el PRB se achica mucho con el proxy, parte del sesgo era artefacto.

2. ¿Es demasiado agresivo el corte «precio ≥ 1,5× avalúo»? Se compara con un filtro relativo al submercado al estilo Cook County
   (desvío robusto de ln(precio/m² construido) dentro de comuna × año, |z| ≤ 2,5, sin usar el avalúo) y se mide, para las ventas que
   un filtro bota y el otro conserva, su precio relativo al vecindario: mediana del precio traído a la fecha de las casas parecidas
   vendidas a ≤ 300 m (mismo material y calidad, ±10 % de terreno y construcción, ±5 años, ventana ±36 meses).
   Una venta de mercado debería quedar cerca de 1,0 con poca dispersión; una no de mercado, lejos.
"""
import argparse, time, numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); a = ap.parse_args()
t0 = time.time(); log = lambda m: print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)
con = duckdb.connect(a.db, read_only=True)
pd.set_option("display.width", 220); pd.set_option("display.max_columns", 30)

idx = {(r[0], r[1], r[2]): r[3] for r in con.execute("select geo, segmento, t, indice from vr_indice where nivel = 'region' and confiable").fetchall()}
nidx = {(r[0], r[1]): r[2] for r in con.execute("select segmento, t, indice from vr_indice where nivel = 'nacional' and confiable").fetchall()}
def indice(region, seg, t): return idx.get((region, seg, t)) or nidx.get((seg, t)) or 100.0
def tq_de(f): return (f.dt.year - 2018) * 4 + f.dt.quarter - 1

def prb(ratio, valor):
    """IAAO: pendiente de (ratio/mediana − 1) sobre ln(valor)/ln(2). Devuelve (pendiente, n)."""
    m = np.isfinite(ratio) & np.isfinite(valor) & (valor > 0)
    if m.sum() < 30: return np.nan, int(m.sum())
    y = ratio[m] / np.median(ratio[m]) - 1; x = np.log(valor[m]) / np.log(2)
    return float(np.polyfit(x, y, 1)[0]), int(m.sum())

print("\n================ 1. ¿Cuánto del PRB es real? ================")
for grupo, suj, seg, rcol in [("casa", "td_hed_casa_sujetos", "H_sin_copropiedad", "ratio_av"), ("departamento", "td_ancla_depto_sujetos", "H_copropiedad", "ratio_av_paq")]:
    s = con.execute(f"select id, comuna, manzana, predio, fecha, uf, av_uf, zona, segmento, region from {suj}").fetchdf()
    s["tq"] = tq_de(s.fecha)
    # otra venta de mercado del mismo rol (≠ fecha), traída a la fecha del sujeto con el índice regional del segmento
    o = con.execute(f"""select s.id, v.fecha fecha_o, v.uf uf_o from {suj} s join tf_ventas v using (comuna, manzana, predio)
                        where v.fecha <> s.fecha and v.n_roles_mismo_monto = 1 and v.uf > 0 and v.{rcol} >= 1.5 and abs(datediff('day', v.fecha, s.fecha)) <= 365 * 6""").fetchdf()
    o["tq_o"] = tq_de(o.fecha_o)
    o = o.merge(s[["id", "region", "tq"]], on="id")
    o["proxy"] = o.uf_o * np.array([indice(r, seg, t) / indice(r, seg, to) for r, t, to in zip(o.region, o.tq, o.tq_o)])
    o = o.sort_values("fecha_o").groupby("id").last().reset_index()[["id", "proxy", "fecha_o"]]
    s = s.merge(o, on="id", how="left")
    r = con.execute("select sujeto_id id, metodo, est_uf from bt_resultados where est_uf is not null").fetchdf()
    metodos = [m for m in r.metodo.unique() if (grupo == "casa") == ("casa" in m)]
    est = r.pivot_table(index="id", columns="metodo", values="est_uf")
    d = s.merge(est, left_on="id", right_index=True, how="left")
    otro = {"grilla_casa_sin_av_limpio_lasso": "ancla_casa", "ancla_casa": "grilla_casa_sin_av_limpio_lasso", "gbm_casa": "ancla_casa", "costo_casa": "ancla_casa", "ancla_depto": None}
    filas = []
    for m in sorted(metodos):
        if m not in d: continue
        for (zona, segm), g in d.groupby(["zona", "segmento"]):
            e = g[m].values; p = g.uf.values; ratio = e / p
            mix = 0.5 * (p + e / np.nanmedian(ratio))
            fila = dict(metodo=m, zona=zona, segmento=segm, n=int(np.isfinite(e).sum()))
            fila["PRB_iaao"], _ = prb(ratio, mix)
            fila["PRB_vs_precio"], _ = prb(ratio, p)
            fila["PRB_vs_propia_est"], _ = prb(ratio, e)
            fila["PRB_vs_otra_venta"], fila["n_otra_venta"] = prb(ratio, g.proxy.values)
            om = otro.get(m)
            if om and om in g: fila["PRB_vs_otro_metodo"], _ = prb(ratio, g[om].values)
            filas.append(fila)
    t = pd.DataFrame(filas)
    for c in [c for c in t.columns if c.startswith("PRB")]: t[c] = t[c].round(3)
    print(f"\n--- {grupo}: PRB según contra qué «valor» se mide (IAAO: |PRB| ≤ 0,05 ok, > 0,10 inequidad) ---")
    print(t.to_string(index=False))
    # ratio mediano por quintil del valor, con precio vs con proxy (grilla casas / ancla deptos)
    m = "grilla_casa_sin_av_limpio_lasso" if grupo == "casa" else "ancla_depto"
    g = d[d[m].notna()].copy(); g["ratio"] = g[m] / g.uf
    for col, nombre in [("uf", "precio pagado"), ("proxy", "otra venta del mismo rol (traída a la fecha)")]:
        h = g[g[col].notna()].copy()
        if len(h) < 100: continue
        h["quintil"] = pd.qcut(h[col], 5, labels=["q1 barato", "q2", "q3", "q4", "q5 caro"])
        print(f"\n{grupo} · {m} · ratio est/pagado mediano por quintil de {nombre} (n={len(h)}):")
        print(h.groupby("quintil", observed=True).ratio.agg(n="size", ratio_mediano="median").round(3).to_string())
    log(f"{grupo} listo")

print("\n================ 2. ¿Es demasiado agresivo el corte ≥ 1,5× avalúo? (casas) ================")
b = con.execute("""select v.id, v.comuna, v.manzana, v.predio, v.fecha, v.uf, v.av_uf, v.ratio_av, v.ter, v.con, split_part(v.material, '|', 1) mat1,
                          try_cast(split_part(v.calidad, '|', 1) as int) cal1, least(v.edad_en_venta, 100) edad, r.region, case when r.region = 'RM' then 'RM' else 'regiones' end zona, r.lat, r.lon
                   from tf_ventas v join tf_rol r using (comuna, manzana, predio)
                   where r.tipo = 'casa' and v.fecha >= date '2022-04-01' and v.n_roles_mismo_monto = 1 and v.av_uf > 0 and v.ter > 0 and v.con > 0 and v.uf > 0
                     and r.ubicacion_verificable and r.lat is not null and r.lon is not null""").fetchdf()
b["tq"] = tq_de(b.fecha); b["anio"] = b.fecha.dt.year
b["A"] = (b.ratio_av.between(0.4, 6)) & ((b.ratio_av - 1).abs() >= 0.05) & (b.ratio_av >= 1.5)        # corte actual
b["lpm"] = np.log(b.uf / b.con)
g = b.groupby(["comuna", "anio"]).lpm
med = g.transform("median"); mad = g.transform(lambda x: np.median(np.abs(x - np.median(x))) * 1.4826)
b["z"] = (b.lpm - med) / mad.replace(0, np.nan)
b["B"] = (b.z.abs() <= 2.5) & (b.uf >= 200)                                                             # filtro relativo al submercado, sin avalúo
log(f"ventas de casas con atributos 2022-04 → hoy: {len(b):,}")
print("\nUniversos (A = precio ≥ 1,5× avalúo [actual]; B = |z| ≤ 2,5 de ln(precio/m²) dentro de comuna × año, sin avalúo):")
print(pd.crosstab(b.A.map({True: "A conserva", False: "A bota"}), b.B.map({True: "B conserva", False: "B bota"}), margins=True).to_string())
print(f"excluye A: {100 * (~b.A).mean():.1f} % · excluye B: {100 * (~b.B).mean():.1f} %")

# precio relativo al vecindario: mediana del precio traído a la fecha de casas parecidas a ≤ 300 m, ±36 meses (pool = todas, sin filtro)
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
P = xyz(b.lat.values, b.lon.values); tree = cKDTree(P)
ind = np.array([indice(r, "H_sin_copropiedad", t) for r, t in zip(b.region, b.tq)])
luf = np.log(b.uf.values); lcon = np.log(b.con.values); lter = np.log(b.ter.values); edad = b.edad.values.astype(float)
mat = b.mat1.values; cal = b.cal1.values; tq = b.tq.values; ids = b.id.values
rel = np.full(len(b), np.nan); nvec = np.zeros(len(b), int)
vec = tree.query_ball_point(P, r=300.0)
for i, v in enumerate(vec):
    v = np.array([j for j in v if j != i])
    if len(v) == 0: continue
    m = (mat[v] == mat[i]) & (cal[v] == cal[i]) & (np.abs(lcon[v] - lcon[i]) <= 0.1) & (np.abs(lter[v] - lter[i]) <= 0.1) & (np.abs(edad[v] - edad[i]) <= 5) & (np.abs(tq[v] - tq[i]) <= 12)
    v = v[m]
    if len(v) < 3: continue
    padj = luf[v] + np.log(ind[i] / ind[v])
    rel[i] = np.exp(luf[i] - np.median(padj)); nvec[i] = len(v)
b["rel"] = rel; b["nvec"] = nvec
h = b[b.rel.notna()].copy()
h["grupo"] = np.select([h.A & h.B, h.A & ~h.B, ~h.A & h.B], ["A y B conservan", "solo A conserva (B bota)", "solo B conserva (A bota)"], "ambos botan")
log(f"con ≥ 3 vecinas gemelas a 300 m: {len(h):,} de {len(b):,}")
print("\nPrecio pagado / mediana de las gemelas vecinas traídas a la fecha (1,0 = paga lo que pagan las iguales):")
print(h.groupby(["zona", "grupo"]).rel.agg(n="size", p10=lambda x: x.quantile(.1), p25=lambda x: x.quantile(.25), mediana="median", p75=lambda x: x.quantile(.75), p90=lambda x: x.quantile(.9),
      dentro_20pct=lambda x: 100 * ((x - 1).abs() <= 0.2).mean()).round(2).to_string())
print("\nLo mismo, por tramo de precio/avalúo (solo ventas con gemelas):")
h["tramo"] = pd.cut(h.ratio_av, [0, 0.95, 1.05, 1.5, 2, 3, 100], labels=["< 0,95×", "≈ 1× (al avalúo)", "1,05–1,5×", "1,5–2×", "2–3×", "> 3×"])
print(h.groupby(["zona", "tramo"], observed=True).rel.agg(n="size", mediana="median", p25=lambda x: x.quantile(.25), p75=lambda x: x.quantile(.75), dentro_20pct=lambda x: 100 * ((x - 1).abs() <= 0.2).mean()).round(2).to_string())
print("\n¿Cuántas ventas con precio 'normal' para su vecindario (0,8–1,25 de las gemelas) bota cada filtro?")
n = h[(h.rel.between(0.8, 1.25))]
print(f"  ventas normales con gemelas: {len(n):,} · bota A: {(~n.A).sum():,} ({100 * (~n.A).mean():.1f} %) · bota B: {(~n.B).sum():,} ({100 * (~n.B).mean():.1f} %)")
an = h[~h.rel.between(0.6, 1.6)]
print(f"  ventas claramente anómalas (fuera de 0,6–1,6): {len(an):,} · conserva A: {an.A.sum():,} ({100 * an.A.mean():.1f} %) · conserva B: {an.B.sum():,} ({100 * an.B.mean():.1f} %)")
log("listo")
