"""Piso de ruido del precio declarado de casas: cuánto difieren dos ventas que un modelo perfecto tasaría igual.

Dos medidas, ambas sobre el dataset de casas `td_hed_casa` (solo lectura):
  1. Gemelas: dos casas distintas de la misma villa (AH), mismo material, misma calidad, terreno y construcción dentro de ±10 %, edad
     dentro de ±5 años, vendidas en el mismo trimestre (o en trimestres contiguos). La mejor tasación posible de una es el precio de la otra.
  2. Ventas repetidas del mismo rol a menos de 12 meses (`vr_pares` del índice), que incluyen la plusvalía de esos meses (≈ 3–6 %).
Se informa la diferencia mediana |p_a / p_b − 1| por segmento y zona: ningún modelo que use solo estas variables baja de ahí.
"""
import argparse, duckdb, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); a = ap.parse_args()
pd.set_option("display.width", 200)
con = duckdb.connect(a.db, read_only=True)
def gemelas(dtq):
    return con.execute(f"""
    with c as (select id, sm1, ah, mat1, cal1, lter, lcon, edad, tq, uf, segmento, zona, manzana, predio from td_hed_casa where ah is not null)
    select a.segmento, a.zona, count(*) n_pares, count(distinct a.id) n_casas,
           round(100 * median(abs(a.uf / b.uf - 1)), 1) dif_mediana_pct, round(100 * quantile_cont(abs(a.uf / b.uf - 1), 0.75), 1) dif_p75_pct,
           round(100 * (exp(median(abs(ln(a.uf / b.uf)))) - 1), 1) dif_log_pct
    from c a join c b on a.sm1 = b.sm1 and a.ah = b.ah and a.mat1 = b.mat1 and a.cal1 = b.cal1 and a.id < b.id
         and not (a.manzana = b.manzana and a.predio = b.predio)
         and abs(a.lter - b.lter) < 0.1 and abs(a.lcon - b.lcon) < 0.1 and abs(a.edad - b.edad) <= 5 and abs(a.tq - b.tq) <= {dtq}
    group by 1, 2 order by 1, 2""").fetchdf()
print("1. Casas gemelas (misma villa, material, calidad, ±10 % terreno y construcción, ±5 años), mismo trimestre:")
print(gemelas(0).to_string(index=False))
print("   … con trimestres contiguos (más pares):")
print(gemelas(1).to_string(index=False))
print("\n1b. Gemelas (trimestres contiguos) separando primeras ventas de casas nuevas y casas usadas:")
print(con.execute("""
    with c as (select id, sm1, ah, mat1, cal1, lter, lcon, edad, tq, uf, segmento, zona, manzana, predio, es_primera_venta_nueva nueva from td_hed_casa where ah is not null)
    select a.segmento, a.zona, case when a.nueva then 'ambas nuevas' else 'ambas usadas' end tipo, count(*) n_pares, count(distinct a.id) n_casas,
           round(100 * median(abs(a.uf / b.uf - 1)), 1) dif_mediana_pct, round(100 * quantile_cont(abs(a.uf / b.uf - 1), 0.75), 1) dif_p75_pct
    from c a join c b on a.sm1 = b.sm1 and a.ah = b.ah and a.mat1 = b.mat1 and a.cal1 = b.cal1 and a.id < b.id and a.nueva = b.nueva
         and not (a.manzana = b.manzana and a.predio = b.predio)
         and abs(a.lter - b.lter) < 0.1 and abs(a.lcon - b.lcon) < 0.1 and abs(a.edad - b.edad) <= 5 and abs(a.tq - b.tq) <= 1
    group by 1, 2, 3 order by 1, 2, 3""").fetchdf().to_string(index=False))
print("\n1c. Error de cada fórmula sobre los sujetos de casas, separando nuevas y usadas (bt_resultados ∩ td_hed_casa):")
print(con.execute("""
    select r.metodo, r.zona, case when d.es_primera_venta_nueva then 'nueva' else 'usada' end tipo, count(*) n,
           round(100 * median(abs(r.est_uf / r.pagado_uf - 1)), 1) err_mediano_pct, round(100 * quantile_cont(abs(r.est_uf / r.pagado_uf - 1), 0.75), 1) err_p75_pct
    from bt_resultados r join td_hed_casa d on d.id = r.sujeto_id
    where r.metodo in ('grilla_casa', 'hed_casa', 'gbm_casa', 'gbm_casa_catastro', 'ancla_casa', 'costo_casa', 'grilla_casa_sin_av', 'gbm_casa_sin_av', 'grilla_casa_sin_av_limpio', 'gbm_casa_sin_av_limpio', 'grilla_casa_sin_av_limpio_lasso') and r.est_uf is not null and r.grupo = 'casa'
    group by 1, 2, 3 order by 1, 2, 3""").fetchdf().to_string(index=False))
print("   … segmento económico:")
print(con.execute("""
    select r.metodo, r.zona, case when d.es_primera_venta_nueva then 'nueva' else 'usada' end tipo, count(*) n,
           round(100 * median(abs(r.est_uf / r.pagado_uf - 1)), 1) err_mediano_pct
    from bt_resultados r join td_hed_casa d on d.id = r.sujeto_id
    where r.metodo in ('grilla_casa', 'hed_casa', 'gbm_casa', 'ancla_casa') and r.est_uf is not null and r.grupo = 'casa económica'
    group by 1, 2, 3 order by 1, 2, 3""").fetchdf().to_string(index=False))
print("\n2. Ventas repetidas del mismo rol (casas) a ≤ 12 meses, sin excluidas:")
print(con.execute("""
    select case when region = 'RM' then 'RM' else 'regiones' end zona, count(*) n_pares, round(median(dias)) dias_med,
           round(100 * median(abs(ratio - 1)), 1) dif_mediana_pct, round(100 * quantile_cont(abs(ratio - 1), 0.75), 1) dif_p75_pct,
           round(100 * (median(ratio) - 1), 1) plusvalia_med_pct
    from vr_pares where segmento = 'H_sin_copropiedad' and dias between 30 and 365 and excluido is null group by 1 order by 1""").fetchdf().to_string(index=False))
print("   … a ≤ 6 meses:")
print(con.execute("""
    select case when region = 'RM' then 'RM' else 'regiones' end zona, count(*) n_pares,
           round(100 * median(abs(ratio - 1)), 1) dif_mediana_pct, round(100 * quantile_cont(abs(ratio - 1), 0.75), 1) dif_p75_pct
    from vr_pares where segmento = 'H_sin_copropiedad' and dias between 30 and 183 and excluido is null group by 1 order by 1""").fetchdf().to_string(index=False))
print("\nLectura: si dos casas iguales vendidas al mismo tiempo difieren X %, el error mediano de un modelo perfecto con estas variables es ≈ X/√2.")
