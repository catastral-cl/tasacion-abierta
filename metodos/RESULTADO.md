# Insumos comunes y primera tasación: el ancla fiscal (25-12-2026)

Primer bloque del orden de `docs/METODOS.md` §7. Todo corre en la VPS de datos sobre `tasacion.duckdb`; ninguna base existente se toca.
Los scripts reciben todas las rutas por argumento.

## Insumos (`insumos.py`, 60 s)

| Tabla | Qué es | Medido |
|---|---|---|
| `tf_rol` | un registro por rol con ficha SII: tipo (casa / depto / sitio / otros), región, copropiedad y bien común, ubicación verificable | 9.665.316 roles |
| `tf_uf_dia` | UF del día: mediana de pesos / UF por fecha en las escrituras que traen ambos montos, guarda 20.000–60.000, `ASOF` sobre un calendario | 3.012 días, 26.797 → 43.675 CLP/UF |
| `tf_ventas` | las compraventas F2890 2018→2026-03 con monto en UF, deduplicadas, con el avalúo **del semestre de la venta** (o del primer semestre en que el rol aparece), atributos del rol en ese semestre, banderas de paquete chico, lote, primera venta nueva, y el ratio del paquete completo | 2.771.077 ventas: 1.685.124 con avalúo del semestre, 1.057.992 con el primero enrolado, 27.961 sin avalúo |
| `tf_paquetes` | los grupos de 2–3 roles vendidos juntos (misma comuna, fecha y UF): avalúo y superficies sumados | 147.530 grupos: 9.959 con una vivienda, 45.612 con dos o más, 90.788 sin vivienda |
| `tf_submercado` | tres niveles por rol: comuna × tipo (sm1), área homogénea SII × tipo si tiene ≥ 200 ventas en 36 meses (sm2), edificio para deptos (sm3) | 1.275 sm1, 586 sm2, 34.633 sm3 |
| `tf_embudo` | por comuna × tipo (casa / depto, ventas desde 2019): cuántas ventas quedan fuera por cada regla y el % usable | abajo |

**Embudo.** Departamentos: 77,9 % de las ventas usables (lotes 12,6 %, ratio > 3 6,5 %, ratio < 0,6 3,3 %). Casas: 61,2 % (lotes
11,6 %, **ratio > 3: 19,1 %**, ratio < 0,6: 10,8 %). 319 celdas comuna × tipo con ≥ 200 ventas quedan bajo el 70 % usable; las peores
son comunas donde casi toda la venta de departamentos es vivienda social transferida a valor nominal (Santa Juana: 275 de 284 a 53–89 UF).
La regla del diseño («una regla que bota más del 30 % de las ventas de una comuna se revisa») se dispara en casas por el tope del ratio:
hay que medir con una ventana ancha antes de dar por buenos los resultados de casas (abajo).

## Ancla fiscal (`ancla_fiscal.py`, 10 s; METODOS §1)

Fórmula: `ln(venta / avalúo) = a + b · (ln avalúo − media del submercado)`, ajuste de Huber por submercado sm1 con encogimiento de `b`
hacia la pendiente de su región × tipo (`k = n / (n + 100)`); con menos de 30 ventas se usa directamente la pendiente regional. Entrena
con las ventas de 36 meses anteriores al periodo de prueba (2022-04 → 2025-03): 380.216 ventas de casas y departamentos con ratio del
paquete entre 0,6 y 3,0, sin lotes. Resultado: 494 submercados (434 con pendiente propia, 60 con la regional).

| Parámetro | Casas | Departamentos |
|---|---|---|
| Ratio mediano venta / avalúo (RM) | 1,69 | 1,82 |
| Ratio mediano por región | 1,44 (Coquimbo) → 1,75 (Los Lagos) | 1,58 (Maule) → 2,04 (Los Ríos) |
| Pendiente `b` mediana (p10 – p90) | −0,033 (−0,109 – 0,039) | **−0,206** (−0,475 – −0,030) |
| Pendiente regional | RM −0,067; regiones +0,01 a +0,03 | RM −0,236; Biobío −0,193; Valparaíso −0,151 |

Lectura: en departamentos el ratio cae con el avalúo (un depto con el doble de avalúo vende a un 13 % menos de ratio), así que la
corrección por tramo importa; en casas la pendiente es casi nula salvo en la RM.

**Verificaciones del diseño.** Ratio mediano estable por semestre: 1,73–1,81 entre 2022S1 y 2025S1. PRD dentro de 0,98–1,03 en los 248
submercados con n ≥ 200 (en la muestra de entrenamiento; fuera de muestra ver la tabla). **Ratio nueva / usada: mediana 1,108 entre
submercados, y 154 de 235 superan el 10 %** → la verificación del diseño falla: la primera venta de una unidad nueva paga un 11 % más
por unidad de avalúo que una usada. Corrección pendiente: término `es_primera_venta_nueva` en el ancla.

## En el arnés (1.600 sujetos, los mismos de la línea base)

| Celda | Tasación | Error mediano | Error p75 | Pagado dentro de p10–p90 | COD | PRD |
|---|---|---|---|---|---|---|
| Casa RM | ancla con corrección | 27,1 % | 62,2 % | 80 % | 37,5 | 1,11 |
| | ancla sin corrección (mediana del submercado) | 27,3 % | 59,1 % | 80 % | 38,2 | 1,10 |
| | fiscal de la línea base (mediana de la comuna) | 28,1 % | 57,4 % | 50 % (p25–p75) | 38,1 | 1,09 |
| Casa regiones | ancla con corrección | 32,0 % | 52,0 % | 76 % | 40,2 | 1,13 |
| | ancla sin corrección | 32,7 % | 52,6 % | 75 % | 40,5 | 1,12 |
| | fiscal de la línea base | 31,9 % | 57,1 % | 40 % | 40,8 | 1,13 |
| Depto RM | **ancla con corrección** | **18,6 %** | 29,8 % | 78 % | 27,3 | 1,10 |
| | ancla sin corrección | 20,4 % | 31,9 % | 77 % | 27,1 | 1,07 |
| | fiscal de la línea base | 20,2 % | 32,4 % | 46 % | 27,4 | 1,06 |
| Depto regiones | **ancla con corrección** | **18,9 %** | 32,9 % | 78 % | 27,2 | 1,12 |
| | ancla sin corrección | 20,9 % | 34,5 % | 79 % | 28,1 | 1,08 |
| | fiscal de la línea base | 21,4 % | 34,5 % | 44 % | 28,6 | 1,08 |

Cobertura 100 % en las cuatro celdas (toda vivienda con avalúo tiene ancla).

## Undécima corrida: recuperación por gemelas en el universo de casas (26-12)

`datasets.py --recuperar-gemelas`: una casa vendida entre 1,05× y 1,5× el avalúo vuelve al universo si pagó entre 0,8 y 1,25 de la mediana
(traída a la fecha) de ≥ 3 gemelas vecinas vendidas a mercado (≤ 300 m, mismo material y calidad, ±10 % terreno y construcción, ±5 años,
±36 meses). Sale del diagnóstico del 26-12 (`docs/DIAGNOSTICO_PRB_UNIVERSO_2026-12-26.md`): el corte 1,5× botaba un 17 % de ventas que
parecían de mercado.

| | 10.ª corrida | 11.ª (con recuperadas) |
|---|---|---|
| Universo casas | 177.486 | **179.247** (+1.761, +1,0 %; 45.539 candidatas, 3,9 % pasan) |
| Grilla casa RM / regiones (error mediano · COD) | 12,2 · 16,1 / 11,9 · 17,7 | 12,3 · 16,1 / 12,1 · 17,8 |
| Grilla económica RM / regiones | 14,4 · 21,2 / 19,8 · 28,0 | 14,4 · 21,2 / 19,8 · 28,0 |
| Ancla casa RM / regiones | 13,2 · 15,4 / 16,2 · 19,2 | 13,1 · 15,4 / 16,2 · 19,2 |
| GBM casa RM / regiones | 11,6 · 14,4 / 14,7 · 20,8 | 11,5 · 16,9 / 14,7 · 20,8 |

Resultado: **neutro**. Con gemelas de mercado exigidas (no cualquier vecina, como en el diagnóstico) solo pasa el 3,9 % de las candidatas,
el universo crece 1 % y ningún error se mueve más de 0,2 puntos. Las 1.761 recuperadas son 1.324 generales de regiones, 307 generales de
la RM y 130 económicas. Se deja activada (regla transparente, no daña) pero no es la palanca: el 17 % «perdido» del diagnóstico se
medía contra gemelas de cualquier tipo; contra gemelas de mercado, la mayoría no tiene 3 a 300 m.

## Duodécima corrida: corrección de regresividad en departamentos (26-12)

`metodos/regresividad_depto.py`, paso 3 del plan tras la literatura. Solo deptos, porque el diagnóstico mostró que en casas de la RM el
sesgo era artefacto. Insumo nuevo: **precio interpolado del vecindario** (P_int): mediana del UF/m² de las otras ventas de mercado del
mismo edificio (≥ 3; si no, deptos a ≤ 300 m, ≥ 5), traída a la fecha con el índice; 96 % de cobertura; en los sujetos solo ventas
anteriores. Correlación con el precio pagado 0,967 (el avalúo: 0,947).

Variantes sobre el mismo ancla ln r = a + b·(ln Av − m) + c·nueva:
- **Penalización** (Cook County): Σ residuo² + λ·(proyección del residuo sobre ln P_int)², pesos Huber; λ → ∞ es variable instrumental.
  La pendiente regional b del económico RM pasa de −0,32 (λ=0) a −0,13 (λ=3) y −0,06 (λ=30).
- **Tramos** (NYC): tercil de ln(P_int/m²) dentro de región × segmento; (a, b, c) por submercado × tramo.
- **Las dos juntas**: tramos con λ = 30.

PRB medido contra otra venta del mismo rol (el proxy independiente del diagnóstico; n = 123 RM eco, 54 regiones eco, 32–36 general):

| Celda | Variante | Error mediano | COD | PRB vs precio | **PRB vs otra venta** |
|---|---|---|---|---|---|
| Depto económico RM | ancla (base) | 11,7 | 15,0 | −0,22 | **−0,16** |
| | penalización λ=3 / λ=30 | 12,6 / 13,5 | 15,8 / 16,5 | −0,19 / −0,17 | −0,12 / −0,10 |
| | tramos | **11,5** | **14,9** | −0,22 | −0,17 |
| | tramos + λ=30 | 12,6 | 16,7 | −0,19 | **−0,09** |
| Depto económico regiones | ancla (base) | 16,5 | 18,3 | −0,20 | **−0,11** |
| | penalización λ=3 / λ=30 | 17,4 / 16,7 | 19,3 / 20,0 | −0,15 / −0,13 | −0,05 / **−0,03** |
| | tramos | **14,9** | **17,6** | −0,18 | −0,10 |
| | tramos + λ=30 | 16,2 | 19,1 | −0,14 | **−0,05** |
| Depto general RM | ancla (base) | 14,1 | 15,1 | −0,05 | −0,01 |
| | tramos | **12,1** | **14,3** | −0,06 | −0,03 |
| Depto general regiones | ancla (base) | 11,7 | 14,1 | −0,12 | −0,09 |
| | tramos | **11,0** | **13,2** | −0,11 | −0,09 |
| | tramos + λ=30 | 11,5 | 13,7 | −0,06 | −0,07 |

Lectura:
1. **Los tramos por precio interpolado mejoran la precisión en las cuatro celdas** (RM general 14,1 → 12,1; regiones económico 16,5 → 14,9)
   y no tocan el sesgo. Es información nueva (el nivel de precio del edificio) entrando por una vía transparente: un juego de coeficientes
   por tercil.
2. **La penalización compra equidad con precisión**, como reporta Cook County: en el económico de regiones lleva el PRB real de −0,11 a
   −0,03 (pasa IAAO) con el error casi igual; en el económico de la RM lo baja de −0,16 a −0,10 pero cuesta 1,8 puntos de error.
3. **Juntas** quedan en el medio: económico regiones −0,05 con error 16,2 (mejor que la base en los dos ejes); económico RM −0,09 con
   error 12,6 (0,9 puntos peor que la base). Con n = 123 el intervalo del PRB es ±0,10: −0,09 no se distingue de −0,16 ni de 0.
4. En general RM y regiones no había sesgo real; ahí solo aplican los tramos.

**Decisión de Cris (26-12): tramos en todas las celdas + penalización λ=30 solo en el económico de regiones.** Es el método
`ancla_depto_pub` (`tm_ancla_depto_publicado` guarda la regla): RM general 12,1 % / COD 14,3 / PRB real −0,03; regiones general
11,0 % / 13,2 / −0,09; RM económico 11,5 % / 14,9 / −0,17 (queda el sesgo, se declara); regiones económico 16,2 % / 19,1 / −0,05.

## Decimotercera corrida: el rango de la grilla, calibrado (26-12)

Hallazgo: el rango que publicaba la grilla era el p25–p75 de los precios ajustados de los vecinos. Cubre el 50 % por construcción y en el
arnés cubría el 46–48 % del pagado: respondía «cuánto varían los vecinos», no «dónde está el valor». El ancla, con cuantiles 10/90 de
sus residuos, cubría el 72–84 %.

Arreglo (`sin_avaluo.py --calibrar-rango`, METODOS §3): **predicción conforme escalada**. Se tasan 10.000 ventas del último año de
entrenamiento (2.500 por celda, solo con ventas anteriores), se toma el residuo ln(pagado / estimación) dividido por la dispersión de los
comparables de ese caso (ln hi − ln lo, piso 0,05) y se guardan sus cuantiles 10 y 90 por zona × segmento (`tm_grilla_casa_rango_limpio_lasso`).
El rango de cada tasación es estimación × exp(cuantil × su propia dispersión): angosto donde los vecinos coinciden, ancho donde no.
Se midió también el rango fijo (cuantiles 10/90 del residuo sin escalar). La estimación puntual no cambia.

| Celda | Rango | Pagado dentro | Bajo el rango / sobre | Ancho hi/lo mediano (p10–p90) |
|---|---|---|---|---|
| Casa RM | vecinos p25–p75 (antes) | 47,6 % | | |
| | fijo p10–p90 | 76,0 % | 14 / 10 | 1,62 |
| | **escalado** | **79,3 %** | 12,5 / 8,2 | 1,61 (1,29–2,32) |
| Casa regiones | antes / fijo / **escalado** | 45,3 / 79,6 / **74,6 %** | 13,3 / 12,2 | 1,59 (1,17–2,75) |
| Casa económica RM | antes / fijo / **escalado** | 46,5 / 81,6 / **76,5 %** | 13,0 / 10,5 | 1,88 (1,43–2,59) |
| Casa económica regiones | antes / fijo / **escalado** | 41,5 / 79,2 / **79,8 %** | 10,0 / 10,2 | 2,24 (1,50–4,41) |

Lectura: las dos versiones calibradas cubren 75–82 % (nominal 80); la escalada es algo más angosta en mediana y, sobre todo, distinta por
caso (en la RM va de ±13 % a ±50 %), que es lo que la ficha necesita. El costo es la verdad del método: con 12 % de error mediano, un
rango honesto al 80 % es de ±20–25 % alrededor del valor. La casa de Maipú pasa de 2.657–3.162 (fallaba) a **2.306–3.341** (contiene
los 3.305 pagados). Los cuantiles son asimétricos (q10 −0,41, q90 +0,29 en ln, RM económico): la grilla se equivoca más por arriba que
por abajo, consistente con el ratio mediano 1,05.

## Qué dice

1. **La corrección por tramo mejora 1,6–2,5 puntos en departamentos** (donde `b` es −0,2) y nada en casas (donde `b` ≈ 0). Es lo que
   los coeficientes anticipaban: la corrección se aplica donde los datos la piden.
2. **El rango está calibrado**: 76–80 % de los pagos caen dentro del p10–p90 (el objetivo es 80 %). Es la primera tasación de la casa con
   un rango que dice lo que promete.
3. **Contra la vara** (error < 20 %, COD < 25): departamentos pasan el error (18,6–18,9 %) y no el COD (27); casas no pasan ninguna
   (27–32 %, COD 37–40). El ancla es el piso que el diseño pedía, no la tasación final.
4. **El PRD fuera de muestra no baja con la corrección** (1,10–1,13). Con COD de 27–40 el PRD se sesga hacia arriba por el ruido del
   precio (IAAO), así que no mide la regresividad del modelo; la verificación pasa a usar el PRB por submercado.
5. **Dos correcciones antes del hedónico:** (a) término nueva / usada en el ancla (ratio 1,108); (b) repetir la medición de casas con
   una ventana de ratio ancha (0,4–5,0) en sujetos y entrenamiento, porque el tope 3,0 bota el 19 % de las ventas de casas y la cifra
   actual es optimista.

## Dónde está

`tasacion.duckdb` en la VPS de datos: `tf_*` (insumos), `tf_ancla_train`, `tm_ancla` (parámetros por submercado, publicables),
`tm_ancla_diag`, y en el arnés `bt_resultados` / `bt_metricas` con los métodos `ancla` y `ancla_sin_correccion`. Respaldo previo a la
corrida: `tasacion.bak-<fecha>.duckdb` junto a la base.

---

# Segunda corrida (25-12, noche): un dataset por fórmula, casas con fórmula propia

Regla de Cris del 25-12: **no hay dataset compartido** (cada fórmula arma el suyo, con sus propios sujetos de prueba) y **casas y
departamentos no comparten fórmula**. Lo anterior medía a todas las fórmulas sobre los 1.600 sujetos elegidos con las reglas de los
comparables (ratio 0,6–3,0), que botan el 19 % de las casas reales. Desde aquí cada celda se mide sobre sus propios sujetos
(`metodos/datasets.py`, METODOS §0); las cifras de casas **no son comparables** con las de la primera corrida: el universo es más ancho.

## Embudos (36 meses de entrenamiento + 12 de prueba, ventas desde 2022-04)

| Dataset | Entran | Regla que más bota | Quedan | Sujetos |
|---|---|---|---|---|
| `td_ancla_casa` | 344.341 casas | un rol por escritura −61.369; ratio fuera de 0,4–6 −22.455; sin terreno o construcción −13.935 | 245.611 (71 %) | 400 RM + 400 regiones |
| `td_ancla_depto` | 352.269 deptos | lotes y transferencias masivas −53.081; ratio fuera de 0,4–4 −7.808 | 291.048 (83 %), **156.718 primeras ventas (54 %)** | 400 + 400 |
| `td_costo_casa` | 245.611 | líneas de construcción del semestre: 387.065 líneas, 4 no valuables | 245.611 | 400 + 400 |

## Resultados por celda (error = |estimación / pagado − 1|; rango p10–p90; PRB < −0,05 = regresivo)

| Celda | Tasación | Error mediano | Error p75 | Dentro del rango | COD | PRD | PRB |
|---|---|---|---|---|---|---|---|
| Depto RM | **ancla con ln(avalúo) + nueva/usada** | **16,4 %** | 29,8 % | 78 % | 28,5 | 1,10 | −0,11 |
| | ancla sin corrección (mediana del submercado) | 24,6 % | 42,0 % | 74 % | 37,4 | 1,07 | −0,02 |
| Depto regiones | **ancla con corrección** | **20,5 %** | 37,3 % | 79 % | 35,9 | 1,17 | −0,35 |
| | ancla sin corrección | 23,5 % | 43,0 % | 79 % | 39,1 | 1,10 | −0,03 |
| Casa RM | **ancla con ln(avalúo) + cuota de suelo** | **29,5 %** | 56,9 % | 80 % | 46,6 | 1,19 | −0,17 |
| | ancla sin corrección | 29,7 % | 66,4 % | 81 % | 49,0 | 1,14 | −0,08 |
| | costo Res. 143 calibrado (k_suelo 2,1, k_const 2,2) | 32,1 % | 62,6 % | 81 % | 48,8 | 1,15 | −0,09 |
| | costo Res. 143 fiscal puro (k = 1) | 54,0 % | 63,9 % | 80 % | 50,1 | 1,19 | −0,11 |
| Casa regiones | **ancla con corrección** | **34,0 %** | 58,0 % | 79 % | 55,4 | 1,30 | −0,20 |
| | ancla sin corrección | 37,6 % | 59,3 % | 83 % | 56,8 | 1,25 | −0,11 |
| | costo calibrado | 35,4 % | 64,1 % | 81 % | 58,8 | 1,26 | −0,13 |
| | costo fiscal puro | 56,8 % | 69,2 % | 83 % | 56,9 | 1,25 | −0,14 |

Cobertura 100 % en todo. Parámetros publicados: `tm_ancla_casa` (332 submercados), `tm_ancla_depto` (167), `tm_costo_casa` (332).

## Qué dice

**Departamentos.** El término nueva/usada hace el trabajo: una primera venta paga `exp(0,17) ≈ 19 %` más que una usada por unidad de
avalúo (RM 0,18; regiones 0,03–0,32), y la verificación del diseño pasa (residuo nueva vs usada 0,99 tras corregir; antes 1,07). Con el
dataset propio, que incluye las primeras ventas (la mitad del mercado), el error en la RM baja de 24,6 % a **16,4 %** y pasa la vara de
error; el COD (28,5) sigue sobre 25. En regiones el error es 20,5 % y el PRB −0,35 dice que la ancla **subvalora lo caro**: los deptos
de más de 3.000 UF salen a 0,80–0,83 del precio y los de menos de 1.500 UF a 1,52. La pendiente `b` (−0,29) comprime demasiado en
regiones; corrección pendiente: `b` por tramo de avalúo o por sm2 (AH × tipo).

**Casas.** Con su propio dataset (ratio 0,4–6), la ancla da 29,5 % en la RM y 34,0 % en regiones; la cuota de suelo aporta 3,6 puntos en
regiones y nada en la RM. **El costo de reposición no gana al avalúo**: el mercado paga 2,1 veces el valor fiscal del suelo y 2,2 veces el
de la construcción, y como los dos múltiplos son casi iguales, la fórmula de dos piezas colapsa a «2 × avalúo reconstruido» y queda en
32–35 %. La depreciación fiscal (Anexo 3) coincide con la de mercado dentro de ±7 % en todos los tramos de edad: la Res. 143 reproduce
bien la estructura, lo que no reproduce es el nivel. Paridad de la reconstrucción contra el avalúo: 0,86 (p10 0,78, p90 0,95); falta el
14 %, probablemente los coeficientes del área homogénea por rango de superficie.

**Dónde está el error de casas.** No en la edad ni en la cuota de suelo (27–39 % en todos los tramos), sino en el **precio**: las casas
vendidas bajo 1.000 UF (30 % de los sujetos) tienen 66 % de error y la ancla las estima a 1,66 veces lo pagado; entre 1.000 y 4.000 UF
el error es 24–29 %, y sobre 8.000 UF, 11 %. Lo mismo en deptos de regiones bajo 1.500 UF (52 %, ratio 1,52). Es un **segmento**, no
una fórmula: la vivienda barata se vende por debajo de lo que su avalúo sugiere (precios tope de la vivienda con subsidio, reventas
reguladas, transferencias intrafamiliares sobre el valor nominal). Dentro de una comuna grande la dispersión también es alta (COD de
entrenamiento 30–45 en Maipú, La Florida, Talca, Coquimbo), y el área homogénea explica una parte: en Maipú el ratio mediano por AH va
de 1,48 a 1,86.

## Cuarta corrida: hedónico de casas y grilla de comparables de casas

Fecha: 25-12-2026 · scripts `metodos/datasets.py` (`td_hed_casa`), `metodos/hedonico_casa.py` · dataset `td_hed_casa` 214.298 casas
(`td_ancla_casa` con ubicación verificable y material / calidad legibles; 1.753 villas AH), prueba 43.340 · sujetos 1.600 (400 por
zona × segmento).

**Hedónico** (§2 de METODOS): ln precio sobre ln terreno, ln construcción, edad y edad², calidad, material, ln valor AH del suelo,
ln avalúo, estacionalidad y tendencia, con efecto fijo por villa (AH con ≥ 20 ventas) y pendientes por región × segmento; más una
corrección con el residuo de las 10 ventas más cercanas (≤ 1 km). **Grilla** (§3): mediana ponderada de los vecinos vendidos del mismo
segmento (500 → 2.000 m hasta juntar 8, 36 meses), cada uno ajustado con las β del hedónico y traído a la fecha con el índice regional.

| Celda | Tasación | Error mediano | Error p75 | Dentro del rango | COD | PRD | PRB |
|---|---|---|---|---|---|---|---|
| **Casa RM** | **grilla de vecinos** | **19,0 %** | 41,1 % | 52 % (p25–p75) | 42,2 | 1,19 | −0,20 |
| | hedónico + vecinos | 23,5 % | 39,7 % | 78 % (p10–p90) | 43,2 | 1,20 | −0,22 |
| | costo calibrado (3.ª corrida) | 21,4 % | 46,5 % | 84 % | 45,9 | 1,18 | −0,17 |
| **Casa regiones** | **grilla de vecinos** | **21,7 %** | 44,3 % | 44 % | 45,8 | 1,24 | −0,25 |
| | hedónico + vecinos | 30,6 % | 77,1 % | 72 % | 122 | 1,38 | +1,72 |
| | costo / ancla (3.ª corrida) | 26,6 % / 26,8 % | | | 54 / 49 | | |
| Casa económica RM | grilla de vecinos | **23,3 %** | 48,9 % | 50 % | 48,0 | 1,22 | −0,76 |
| | hedónico + vecinos | 31,0 % | 48,6 % | 85 % | 45,1 | 1,23 | −0,82 |
| | ancla por villa (3.ª corrida) | 25,1 % | | | 45,2 | | |
| Casa económica regiones | grilla de vecinos | **28,2 %** | 56,8 % | 49 % | 55,2 | 1,30 | −0,40 |
| | hedónico + vecinos | 35,0 % | 56,5 % | 84 % | 57,7 | 1,31 | −0,43 |
| | ancla por villa (3.ª corrida) | 31,9 % | | | 56,4 | | |

La grilla tasó 1.566 de 1.600 sujetos (los 34 restantes no tienen 8 vecinos del mismo segmento a 2 km); el resto de fórmulas, todos.

**Diagnóstico del hedónico (`tm_hed_casa_diag`).** Dentro de una villa, el conjunto completo de atributos explica casi lo mismo que el
ln avalúo solo: R² within 0,27 con todo vs 0,27 solo avalúo en la RM general; 0,07 vs 0,05 en la RM económica; en regiones la mejora
es de 0 a 3 puntos. La dispersión robusta del residuo es 0,35 ln en casas generales de la RM y 0,40–0,65 en el segmento económico.

## Qué dice

1. **La grilla de vecinos es la mejor fórmula de casas hasta ahora en las cuatro celdas**: 19,0 % en la RM (desde 21,4), 21,7 % en
   regiones (desde 26,6), 23,3 % y 28,2 % en el segmento económico (desde 25,1 y 31,9). Sigue sobre la vara: COD 42–55 contra 25.
2. **Para casas, los atributos fiscales no agregan nada sobre el avalúo.** Terreno, construcción, edad, calidad y material ya están
   dentro del avalúo (es como el SII lo calcula), y lo que queda después del avalúo y la villa es dispersión de 0,35–0,65 ln que ninguna
   variable del catastro explica. Un hedónico con variables del SII es, en la práctica, la ancla con más parámetros: rinde igual (23,5 %
   en la RM) o peor (regiones, donde las pendientes por región se vuelven inestables: COD 122).
3. **Lo que sí mueve el error es mirar a los vecinos vendidos hace poco, ajustados y traídos a la fecha**: esa es la información que el
   avalúo no tiene (el nivel real de precios de ese barrio, hoy). El rango p25–p75 de la grilla está bien calibrado (44–52 % de los
   pagados caen dentro, contra 50 % esperado).
4. **La dispersión restante no la explican las variables del catastro.** Dos casas iguales en la misma villa se escrituran con diferencias
   de ±30 % (medido en la quinta corrida): la siguiente ganancia está en traer información nueva, no en modelar más.

## Quinta corrida: piso de ruido y techo de caja negra (¿sirve una red neuronal?)

Fecha: 25-12-2026 · scripts `metodos/piso_ruido.py` (solo lectura), `metodos/gbm_techo.py` · pregunta de Cris: ¿hay un modelo flexible
(red neuronal, árboles) que baje el error de casas?

**Piso: cuánto difieren dos casas que un modelo perfecto tasaría igual.** Pares de casas distintas de la misma villa (AH), mismo
material y calidad, terreno y construcción dentro de ±10 %, edad dentro de ±5 años, vendidas en trimestres contiguos. La mejor tasación
posible de una es el precio de la otra.

| Segmento · zona | Ambas nuevas (primera venta) | Ambas usadas |
|---|---|---|
| Casa general RM | 4,5 % (43.246 pares) | **30,8 %** (50.348 pares) |
| Casa general regiones | 5,2 % (129.319) | **28,7 %** (23.425) |
| Casa económica RM | 6,1 % (8.409) | **30,8 %** (34.810) |
| Casa económica regiones | 4,5 % (26.589) | **34,2 %** (56.928) |

Diferencia mediana |p_a / p_b − 1|. Ventas repetidas del mismo rol a menos de 12 meses: 10,7 % RM, 19,1 % regiones (p75 41–51 %).

**Techo: gradient boosting con todas las variables** (`gbm_casa`: avalúo, terreno, construcción, edad, calidad, material, cuota de suelo,
nueva/usada, trimestre, valor AH, lat/lon, región, segmento; pérdida absoluta en ln precio, rango con modelos cuantil p10–p90) y la
variante solo catastro (`gbm_casa_catastro`, sin lat/lon ni valor AH). Mismos sujetos que el hedónico y la grilla.

| Celda | Grilla de vecinos (4.ª corrida) | GBM todo | GBM solo catastro |
|---|---|---|---|
| Casa RM | **19,0 %** · COD 42 | 19,5 % · COD 42 | 19,7 % · COD 43 |
| Casa regiones | **21,7 %** · COD 46 | 22,4 % · COD 43 | 22,9 % · COD 45 |
| Casa económica RM | 23,3 % · COD 48 | **21,5 %** · COD 44 | 22,9 % · COD 44 |
| Casa económica regiones | **28,2 %** · COD 55 | 29,8 % · COD 55 | 30,5 % · COD 56 |

Error de las fórmulas por tipo de casa (sujetos generales): usadas, grilla 19,7 % RM / 23,9 % regiones, GBM 20,1 % / 25,6 %; nuevas,
grilla 13,7 % / 12,3 %, GBM 8,2 % / 10,6 %, ancla 6,7 % / 22,4 %. Las nuevas son el 5 % de los sujetos: la mayoría de las casas nuevas se
vende antes de estar enroladas y no entra en ningún dataset (34 % de las ventas habitacionales, DISENO §3.1).

## Qué dice

1. **La caja negra no gana a la grilla**: ±1 punto en las cuatro celdas, con las mismas variables. El límite no es la forma de la fórmula.
2. **El límite es la información, y se puede medir**: dos casas **usadas** iguales en la misma villa, vendidas al mismo tiempo, se
   escrituran con un 30 % de diferencia mediana. Con esas variables, el mejor modelo posible queda en torno a 30 / √2 ≈ 21 %. La grilla
   está en 19,7 % en usadas de la RM: **ya está en el piso**.
3. **Las casas nuevas sí son deterministas** (4–6 % entre gemelas, porque las vende la misma inmobiliaria a precio de lista) y las fórmulas
   las tasan entre 7 y 14 %: ahí hay espacio, pero son pocas en el dataset. La ancla las clava en la RM (6,7 %).
4. **Lo que distingue dos casas usadas iguales no está en el catastro**: estado de conservación, remodelaciones, forma de pago,
   relación entre las partes. Para bajar de 20 % hay que traer información nueva, no modelos nuevos: la oferta publicada de la misma casa
   o de su villa (`ofertas.duckdb`, §5 renta de METODOS) es la candidata natural, porque el precio pedido sí refleja el estado.
5. Una red neuronal sobre datos tabulares rinde igual o peor que los árboles (literatura: Grinsztajn et al. 2022) y costaría la
   transparencia que define el proyecto. Se descarta; el GBM queda como control de techo, no como fórmula.

## Sexta corrida: ¿dependen las casas del avalúo? (pregunta de Cris)

Fecha: 25-12-2026 · script `metodos/sin_avaluo.py` · sospecha: «el avalúo viene por zonas (áreas homogéneas) y no tiene que ver con el
valor comercial; intuyo que estamos prediciendo el avalúo». El objetivo siempre fue el precio pagado; pero las fórmulas de casas se
apoyan en el avalúo como variable (en el GBM completo pesa 0,39 de importancia; la siguiente, edad, 0,05) y los datasets se limpian con
él (ventana 0,4–6 y «≥ 5 % del avalúo»). Se separan los dos usos con los MISMOS 1.600 sujetos:

| Celda | Grilla con avalúo (4.ª) | **Grilla sin avalúo, dataset limpio con avalúo** | Grilla sin avalúo en nada | GBM con todo | GBM sin avalúo, limpio | GBM sin avalúo en nada |
|---|---|---|---|---|---|---|
| Casa RM | 19,0 % | **18,8 %** | 22,9 % | 19,5 % | 21,7 % | 24,9 % |
| Casa regiones | 21,7 % | **21,2 %** | 25,7 % | 22,4 % | 24,4 % | 30,6 % |
| Casa económica RM | 23,3 % | **21,6 %** | 25,2 % | 21,5 % | 22,1 % | 25,4 % |
| Casa económica regiones | 28,2 % | **28,2 %** | 31,2 % | 29,8 % | 28,1 % | 32,7 % |

«Sin avalúo en nada» = dataset `td_sinav_casa` (258.248 casas) armado sin avalúo ni valor AH ni ventana de ratio, limpiado solo con el
precio por m² construido dentro de la comuna (p2–p99); dentro quedan 29.570 escrituras al avalúo fiscal y 16.249 fuera de la ventana
0,4–6, que no se pueden identificar sin avalúo. La grilla sin avalúo ajusta los vecinos solo por ln terreno, ln construcción, edad y
edad², con pendientes estimadas dentro de la villa sobre precios pagados (`tm_sinav_casa_beta`: construcción 0,4–0,65, terreno ≈ 0 salvo
RM 0,28, edad −1 a −2 % por año), y filtra comparables de tamaño parecido (±0,5 ln construcción, ±0,7 ln terreno). Cobertura 90–98 %.

## Qué dice

1. **La grilla no necesita el avalúo como variable**: con el mismo dataset, vecinos vendidos ajustados por m² y edad dan 18,8 % en la RM
   y 21,2 % en regiones, igual o mejor que con avalúo. Para casas, la fórmula del proyecto puede ser **puro mercado**: precios pagados
   por los vecinos, ajustados con pendientes también estimadas de precios pagados, traídos a la fecha con el índice de ventas repetidas.
2. **El avalúo sí es imprescindible para limpiar**: sin él no se distinguen las escrituras al valor fiscal ni los precios inverosímiles,
   y todo empeora 3 a 8 puntos con sesgo a la baja (ratio mediano 0,92–0,96). Su papel queda acotado a filtro de ventas no de mercado.
3. **El GBM sí se apoya en el avalúo** (pierde 2 puntos sin él): como variable comprimida resume terreno, construcción, edad, calidad y
   zona; pero no agrega información que los vecinos no tengan.
4. **El piso no cambia**: la grilla sin avalúo en casas usadas da 20,9 % RM / 24,8 % regiones, sobre el piso de ≈ 21 % medido con gemelas.
   Lo que falta para bajar de 20 % sigue siendo información que no está en el catastro ni en el precio de los vecinos.

## Séptima corrida: selección de variables con lasso, y la oferta publicada

Fecha: 25-12-2026 · scripts `metodos/lasso_casa.py` (solo lectura), `metodos/sin_avaluo.py --variables lasso`, `metodos/ofertas_match.py`
(solo lectura) · pedido de Cris: «me hace ruido la selección de variables; corre un lasso».

**Lasso** sobre ln precio pagado, muestra de 95.661 casas de entrenamiento, candidatas estandarizadas (terreno, construcción, edad, edad²,
calidad, material, nueva/usada, tendencia, estacionalidad, lat, lon, región y, en la variante con avalúo, ln avalúo, ln valor AH y cuota
de suelo), 5 pliegues. Orden de entrada y coeficiente (desviaciones estándar de ln precio por desviación de la variable):

| Corrida | Entran primero (coef. al alpha óptimo) | Quedan a la regla 1-SE | R² · error mediano |
|---|---|---|---|
| Pool, con avalúo | ln avalúo (0,80) → nueva (0,04), calidad, cuota de suelo (−0,04), terreno (−0,06) | 21 variables, todas chicas salvo ln avalúo | 0,66 · 35 % |
| Villa, con avalúo | ln avalúo (0,54) → cuota de suelo (−0,09), ln valor AH (0,12), material E, nueva, tendencia | 7 | 0,40 · 32 % |
| Pool, sin avalúo | construcción (0,32), **calidad (−0,30)**, lon, **material E (−0,15)**, regiones, nueva, material F y B, terreno (0,10), edad (−0,10) | 27 | 0,51 · 40 % |
| **Villa, sin avalúo** | **construcción (0,28), calidad (−0,18), terreno (0,18), material E (−0,06), edad (−0,18), nueva, material B y F, tendencia** | 12 | 0,28 · 33 % |

(Calidad 1 es la mejor en la escala del SII, por eso el signo negativo.)

**Grilla sin avalúo con las variables que el lasso retiene** (ajustes por ln terreno, ln construcción, edad, edad², calidad, material
E/B/F/C/G y nueva; pendientes dentro de la villa sobre precios pagados: construcción 0,40, terreno 0,16, calidad −0,22 por grado,
material E −0,21, F −0,34, edad −0,9 % por año):

| Celda | Grilla sin avalúo, solo tamaño y edad (6.ª) | **Grilla sin avalúo, variables del lasso** | Mejor anterior con avalúo |
|---|---|---|---|
| Casa RM | 18,8 % | **18,0 %** · COD 43 | 19,0 % |
| Casa regiones | 21,2 % | **20,5 %** · COD 46 | 21,7 % |
| Casa económica RM | 21,6 % | 22,8 % · COD 47 | 21,5 % (GBM) |
| Casa económica regiones | 28,2 % | **27,9 %** · COD 57 | 28,2 % |

Casas usadas: 18,9 % RM, 24,6 % regiones. Cobertura 90–98 % (los sujetos sin 3 vecinos de tamaño parecido a 2 km quedan sin tasar).

**Oferta publicada: no se puede probar todavía.** `ofertas.duckdb` tiene 88.382 avisos de casas en venta con coordenadas, pero el
monitor empezó el 18-07-2026 y las escrituras F2890 llegan hasta el 31-03-2026: ninguna venta del dataset tiene un aviso contemporáneo
(0 de 43.340 emparejadas). La prueba queda armada (`ofertas_match.py`: cercanía ≤ 60 m, m² entre 0,8 y 1,25 de la construcción fiscal,
aviso visto entre 400 días antes y 30 después de la escritura) para correrla cuando el SII publique las escrituras de abril a diciembre
de 2026.

## Qué dice

1. **El lasso confirma la sospecha sobre la selección de variables**: calidad y material pesan tanto como el terreno dentro de la villa,
   y yo los había dejado fuera de la grilla sin avalúo. Con ellos la grilla baja a **18,0 % en la RM y 20,5 % en regiones**, el mejor
   resultado de casas hasta ahora y ya bajo la ancla y el costo con avalúo.
2. **Con avalúo, el lasso no deja casi nada más**: el ln avalúo entra solo y lejos (0,54–0,80), y detrás vienen correcciones chicas (cuota
   de suelo negativa: a igual avalúo, el mercado paga menos por el suelo fiscal que por la construcción fiscal; valor AH positivo).
3. **La fórmula de casas queda definida como puro mercado**: vecinos vendidos del mismo tamaño, ajustados por construcción, terreno, edad,
   calidad, material y nueva/usada con pendientes de precios pagados, traídos a la fecha con el índice; avalúo solo como filtro.
4. El piso de las usadas (≈ 21 %) sigue ahí: 18,9 % en la RM ya está por debajo de la estimación del piso, que era gruesa (30 / √2);
   lo que falta para las usadas es información externa, y la oferta publicada hay que esperarla.

## Octava corrida: red neuronal como techo (segunda insistencia de Cris)

Fecha: 26-12-2026 · script `metodos/red_casa.py` (PyTorch CPU) · pregunta: «el modelo elige las variables y aprende contra qué comparar».
Tres redes sobre el mismo entrenamiento (170.958 casas) y los mismos 1.600 sujetos; pérdida Huber en ln precio, parada temprana con
10 % de validación, rango p10–p90 del residuo de validación por segmento.

| Celda | **Grilla puro mercado (7.ª)** | MLP + embeddings de villa/comuna/región/material, con avalúo | MLP sin avalúo | Red de vecinos con atención (20 ventas anteriores más cercanas; aprende peso y ajuste de cada una) | GBM (5.ª) |
|---|---|---|---|---|---|
| Casa RM | **18,0 %** · COD 43 | 21,4 % · COD 41 | 21,1 % · COD 45 | 21,4 % · COD 42 | 19,5 % |
| Casa regiones | **20,5 %** · COD 46 | 22,2 % · COD 45 | 25,5 % · COD 49 | 22,2 % · COD 45 | 22,4 % |
| Casa económica RM | 22,8 % · COD 47 | 23,9 % · COD 45 | 23,2 % · COD 46 | 24,6 % · COD 46 | **21,5 %** |
| Casa económica regiones | **27,9 %** · COD 57 | 29,3 % · COD 56 | 31,4 % · COD 65 | 30,4 % · COD 58 | 29,8 % |

Error absoluto medio de validación en ln: MLP con avalúo 0,381, MLP sin avalúo 0,392, red de vecinos 0,399; el GBM dio 0,373. Las
redes convergen en 14–26 épocas y luego solo sobreajustan. Los rangos p10–p90 de las redes cubren 80–91 % de los pagados (bien calibrados
o algo anchos).

## Qué dice

1. **Ninguna red gana a la grilla**: quedan 2 a 5 puntos por encima en las celdas generales y empatan o pierden en las económicas, con
   el mismo COD. La red de vecinos, que es la versión automática de la grilla (elige a quién comparar y cuánto ajustar), da 21,4 % donde
   la grilla con pendientes del lasso da 18,0 %.
2. Con GBM, lasso, gemelas y tres redes la conclusión es la misma desde cuatro ángulos: **con estas variables el límite es la
   información, no el modelo**. Las redes se descartan como fórmula y quedan registradas como control de techo.
3. **La selección de variables ya la hizo el lasso con transparencia** (séptima corrida) y la grilla aprende contra qué comparar con reglas
   a la vista (distancia, tamaño, tiempo, pendientes publicadas). Lo que una red haría por dentro, aquí está escrito afuera y rinde mejor.

## Novena corrida: el universo de venta de mercado (lo que faltaba era limpieza, no información)

Fecha: 26-12-2026 · `metodos/datasets.py --mercado-casa 1.5`, luego grilla puro mercado, ancla, costo, GBM y piso de gemelas sobre el
nuevo universo · disparador: el paper de Santiago (Riveros et al. 2024) reporta MAPE medio 20 % y limpia con «precio ≥ 1× avalúo»; nuestro
MAPE medio era 44 % con mediana 18 %: una cola pesada.

**La cola, por tramo de precio pagado sobre avalúo** (sujetos de casas RM, grilla de la 7.ª corrida): precio < 1× avalúo (13 % de los
sujetos) error mediano **164 %**; 1–1,5× (18 %) 37 %; **1,5–3× (61 %) 10,9 %**; > 3× (7 %) 23 %. Deptos, lo mismo: < 1× 141 %, 1–1,5× 31 %,
1,5–3× 12 %. Y las gemelas usadas que ambas se pagaron ≥ 1,5× avalúo difieren 16 % (no 30 %). Una escritura bajo el avalúo fiscal no es un
precio de mercado (herencia, adjudicación, venta parcial, precio pactado); entre 1× y 1,5× es zona gris con comportamiento de no mercado.

**Regla nueva (observable en la escritura, documentada en el embudo):** universo de casas = precio pagado ≥ 1,5 × avalúo fiscal del semestre.
Embudo: 215.824 → ≥ 1×: 186.631 (−13,5 %) → ≥ 1,5×: **148.392 (−31,2 % en total)**. La fracción excluida se publica como «escrituras no
de mercado» y la ficha debe decir que a esas no les aplica la tasación. Salvedad: el umbral usa el precio pagado; sale del entrenamiento
(gemelas por tramo) y define a qué población se le mide el error, igual que la validación de ventas que exige IAAO.

| Celda (universo de mercado) | **Grilla puro mercado** | Ancla | Costo Res. 143 | GBM (techo) | Antes (7.ª, grilla) |
|---|---|---|---|---|---|
| Casa RM | **11,7 %** · COD **14,0** · PRD 1,02 · PRB −0,02 | 12,2 % · 15,2 | 14,1 % · 15,9 | 12,0 % · 15,5 | 18,0 % · 43 |
| Casa regiones | **12,8 %** · COD 19,3 · PRD 1,06 | 16,7 % · 19,9 | 19,1 % · 22,2 | 15,7 % · 21,1 | 20,5 % · 46 |
| Casa económica RM | **14,9 %** · COD 22,8 · PRB −0,21 | 17,4 % · 21,0 | 21,5 % · 23,7 | 16,3 % · 24,3 | 22,8 % · 47 |
| Casa económica regiones | **19,8 %** · COD 28,6 | 21,2 % · 27,3 | 23,3 % · 31,2 | 19,7 % · 34,4 | 27,9 % · 57 |

Casas usadas: grilla 12,3 % RM, 14,5 % regiones. Cobertura de la grilla 92–98 %. Gemelas usadas en el nuevo universo: 13,6 % RM general,
13,8 % regiones, 19–20 % económico (piso ≈ 10 % y 14 %). El costo ahora sí separa suelo de construcción (k_suelo 3,4, k_const 2,5), con la
depreciación fiscal igual a la de mercado en todos los tramos de edad (0,95–1,01).

## Qué dice

1. **Casa RM pasa la vara del proyecto y la de IAAO**: COD 14,0 dentro de 5–15 para residencial heterogéneo, PRD 1,02 dentro de
   0,98–1,03, PRB −0,02 dentro de ±0,05, nivel 1,06. Casa regiones y casa económica RM pasan la vara del proyecto (COD < 25).
2. **El diagnóstico de las corridas 5 a 8 estaba contaminado**: el «piso de 21 %» y la cola del error venían de un 31 % de escrituras
   que no son precios de mercado y que la ventana 0,4–6 dejaba pasar. Con ellas fuera, la grilla está en 12 %, no en 18–20 %, y el
   GBM y las redes tampoco ganaban porque el problema nunca fue el modelo. Era limpieza, como Cris sostuvo desde el principio.
3. **La misma cola existe en deptos** (< 1× avalúo: 141 % de error; 8–11 % de las ventas): aplicar la regla a deptos es el paso siguiente.
4. Las fórmulas se ordenan igual que antes (grilla > ancla ≈ GBM > costo), pero ahora las diferencias son de 1 a 4 puntos y todas
   pasan la vara en la RM: la elección entre ellas es de transparencia y cobertura, no de precisión.

## Décima corrida: base de escrituras hasta octubre de 2026, deptos con universo de mercado y la oferta publicada

Fecha: 26-12-2026 · cadena completa (`indice/ventas_repetidas.py` → `metodos/insumos.py` → línea base → `datasets.py --mercado-casa 1.5
--mercado-depto 1.5` → ancla, costo, grilla puro mercado, GBM, gemelas, `ofertas_match.py`) sobre la `escrituras.duckdb` recargada desde el
F2890 **abierto** del portal de transparencia del SII (corte 01-12-2026: escrituras completas hasta octubre de 2026, serie desde 2001). Los
sujetos de prueba ahora van de abril de 2025 a noviembre de 2026 (526 de los 1.600 de casas son ventas que antes no existían).

**Deptos con la regla de mercado** (precio ≥ 1,5× avalúo del conjunto; embudo 330.743 → ≥ 1×: 299.273 → ≥ 1,5×: **243.120, −26,5 %**):

| Celda | Ancla fiscal (antes) | Ancla fiscal (universo de mercado) | IAAO otros residenciales (COD 5–20) |
|---|---|---|---|
| Depto RM | 14,7 % | **14,1 %** · COD **15,1** · PRD 1,04 · PRB −0,02 | ✅ |
| Depto regiones | — | **11,7 %** · COD 14,1 · PRD 1,05 · PRB −0,09 | ✅ |
| Depto económico RM | — | **11,7 %** · COD 15,0 · PRD 1,04 · PRB −0,14 | ✅ (PRB fuera de ±0,10) |
| Depto económico regiones | — | 16,5 % · COD 18,3 · PRD 1,05 · PRB −0,12 | ✅ (PRB fuera) |

La mejora en deptos RM es menor que en casas (0,6 puntos) porque el ancla ya limpiaba el conjunto vendido y el 56 % del universo son
primeras ventas de unidades nuevas, homogéneas. El PRB negativo en los económicos dice que el ancla sobreestima los baratos: queda para el
árbol de segmentos.

**Casas, misma regla, base nueva** (177.486 ventas, −31 % del universo con avalúo): grilla puro mercado **12,2 % · COD 16,1** (RM), 11,9 · 17,7
(regiones), 14,4 · 21,2 (económica RM), 19,8 · 28,0 (económica regiones); GBM 11,6 · 14,4; ancla 13,2 · 15,4; costo 17,0 · 17,8. Sobre las
ventas nuevas (abril–octubre 2026) la grilla da 13,6 % contra 13,2 % en las anteriores: **el 11,7 % de la 9.ª corrida no era suerte de la
muestra**; el método se sostiene en datos que no existían cuando se diseñó.

**Oferta publicada (primer cruce con traslape temporal):** avisos de casas en venta de Portal Inmobiliario 18-07 → 25-12-2026 (88.382
avisos) contra ventas de prueba. Solo el **2,4 %** de las ventas (1.375 de 57.796) tiene un aviso emparejable (≤ 60 m, m² 0,8–1,25×, visto
entre 400 días antes y 30 después de la escritura): la captura empezó en julio y las ventas de 2025 no tienen avisos.

| Celda | n | pagado vs pedido (mediana) | \|dif\| mediana | p75 | dentro de ±15 % |
|---|---|---|---|---|---|
| Casa general usada RM | 809 | **−7,8 %** | **10,8 %** | 22,1 % | 62 % |
| Casa general usada regiones | 353 | −9,0 % | 11,4 % | 24,5 % | 58 % |
| Casa económica usada RM | 102 | −17,1 % | 20,6 % | 35,3 % | 39 % |
| Casa económica usada regiones | 94 | −15,4 % | 16,5 % | 30,0 % | 44 % |
| Emparejamiento estricto (≤ 30 m, m² 0,9–1,1), regiones | 182 | −8,7 % | 9,2 % | 16,8 % | — |

Lectura: en el segmento general el precio pedido, descontado un 8–9 %, predice el pagado con un error mediano de 9–11 %, igual o mejor
que la grilla (12 %), pero solo existe para una de cada 40 ventas hoy (una de cada ~8 cuando la captura cubra 12 meses). En el económico
el descuento es el doble y la dispersión también: ahí el aviso vale menos. La oferta no reemplaza la fórmula: la afina cuando existe.

## Qué dice

1. **Las dos familias pasan la vara con el universo de venta de mercado.** Casas: grilla puro mercado 12 % y COD 16 en la RM (IAAO
   residencial heterogéneo 5–15: en el borde), 12 % y COD 18 en regiones. Deptos: ancla 14 % y COD 15 en la RM (IAAO otros residenciales
   5–20). El 26–31 % de las escrituras que quedan fuera no son precios de mercado y se publican como tales.
2. **El resultado es estable fuera de muestra en el tiempo**: las ventas de 2026 que llegaron con el F2890 abierto dan el mismo error.
3. **La oferta publicada es un afinador, no un método**: cubre el 2,4 % de las ventas y rinde parecido a la grilla donde existe.
4. Queda la inequidad vertical en los segmentos económicos (PRB −0,12 a −0,25 en todos los métodos): los baratos se sobreestiman. Es
   lo que debería resolver el árbol de segmentos (método pendiente de Cris).

## Decimocuarta corrida: comparación externa (26-12)

27 ventas de 2026 (8 por celda tipo × zona) se compararon contra tasaciones externas tomadas el mismo día. El detalle queda fuera
de este repositorio. Lo que se traslada: una cifra tomada hoy tasa con todas las ventas hasta la fecha, posiblemente incluida la que
se comprueba, mientras el arnés se prohíbe la información posterior a cada venta; la prueba justa es el registro prospectivo
(16.ª corrida). La diferencia publicable sigue siendo la evidencia a la vista y el error medido, no un número mejor.

## Decimoquinta corrida: comparables hasta el día antes de cada venta (26-12)

Corrección al arnés, no al método: el pool de comparables de la grilla cortaba en el fin del entrenamiento y dejaba a cada venta de
2026 entre 4 y 10 meses sin vecinos recientes, un castigo que un tasador en vivo no tiene. Con `--comparables-hasta-la-venta` entran
todas las ventas anteriores a la fecha de cada venta tasada (58.156 del periodo de prueba se suman a 119.625), siempre a libro cerrado:
nada posterior a la venta, ni la venta propia. Betas, lasso y calibración del rango siguen saliendo solo del entrenamiento.

| celda | error mediano antes | ahora | COD antes | ahora | PRB | en rango |
|---|---|---|---|---|---|---|
| casa RM | 12,3 % | **11,5 %** | 16,1 | 15,9 | −0,02 | 80,6 % |
| casa regiones | 12,1 % | **11,7 %** | 17,8 | 16,9 | −0,04 | 80,1 % |
| casa económica RM | 14,4 % | **14,0 %** | 21,2 | 20,5 | −0,21 | 78,1 % |
| casa económica regiones | 19,8 % | **18,7 %** | 28,0 | 27,9 | −0,16 | 79,5 % |

Mejora real pero chica (0,4 a 1,1 puntos). Sobre los 14 casos de casas de la 14.ª corrida el error pasa de 12,4 % a 12,0 % contra el
7,0 % del servicio B. **La fecha de corte no explica la brecha: es de método.** Qué hace distinto el servicio B no se sabe (puede usar la
venta propia, la oferta publicada o una selección de comparables mejor); la única comparación que lo dirime es la prospectiva.

## Registro prospectivo: tasaciones de hoy para comparar en enero (26-12)

Diseño (decisión de Cris 26-12): avisos vivos del Portal Inmobiliario (venta, casa o depto, con coordenada) asignados a un rol del
catastro a ≤ 45 m con superficie compatible y candidato único; publicados desde el 15-10, precio pedido entre 1,3 y 8 veces el
avalúo; tope de 16 casas y 12 deptos por comuna. Quedan **153 roles de 13 comunas de la RM** (93 casas, 60 deptos; el monitor diario
solo cubre la RM). Se tasan hoy con `metodos/tasar_rol.py` (tasador en vivo: grilla con todas las ventas hasta hoy menos el rol
propio; ancla publicada para deptos) y se guardan con fecha en `comparacion/prospectiva_registro_2026-12-26.csv`.
Cuando el SII publique las escrituras de noviembre–diciembre (enero de 2027), los roles que se hayan vendido dirimen la comparación
sin que nadie tenga la hoja de respuestas.

Estado: 149 de 153 con tasación nuestra y **152 de 153 con la del servicio B** (64 el 26-12; el bloqueo por «demasiados intentos
seguidos» se levantó solo en ~14 horas y los 88 restantes se consultaron el 27-12, uno por uno, con 10 s entre consultas y sin
cambiar de IP: **su tasación gratuita tolera ~65 consultas seguidas por IP y el bloqueo es temporal**). Tres casas no venían
calculadas y hubo que pedir el cálculo en la página; una (Av. Grecia 1137, Maipú) la entregó con aviso de «baja confianza»; todo
queda anotado en . Lectura preliminar con las dos cifras (sin precio real
todavía): en las **89 casas** B queda 10 % bajo nuestra fórmula pura (mediana B/fórmula 0,90) y 12 % bajo la cifra con oferta, y cae
dentro de nuestro rango en el 78 %; en los **60 deptos** B queda 10 % *sobre* la fórmula pura (1,10) y 3 % bajo la cifra con oferta
(0,97), dentro de nuestro rango en el 68 %. El pedido del aviso está 24–26 % sobre B en los dos tipos. No dice quién acierta: lo dirá
la escritura.

**Primer cruce (26-12):** ninguno de los 153 roles aparece aún escriturado en el F2890 (cargado hasta noviembre de 2026). Lo
esperable: en las ventas de prueba desde agosto, una casa publicada se escritura en mediana 53 días después del primer aviso (p25–p75:
31–67) y un depto en 43 (28–64), medido sobre una captura de solo cinco meses, así que es una cota baja. Los avisos del registro son del
20-11 al 25-12, por lo que las escrituras caerán entre enero y marzo de 2027: el ZIP de enero traerá las primeras y el de marzo la mayoría.
Resolución con `comparacion/cruce_prospectivo.py --registro … --escrituras …`, un comando por ZIP mensual.

**Extensión a regiones (26-12, noche).** Con la primera captura nacional de avisos (344 comunas, misma tarde) se armó la muestra de
regiones con la misma regla (`comparacion/prospectiva_muestra.py`: candidato único a ≤45 m, superficie compatible, pedido 1,3–8× el
avalúo; tope 10 casas y 8 deptos por comuna): **962 roles de 152 comunas de las 15 regiones** (851 casas, 111 deptos; Valparaíso 287,
Biobío 109, O'Higgins 106, Araucanía 87, Maule 80, Los Lagos 70…). Tasados a ciegas hoy con `tasar_rol.py`: 759 de 962 (todos los
deptos; 203 casas sin tasar por falta de comparables a 2 km, concentradas en comunas ralas como Frutillar, Mostazal, Villarrica y
Vichuquén: ahí la grilla no alcanza y se declara). Donde hay aviso vecino o propio (343 casas, 61 deptos) la cifra con oferta queda 9 %
sobre la fórmula pura; el pedido está 27 % sobre la fórmula y 12 % sobre la cifra con oferta, y cae dentro de nuestro rango en el 52 %
de los casos (en la RM era 15 % y 85 %: en regiones la fórmula es más baja respecto del pedido, o los vendedores piden más; lo dirá la
escritura). El servicio B no se consultó para regiones (962 casos exceden su tope por IP; si se quiere, se muestrea después). Registro:
`comparacion/prospectiva_registro_regiones_2026-12-26.csv` (armado con `comparacion/prospectiva_registro.py`), se resuelve con el mismo
`cruce_prospectivo.py`. De paso, `tasar_rol.py` ya no cae cuando un rol no tiene ningún comparable en 2 km y toma la UF del último día
no posterior a hoy.

## Decimosexta corrida: la oferta publicada como insumo declarado (26-12)

Script `metodos/oferta_insumo.py`. Sobre las 12.921 ventas de prueba desde agosto de 2026 (las únicas con avisos anteriores a la
escritura: la captura del Portal Inmobiliario empieza en julio de 2026), a libro cerrado, con dos señales de oferta:

- **Avisos vecinos** (≤ 300 m, m² 0,8–1,25×, sin proyectos, vistos antes de la venta): mediana ponderada del UF/m² pedido por los m²
  del sujeto, menos el descuento pedido→pagado de la celda, combinada con la fórmula con peso n/(n+k). Cubre el 70 % de las ventas.
- **Aviso propio** (la misma propiedad publicada: ≤ 40 m, m² 0,9–1,1×, visto hasta 400 días antes): precio pedido menos el descuento
  de la celda, combinado con peso v. Cubre el 24 % (casas 16 % en la RM, deptos 50 %).

Descuento, k y v se calibran por celda con 5 pliegues y se guardan en `tm_oferta_insumo`; el error se mide fuera del pliegue.

| celda | n | con avisos vecinos | fórmula | +vecinos | con aviso propio | fórmula | +vecinos | +propio (v) | todas: fórmula → con oferta |
|---|---|---|---|---|---|---|---|---|---|
| casa RM general | 2.009 | 82 % | 10,9 | 10,7 | 330 (16 %) | 10,0 | 8,4 | **4,7** (1,0) | 11,6 → 10,9 |
| casa RM económica | 686 | 51 % | 12,6 | 12,4 | 31 (5 %) | 10,5 | 10,3 | 8,9 (1,0) | 13,7 → 13,6 |
| casa regiones general | 1.623 | 64 % | 14,6 | 13,3 | 143 (9 %) | 14,4 | 10,2 | **6,6** (0,85) | 14,9 → 13,6 |
| casa regiones económica | 2.056 | 22 % | 17,5 | 17,5 | 27 (1 %) | 14,7 | 13,1 | 4,3 (1,0) | 19,3 → 19,3 |
| depto RM general | 3.611 | 92 % | 11,6 | 12,2 | 1.813 (50 %) | 11,6 | 11,9 | 10,4 (0,5) | 11,6 → 11,4 |
| depto RM económico | 723 | 90 % | 12,5 | 11,8 | 206 (29 %) | 14,5 | 12,4 | 13,9 (0,3) | 12,4 → 12,0 |
| depto regiones general | 1.738 | 79 % | 12,3 | 11,2 | 511 (29 %) | 10,9 | 9,4 | 9,2 (0,3) | 12,7 → 11,4 |
| depto regiones económico | 475 | 64 % | 13,7 | 11,9 | 78 (16 %) | 12,6 | 9,7 | 8,0 (0,5) | 14,5 → 12,4 |

Descuentos pedido→pagado medidos: aviso propio 7–9 % en casas generales, 9–16 % en económicas y regiones, 6–12 % en deptos; avisos
vecinos 6–11 % general, 16–31 % económico.

**Lo que dice.** Los avisos vecinos aportan poco (0 a 1,4 puntos): el pedido de la cuadra, sin terreno ni edad, es una señal más
ruidosa que las ventas. El aviso propio es otra cosa: **cuando la casa está publicada, el precio pedido menos 7 % predice el pagado con
4,7 % de error en la RM**, la mitad de la grilla, y la validación cruzada elige darle todo el peso (v = 1). En deptos el aviso «propio»
suele ser una unidad vecina del mismo edificio (misma coordenada) y vale menos (10 %, v 0,3–0,5). Una propiedad en venta hoy casi siempre
tiene aviso, y quien lo usa acierta el precio de escritura.

**Cómo se publica (insumo declarado, no caja negra):** la ficha muestra las dos cifras separadas, «lo que dicen las ventas» (fórmula
pura, el valor) y «lo que dice la oferta» (pedido menos el descuento medido), y la combinación con su peso. El error de cada una va
junto. Tope opcional al peso del aviso propio (`tasar_rol.py --v-max`): con v = 0,7 en casas RM general el error es 5,2 % en vez de 4,7.

Registro prospectivo retasado con oferta: 90 casas y 69 deptos con cifra «con oferta»; 51 casas y 32 deptos con aviso propio detectado.

## Decimoséptima corrida: dos arneses, fuga del índice y la cifra que se publica (26-12)

Scripts `metodos/datasets.py` (sujetos congelados), `indice/ventas_repetidas.py --vintages auto`, `metodos/fuga_indice.py`,
`metodos/oferta_insumo.py` (arnés móvil), `metodos/sin_avaluo.py --indice-vintage`. Diseño en METODOS §0b.

**1. Arnés fijo congelado.** Los 1.600 sujetos de cada fórmula quedaron fijados por (rol, fecha, UF) en `td_sujetos_fijos`; hasta hoy se
volvían a sortear en cada refresco sobre un pool que crece, y por eso dos corridas no eran estrictamente comparables.

**2. Fuga del índice.** Sujetos fijos tasados con el índice completo y con el índice que existía en su trimestre (7 cortes, 2025Q2–2026Q4):

| celda | n | índice completo | índice vintage | fuga (puntos) | revisión del índice (mediana) |
|---|---|---|---|---|---|
| casa RM general | 392 | 11,52 | 11,89 | +0,37 | 2,7 % |
| casa RM económica | 392 | 14,00 | 14,28 | +0,28 | 2,1 % |
| casa regiones general | 366 | 11,69 | 12,36 | **+0,67** | 2,1 % |
| casa regiones económica | 376 | 18,70 | 19,05 | +0,35 | 2,1 % |
| depto RM general | 400 | 12,07 | 11,98 | −0,09 | 1,4 % |
| depto RM económico | 399 | 11,47 | 11,47 | 0,00 | 1,4 % |
| depto regiones general | 400 | 11,00 | 11,28 | +0,28 | 1,9 % |
| depto regiones económico | 390 | 16,23 | 16,28 | +0,05 | 2,2 % |

El índice conocido en el trimestre del sujeto está en mediana un 2 % por debajo del definitivo (mercado al alza más pares que llegan
tarde): los comparables se llevaban a la fecha con una revalorización que nadie tenía ese día. En casas la fuga es real aunque chica; en
deptos el P_int se arma con vecinos del mismo período y el índice casi no interviene. Decisión: la grilla del arnés pasa a usar el índice
vintage (`--indice-vintage`); las cifras de casas de las corridas anteriores están infladas en 0,3–0,7 puntos a favor. Arnés fijo re-corrido con el índice vintage (`grilla_casa_sin_av_limpio_lasso`): **casa RM 11,9 %** (antes 11,5),
**regiones 12,4 %** (11,7), económica RM 14,3 % (14,0), económica regiones 19,0 % (18,7); PRD 1,03–1,09, en rango 78–81 %. Estas son
las cifras vigentes del arnés fijo para casas.

**3. Arnés móvil (la cifra publicada).** Todas las ventas de mercado de prueba del 27-11-2025 al 27-11-2026, 66.553 con fórmula:

| celda | n | fórmula pura | con oferta | COD | PRD | PRB | aviso propio |
|---|---|---|---|---|---|---|---|
| casa RM general | 8.521 | 11,5 | 11,4 | 15,5 | 1,050 | −0,06 | 4 % |
| casa RM económica | 3.314 | 14,7 | 14,6 | 20,6 | 1,053 | −0,43 | 1 % |
| casa regiones general | 8.183 | 13,7 | 13,4 | 19,5 | 1,053 | −0,11 | 2 % |
| casa regiones económica | 9.775 | 19,0 | 19,0 | 27,9 | 1,091 | −0,38 | 0,3 % |
| depto RM general | 19.110 | 11,5 | 11,4 | 13,7 | 1,024 | −0,05 | 11 % |
| depto RM económico | 3.438 | 12,3 | 12,2 | 15,6 | 1,041 | −0,24 | 7 % |
| depto regiones general | 11.914 | 12,1 | 11,9 | 14,4 | 1,038 | −0,10 | 5 % |
| depto regiones económico | 2.298 | 15,1 | 14,7 | 18,7 | 1,031 | −0,11 | 4 % |

Las cifras móviles coinciden con el arnés fijo (casas RM general 11,5 en ambos; deptos 11,5 vs 12,1): dos muestras distintas, misma
fórmula, mismo error. Por semestre (2025S2, 2026S1, 2026S2) el error es estable dentro de ±0,6 puntos; en 2026S2, el único con avisos,
la oferta baja deptos regiones general de 12,7 a 11,6 y casas regiones general de 14,4 a 13,1. La oferta aún pesa poco en la ventana
completa porque la captura de avisos empezó en julio de 2026: en doce meses la ventana entera la tendrá.

La cifra que se publica en la ficha es la móvil de 12 meses de su celda (fórmula pura y con oferta, cada una con su COD, PRD y PRB);
el arnés fijo queda para el historial de corridas.

## Decimoctava corrida: el histórico de avisos de mayo y lo que la unidad no resuelve en deptos (26-12)

**Qué se hizo.** Se buscó histórico de avisos hacia atrás. Fuera de casa no existe: ningún portal ni repositorio público abre avisos históricos de Chile con
coordenadas, y las API de los portales solo exponen avisos vigentes. Dentro de casa sí: el scraper anterior a este proyecto dejó una **vista de mapa de la RM del 2 al 8 de
mayo de 2026** (149.345 avisos, 56 comunas, venta y arriendo, con coordenadas) y unos logs de julio de 2025 que resultaron ser 860
arriendos de Providencia (sin ventas; descartados). El snapshot de mayo se cargó a la serie de ofertas por la misma puerta que la corrida
diaria, con los precios en pesos convertidos a UF con la UF del 08-05-2026 (37.000 avisos). La captura queda así: mayo 2026 (RM) ·
18-07 → 17-08 (nacional, semanal) · 20-11 → hoy (16 comunas RM, diaria). Huecos: 8-05 → 15-07 y 17-08 → 20-11.

**Arnés móvil con el snapshot de mayo** (12 meses, las mismas 66.553 ventas):

| celda | ventas con aviso propio | error con oferta | error donde hay aviso propio |
|---|---|---|---|
| casa RM general | 4,1 % → 9,4 % | 11,4 → **11,0 %** | 4,9 % |
| casa RM económica | 1,0 → 2,6 % | 14,6 → 14,6 | 10,9 % |
| casa regiones general | 1,9 → 2,0 % | 13,4 → 13,5 | 6,4 % |
| depto RM general | 10,7 → 22,2 % | 11,4 → 11,4 | 10,7 % |
| depto RM económico | 6,6 → 14,1 % | 12,2 → **11,8** | 11,0 % |
| depto regiones general | 4,6 → 4,8 % | 11,9 → 11,9 | 9,1 % |

Regiones no cambia porque el scrape de mayo era solo RM. En casas el aviso propio sigue valiendo (4,9 %) y la cobertura se duplicó. En
deptos la cobertura también se duplicó y el error casi no se mueve.

**Diagnóstico en deptos: ¿es que el «propio» es otra unidad del edificio?** Se midió sobre las 37.483 ventas de deptos de los 12 meses
(`metodos/diag_propio_unidad.py`, solo lectura): 5.384 tienen un aviso a ≤40 m con m² ±10 % visto antes de la venta (14,4 %). La
dispersión del pedido respecto al precio pagado (mediana del desvío absoluto en ln) es **~10 % haga lo que se haga**: 10,4 % con un solo
candidato y 10,0 % con 4–10; 9,2 % si los m² del aviso calzan a ≤1 % y 12,5 % si difieren 6–10 %; 8,8 % con candidato único a ≤3 % de
m² contra 11,0 % el resto. El piso no se puede usar: lo dice el 2,6 % de los títulos (el SII lo trae en el 63 % de las unidades);
donde coincide (16 casos) la dispersión es la misma. Ponderar los candidatos por cercanía de m² (σ 3 %) no cambia nada (10,3 → 10,5 %
RM). Las ventas nuevas (primera venta) tienen otro descuento (pedido 2,6 % **bajo** el precio, contra 10,5 % sobre él en usadas), pero
separarlas gana ~0,6 puntos sobre el 14 % con aviso: ~0,1 punto en la cifra publicada.

**Qué dice.** En deptos el pedido publicado no es una señal fuerte del precio de cierre, aunque sea el mismo departamento: la dispersión
de ~9–10 % es la negociación, lo que entra o no en la escritura (estacionamiento, bodega) y el momento. Identificar la unidad exacta
(por piso, m² o dirección) no la reduce. Por eso la fórmula pura de deptos (11,5–11,9 %), que ya ancla en las ventas del propio
edificio, está a un punto del mejor caso con aviso. **No se construye el emparejamiento por unidad.** La palanca de deptos no está en la
oferta; está en las ventas del edificio (que ya se usan) y en limpiar qué incluye cada escritura. En casas, en cambio, la oferta sigue
siendo la palanca y lo que falta es cobertura: capturar todas las comunas, no solo 16 de la RM.

**Operación.** La ingesta diaria del monitor de ofertas había fallado hoy por dos causas ajenas a este proyecto, corregidas de paso: un
servicio aparte (simulador privado) mantenía la base abierta en lectura y bloqueaba al escritor; y la UF implícita se calculaba desde la
fecha máxima de escrituras, que el F2890 nuevo trae con una escritura fechada en 2027 (quedó acotada a fechas no futuras).

## Lo que sigue

- **Comparación prospectiva**: registro hecho el 26-12 (153 roles). El servicio B quedó completo el 27-12 (152 de 153); en enero de 2027, cruzar con el F2890 de noviembre–diciembre.
0. Hecho el 26-12 (`docs/DIAGNOSTICO_PRB_UNIVERSO_2026-12-26.md`): el PRB de las casas económicas de la RM medido contra otra venta del rol
   es +0,04 (era −0,32 contra el precio): artefacto del ruido del precio, no se corrige. En deptos económicos queda −0,11 a −0,16 real.
   El corte 1,5× avalúo queda validado por las gemelas vecinas; el filtro por desvíos sin avalúo no sirve (conserva el 87 % de las anómalas).
   La recuperación por gemelas de mercado (11.ª corrida) suma solo 1 % al universo y no mueve el error: queda activada, no es palanca.
1. Hecho el 26-12 (13.ª corrida): el rango de la grilla ahora es predicción conforme escalada (cobertura 75–80 %, antes 46 %).
2. Hecho el 26-12 (12.ª corrida): tramos por precio interpolado mejoran la precisión en deptos (hasta 2 puntos); la penalización corrige
   el PRB real en económico regiones y a medias en económico RM, con costo de error. Falta la decisión de Cris por celda.
2. Casas nuevas como dataset propio (gemelas nuevas difieren 4–6 %: ahí la vara es más exigente); hedónico de deptos por edificio.
3. Índice de ventas repetidas desde 2001 (`--desde 2002-01-01`, no necesita avalúo) y re-correr la oferta publicada cuando la captura PI
   cumpla 12 meses (mayo 2027 en la RM con el snapshot histórico) o cada vez que el SII publique un corte nuevo del F2890. La captura
   nacional de venta (344 comunas, dos veces por semana) queda propuesta en el monitor de avisos; sin ella las regiones no tendrán aviso propio.
4. ~~Ficha en lab.catastral.cl/tasacion~~ publicada el 27-12 como beta (`metodos/tasador.py` + `etl/build_tasacion_publica.py` + `api/` + `web/`). Falta mostrar el embudo (lista de comparables) y repetir el ETL con cada corte nuevo del F2890 o de los avisos.
