"""Techo de referencia para casas: un modelo de árboles (gradient boosting) con todas las variables, como caja negra de control.

No es una fórmula del proyecto: sirve para saber cuánto más se puede sacar de estas variables con un modelo flexible. Si no gana
claramente a la grilla de vecinos (§3 de METODOS), el límite lo pone el dato, no la fórmula.
Entrena HistGradientBoosting (scikit-learn) sobre `td_hed_casa` (entrenamiento), pérdida absoluta en ln precio; rango con dos modelos
cuantil (p10, p90). Dos variantes: `gbm_casa` (todo: catastro + ubicación + tiempo) y `gbm_casa_catastro` (solo variables del SII, sin
lat/lon ni valor AH). Importancia por permutación sobre una muestra de validación en `tm_gbm_casa_importancia`.
"""
import argparse, sys, time, pathlib, numpy as np, pandas as pd, duckdb
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--iter", type=int, default=800); a = ap.parse_args()
t0 = time.time(); log = lambda m: print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)
con = duckdb.connect(a.out)
tr = con.execute("select * from td_hed_casa where not es_prueba").fetchdf()
log(f"entrenamiento: {len(tr):,} casas")
CAT = {"mat1": None, "region": None, "segmento": None}
for c in CAT: CAT[c] = {v: i for i, v in enumerate(sorted(tr[c].dropna().unique()))}
TODO = ["lav", "lter", "lcon", "edad", "cal1", "sh_suelo", "nueva", "tq", "lah", "lat", "lon", "mat1", "region", "segmento"]
CATASTRO = ["lav", "lter", "lcon", "edad", "cal1", "sh_suelo", "nueva", "tq", "mat1", "region", "segmento"]
def X_de(d, cols):
    f = pd.DataFrame(index=d.index)
    for c in cols:
        if c == "nueva": f[c] = d.es_primera_venta_nueva.astype(float)
        elif c in CAT: f[c] = d[c].map(CAT[c]).fillna(-1).astype(int)
        else: f[c] = d[c].astype(float)
    return f
def ajustar(cols, loss, q=None, it=None):
    X = X_de(tr, cols); cat = [c in CAT for c in cols]
    m = HistGradientBoostingRegressor(loss=loss, quantile=q, max_iter=it or a.iter, learning_rate=0.05, max_leaf_nodes=63, min_samples_leaf=40,
                                      l2_regularization=1.0, categorical_features=cat, early_stopping=True, validation_fraction=0.1, n_iter_no_change=30, random_state=20261225)
    m.fit(X, tr.luf.values); return m
modelos = {}
for nombre, cols in [("gbm_casa", TODO), ("gbm_casa_catastro", CATASTRO)]:
    m = ajustar(cols, "absolute_error"); lo = ajustar(cols, "quantile", 0.10, 300); hi = ajustar(cols, "quantile", 0.90, 300)
    modelos[nombre] = (cols, m, lo, hi); log(f"{nombre}: {m.n_iter_} iteraciones, pérdida de validación {m.validation_score_[-1]:.4f}")
    def tasar(s, cols=cols, m=m, lo=lo, hi=hi):
        x = X_de(pd.DataFrame([s._asdict()]), cols)
        return float(np.exp(m.predict(x)[0])), float(np.exp(lo.predict(x)[0])), float(np.exp(hi.predict(x)[0])), 0
    arnes.evaluar(con, nombre, tasar, log, sujetos="td_hed_casa_sujetos")
    for r in arnes.metricas(con, nombre): print(" ", r)
# importancia por permutación del modelo completo, sobre una muestra de prueba del propio dataset
cols, m, *_ = modelos["gbm_casa"]
pr = con.execute("select * from td_hed_casa where es_prueba using sample reservoir(8000 rows) repeatable (1)").fetchdf()
imp = permutation_importance(m, X_de(pr, cols), pr.luf.values, scoring="neg_mean_absolute_error", n_repeats=5, random_state=1, n_jobs=4)
d = pd.DataFrame({"variable": cols, "aumento_error_ln": imp.importances_mean, "sd": imp.importances_std}).sort_values("aumento_error_ln", ascending=False)
con.execute("create or replace table tm_gbm_casa_importancia as select * from d")
print("  importancia por permutación (aumento del error absoluto medio en ln al barajar la variable):"); print(d.round(4).to_string(index=False))
log("listo")
