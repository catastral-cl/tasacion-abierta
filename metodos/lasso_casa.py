"""Selección de variables con lasso para el precio pagado de casas (solo lectura sobre `td_hed_casa`, entrenamiento).

Objetivo: ln precio pagado (UF). Candidatas estandarizadas: ln terreno, ln construcción, edad, edad², calidad, material (dummies),
nueva/usada, tendencia (trimestre), estacionalidad, lat, lon, región (dummies) y las variables derivadas del avalúo (ln avalúo,
ln valor AH del suelo, cuota de suelo). Cuatro corridas: pool / dentro de la villa (efecto fijo AH o comuna) × con / sin avalúo.
LassoCV con 5 pliegues; se informa el camino (orden en que entran las variables), los coeficientes al alpha óptimo y al de la regla
1-SE, y el R² y el error absoluto mediano de validación. Coeficientes en desviaciones estándar de ln precio por desviación estándar
de la variable, comparables entre sí.
"""
import argparse, time, numpy as np, pandas as pd, duckdb
from sklearn.linear_model import LassoCV, lasso_path
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import KFold
ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); ap.add_argument("--muestra", type=int, default=120000); a = ap.parse_args()
t0 = time.time(); log = lambda m: print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)
pd.set_option("display.width", 220)
con = duckdb.connect(a.db, read_only=True)
tr = con.execute(f"select * from td_hed_casa where not es_prueba and lat is not null using sample reservoir({a.muestra} rows) repeatable (7)").fetchdf()
log(f"muestra de entrenamiento: {len(tr):,} casas")
nah = tr.groupby(["sm1", "ah"]).size(); tr["fe"] = [f"{s}|{h}" if nah.get((s, h), 0) >= 20 else s for s, h in zip(tr.sm1, tr.ah)]
def matriz(d, con_avaluo):
    X = pd.DataFrame({"ln_terreno": d.lter, "ln_construccion": d.lcon, "edad": d.edad / 10, "edad2": (d.edad / 10) ** 2, "calidad": d.cal1.astype(float),
                      "nueva": d.es_primera_venta_nueva.astype(float), "tendencia": d.tq / 4, "lat": d.lat, "lon": d.lon}, index=d.index)
    for m in ["B", "C", "E", "F", "G", "L"]: X[f"mat_{m}"] = (d.mat1 == m).astype(float)
    for q in range(1, 4): X[f"trim_{q}"] = ((d.tq % 4) == q).astype(float)
    for r in sorted(d.region.unique()):
        if r != "RM": X[f"reg_{r}"] = (d.region == r).astype(float)
    if con_avaluo: X["ln_avaluo"] = d.lav; X["ln_valor_ah"] = d.lah; X["cuota_suelo"] = d.sh_suelo
    return X
def correr(nombre, X, y):
    sc = StandardScaler(); Xs = sc.fit_transform(X.values); ys = (y - y.mean()) / y.std()
    cv = KFold(5, shuffle=True, random_state=1)
    m = LassoCV(cv=cv, n_alphas=60, max_iter=5000, n_jobs=5, random_state=1).fit(Xs, ys)
    mse = m.mse_path_.mean(1); se = m.mse_path_.std(1) / np.sqrt(5); i_opt = int(np.argmin(mse)); umbral = mse[i_opt] + se[i_opt]
    i_1se = int(np.where(mse <= umbral)[0].min()); alphas = m.alphas_
    # camino: alpha al que cada variable entra por primera vez
    al, coefs, _ = lasso_path(Xs, ys, alphas=alphas, max_iter=5000)
    entra = {c: (al[np.argmax(np.abs(coefs[j]) > 1e-6)] if (np.abs(coefs[j]) > 1e-6).any() else np.nan) for j, c in enumerate(X.columns)}
    from sklearn.linear_model import Lasso
    m1 = Lasso(alpha=alphas[i_1se], max_iter=5000).fit(Xs, ys)
    pred = m.predict(Xs); r2 = 1 - ((ys - pred) ** 2).sum() / ((ys - ys.mean()) ** 2).sum()
    err = np.median(np.abs(np.exp((ys - pred) * y.std()) - 1))
    d = pd.DataFrame({"variable": X.columns, "entra_en_alpha": pd.Series(entra).values, "coef_optimo": m.coef_, "coef_1se": m1.coef_}).sort_values("entra_en_alpha", ascending=False)
    d["entra_en_alpha"] = d.entra_en_alpha.round(4); d[["coef_optimo", "coef_1se"]] = d[["coef_optimo", "coef_1se"]].round(3)
    print(f"\n== {nombre}: alpha óptimo {alphas[i_opt]:.4f} ({int((m.coef_ != 0).sum())} variables), alpha 1-SE {alphas[i_1se]:.4f} ({int((m1.coef_ != 0).sum())} variables) · "
          f"R² {r2:.3f} · error abs mediano {100 * err:.1f} % · (orden de entrada: primero las de alpha mayor)")
    print(d.to_string(index=False)); return d
y = tr.luf.values
res = {}
for con_av in (True, False):
    X = matriz(tr, con_av); etiqueta = "con avalúo" if con_av else "sin avalúo"
    res[("pool", etiqueta)] = correr(f"POOL {etiqueta} (nivel entre comunas incluido)", X, y)
    Xw = X.drop(columns=[c for c in X.columns if c.startswith("reg_")]); Xw = Xw - Xw.groupby(tr.fe).transform("mean"); yw = y - pd.Series(y, index=tr.index).groupby(tr.fe).transform("mean").values
    Xw = Xw.loc[:, Xw.std() > 1e-9]
    res[("villa", etiqueta)] = correr(f"DENTRO DE LA VILLA {etiqueta} (efecto fijo AH / comuna quitado)", Xw, yw)
log("listo")
