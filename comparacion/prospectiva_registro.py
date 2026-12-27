#!/usr/bin/env python3
"""Arma el registro prospectivo: la tasación a ciegas de hoy (`metodos/tasar_rol.py`) más el aviso que originó cada rol
(`comparacion/prospectiva_muestra.py`). Misma forma que
`prospectiva_registro_2026-12-26.csv` (RM), para que `cruce_prospectivo.py` lo resuelva igual.
  python3 comparacion/prospectiva_registro.py --tasacion comparacion/prospectiva_tasacion_regiones_<f>.csv --muestra comparacion/prospectiva_muestra_regiones_<f>.csv --salida comparacion/prospectiva_registro_regiones_<f>.csv
"""
import argparse, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument("--tasacion", required=True); ap.add_argument("--muestra", required=True); ap.add_argument("--salida", required=True)
a = ap.parse_args()
t = pd.read_csv(a.tasacion); m = pd.read_csv(a.muestra)
k = ["comuna", "manzana", "predio"]
r = t.merge(m[k + ["aviso", "precio_uf_actual", "first_seen"]], on=k, how="left")
cols = [c for c in r.columns if c not in ("est_con_oferta_uf", "n_avisos_vecinos", "pedido_propio_uf")] + [c for c in ("est_con_oferta_uf", "n_avisos_vecinos", "pedido_propio_uf") if c in r.columns]
r = r[cols]; r.to_csv(a.salida, index=False)
ok = r.est_uf.notna() if "est_uf" in r else pd.Series(True, index=r.index)
print(f"registro: {len(r)} roles · con tasación {int(ok.sum())} · con cifra con oferta {int(r.est_con_oferta_uf.notna().sum()) if 'est_con_oferta_uf' in r else 0}")
print(r.groupby(["tipo", "zona"]).agg(n=("est_uf", "size"), tasados=("est_uf", "count"), pedido_sobre_nuestra=("precio_uf_actual", lambda s: round((s / r.loc[s.index, "est_uf"]).median(), 2))).to_string())
print("→", a.salida)
