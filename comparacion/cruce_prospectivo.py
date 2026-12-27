"""Resolución del registro prospectivo (26-12): cruza los roles tasados a ciegas (`prospectiva_registro_<fecha>.csv`: nuestra cifra,
la cifra con oferta y el precio pedido) con las escrituras F2890 posteriores a la publicación del aviso.
Solo lectura. Escribe `prospectiva_resuelto_<hoy>.csv` y el resumen por tipo: error mediano de cada cifra contra el precio de escritura.
Correr en la VPS de datos cuando llegue cada ZIP mensual del F2890: python3 cruce_prospectivo.py --registro <csv> --escrituras <duckdb>"""
import argparse, duckdb, pandas as pd, numpy as np, datetime as dt
ap = argparse.ArgumentParser(); ap.add_argument("--registro", required=True); ap.add_argument("--escrituras", required=True); ap.add_argument("--salida", default="")
a = ap.parse_args(); pd.set_option("display.width", 220)
c = duckdb.connect(); c.execute(f"attach '{a.escrituras}' as e (read_only)")
c.execute(f"create temp table r as select * from read_csv_auto('{a.registro}')")
print("escrituras cargadas hasta:", c.execute("select max(fecha) from e.escrituras where fecha <= current_date").fetchone()[0])
res = c.execute("""select r.*, x.fecha fecha_venta, x.monto_uf_norm vendido_uf
    from r left join e.escrituras x on x.comuna = r.comuna and x.manzana = r.manzana and x.predio = r.predio
      and x.fecha >= r.first_seen - interval 30 day and x.monto_uf_norm is not null
    qualify row_number() over (partition by r.comuna, r.manzana, r.predio order by x.fecha) = 1""").fetchdf()
n = int(res.vendido_uf.notna().sum()); print(f"roles del registro: {len(res)} · ya escriturados: {n}")
if n:
    v = res[res.vendido_uf.notna()].copy()
    for col, nom in [("est_uf", "tasación abierta (fórmula pura)"), ("est_con_oferta_uf", "tasación abierta con oferta"), ("precio_uf_actual", "precio pedido en el aviso")]:
        e = (v[col] / v.vendido_uf - 1).dropna()
        print(f"  {nom:36s} n={len(e):3d} · error mediano {100 * e.abs().median():5.1f} % · sesgo mediano {100 * e.median():+5.1f} %")
    for t, g in v.groupby("tipo"):
        print(f"  [{t}] n={len(g)} · fórmula {100 * (g.est_uf / g.vendido_uf - 1).abs().median():.1f} % · con oferta {100 * (g.est_con_oferta_uf / g.vendido_uf - 1).abs().median():.1f} %")
out = a.salida or f"prospectiva_resuelto_{dt.date.today()}.csv"; res.to_csv(out, index=False); print("→", out)
