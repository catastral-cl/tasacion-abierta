#!/usr/bin/env python3
"""Un dataset por fórmula (METODOS §0, regla del 25-12): sobre la capa de hechos (tf_ventas, tf_rol, tf_submercado) cada fórmula
arma su propia tabla `td_<formula>` con sus reglas de qué venta entra, y sus propios sujetos de prueba `td_<formula>_sujetos`.
Las reglas y el n que bota cada una quedan en `td_embudo`. Nada aquí es de otra fórmula.

  td_ancla_casa   casas: un rol por escritura, terreno y construcción conocidos, avalúo del semestre, ratio 0,4–6 (el tope 3,0 de los
                  comparables bota el 19 % de las casas reales: ratio 3–5 = casa de 1.800 UF con avalúo 490), cuota de suelo del rol.
  td_ancla_depto  departamentos: paquete chico permitido (depto + estacionamiento, ratio del conjunto), lotes fuera, ratio 0,4–4,
                  bandera nueva/usada (la mitad de las ventas 2025 son primeras ventas).
  td_costo_casa   casas de td_ancla_casa con semestre ≥ 2022S1 (cadena de reajuste de la Res. 143) y sus líneas de construcción del
                  semestre de la venta valorizadas con res143.py; suelo = valor unitario del área homogénea × terreno.
"""
import argparse, time, sys, pathlib
import duckdb
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import res143
t0 = time.time(); log = lambda m: print(f"[{time.time()-t0:7.1f}s] {m}", flush=True)
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--predios", required=True); ap.add_argument("--catastro", required=True)
ap.add_argument("--desde-prueba", default="2025-04-01"); ap.add_argument("--meses", type=int, default=36)
ap.add_argument("--por-celda", type=int, default=400); ap.add_argument("--semilla", type=int, default=20261225)
ap.add_argument("--fijar-sujetos", action="store_true", help="vuelve a sortear los sujetos del arnés fijo y los congela en td_sujetos_fijos (llave natural rol+fecha+uf); sin esto, si ya hay congelados, se reusan")
ap.add_argument("--mercado-depto", type=float, default=None, help="ídem para departamentos, sobre el ratio del conjunto vendido (p. ej. 1.5)")
ap.add_argument("--recuperar-gemelas", action="store_true", help="casas entre 1,05× y el umbral de mercado que pagan como sus gemelas vecinas de mercado (0,8–1,25 de la mediana) vuelven al universo, marcadas recuperada_gemelas")
ap.add_argument("--mercado-casa", type=float, default=None, help="universo de venta de mercado para casas: precio pagado ≥ este múltiplo del avalúo (p. ej. 1.5). Sin él, ventana 0,4–6 como antes")
a = ap.parse_args()
con = duckdb.connect(a.out)
con.execute(f"create or replace view p26 as select comuna, manzana, predio, ah_valor_unitario, dc_sup_terreno ter26, dc_avaluo_fiscal av26, nombre_comuna from read_parquet('{a.predios}')")
con.execute(f"attach '{a.catastro}' as cat (read_only)")
con.execute("create table if not exists td_embudo (formula varchar, paso int, regla varchar, n bigint, corrida timestamp default now())")
con.execute("delete from td_embudo")

# ── arnés FIJO (26-12): los sujetos se sortean una vez y se congelan por llave natural (rol, fecha, uf), porque `id` se renumera en cada
# refresco. Así las corridas son comparables entre sí. La cifra publicada sale del arnés MÓVIL (metodos/oferta_insumo.py, últimos 12 meses).
con.execute("create table if not exists td_sujetos_fijos (formula varchar, comuna int, manzana int, predio int, fecha date, uf double, fijado date)")
def sujetos(formula, tabla):
    n_f = con.execute("select count(*) from td_sujetos_fijos where formula = ?", [formula]).fetchone()[0]
    grupo = "replace (case when segmento = 'economico' then grupo || ' económica' else grupo end as grupo)"
    if a.fijar_sujetos or n_f == 0:
        con.execute(f"""create or replace table {tabla}_sujetos as select * {grupo}
            from (select *, row_number() over (partition by zona, segmento order by hash(id + {a.semilla})) rn from {tabla} where es_prueba) where rn <= {a.por_celda}""")
        con.execute("delete from td_sujetos_fijos where formula = ?", [formula])
        con.execute(f"insert into td_sujetos_fijos select '{formula}', comuna, manzana, predio, fecha, uf, current_date from {tabla}_sujetos")
        log(f"{tabla}_sujetos: sorteados y congelados {con.execute(f'select count(*) from {tabla}_sujetos').fetchone()[0]}")
    else:
        con.execute(f"""create or replace table {tabla}_sujetos as select * {grupo}, 0 rn from {tabla} t
            semi join td_sujetos_fijos f on f.formula = '{formula}' and f.comuna = t.comuna and f.manzana = t.manzana and f.predio = t.predio and f.fecha = t.fecha and f.uf = t.uf
            where t.es_prueba""")
        n = con.execute(f"select count(*) from {tabla}_sujetos").fetchone()[0]
        log(f"{tabla}_sujetos: {n} de {n_f} congelados encontrados" + ("" if n == n_f else f" ⚠️ faltan {n_f - n} (ya no cumplen las reglas del dataset)"))
def embudo(formula, pasos):
    for i, (regla, sql) in enumerate(pasos):
        n = con.execute(f"select count(*) from ({sql})").fetchone()[0]
        con.execute("insert into td_embudo (formula, paso, regla, n) values (?,?,?,?)", [formula, i, regla, n])
        log(f"  {formula} · {regla}: {n:,}")
ini = f"date '{a.desde_prueba}' - interval '{a.meses} months'"
def segmentar(T):
    """Clave del modelo por segmento: la vivienda económica se tasa por su villa (AH × tipo, sm2) cuando el AH junta ≥ 30 ventas
    de entrenamiento del segmento; si no, por comuna × tipo. La general, por comuna × tipo. Región también lleva el segmento."""
    con.execute(f"""alter table {T} add column sm_modelo varchar; alter table {T} add column reg_modelo varchar""")
    con.execute(f"""update {T} set reg_modelo = region || '|' || segmento""")
    con.execute(f"""with ok as (select sm2 from {T} where segmento = 'economico' and not es_prueba and sm2 is not null group by 1 having count(*) >= 30)
    update {T} set sm_modelo = segmento || '|' || case when segmento = 'economico' and sm2 in (select sm2 from ok) then sm2 else sm1 end""")
    log(f"  {T}: segmentos {con.execute(f'select segmento, count(*), count(distinct sm_modelo) from {T} group by 1').fetchall()}")

# ── casas ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
base_casa = f"""select v.*, r.region, case when r.region = 'RM' then 'RM' else 'regiones' end zona, s.sm1, s.sm2, p.nombre_comuna,
       p.ah_valor_unitario, least(0.95, greatest(0.05, p.ah_valor_unitario * p.ter26 / nullif(p.av26, 0))) sh_suelo
from tf_ventas v join tf_rol r using (comuna, manzana, predio) join tf_submercado s using (comuna, manzana, predio) left join p26 p using (comuna, manzana, predio)
where r.tipo = 'casa' and v.fecha >= {ini}"""
reglas_casa = [
    ("ventas de casas en la ventana", base_casa),
    ("un rol por escritura (sin paquetes ni lotes)", base_casa + " and v.n_roles_mismo_monto = 1"),
    ("con avalúo del semestre o del primero enrolado", base_casa + " and v.n_roles_mismo_monto = 1 and v.av_uf > 0"),
    ("terreno y construcción conocidos en el semestre", base_casa + " and v.n_roles_mismo_monto = 1 and v.av_uf > 0 and v.ter > 0 and v.con > 0"),
    ("ratio venta/avalúo entre 0,4 y 6 (fuera: valor nominal o error)", base_casa + " and v.n_roles_mismo_monto = 1 and v.av_uf > 0 and v.ter > 0 and v.con > 0 and v.ratio_av between 0.4 and 6"),
    ("cuota de suelo del rol conocida (área homogénea)", base_casa + " and v.n_roles_mismo_monto = 1 and v.av_uf > 0 and v.ter > 0 and v.con > 0 and v.ratio_av between 0.4 and 6 and p.ah_valor_unitario > 0 and p.av26 > 0"),
    ("precio no declarado al avalúo fiscal (|ratio − 1| ≥ 5 %: el 12 % de las casas se escritura al avalúo, no es precio de mercado)", base_casa + " and v.n_roles_mismo_monto = 1 and v.av_uf > 0 and v.ter > 0 and v.con > 0 and v.ratio_av between 0.4 and 6 and p.ah_valor_unitario > 0 and p.av26 > 0 and abs(v.ratio_av - 1) >= 0.05"),
    ]
if a.mercado_casa:
    B = base_casa + " and v.n_roles_mismo_monto = 1 and v.av_uf > 0 and v.ter > 0 and v.con > 0 and v.ratio_av between 0.4 and 6 and p.ah_valor_unitario > 0 and p.av26 > 0 and abs(v.ratio_av - 1) >= 0.05"
    reglas_casa += [
        ("venta de mercado: precio ≥ 1× avalúo (bajo el avalúo = herencia, adjudicación, venta parcial o precio pactado: el error de la grilla ahí es 160 %)", B + " and v.ratio_av >= 1"),
        (f"venta de mercado: precio ≥ {a.mercado_casa}× avalúo (entre 1× y {a.mercado_casa}× las gemelas difieren 49 %, contra 16 % sobre {a.mercado_casa}×)", B + f" and v.ratio_av >= {a.mercado_casa}"),
    ]
    if a.recuperar_gemelas:
        # «paga como las iguales»: una venta entre 1,05× y el umbral vuelve al universo si su precio está en 0,8–1,25 de la mediana (traída a la
        # fecha con el índice regional) de ≥ 3 gemelas VENDIDAS A MERCADO a ≤ 300 m: mismo material y calidad, ±10 % terreno y construcción,
        # ±5 años, ±36 meses. Diagnóstico del 26-12 (docs/DIAGNOSTICO_PRB_UNIVERSO_2026-12-26.md): el corte botaba un 17 % de ventas de mercado.
        import numpy as np
        from scipy.spatial import cKDTree
        q = con.execute(f"""select v.id, v.uf, v.ter, v.con, split_part(v.material, '|', 1) mat1, try_cast(split_part(v.calidad, '|', 1) as int) cal1,
                   least(v.edad_en_venta, 100) edad, (year(v.fecha) - 2018) * 4 + quarter(v.fecha) - 1 tq, r.region, r.lat, r.lon, v.ratio_av >= {a.mercado_casa} es_mercado
            from (select id from ({B} and v.ratio_av >= 1.05 and r.ubicacion_verificable and r.lat is not null and r.lon is not null) x) ids
            join tf_ventas v on v.id = ids.id join tf_rol r on r.comuna = v.comuna and r.manzana = v.manzana and r.predio = v.predio""").fetchdf()
        idx = {(r[0], r[1]): r[2] for r in con.execute("select geo, t, indice from vr_indice where nivel = 'region' and segmento = 'H_sin_copropiedad' and confiable").fetchall()}
        nidx = {r[0]: r[1] for r in con.execute("select t, indice from vr_indice where nivel = 'nacional' and segmento = 'H_sin_copropiedad' and confiable").fetchall()}
        ind = np.array([idx.get((r, t)) or nidx.get(t) or 100.0 for r, t in zip(q.region, q.tq)])
        la, lo = np.radians(q.lat.values), np.radians(q.lon.values)
        P = np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * 6371000.0
        mk = q.es_mercado.values.astype(bool); tree = cKDTree(P[mk]); Pm = np.where(mk)[0]
        luf = np.log(q.uf.values); lcon = np.log(q.con.values); lter = np.log(q.ter.values); edad = q.edad.values.astype(float)
        mat = q.mat1.values; cal = q.cal1.values; tq = q.tq.values
        cand = np.where(~mk)[0]; rec = []
        for i, vs in zip(cand, tree.query_ball_point(P[cand], r=300.0)):
            v = Pm[np.array(vs, int)] if vs else np.array([], int)
            if len(v) == 0: continue
            m = (mat[v] == mat[i]) & (cal[v] == cal[i]) & (np.abs(lcon[v] - lcon[i]) <= 0.1) & (np.abs(lter[v] - lter[i]) <= 0.1) & (np.abs(edad[v] - edad[i]) <= 5) & (np.abs(tq[v] - tq[i]) <= 12)
            v = v[m]
            if len(v) < 3: continue
            rel = np.exp(luf[i] - np.median(luf[v] + np.log(ind[i] / ind[v])))
            if 0.8 <= rel <= 1.25: rec.append((int(q.id.values[i]), float(rel), int(len(v))))
        con.execute("create or replace table td_casa_recuperada (id bigint, rel_gemelas double, n_gemelas int)")
        if rec: con.executemany("insert into td_casa_recuperada values (?,?,?)", rec)
        log(f"  recuperación por gemelas: {len(cand):,} candidatas entre 1,05× y {a.mercado_casa}× · {len(rec):,} pagan como sus gemelas de mercado (0,8–1,25) y vuelven al universo")
        reglas_casa.append((f"+ recuperadas: entre 1,05× y {a.mercado_casa}× pero pagan como ≥ 3 gemelas vecinas de mercado (0,8–1,25 de su mediana a ≤ 300 m)",
                            B + f" and (v.ratio_av >= {a.mercado_casa} or v.id in (select id from td_casa_recuperada))"))
    else:
        con.execute("create or replace table td_casa_recuperada (id bigint, rel_gemelas double, n_gemelas int)")
embudo("ancla_casa", reglas_casa)
con.execute(f"""create or replace table td_ancla_casa as
select id, comuna, manzana, predio, fecha, periodo_venta, periodo_av, av_origen, uf, uf_dia, av_uf, ln(av_uf) lav, ln(uf / av_uf) lr, sh_suelo, ter, con, anio,
       material, calidad, edad_en_venta, es_primera_venta_nueva, region, zona, sm1, sm2, nombre_comuna, ah_valor_unitario, 'casa' grupo,
       case when av_uf < 700 then 'economico' else 'general' end segmento,
       fecha >= date '{a.desde_prueba}' es_prueba, id in (select id from td_casa_recuperada) recuperada_gemelas
from ({reglas_casa[-1][1]})""")
segmentar("td_ancla_casa")
sujetos("ancla_casa", "td_ancla_casa")
log(f"td_ancla_casa: {con.execute('select count(*), sum(es_prueba::int) from td_ancla_casa').fetchone()} · sujetos {con.execute('select zona, count(*) from td_ancla_casa_sujetos group by 1').fetchall()}")

# ── departamentos ──────────────────────────────────────────────────────────────────────────────────────────────────────
base_dep = f"""select v.*, r.region, case when r.region = 'RM' then 'RM' else 'regiones' end zona, s.sm1, s.sm2, s.sm3, p.nombre_comuna
from tf_ventas v join tf_rol r using (comuna, manzana, predio) join tf_submercado s using (comuna, manzana, predio) left join p26 p using (comuna, manzana, predio)
where r.tipo = 'depto' and v.fecha >= {ini}"""
reglas_dep = [
    ("ventas de departamentos en la ventana", base_dep),
    ("sin lotes de proyecto ni transferencias masivas (> 3 roles al mismo precio)", base_dep + " and not v.es_lote_proyecto"),
    ("con avalúo del conjunto vendido (depto solo o depto + estacionamiento/bodega)", base_dep + " and not v.es_lote_proyecto and v.ratio_av_paq is not null"),
    ("construcción conocida en el semestre", base_dep + " and not v.es_lote_proyecto and v.ratio_av_paq is not null and v.con > 0"),
    ("ratio venta/avalúo del conjunto entre 0,4 y 4", base_dep + " and not v.es_lote_proyecto and v.ratio_av_paq is not null and v.con > 0 and v.ratio_av_paq between 0.4 and 4"),
    ("precio no declarado al avalúo fiscal (|ratio − 1| ≥ 5 %)", base_dep + " and not v.es_lote_proyecto and v.ratio_av_paq is not null and v.con > 0 and v.ratio_av_paq between 0.4 and 4 and abs(v.ratio_av_paq - 1) >= 0.05"),
]
if a.mercado_depto:
    BD = base_dep + " and not v.es_lote_proyecto and v.ratio_av_paq is not null and v.con > 0 and v.ratio_av_paq between 0.4 and 4 and abs(v.ratio_av_paq - 1) >= 0.05"
    reglas_dep += [
        ("venta de mercado: precio ≥ 1× avalúo del conjunto (bajo el avalúo el error del ancla es 140 %)", BD + " and v.ratio_av_paq >= 1"),
        (f"venta de mercado: precio ≥ {a.mercado_depto}× avalúo del conjunto (entre 1× y {a.mercado_depto}× el error es 31–36 %, sobre {a.mercado_depto}× 12–14 %)", BD + f" and v.ratio_av_paq >= {a.mercado_depto}"),
    ]
embudo("ancla_depto", reglas_dep)
con.execute(f"""create or replace table td_ancla_depto as
select id, comuna, manzana, predio, fecha, periodo_venta, periodo_av, av_origen, uf, uf_dia, uf / ratio_av_paq av_uf, ln(uf / ratio_av_paq) lav, ln(ratio_av_paq) lr,
       es_paquete_chico, coalesce(paq_con, con) con, anio, material, calidad, edad_en_venta, coalesce(es_primera_venta_nueva, false) es_primera_venta_nueva,
       region, zona, sm1, sm2, sm3, nombre_comuna, 'departamento' grupo, case when uf / ratio_av_paq < 800 then 'economico' else 'general' end segmento,
       fecha >= date '{a.desde_prueba}' es_prueba
from ({reglas_dep[-1][1]})""")
segmentar("td_ancla_depto")
sujetos("ancla_depto", "td_ancla_depto")
log(f"td_ancla_depto: {con.execute('select count(*), sum(es_prueba::int), sum(es_primera_venta_nueva::int) from td_ancla_depto').fetchone()} · sujetos {con.execute('select zona, count(*) from td_ancla_depto_sujetos group by 1').fetchall()}")

# ── costo de casas: líneas del semestre de la venta valorizadas con la Res. 143 ────────────────────────────────────────
reglas_costo = [
    ("casas de td_ancla_casa", "select * from td_ancla_casa"),
    ("semestre del avalúo ≥ 2022S1 (cadena de reajuste de la Res. 143)", "select * from td_ancla_casa where periodo_av >= '2022S1'"),
]
embudo("costo_casa", reglas_costo)
con.execute("""create or replace table td_costo_lineas as
select c.id, l.correlativo, l.material, l.calidad, l.anio_construccion, l.sup_construida, l.condicion_especial, c.periodo_av, c.nombre_comuna
from (select * from td_ancla_casa where periodo_av >= '2022S1') c
join cat.lineas l on l.periodo = c.periodo_av and l.comuna = c.comuna and l.manzana = c.manzana and l.predio = c.predio""")
filas = con.execute("select id, material, calidad, anio_construccion, sup_construida, condicion_especial, periodo_av, nombre_comuna from td_costo_lineas").fetchall()
val = {}
for id_, mat, cal, anio, sup, cond, per, nom in filas:
    v = res143.valor_linea_clp(mat, cal, anio, sup, cond, per, nom)
    d = val.setdefault(id_, [0.0, 0, 0]); d[2] += 1
    if v is None: d[1] += 1
    else: d[0] += v
con.execute("create or replace table td_costo_valor (id bigint, const_clp double, lineas_omitidas int, lineas int)")
con.executemany("insert into td_costo_valor values (?,?,?,?)", [[k, *v] for k, v in val.items()])
con.execute("""create or replace table td_costo_casa as
select c.*, x.const_clp, x.lineas, x.lineas_omitidas, x.const_clp / c.uf_dia const_uf,
       c.ah_valor_unitario * c.ter / (select 1.0) suelo26_clp,
       c.ah_valor_unitario * c.ter / c.uf_dia suelo_uf_26
from td_ancla_casa c join td_costo_valor x using (id) where c.periodo_av >= '2022S1' and x.const_clp > 0""")
# el valor unitario del AH es de 2026S2: se lleva al semestre de la venta con la misma cadena de reajuste (en Python por claridad)
rea = {per: res143.reajuste_vuc(per) / res143.reajuste_vuc("2026S2") for per in [r[0] for r in con.execute("select distinct periodo_av from td_costo_casa").fetchall()]}
con.execute("create or replace table td_costo_rea (periodo_av varchar, f double)"); con.executemany("insert into td_costo_rea values (?,?)", list(rea.items()))
con.execute("""create or replace table td_costo_casa as
select c.* exclude (suelo26_clp, suelo_uf_26), c.suelo_uf_26 * r.f suelo_uf, (c.const_clp + c.ah_valor_unitario * c.ter * r.f) / (c.av_uf * c.uf_dia) paridad
from td_costo_casa c join td_costo_rea r using (periodo_av)""")
con.execute("insert into td_embudo (formula, paso, regla, n) select 'costo_casa', 2, 'con líneas de construcción valuables en ese semestre', count(*) from td_costo_casa")
sujetos("costo_casa", "td_costo_casa")
log(f"td_costo_casa: {con.execute('select count(*), sum(es_prueba::int), round(median(paridad),3), round(quantile_cont(paridad,0.1),3), round(quantile_cont(paridad,0.9),3) from td_costo_casa').fetchone()} (n, prueba, paridad suelo+construcción vs avalúo: mediana, p10, p90)")
log(f"  líneas omitidas: {con.execute('select sum(lineas_omitidas), sum(lineas) from td_costo_casa').fetchone()}")

# ── hedónico y grilla de casas: atributos separados + ubicación + villa (AH) para efectos fijos ────────────────────────
reglas_hed = [
    ("casas de td_ancla_casa (mismas reglas de mercado)", "select * from td_ancla_casa"),
    ("ubicación verificable (polígono propio, no punto imputado)", "select t.* from td_ancla_casa t join tf_rol r using (comuna, manzana, predio) where r.ubicacion_verificable"),
    ("material y calidad de la línea dominante legibles", "select t.* from td_ancla_casa t join tf_rol r using (comuna, manzana, predio) where r.ubicacion_verificable and try_cast(split_part(t.calidad, '|', 1) as int) between 1 and 5 and split_part(t.material, '|', 1) in ('A','B','C','E','F','G','L')"),
]
embudo("hed_casa", reglas_hed)
con.execute(f"""create or replace table td_hed_casa as
select t.*, r.lat, r.lon, r.ah, split_part(t.material, '|', 1) mat1, try_cast(split_part(t.calidad, '|', 1) as int) cal1,
       ln(t.ter) lter, ln(t.con) lcon, ln(t.uf) luf, ln(t.ah_valor_unitario) lah, least(t.edad_en_venta, 100) edad,
       (year(t.fecha) - 2018) * 4 + quarter(t.fecha) - 1 tq
from ({reglas_hed[-1][1]}) t join tf_rol r using (comuna, manzana, predio)""")
sujetos("hed_casa", "td_hed_casa")
log(f"td_hed_casa: {con.execute('select count(*), sum(es_prueba::int), count(distinct ah) from td_hed_casa').fetchone()} (n, prueba, AH distintos)")
con.execute("detach cat"); log("listo")
