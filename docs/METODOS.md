# Métodos: cómo se preparan los datos, se corre, se corrige y se verifica cada fórmula

Complemento de `DISENO.md`. Allí están las fórmulas con sus fuentes (§2) y el tratamiento general de los datos (§3). Aquí, **por
fórmula**, lo que falta para construir cada tasación: qué tabla se arma para ella, cómo se corre, qué correcciones tiene permitidas
y qué pruebas dicen que la fórmula está bien aplicada. Las cinco tasaciones se publican lado a lado para el mismo predio; el
arnés `backtest/` las mide a todas con las mismas métricas, cada una sobre sus propios sujetos (§0). La línea base de partida está en `backtest/RESULTADO.md`.

Convención de tablas: `tf_` (hechos) para la capa común; `td_` para el dataset de cada fórmula; `tm_` para los modelos ajustados (coeficientes, ratios,
índices); `tr_` para los resultados por predio. Todas llevan `corte` (fecha de la base de ventas) y `version` (hash del código).

## 0. Capa de hechos y un dataset por fórmula

**Regla (25-12):** no hay un dataset compartido. Lo común es solo la **capa de hechos**, que no toma decisiones de ninguna fórmula; encima,
**cada fórmula arma su propio dataset** (`td_<formula>`) con sus reglas de qué venta entra, su limpieza y **sus propios sujetos de
prueba** (`td_<formula>_sujetos`). Las fórmulas se comparan por celda (tipo × zona) con las mismas métricas, no con la misma muestra:
un sujeto que una fórmula no puede tasar no es un sujeto de esa fórmula. Y **casas y departamentos no comparten fórmula**: la casa es
suelo + construcción, que se mueven distinto; el departamento es una unidad dentro de un edificio.

Capa de hechos (`metodos/insumos.py`):

| Tabla | Contenido | Regla (de DISENO §3) |
|---|---|---|
| `tf_ventas` | una fila por venta F2890 desde 2018, con monto en UF | sin duplicados exactos; UF del día de `tf_uf_dia`; paquete por (comuna, fecha, UF) → `es_paquete_chico` (2–3 roles, avalúo del conjunto) y `es_lote_proyecto` (> 3); **avalúo del semestre de la venta** (`av_origen`); atributos del rol en ese semestre; `edad_en_venta`; `es_primera_venta_nueva` |
| `tf_rol` | atributos vigentes del rol | tipo (casa / depto / sitio / otros) por destino y bien común; región; AH; ubicación verificable |
| `tf_submercado` | tres niveles por rol | comuna × tipo (sm1); AH × tipo con ≥ 200 ventas en 36 meses (sm2); edificio para deptos (sm3) |
| `tf_embudo` | por comuna × tipo, qué bota cada regla general | alerta si una celda con ≥ 200 ventas queda bajo el 70 % usable |
| `tm_indice` | índice de tiempo (ya construido: `vr_indice`) | se usa cuando la ventana supera 12 meses |

Datasets por fórmula (`metodos/datasets.py`; cada uno deja su embudo en `td_embudo`):

| Dataset | Fórmula | Qué venta entra | Sujetos de prueba |
|---|---|---|---|
| `td_ancla_casa` | ancla fiscal de casas (§1) | casa, un rol por escritura, avalúo del semestre, terreno y construcción conocidos, **ratio 0,4–6** (el tope 3,0 de los comparables bota el 19 % de las casas reales), cuota de suelo del rol (valor AH × terreno / avalúo) | 400 RM + 400 regiones de las ventas desde 2025-04 que cumplen lo mismo |
| `td_ancla_depto` | ancla fiscal de deptos (§1) | depto, paquete chico permitido (avalúo del conjunto), sin lotes, construcción conocida, ratio 0,4–4, bandera nueva / usada | ídem; las primeras ventas entran (son la mitad del mercado 2025) |
| `td_costo_casa` | costo de casas (§4) | `td_ancla_casa` con semestre ≥ 2022S1 y líneas de construcción valuables del semestre de la venta (Res. 143) | ídem, del propio dataset |
| `td_hed_casa` | hedónico y grilla de casas (§2, §3) | `td_ancla_casa` con ubicación verificable y material / calidad legibles | ídem, del propio dataset |
| `td_hed_depto` | hedónico de deptos (§2) | por construir | |
| `td_grilla_depto` | comparables con grilla de deptos (§3) | por construir | |
| `td_renta_*` | renta (§5) | por construir | |

Dos reglas que valen para todos los datasets (25-12): (1) **precio declarado al avalúo** (`|ratio − 1| < 5 %`) fuera: es el mínimo
tributario, no un precio; (2) **segmento por avalúo**, observable antes de tasar: económico (casas con avalúo < 700 UF, deptos < 800 UF) y
general, con parámetros propios por segmento y sujetos de prueba propios; la vivienda económica se tasa por su **villa** (AH × tipo)
cuando el AH junta ≥ 30 ventas, porque sus casas son iguales entre sí y distintas del resto de la comuna.

Diagnóstico común: si una regla de un dataset bota más del 30 % de las ventas de una comuna, se revisa la regla antes de seguir.

**Universo de venta de mercado (26-12).** Una escritura con precio bajo el avalúo fiscal no es un precio de mercado (herencias,
adjudicaciones, ventas parciales, precios pactados): la grilla yerra 160 % en ellas y entre 1× y 1,5× del avalúo las casas gemelas difieren
49 %. Todos los datasets de casas se limitan a **precio pagado ≥ 1,5 × avalúo del semestre** (`datasets.py --mercado-casa 1.5`), el embudo
publica la fracción excluida (31 % de las casas) y la ficha declara que a esas escrituras no les aplica la tasación. Con ese universo la
grilla puro mercado da 12 % y COD 16 en casas de la RM (`metodos/RESULTADO.md`, novena y décima corridas). En deptos la misma regla sobre el
ratio del conjunto vendido (`--mercado-depto 1.5`, excluye el 26 %) deja el ancla en 14,1 % y COD 15,1 en la RM (10.ª corrida). El corte 1,5× quedó validado el 26-12 contra las gemelas vecinas
(`docs/DIAGNOSTICO_PRB_UNIVERSO_2026-12-26.md`); la recuperación «paga como sus gemelas de mercado» (`--recuperar-gemelas`, tramo 1,05–1,5×,
0,8–1,25 de ≥ 3 gemelas de mercado a ≤ 300 m) está activada, suma 1 % y no cambia el error (11.ª corrida).

**La oferta publicada (26-12).** Cruce de avisos de Portal Inmobiliario (desde julio 2026) con las ventas: el 2,4 % de las ventas tiene aviso;
donde existe, el precio pedido menos 8–9 % predice el pagado con 9–11 % de error en casas generales usadas (igual que la grilla), y peor en
económicas (descuento 15–17 %, error 17–21 %). Es un afinador de la fórmula cuando hay aviso, no un método (`metodos/ofertas_match.py`).

### 0b. Dos arneses, con propósitos distintos (26-12)

| Arnés | Sujetos | Para qué | Dónde |
|---|---|---|---|
| **Fijo** | 400 ventas de mercado por celda (tipo × zona × segmento) sorteadas una vez y **congeladas por llave natural** (rol, fecha, UF) en `td_sujetos_fijos`; `id` se renumera en cada refresco, por eso no sirve de llave | comparar versiones del método entre sí: todas las corridas de `RESULTADO.md` miden sobre los mismos casos | `datasets.py` (reusa los congelados; `--fijar-sujetos` vuelve a sortear) → `bt_resultados`, `bt_metricas` |
| **Móvil** | **todas** las ventas de mercado de prueba de los **últimos 12 meses** (ventana que se redibuja en cada refresco), con desglose por semestre | la cifra que se publica: «cuánto nos equivocamos hoy», para la fórmula pura y para la fórmula con la oferta publicada, con COD, PRD y PRB | `oferta_insumo.py` → `bt_movil` (una fila por celda, ventana y fecha de corrida; el historial se conserva) |

Se descartó tener dos ventanas móviles con cortes distintos: darían dos cifras parecidas sin propósito distinto. El semestre entra como
desglose dentro de la ventana de 12 meses porque coincide con la vigencia del avalúo.

**Fuga del índice (medida y cerrada el 26-12).** El índice de ventas repetidas se estima con todas las ventas, incluidas las posteriores a
cada sujeto; un tasador en vivo solo tiene el índice hasta el trimestre anterior. `indice/ventas_repetidas.py --vintages auto` re-estima
las series H_* con los pares cerrados antes de cada trimestre de corte (`vr_indice_vintage`) y `metodos/fuga_indice.py` tasa los sujetos
fijos con ambos índices. Resultado: en casas el índice completo regalaba 0,3–0,7 puntos de error (regiones general 0,67); en deptos nada
(P_int se construye con vecinos del mismo período). La grilla del arnés usa desde entonces el índice vintage (`--indice-vintage`).

## 1. Ancla fiscal (DISENO §2.6): `V = Avalúo_t × r̂(submercado, tramo, …)`, una por tipo

**Preparar.** `td_ancla_casa` y `td_ancla_depto` (§0). `r = venta / avalúo del semestre`; en deptos vendidos con estacionamiento o
bodega, del conjunto.

**Correr.** Por submercado sm1 (comuna × tipo), ajuste de Huber:
- casas: `ln r = a + b·(ln Av − m) + c·(cuota_suelo − m_c)`; la cuota de suelo es valor AH × terreno / avalúo y separa la casa cuyo
  valor es el terreno de la casa cuyo valor es lo construido;
- departamentos: `ln r = a + b·(ln Av − m) + d·nueva`; `nueva` = primera venta de una unidad nueva.
Las pendientes se encogen hacia las de región × tipo (`k = n/(n+100)`); con n < 30 se usan las regionales. Rango = `Av × exp(ln r̂ + q10 … q90)`
de los residuos del submercado (calibrado al 80 %). Todo se publica: `tm_ancla_casa`, `tm_ancla_depto`.

**Corregir.** Si la ventana de ratio deja fuera más del 30 % de una comuna, se revisa; si `b` regional cambia de signo entre regiones
se publica por región. Reajuste del avalúo entre su semestre y la fecha de tasación con la cadena SII, no con el IPV.

**Verificar que está bien aplicada.** (a) El residuo mediano es el mismo para cuota de suelo alta y baja (casas) y para nueva y usada
(deptos): dentro de ±10 %, si no la corrección no bastó. (b) Ratio mediano por semestre estable salvo en el reavalúo. (c) PRD de
entrenamiento 0,98–1,03 y **PRB** por celda en el arnés (el PRD fuera de muestra se sesga hacia arriba con COD alto). (d) COD por
submercado publicado.

### 1b. Corrección de regresividad (solo donde el sesgo es real)

El PRB se mide contra un valor independiente del precio de la propia escritura (otra venta del mismo rol traída a la fecha), porque
medido contra el precio pagado está inflado por el ruido del precio (`docs/DIAGNOSTICO_PRB_UNIVERSO_2026-12-26.md`). Donde el sesgo
real supera 0,10 (deptos económicos), `metodos/regresividad_depto.py` ofrece dos correcciones publicables sobre el mismo ancla:
**tramos** (coeficientes por tercil del precio interpolado del edificio, NYC) y **penalización de regresividad** al ajustar (Cook County,
λ en el embudo). Resultados y trade-off en `metodos/RESULTADO.md`, duodécima corrida. En casas de la RM no se corrige: el sesgo era artefacto.

**Variante publicada (decisión 26-12):** tramos en todas las celdas; penalización λ=30 solo en el económico de regiones, la única celda donde corrige el sesgo sin costo de error. En el económico de la RM se publica el ancla por tramos y se declara el PRB (−0,17).

## 2. Hedónico por submercado (DISENO §2.2): `ln P = α_s + Σ β_k x_k + γ_q + ε`

**Preparar.** `tf_hed`: ventas limpias de 48 meses con atributos del rol **en el semestre de la venta**: ln(m² construido),
ln(m² terreno) en casas, edad y edad², calidad y material de la línea dominante (categóricas), ln(avalúo del semestre), piso o
n_pisos si existe, dummies de trimestre `γ_q`, efecto fijo de submercado `α_s`. Recorte: fuera del p1–p99 del unitario dentro del
submercado. Nunca dirección ni dueño.

**Correr.** Una regresión por región × tipo con efectos fijos de submercado nivel 1 (comuna × tipo), robusta (Huber). Predicción
para el sujeto en la fecha de tasación: `P̂ = exp(x'β̂ + α̂_s + γ̂_hoy + σ²/2)`; rango por cuantiles de los residuos del submercado
(p10–p90), no por ±σ normal.

**Corregir.** (a) Submercados chicos: `α_s` encogido hacia la comuna (modelo jerárquico o ridge sobre los efectos fijos); el peso
del encogimiento se publica. (b) Dependencia espacial de los residuos (Dubin 1998, Pace y Hayunga 2020): se mide el I de Moran de los
residuos por comuna; si es significativo, corrección por el **promedio ponderado por distancia de los residuos de los 10 vecinos
vendidos** (kriging simple), sumado a la predicción; la corrección se publica aparte del valor base. (c) Retador: árboles con
gradiente sobre los residuos (§2.8); solo entra si mejora el arnés y se publica con contribuciones SHAP.

**Verificar.** (a) Signos y magnitudes: β de ln(m²) entre 0,6 y 1,1; de edad negativo; de ln(avalúo) positivo. Un signo contrario es
un error de datos (destino heredado, m² por rol en vez de por línea). (b) Residuos por tramo de cada variable (10 tramos): mediana
≈ 0 en todos; una curva indica forma funcional mal puesta. (c) R² dentro del submercado > 0,5 en deptos; si es menor, falta el
edificio como efecto. (d) Validación temporal estricta: ajustar con ventas hasta t, predecir las de t+1..t+4 trimestres (es lo que
hace el arnés). (e) Estabilidad: los β de dos ventanas consecutivas no difieren más que 2 errores estándar.

**Casas (25-12, `metodos/hedonico_casa.py`, dataset `td_hed_casa`).** Variables separadas, no el avalúo total: ln terreno, ln
construcción, edad y edad², calidad (1–5), material (dummies), ln valor AH del suelo, ln avalúo, estacionalidad. Efecto fijo por
**villa** (AH con ≥ 20 ventas; si no, comuna), estimado within; pendientes por región × segmento (económico / general) con Huber, o de
la zona si la región tiene < 1.500 ventas. **Corrección espacial**: media ponderada por distancia del residuo de las 10 ventas más
cercanas (≤ 1 km, mismo segmento), encogida por n/(n+5). Rango = cuantiles p10–p90 del residuo de la villa. Pendientes publicadas en
`tm_hed_casa_beta`, efectos en `tm_hed_casa_alpha`.

## 3. Comparables con grilla de ajustes (DISENO §2.1): `V = Σ w_i · P_i · Π_k a_ik`

**Preparar.** `tf_comp`: las mismas ventas de `tf_hed`, con su punto, fecha y atributos. Los **coeficientes de ajuste `a_ik`
salen del hedónico** del submercado (Colwell, Cannaday y Wu 1983): `a_ik = exp(β_k (x_sujeto − x_i))`; el ajuste por tiempo usa
`tm_indice`.

**Correr.** Candidatos: mismo submercado, radio 500 → 2.000 m, 36 meses, ≥ 6; si el sujeto es depto, primero el **mismo edificio**.
Peso `w_i` = kernel gaussiano sobre una distancia de similitud (distancia física, diferencia de m², de edad y de fecha, cada una
normalizada por su desviación en el submercado); se publican los 6–12 comparables con su precio, sus ajustes uno a uno y su peso.
Rango = p25–p75 de los precios ajustados ponderados.

**Corregir.** (a) Ajuste total > 25 % en un comparable → se baja su peso a la mitad (Appraisal Institute: un comparable que hay que
ajustar mucho no es comparable). (b) Si la dispersión de los precios ajustados (CV) supera 0,35, se amplía el radio antes de bajar
el n (regla heredada de una demo anterior). (c) Paquetes: un comparable vendido en paquete entra con la superficie total del paquete, nunca con la del rol.

**Verificar.** (a) La dispersión de los precios ajustados debe ser **menor** que la de los precios sin ajustar; si no, la grilla
empeora y se revisan los β. (b) El valor de la grilla y el del hedónico para el mismo sujeto difieren menos de 10 % en la mediana
del submercado (son la misma información en dos formas). (c) Prueba de dejar uno fuera sobre los propios comparables: el error
mediano al tasar cada comparable con los otros es el error que se publica para el sujeto.

**Casas (25-12, mismo script).** Comparables = ventas del mismo segmento en 36 meses dentro de 500 → 2.000 m hasta juntar 8, cada una
ajustada con las β del hedónico de casas (`exp(β·(x_s − x_i))`, ajustes > 1,5 en ln se descartan) y traída a la fecha con el índice
regional de casas; peso gaussiano en distancia (σ 400 m) y en tamaño del ajuste (σ 0,25); valor = mediana ponderada, rango p25–p75. Resultado 25-12: la
mejor fórmula de casas en las cuatro celdas (`metodos/RESULTADO.md`, cuarta corrida). **Sexta corrida: la grilla rinde igual o mejor sin
el avalúo como variable** (ajustes solo por ln terreno, ln construcción, edad y edad², con pendientes estimadas dentro de la villa sobre
precios pagados, `metodos/sin_avaluo.py`): esa es la fórmula de casas que se adopta; el avalúo queda solo como filtro de ventas no de
mercado (ventana 0,4–6 y «≥ 5 % del avalúo»), porque sin ese filtro todo empeora 3 a 8 puntos. **Séptima corrida: las variables de ajuste
las elige un lasso dentro de la villa** (`metodos/lasso_casa.py`): construcción, calidad, terreno, material, edad, nueva/usada; con ellas la
grilla da **18,0 % en la RM y 20,5 % en regiones** (`sin_avaluo.py --limpieza-avaluo --variables lasso`).

**Rango de la grilla (26-12).** Nunca la dispersión de los vecinos (cubre el 50 % por construcción y en el arnés cubría el 46 %).
El rango es predicción conforme escalada: cuantiles 10 y 90 del residuo ln(pagado/estimación) dividido por la dispersión de los
comparables, calibrados en el último año de entrenamiento por zona × segmento (`sin_avaluo.py --calibrar-rango`, tabla
`tm_grilla_casa_rango_limpio_lasso`), aplicados a la dispersión de cada caso. Verificación: pagado dentro del rango 75–82 % en las
cuatro celdas (`metodos/RESULTADO.md`, 13.ª corrida). Vale para cualquier fórmula: el rango se calibra con residuos propios, no con ±σ ni con vecinos.

**Pool de comparables (26-12):** todas las ventas anteriores a la fecha de la venta tasada, incluidas las del periodo de prueba (`--comparables-hasta-la-venta`); nunca la venta propia ni nada posterior. Betas y calibración del rango, solo del entrenamiento.

**Tasador en vivo (`metodos/tasar_rol.py`, 26-12):** la misma fórmula del arnés aplicada a roles sin venta a la fecha de hoy: atributos del catastro 2026S2, UF del último día conocido, índice del último trimestre confiable, pool de comparables con todas las ventas de mercado anteriores a hoy (nunca el rol propio), rango calibrado; deptos con la ancla publicada (tramos por precio interpolado del edificio, cortes persistidos en `tm_depto_tramo_cortes`). Es el motor de la ficha pública y del registro prospectivo.

## 3b. La oferta publicada como insumo declarado (26-12)

Dos señales del Portal Inmobiliario, siempre vistas antes de la fecha de tasación: los **avisos vecinos** (≤ 300 m, m² 0,8–1,25×, sin
proyectos; mediana ponderada del UF/m² pedido por los m² del sujeto, menos el descuento pedido→pagado de la celda, con peso n/(n+k)) y el
**aviso propio** (≤ 40 m, m² 0,9–1,1×; pedido menos el descuento, con peso v). Descuento, k y v se calibran por celda con validación
cruzada (`metodos/oferta_insumo.py`, tabla `tm_oferta_insumo`). Se publican por separado la fórmula pura (valor según las ventas) y la
cifra con oferta, cada una con su error. Resultado: los vecinos aportan 0–1,4 puntos; el aviso propio baja el error de casas de 10 % a
4,7 % (RM) y 6,6 % (regiones) donde existe. Regla: la oferta es estadística de la zona y del aviso, nunca identidad de personas.

**Qué no hace (medido el 26-12).** En deptos el aviso propio no identifica la unidad y tampoco hace falta: la dispersión del pedido
respecto al precio pagado es ~10 % aunque el aviso sea del mismo departamento (candidato único, m² iguales, piso coincidente), así que
emparejar por piso o m² no reduce el error y la fórmula pura, anclada en las ventas del propio edificio, queda a un punto del mejor caso.
El insumo de oferta pesa en casas, donde el aviso es la casa. La serie de avisos parte en mayo de 2026 (RM) y es nacional solo desde que
la captura lo sea; donde no hay aviso, la cifra con oferta coincide con la fórmula pura y se declara.

## 4. Costo de reposición depreciado, para casas (DISENO §2.4): `V = k_s·Suelo + k_c·Σ_líneas VUC·SC·CE·DP·FC`

**Preparar.** `td_costo_casa` (§0): las líneas de construcción del rol **en el semestre de la venta** (material, calidad, año, m², condición
especial), valorizadas con `metodos/res143.py` (Anexo 5 VUC al 2S2021 reajustado con la cadena semestral del SII; depreciación Anexo 3
congelada en 2021; factor comunal); suelo = valor unitario del área homogénea SII × m² de terreno, llevado al semestre de la venta con la
misma cadena. Paridad: suelo + construcción reconstruidos contra el avalúo del semestre (`paridad`), publicada.

**Correr.** Por submercado sm1, Huber en términos relativos al avalúo: `V/Av = k_s·S/Av + k_c·C/Av`; `k_s` y `k_c` son cuánto paga el
mercado por cada peso fiscal de suelo y de construcción, encogidos hacia los de la región; rango por cuantiles del residuo logarítmico.
Variante `--fiscal-puro` (`k = 1`): el avalúo reconstruido tal cual, para medir qué aporta la calibración.

**Corregir.** (a) `k_s` por AH donde hay ventas de sitios (suelo observado); (b) depreciación de mercado: `venta / estimación` por tramo
de edad (`tm_costo_casa_diag`), si se aparta de 1 en más de 10 % en un tramo, la depreciación fiscal no basta y se publica la curva de
mercado; (c) nivel 2 (AH × tipo) donde hay n.

**Verificar.** (a) Paridad: la reconstrucción cae dentro de ±5 % del avalúo en la mayoría de los roles; un rol que no cuadra tiene una
línea mal leída o un AH mal asignado. (b) `k_s` y `k_c` dentro de 0,5–3,0. (c) En casas nuevas (edad < 5) la estimación se acerca a
la venta (diferencia mediana < 15 %); en casas viejas el costo tiende a sobrestimar y se declara.

## 5. Renta capitalizada (DISENO §2.5): `V = NOI / c`

**Preparar.** `tf_arriendo`: avisos de arriendo del Portal Inmobiliario por edificio (deptos) o hexágono H3 res. 8 (casas), con
m², dormitorios y precio pedido por m²; ventana 6 meses; sin vendedor ni dirección (estadística por zona, decisión 17-12).
`tf_cap`: en los mismos edificios u hexágonos, precio de venta por m² de `tf_ventas` (12 meses). Tasa `c` = arriendo anual / precio,
por submercado.

**Correr.** `Renta bruta anual` = arriendo pedido por m² × m² del sujeto × 12 × (1 − brecha pedido/pagado) ; `NOI` = renta bruta ×
(1 − vacancia − gastos no recuperables); `V = NOI / c`. Cada factor se publica con su fuente y su n.

**Corregir.** (a) Brecha pedido/pagado de arriendos: no la tenemos medida; se usa como proxy la brecha medida en ventas por m²
(+7 a +12 %) y se declara como supuesto hasta medirla. (b) Vacancia y gastos: parámetros publicados (vacancia 5 %, gastos 15 % de
partida), con análisis de sensibilidad de ±5 puntos en la ficha. (c) `c` nunca se toma de la literatura: sale de los mismos
edificios o hexágonos; donde n < 10 se sube al submercado y se declara.

**Verificar.** (a) `c` por submercado dentro de 3–9 % anual; fuera, hay mezcla de tipos (estacionamientos en el pool). (b) El
valor por renta y el de comparables para el mismo sujeto no difieren más de 20 % en la mediana del submercado; si difieren, el
mercado está pagando expectativa de plusvalía y eso se publica como tal. (c) La brecha pedido/pagado se mide cuando haya arriendos
cerrados (fuente pendiente) y reemplaza el proxy.

## 6. Reconciliación y publicación

Las cinco tasaciones se muestran juntas, cada una con su embudo, su n, su rango y el error medido en el arnés para su celda
(tipo × zona). Valor de referencia = media ponderada por el inverso del error cuadrático medio de cada método en esa celda (los
pesos se publican); si dos métodos difieren más de 25 %, la ficha lo dice en la primera línea y no esconde la diferencia detrás del
promedio. Lo que se publica es un valor de referencia con evidencia, no una tasación certificada (RICS, DISENO §2.8).

## 6b. Controles de techo (no son fórmulas del proyecto)

Gradient boosting (`metodos/gbm_techo.py`) y redes neuronales (`metodos/red_casa.py`: MLP con embeddings y red de vecinos con atención)
se corren sobre los mismos sujetos para saber cuánto más se puede sacar de las mismas variables con un modelo flexible. Resultado 25/26-12:
ninguno gana a la grilla puro mercado (`metodos/RESULTADO.md`, quinta y octava corridas). Se vuelven a correr cuando entren variables nuevas.

## 7. Orden de construcción

1. Capa de hechos `tf_*` (hecho el 25-12) y datasets por fórmula `td_*` (§0).
2. Ancla fiscal por tipo (§1) → arnés sobre sus sujetos (hecho el 25-12: `metodos/RESULTADO.md`).
3. Costo de casas (§4) → arnés sobre sus sujetos (hecho el 25-12).
4. Hedónico de casas y grilla de casas (§2, §3) → arnés (hecho el 25-12: la grilla gana; los atributos fiscales no agregan sobre el avalúo).
5. Hedónico de departamentos por submercado / edificio (§2) y grilla de deptos (§3) → arnés.
6. Oferta publicada (`ofertas.duckdb`) como insumo de casas usadas: prueba armada en `metodos/ofertas_match.py`, bloqueada hasta que el SII
   publique escrituras posteriores a marzo de 2026 (los avisos empiezan en julio de 2026); renta (§5) donde haya arriendos.
7. Reconciliación por tipo y ficha en `lab.catastral.cl/tasacion`.
