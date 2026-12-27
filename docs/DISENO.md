# Tasación abierta — diseño (borrador 2026-12-25)

Proyecto del espacio abierto de catastral.cl (`catastral-cl`): una tasación cuyo cálculo se puede leer de punta a punta.
Frente a las tasaciones de caja negra del mercado, aquí cada número sale de una fórmula publicada, con sus fuentes, los
comparables que usó, los que descartó y por qué, y un error medido contra ventas reales.

Principio: **la fórmula no es el secreto; la evidencia sí.** La literatura de tasación es pública desde hace cincuenta años. Lo que
nadie publica es qué comparables usó y con qué ajustes. Nosotros tenemos 2,2 millones de compraventas reales (F2890) con fecha,
monto y rol, y el avalúo fiscal por línea de construcción. Eso permite hacer lo que la literatura describe, a la vista.

Las fuentes se verificaron bibliográficamente el 25-12-2026 (título, autores, revista, año); los textos completos no se releyeron
para este borrador. Antes de citar un resultado numérico de un paper, leerlo.

---

## 1. Los cuatro enfoques de la literatura y a qué inmueble chileno sirve cada uno

| Enfoque | Idea | Dónde aplica en Chile | Dato nuestro que lo alimenta |
|---|---|---|---|
| **Comparables** (market approach, sales comparison) | El valor es lo que se pagó por inmuebles parecidos, ajustado por las diferencias | Casas, departamentos, oficinas, locales, sitios urbanos, agrícola con suficientes ventas | F2890 (monto, fecha, rol), ficha SII (superficies, año, clase/calidad, destino), coordenada del predio |
| **Hedónico** (regresión de precios implícitos) | El precio es la suma de lo que vale cada atributo | Mercados densos (RM, Valparaíso, Concepción): deptos y casas | Lo mismo, con más de ~200 ventas por submercado |
| **Costo** (cost approach) | Terreno + lo que costaría reponer la construcción, menos depreciación | Industria, bodegas, equipamiento, inmuebles sin mercado de comparables | Avalúo fiscal por línea (Res. 143/2021) y valor de suelo del área homogénea |
| **Renta** (income approach) | El valor es la renta que produce, capitalizada | Oficinas, locales, deptos de inversión | Ofertas de arriendo (monitor PI) frente a ventas de la misma zona |

Las normas que ordenan estos enfoques: IVS 105 «Valuation Approaches and Methods» (IVSC, edición 2022; en la edición 2025 el
capítulo pasó a IVS 103) [[1]] y el manual del Appraisal Institute, *The Appraisal of Real Estate*, 15.ª ed. (2020) [[2]].

---

## 2. Fórmulas, con sus fuentes

### 2.1 Comparables con grilla de ajustes

```
V = Σ_i w_i · P_i · Π_k a_ik          i = comparable, k = atributo
```
`P_i` precio del comparable, `a_ik` ajuste multiplicativo por cada diferencia (superficie, antigüedad, calidad, distancia, fecha),
`w_i` peso del comparable, Σ w_i = 1.

| Pieza | Fuente | Qué aporta |
|---|---|---|
| Fundamento de la grilla (aditiva en $, aditiva en %, multiplicativa) | Colwell, Cannaday y Wu (1983), «The Analytical Foundations of Adjustment Grid Methods», *AREUEA Journal* 11(1):11-29 [[3]] | Demuestra que la grilla multiplicativa es la forma coherente con un modelo log-lineal de precios: los ajustes salen de la regresión hedónica del submercado, no de la opinión del tasador |
| Cuántos comparables y con qué pesos | Vandell (1991), «Optimal Comparable Selection and Weighting in Real Property Valuation», *AREUEA Journal* 19(2):213-239 [[4]]; Gau, Lai y Wang (1992), extensión, 20(1):107-123 [[5]] | Pesos de mínima varianza: no basta «los tres mejores»; los comparables parecidos entre sí aportan menos información de la que parece |
| Vecinos más cercanos en vez de grilla | Isakson (1986), «The Nearest Neighbors Appraisal Technique», *AREUEA Journal* 14(2):274-286 [[6]] | Una sola distancia multiatributo para elegir comparables; en su muestra fue más exacta que la grilla y que el hedónico |
| Compromiso cantidad/parecido | Kummerow, «Error Trade-offs in Selection of Comparable Sales for Residential Valuations» (PRRES) [[7]] | Más comparables bajan la varianza pero suben el sesgo por diferencias; el radio y el tope de n se eligen midiendo |

**Lo que ya hicimos con esto:** una demo anterior usa radio por tipo, filtros explícitos, P25–mediana–P75 y grado A/B/C
con memoria de cálculo; `casa/etl/tasacion.py` usa comparables de barrio con rango p10–p90 validado (cobertura 78 %). Ninguno de los dos
calcula ajustes `a_ik` desde una regresión: usan filtros de parecido. Ese es el salto que propone Colwell et al.

### 2.2 Hedónico

```
ln P = α + Σ_k β_k · x_k + Σ_j γ_j · submercado_j + δ · t + ε
```
`x_k` atributos (ln m² construidos, ln m² terreno, antigüedad, clase y calidad SII, piso, estacionamiento, bodega), `submercado_j`
efectos fijos de barrio o comuna, `t` tiempo. El precio implícito del atributo k es `β_k`.

| Pieza | Fuente | Qué aporta |
|---|---|---|
| Teoría de precios implícitos | Rosen (1974), «Hedonic Prices and Implicit Markets», *Journal of Political Economy* 82(1):34-55 [[8]] | Por qué el precio se descompone en atributos y qué significa cada coeficiente |
| Estado del arte y taxonomía | Hill (2013), «Hedonic Price Indexes for Residential Housing: A Survey, Evaluation and Taxonomy», *Journal of Economic Surveys* 27(5):879-914 [[9]] | Qué especificaciones funcionan, y la prioridad de métodos espaciales con datos georreferenciados |
| Dependencia espacial (los vecinos se parecen) | Dubin (1998), «Predicting House Prices Using Multiple Listings Data», *JREFE* 17(1):35-59 [[10]]; Bourassa, Cantoni y Hoesli (2010), «Predicting House Prices with Spatial Dependence», *Journal of Real Estate Research* 32(2):139-160 [[11]] | Kriging y modelos geoestadísticos con submercados mejoran la predicción frente a OLS; Bourassa et al. (2007) muestran que definir bien los submercados rinde más que el método espacial sofisticado |
| Heterogeneidad espacial (el m² vale distinto en cada barrio) | Brunsdon, Fotheringham y Charlton (1996), *Geographical Analysis* 28(4), regresión geográficamente ponderada (GWR) [[12]] | Coeficientes que varían en el espacio; aplicado a precios de vivienda por Fotheringham, Crespo y Yao (2015) |
| **Chile** | Figueroa y Lever (1992), «Determinantes del precio de la vivienda en Santiago: una estimación hedónica», *Estudios de Economía* 19(1):67-84 [[13]]; Sagner (2009), «Determinantes del precio de viviendas en Chile», DTBC 549 y *El Trimestre Económico* 78(312) (2011) [[14]]; Idrovo y Lennon (2011), índice hedónico de viviendas nuevas del Gran Santiago, CChC DT 65 [[15]] | Qué atributos han resultado significativos en Santiago (superficie, antigüedad, metro, nivel socioeconómico del barrio, zonificación del PRC) y cómo se ha especificado el modelo en Chile |

**Lo que ya hicimos:** `/fichaPropiedad` corre un hedónico con comparables a < 1 km y obtiene R² de 0,13–0,28: con pocas ventas y
sin submercados el modelo no sirve. Confirma a Bourassa et al.: primero los submercados.

### 2.3 Ajuste por tiempo (índice de precios)

Todo comparable de otra fecha se trae a hoy con un índice `I(t)`: `P_i,hoy = P_i · I(hoy) / I(t_i)`.

| Pieza | Fuente | Qué aporta |
|---|---|---|
| Ventas repetidas | Bailey, Muth y Nourse (1963), «A Regression Method for Real Estate Price Index Construction», *JASA* 58(304):933-942 [[16]]; Case y Shiller (1989), «The Efficiency of the Market for Single-Family Homes», *AER* 79(1):125-137 [[17]] | El mismo inmueble vendido dos veces controla por calidad sin atributos; Case-Shiller pondera por el tiempo entre ventas |
| **Chile, el índice oficial** | Banco Central de Chile, *Índice de Precios de Vivienda*: EEE 107 (2014) metodología y EEE 139 (2022) depuración [[18]] | Se construye con las mismas F2890 que usamos, por estratificación mixta, trimestral con 120 días de rezago. Es el índice de referencia; el nuestro (ventas repetidas sobre F2890) se contrasta con él |
| Chile, antecedentes | Parrado, Cox y Fuenzalida (2009), «Evolución de los precios de viviendas en Chile», *Economía Chilena* 12(1):51-68 [[19]] | Primeros índices con datos administrativos |

**Lo que ya hicimos:** el método de plusvalía con IPV (interno) y la serie de mediana de comparables por semestre en una demo anterior.
Falta el índice propio de ventas repetidas: tenemos los pares (mismo rol, dos F2890).

### 2.4 Costo de reposición depreciado

```
V = Suelo + Σ_líneas VUC_clase,calidad · SC · CE · DP(edad) · FC_comuna · CC · R
```
`VUC` valor unitario de construcción, `SC` superficie, `CE` condición especial, `DP` depreciación por edad, `FC` factor comunal,
`CC` factor de comercio (solo centro de Santiago), `R` reajuste a moneda de hoy.

| Pieza | Fuente | Qué aporta |
|---|---|---|
| Enfoque de costo y depreciación (física, funcional, económica) | IVS 105, sección Cost Approach [[1]] | Marco: costo de reposición menos obsolescencias |
| **Tablas chilenas** | SII, Res. Ex. 143/2021: Anexo 3 (método, CE, DP, FC) y Anexo 5 (VUC por clase y calidad, $ 2S2021) [[20]]; «Guía de cálculo del avalúo» del SII [[21]] | Las tablas públicas con las que el Estado tasa la construcción de cada predio del país; vigentes hasta el 31-12-2026 (Res. 22/2026) |
| Valor de suelo | Anexo 2 de la misma resolución (áreas homogéneas) | El valor unitario de suelo AH; es valor fiscal, no de mercado: se usa como piso y como ancla |

**Lo que ya hicimos:** un proyecto anterior reproduce la fórmula con paridad 60/60 contra certificados reales y dejó el diseño
para la base nacional. Aquí el costo de reposición ya está resuelto.

### 2.5 Renta capitalizada

```
V = NOI / c          NOI = renta anual − gastos del dueño;  c = tasa de capitalización observada en la zona
```

| Pieza | Fuente | Qué aporta |
|---|---|---|
| Capitalización directa | IVS 105, Income Approach [[1]]; *The Appraisal of Real Estate*, 15.ª ed., capítulos de capitalización directa [[2]] | Definición de NOI y de la tasa; cuándo usar capitalización directa y cuándo flujo descontado |
| Chile | Sin paper verificado para `c` por zona; las tasas publicadas por consultoras (informes CMF, CBRE, Colliers, GPS) son opiniones, no transacciones | `c` se estima con datos propios: arriendo ofertado (monitor PI) ÷ venta observada (F2890) en el mismo edificio o manzana |

### 2.6 La ancla fiscal: ratio venta / avalúo

Hallazgo propio (casa, 31-08-2026): el avalúo fiscal ya incorpora superficie, clase, calidad y edad, así que el **ratio venta/avalúo de los
comparables** funciona como un hedónico gratuito. Mitad del valor por UF/m² y mitad por ratio bajó el error mediano a 16 %. La literatura
de tasación masiva estudia justamente ese ratio:

| Pieza | Fuente | Qué aporta |
|---|---|---|
| Estudios de ratio (assessment/sales ratio) | IAAO, *Standard on Ratio Studies* (2013, rev. 2022) [[22]] | Mediana del ratio, COD (dispersión) y PRD (regresividad) como medidas de calidad de una tasación masiva |
| Modelos automáticos de valoración | IAAO, *Standard on Automated Valuation Models* (2018) [[23]] | Cómo especificar, calibrar y, sobre todo, **probar** un AVM |

### 2.7 Filtro de ventas que no son de mercado

El 16 % de las escrituras F2890 no es de mercado (traspasos familiares, derechos hereditarios): sin excluirlas el error mediano sube de
16 % a 22 % y el p75 a 55 % (medido en casa). Regla vigente: ratio venta/avalúo fuera de [0,6; 3,0] se excluye, y se publica cuántas
quedaron fuera. El Banco Central depura la misma fuente antes de calcular el IPV (EEE 139) [[18]]; comparar criterios es parte del trabajo.

---

### 2.8 La frontera 2017–2025: modelos de aprendizaje automático, explicabilidad y regulación

Las fórmulas 2.1 a 2.7 vienen de la literatura fundacional (1963–1998) porque es la que define los métodos: las agencias
estadísticas y los bancos centrales siguen construyendo sus índices con ventas repetidas y hedónicos (Eurostat [32], Banco Central
[18]). Lo que cambió en la última década es otra cosa: (a) modelos de árboles con gradiente que bajan el error, (b) herramientas para
explicar cada predicción, y (c) reglas de los reguladores sobre cuándo vale una valoración automática.

| Qué aporta | Fuente | Qué hacemos con ello |
|---|---|---|
| Un AVM con datos hiperlocales llega a 9 % de error absoluto sobre activos multifamiliares de EE. UU., mejor que la tasación manual | Kok, Koponen y Martínez-Barbosa 2017 [24] | Fija la vara: nuestro backtest (§5) se compara contra esa cifra y contra el 16 % medido en casa |
| Para un **índice** de precios, las variables de ubicación finas (splines geoespaciales) casi no cambian el resultado frente a las dummies de zona | Hill y Scholz 2018 [25] | Para el índice basta el submercado; la ubicación fina se reserva para la tasación individual |
| Los residuos de un hedónico espacial todavía tienen estructura que árboles y bosques aleatorios recuperan; la dependencia espacial y temporal hace peligroso aplicar ML «de caja» | Pace y Hayunga 2020 [26] | Modelo **híbrido**: hedónico publicado + modelo de árboles sobre los residuos, nunca ML solo |
| SHAP: descomposición de cada predicción en la contribución de cada variable, con fundamento en valores de Shapley | Lundberg y Lee 2017 [27]; aplicado a vivienda con XGBoost en Trindade Neves et al. 2024 [28] y Tarasov y Dessoulavy-Śliwiński 2025 [29] | Si el modelo de árboles gana en el backtest, se publica por tasación la contribución de cada variable: la caja negra deja de serlo a nivel de cada predio |
| La Autoridad Bancaria Europea admite la valoración de garantías con «modelos estadísticos avanzados» en el origen del crédito, bajo condiciones de calidad y revisión | EBA/GL/2020/06, párr. 210 [30] | Las condiciones del regulador (datos, backtest documentado, revisión humana) son la lista de verificación de §5 |
| RICS: un resultado de AVM sin el juicio de un tasador no es una valoración conforme al Red Book (PS1, 2025); el AVM informa, no certifica | RICS 2021, 2022, 2025 [31] | Lo que publicamos es un **valor de referencia con su evidencia**, no una tasación certificada; se dice así en cada salida |

Regla de decisión: el modelo publicado es el que gana el backtest de §5 **y** cuyo cálculo se puede mostrar por completo en la ficha
(coeficientes o contribuciones SHAP más comparables). Si un modelo gana por menos de 2 puntos de error mediano pero es menos legible,
pierde. La literatura chilena reciente es delgada: no se encontró un artículo arbitrado 2019–2023 con hedónico espacial para Santiago;
la referencia técnica más reciente es la nota metodológica del IPV de 2022 [18]. Ese hueco lo llenamos nosotros, con la medición
publicada.

## 3. Los datos: de dónde sale cada término y qué se le hace antes de entrar a la fórmula

Una fórmula transparente con datos sucios es una caja negra con otra forma. Esta sección fija, fuente por fuente, el tratamiento
que ya está medido en el ecosistema (proyectos anteriores) y el que falta. Cada regla lleva su cifra medida; lo que
no está medido se marca como pendiente.

### 3.1 Compraventas: F2890 (`escrituras.duckdb`, 3,1 M filas, masa desde 2018, corte 2026-03-31)

Qué es: las inscripciones de compraventa de los Conservadores de Bienes Raíces, informadas al SII en el formulario 2890. No es una
fuente distinta del CBR: es el CBR sin la ficha registral (fojas, titular, gravámenes). Campos: comuna, manzana, predio, fecha,
monto en pesos, monto en UF. El Banco Central construye el IPV con la misma fuente, lo que permite calibrar la limpieza contra la suya.

| Paso | Regla | Medido | Estado |
|---|---|---|---|
| Moneda | 1,25 M escrituras traen pesos sin UF. Se convierten con la UF implícita del propio dataset: mediana diaria de `monto_pesos / monto_uf` en las filas que traen ambas, guarda 20.000–60.000 CLP/UF, `ASOF JOIN` por fecha → `monto_uf_norm` + bandera `uf_imputada` | casa: las ventas usables pasan de 134 a 209 de 216 (97 %); filtrar por `monto_uf` a secas botaba el 37 % | ✅ en `Z_L/build_transacciones.py` |
| Monto solo en UF | **El 52 % de las escrituras desde 2018 (1.562.168 de 3.004.682) trae el monto solo en UF, sin pesos** (medido 25-12). Nada que dependa de `monto_pesos` puede ser llave ni filtro: paquetes por (comuna, fecha, UF a 2 decimales) y UF del día en tabla diaria propia (`tf_uf_dia`) | tres corridas del índice y la primera línea base salieron con la llave en pesos; corregido el 25-12 (`indice/RESULTADO.md`) | ✅ regla transversal; anotada en el catálogo de datos |
| Paquetes | El mismo (comuna, fecha, monto en UF) en más de un rol es una escritura que vende varios bienes (depto + estacionamiento + bodega). `n_roles_mismo_monto` 2–3 → `es_paquete_chico`; > 3 → `es_lote_proyecto` (lote de un proyecto nuevo o transferencia de vivienda social a valor nominal: en Santa Juana 275 de 284 ventas de deptos son grupos a 53–89 UF) | **medido 25-12**: 147.530 paquetes chicos (9.959 con una vivienda, 45.612 con 2+, 90.788 sin vivienda); lotes 11,6 % de las ventas de casas y 12,6 % de deptos 2019+ | ✅ **decisión**: el paquete chico es un comparable del conjunto (avalúo y superficies sumados, `ratio_av_paq`); el lote se excluye y se cuenta |
| No es de mercado | Traspasos familiares, derechos hereditarios, cesiones a precio vil. Regla: ratio venta / avalúo fiscal vigente a la fecha fuera de [0,6; 3,0] → excluida y contada | casa: 16 % de las escrituras; sin excluirlas el error mediano sube de 16 % a 22 % y el p75 a 55 % | ✅ regla; **pendiente** calibrar el rango por tipo de inmueble (en sitios eriazos y agrícola el ratio normal es otro) y comparar con la depuración del IPV (EEE 139) |
| Precio declarado al avalúo fiscal | **El 12 % de las compraventas de casas y el 4,5 % de las de departamentos se escrituran a un precio igual al avalúo fiscal (±5 %), en todos los tramos de avalúo y en todas las regiones** (medido 25-12 sobre 195 mil casas y 234 mil deptos 2022–2025): es el mínimo tributario, no un precio de mercado. En los sujetos de prueba de casas eran el 13 % y concentraban el error (73 % contra 28 % en el resto) | `abs(ratio_av − 1) < 0,05` → excluida y contada, en todos los datasets | ✅ regla transversal (METODOS §0) |
| Precio bajo el avalúo fiscal o hasta 1,5× | 31 % de las escrituras de casas; error de la grilla 160 % bajo 1× y 37 % entre 1× y 1,5×; gemelas difieren 49 % en esa franja | fuera del universo de casas (precio ≥ 1,5× avalúo); la fracción excluida se publica (26-12) |
| Montos imposibles | Tope por tipo (casa ≤ 200 mil UF, depto ≤ 60 mil); el tope único de 40 mil UF botaba comparables reales (Vitacura 187.010 UF) | proyecto anterior, 19-11 | ✅ por tipo; publicar el tope en la memoria |
| Duplicados | Misma (rol, fecha, monto) → una fila; mismo rol y fecha con montos distintos → se conservan (son actos distintos del mismo día) pero se marcan | **medido 25-12**: 10.677 filas duplicadas exactas (0,34 % de 3,1 M; 1.820 entre las que traen UF desde 2018) y 6.052 con mismo rol y fecha y otro monto | ✅ regla: deduplicar exactas; marcar las segundas |
| Fecha | Es la fecha de inscripción, no del acuerdo de precio; el dato llega con 7–8 meses de rezago | demo anterior | se declara en la ficha; el índice de tiempo se aplica a la fecha de inscripción |
| Remates y daciones en pago | **No vienen** en la F2890 (fuente aparte: remates judiciales) | demo anterior | se declara: los comparables son ventas voluntarias; un remate no es comparable de mercado |
| Unidad vendida | La escritura va por rol: en un edificio es la unidad, no el edificio. Estacionamientos y bodegas con rol propio se venden aparte | — | el comparable se arma por rol; el «edificio» se reconstruye con el bien común (3.2) |
| Rol aún no enrolado | **34 % de las ventas habitacionales 2019→2026 (453 mil de 1,3 M) son de roles que no existían en el rol SII del semestre de su inscripción** (medido 25-12) | — | el avalúo de referencia es el del primer semestre en que el rol aparece; se marca `av_origen` |
| Primera venta de una unidad nueva | En copropiedad, la primera inscripción (≤ 2 años desde la construcción) lleva el precio de la promesa, pactado 2–3 años antes | **medido 25-12** sobre 27.885 pares de deptos de la RM: índice reventa-a-reventa 120,2 vs 78,5 con unidades nuevas (IPV 121,0) | ✅ se excluye del índice de tiempo; como comparable, se fecha en la promesa si se conoce, o se descarta |
| Ventana | 36 meses (demo anterior), 5 años (casa) | — | **decisión**: ventana larga + índice de tiempo, en vez de ventana corta sin índice |

### 3.2 Ficha del predio: catastro SII (`predios_2026s2`, 10,1 M roles, 131 columnas; `catastro.duckdb` con 18 semestres de `predios` y `lineas`)

Alimenta los atributos `x_k` del hedónico, los ajustes de la grilla y el costo de reposición.

| Atributo | De dónde | Trampa medida | Tratamiento |
|---|---|---|---|
| Superficie de terreno | `dc_sup_terreno` | **Nula en el 100 % de agrícola, 99,5 % de estacionamiento, 97,5 % de bodega, 80 % de oficina, 31 % de habitacional** (medido 09-08-2026) | Para sitios y casas usar el campo; donde es nulo, superficie del polígono propio solo si la geometría es propia (3.3), y declararlo. Nunca «polígono = superficie» sin decirlo |
| Superficie construida | `lineas.sup_construida` por línea | Contar por rol subestima 33 % en estacionamientos y bodegas de edificios; el bloque heredado `m2_const_na` no se reproduce desde ningún período | Recalcular siempre desde las líneas del semestre vigente, por destino de línea; `condicion_especial = 'SB'` marca subterráneo |
| Año de construcción | `anio_construccion` desde las líneas | poblado en el 99,997 % de las líneas con año > 0 (f19) | mínimo y máximo por rol; la edad del hedónico es la de la línea principal |
| Clase, calidad, material | por línea (`material`, `calidad`) | el rol mezcla líneas (casa + galpón) | atributo de la línea dominante en m²; las demás como ajuste |
| Destino | `dc_cod_destino` (código) | las etiquetas de texto del SII fallan: 14.625 falsos eriazos (f19) y 6.815 roles mal descritos (f20) | **siempre por código**, nunca por la descripción |
| Avalúo total, terreno y construcción; exención | ficha y serie | el avalúo cambia por reavalúo (2022, `ah_eacano`) y reajuste IPC semestral | el ratio venta/avalúo se calcula con el avalúo del semestre de la venta (serie), no con el de hoy |
| Área homogénea (AH) y su valor de suelo | `ah`, `ah_valor_unitario` | el ×10 del ETL 2025 ya está corregido (19-10); `valor_comercial` del SII no vale para unidades (−76 % en deptos) | AH como submercado fiscal y como control del valor de suelo; nunca como valor de la unidad |
| Edificio (para deptos) | bien común `dc_bc1_manzana/predio`; `dc_padre_*` viene en 0 en toda la serie | manzanas 9xxxx son unidades de edificio en el 66 % | el edificio = roles que comparten el bien común; el comparable preferente de un depto es otra unidad del mismo edificio (aatech: 94 % con ≥ 20 comparables propios) |
| Vigencia | `metadata.json`: 2026S2, vigente al 01-07-2026, capturado 01-09 → 06-10-2026 | una modificación del SII posterior al corte no es un error | toda tasación muestra la foto que usó |
| Universo | rol de cobro (gira contribución); los PRE ROL (loteos nuevos en trámite) y el «dibujo sin ficha» (735 mil) quedan fuera | tres cifras de predios, ninguna es «la» cifra | la tasación cubre lo que tiene ficha; lo demás se declara «sin ficha SII» |

### 3.3 Ubicación: polígonos y puntos

| Hecho | Medido | Tratamiento |
|---|---|---|
| Techo de cobertura de polígono propio 98,5 % | serie f3q | el punto del comparable es el centroide del polígono propio |
| **136.111 roles en 218 comunas tienen lat/lon del punto de referencia del sector agrícola** (`match_method = 'csa_utm_pip'`): todos los roles del sector comparten el mismo punto | 02-12-2026 (Imerys) | **excluidos de cualquier búsqueda por radio**; se declaran «ubicación no verificable» |
| Bien común inflado: el polígono del rol sumaba el bien común del condominio | corregido en f18 (27-10): 30.302 → 1.719 roles con área > 2× el terreno SII | usar la capa f18 o posterior; los ~1.500 que siguen > 2× son cuotas de copropiedad, no comparables |
| Polígono ≠ superficie | regla 28-11 | la superficie es la del título o del SII; el polígono solo ubica |
| Distancias | `ST_Length_Spheroid` de DuckDB subestimó 12 % una red | radios con Haversine (caja + distancia, 0,02 s) y longitudes en UTM 19S (`always_xy := true`) |
| Código de comuna | SII ≠ INE (`sii_cut_mapping.json`) | todo por código SII; el nombre sin tildes es trampa de búsqueda, no de cálculo |

### 3.4 Índice de tiempo

| Fuente | Cobertura | Uso |
|---|---|---|
| IPV del Banco Central (estratificación mixta sobre F2890 + CBR) | 2002Q1 → hoy, trimestral, 120 días de rezago, por región y tipo | **nivel**: trae cada comparable a hoy. Regla de oro (13-09): el IPV pone el nivel, nuestro dato discrimina el predio; nunca rankear por plusvalía en %, porque el valor de hoy se cancela |
| Ventas repetidas propias (pares del mismo rol en F2890) | 2018 → 2026 | **hay materia prima de sobra (medido 25-12)**: 254.600 roles con 2 o más ventas limpias, 298.737 pares (32.882 roles con 3+); RM 37.356 pares, Biobío 33.677, Valparaíso 32.790, Los Lagos 31.693; intervalo mediano 1,4–1,9 años; ratio mediano entre ventas 1,0–1,26. De los 101.311 pares de la RM, 10.356 (10 %) saltan ×3 o ÷3: remodelación, paquete o venta no de mercado, se excluyen del índice y se publican aparte. **Construido el 25-12** (`indice/ventas_repetidas.py`, resultados en `indice/RESULTADO.md`): contra el IPV nacional la diferencia media es 3,3 % (departamentos 1,6 %, RM 3,0 %) en 33 trimestres, 115 series; la hipótesis del precio de promesa quedó probada y convertida en regla (RESULTADO.md) |
| Mediana de comparables por semestre (demo anterior) | donde hay n suficiente | solo como serie visible, no como índice |

### 3.5 Precios pedidos y arriendos: Portal Inmobiliario (`ofertas.duckdb`)

Uso decidido el 17-12: **estadística por zona**, no cruce aviso → rol (la dirección en texto es aproximada; en deptos basta llegar al
edificio). Trampas medidas: la brecha pedido/pagado en UF totales es mix de tamaño (Plaza Ñuñoa +72 % en total, +12 % por m²): toda
lectura es **por m²**. Para la tasa de capitalización: arriendo ofertado del mismo edificio o hexágono H3 ÷ venta F2890 del mismo
edificio o hexágono, misma ventana; se publica n de cada lado. El vendedor no interesa y no se guarda.

### 3.6 Costo de reposición: tablas de la Res. 143/2021

VUC en $ del 2S2021 × reajuste (calibrado con nuestra serie: cociente de avalúo en roles sin cambios; un certificado real cuadra con
1,3322), depreciación por edad (Anexo 3, años hasta 2021 inclusive con tope), factor comunal en 4 grupos, CC solo centro de Santiago,
coeficiente OB por volumen. Paridad medida 60/60 contra certificados (60 certificados reales). Lo no exacto se declara: CC e ICE.

### 3.7 Lo que está en la ficha pero no entra al valor

Norma del PRC, afectaciones a utilidad pública, alertas MOP y faja DFL 850, deuda TGR, DS 68: se muestran como **alertas**, no como
ajustes de precio, mientras no haya evidencia medida de su efecto en las ventas. Un ajuste sin regresión que lo respalde es opinión.

### 3.8 El embudo se publica

Cada tasación muestra el embudo de datos tal como lo hacía una demo anterior: ventas en la comuna → en el radio → con superficie calculable →
en la ventana → dentro del ratio → sin paquetes → sin ubicación imputada → comparables finales. Con el n en cada paso. Y cada dataset
va con su corte y su md5: la tasación cita versiones, no «la base».

---

## 4. Qué se publica en cada tasación (el contrato de transparencia)

1. El enfoque usado y por qué (regla por tipo de inmueble, §1) y el embudo de datos (§3.8).
2. La fórmula con cada término y su fuente (§2).
3. La lista completa de comparables candidatos, los que quedaron y los que se excluyeron, con el motivo de cada exclusión.
4. Los ajustes aplicados a cada comparable, de dónde salió cada coeficiente (regresión del submercado, fecha, versión).
5. El índice de tiempo usado y su fecha de corte.
6. El rango (P25–mediana–P75 o p10–p90), el grado de confianza y el error medido para ese tipo de inmueble y zona.
7. Lo que **no** se pudo ajustar (vista, estado interior, remodelaciones): se declara, no se inventa.

Sin personas: ni dueño, ni RUT, ni contactos. El predio es la unidad.

---

## 5. Protocolo de medición (antes de publicar cualquier número)

- **Backtest leave-one-out** sobre ventas F2890 de calidad «ok» de los últimos 36 meses: para cada venta, tasar sin ella y comparar.
- Por tipo de inmueble (depto, casa, oficina, local, sitio, agrícola) y por zona (comuna; luego barrio).
- Métricas: error absoluto mediano y p75, cobertura del rango (qué % de ventas reales cae dentro), COD y PRD del ratio tasación/venta,
  siguiendo las normas IAAO [[22]] [[23]].
- Los tres métodos que ya existen (demo anterior, casa, ficha) se corren contra la misma muestra primero: ese es el punto de partida y ya es publicable.
- Nada se publica como «valor» sin su error medido; donde no hay comparables se dice «sin evidencia» (como hace casa con las megapropiedades).

---

**Línea base medida el 25-12 (`backtest/RESULTADO.md`):** las implementaciones de comparables que ya existían dan error mediano 14–32 % y
COD 23–50 sobre 1.600 ventas reales con el avalúo del semestre de cada venta: departamentos cerca de la vara, casas lejos; el rango
p10–p90 del método `casa` es el único calibrado. **Tasaciones construidas (`metodos/RESULTADO.md`), cada una sobre su propio dataset y sus propios sujetos (regla del 25-12: un dataset
por fórmula, casas y departamentos con fórmulas distintas, segmento económico aparte):** ancla de departamentos con nueva/usada **14,7 % y
COD 24,5 en la RM (primera celda que pasa la vara)**, 18,0 % en regiones; casas 21–27 % (ancla con cuota de suelo y costo Res. 143
calibrado empatan; el mercado paga 2,3× el valor fiscal de suelo y construcción); económico 15–32 %. Las ventas declaradas al avalúo
(12 % de las casas) se excluyen como no de mercado.
Vara para publicar cualquier fórmula: error mediano < 20 % y COD < 25 por celda. La preparación de datos, las correcciones y las
verificaciones **por fórmula** están en `docs/METODOS.md`. Cuarta corrida del 25-12: la grilla de vecinos ajustados es la mejor fórmula de casas (19,0 % RM, 21,7 % regiones), y el
hedónico con atributos del SII no supera al avalúo solo. Quinta corrida: un gradient boosting con todo empata a la grilla, y dos casas
usadas iguales de la misma villa difieren 30 % al escriturarse: con variables del catastro el piso es ≈ 21 % y la grilla ya está ahí. Sexta corrida: la grilla rinde igual sin el avalúo como variable
(18,8 % RM); el avalúo se usa solo para filtrar ventas no de mercado, sin ese filtro todo empeora 3 a 8 puntos.

## 6. Lo que no se replica del mercado

- No se vende el número; se publica el método, los datos y el error. Vender datos, no oportunidades.
- No hay «ajuste del tasador»: todo ajuste viene de una regresión o una tabla, con versión.
- No se usa `valor_comercial` del SII para unidades (−76 % en departamentos, medido 12-10-2026).

---

## Fuentes

1. IVSC, *International Valuation Standards*, IVS 105 Valuation Approaches and Methods (ed. 2022). https://www.ivsc.org/wp-content/uploads/2021/10/IVS105ValuationApproaches.pdf
2. Appraisal Institute, *The Appraisal of Real Estate*, 15.ª ed., 2020. https://www.appraisalinstitute.org/15edition/
3. Colwell, P., Cannaday, R., Wu, C. (1983). The Analytical Foundations of Adjustment Grid Methods. *AREUEA Journal* 11(1):11-29. https://doi.org/10.1111/1540-6229.00277
4. Vandell, K. (1991). Optimal Comparable Selection and Weighting in Real Property Valuation. *AREUEA Journal* 19(2):213-239. https://ideas.repec.org/a/bla/reesec/v19y1991i2p213-239.html
5. Gau, G., Lai, T., Wang, K. (1992). Optimal Comparable Selection and Weighting in Real Property Valuation: An Extension. *AREUEA Journal* 20(1):107-123. https://ideas.repec.org/a/bla/reesec/v20y1992i1p107-123.html
6. Isakson, H. (1986). The Nearest Neighbors Appraisal Technique: An Alternative to the Adjustment Grid Methods. *AREUEA Journal* 14(2):274-286. https://doi.org/10.1111/1540-6229.00387
7. Kummerow, M. Error Trade-offs in Selection of Comparable Sales for Residential Valuations. PRRES. https://www.prres.org/uploads/497/1161/Kummerow_Error_Trade_offs_in_Selection_of_Comparable_Sales_for_Residential_Valuations.pdf
8. Rosen, S. (1974). Hedonic Prices and Implicit Markets: Product Differentiation in Pure Competition. *Journal of Political Economy* 82(1):34-55. https://doi.org/10.1086/260169
9. Hill, R. (2013). Hedonic Price Indexes for Residential Housing: A Survey, Evaluation and Taxonomy. *Journal of Economic Surveys* 27(5):879-914. https://econpapers.repec.org/RePEc:bla:jecsur:v:27:y:2013:i:5:p:879-914
10. Dubin, R. (1998). Predicting House Prices Using Multiple Listings Data. *Journal of Real Estate Finance and Economics* 17(1):35-59. https://doi.org/10.1023/A:1007751112669
11. Bourassa, S., Cantoni, E., Hoesli, M. (2010). Predicting House Prices with Spatial Dependence: A Comparison of Alternative Methods. *Journal of Real Estate Research* 32(2):139-160. https://doi.org/10.1080/10835547.2010.12091276
12. Brunsdon, C., Fotheringham, A. S., Charlton, M. (1996). Geographically Weighted Regression: A Method for Exploring Spatial Nonstationarity. *Geographical Analysis* 28(4):281-298. Aplicación a vivienda: Fotheringham, Crespo, Yao (2015), *Annals of Regional Science* 54(2):417-436. https://ideas.repec.org/a/spr/anresc/v54y2015i2p417-436.html
13. Figueroa, E., Lever, G. (1992). Determinantes del precio de la vivienda en Santiago: una estimación hedónica. *Estudios de Economía* 19(1):67-84. https://repositorio.uchile.cl/handle/2250/128244
14. Sagner, A. (2009). Determinantes del precio de viviendas en Chile. Banco Central de Chile, Documento de Trabajo 549; versión en *El Trimestre Económico* 78(312):813-839 (2011). https://www.bcentral.cl/contenido/-/details/working-papers-n-549
15. Idrovo, B., Lennon, J. (2011). Índice de Precios de Viviendas Nuevas para el Gran Santiago. CChC, Documento de Trabajo 65 (MPRA 31400). https://mpra.ub.uni-muenchen.de/31400/
16. Bailey, M., Muth, R., Nourse, H. (1963). A Regression Method for Real Estate Price Index Construction. *Journal of the American Statistical Association* 58(304):933-942.
17. Case, K., Shiller, R. (1989). The Efficiency of the Market for Single-Family Homes. *American Economic Review* 79(1):125-137. Versión NBER 1987: https://www.nber.org/papers/w2393.pdf
18. Banco Central de Chile. Índice de Precios de Vivienda: Estudio Económico Estadístico 107 (2014) y 139 (2022). https://www.bcentral.cl/contenido/-/detalle/estudio-economico-estadistico-n-139
19. Parrado, E., Cox, P., Fuenzalida, M. (2009). Evolución de los precios de viviendas en Chile. *Economía Chilena* 12(1):51-68. https://ideas.repec.org/a/chb/bcchec/v12y2009i1p51-68.html
20. SII. Resolución Exenta 143 de 2021, Anexo 3 (método de tasación de construcciones) y Anexo 5 (valores unitarios). https://www.sii.cl/normativa_legislacion/resoluciones/2021/reso143.pdf · https://www.sii.cl/normativa_legislacion/resoluciones/2021/reso143_anexo3.pdf · https://www.sii.cl/normativa_legislacion/resoluciones/2021/reso143_anexo5.pdf
21. SII. Guía de cálculo del avalúo, reavalúo 2022. https://www.sii.cl/destacados/reavaluo/2022/guia_calculo_avaluo.pdf
22. IAAO. *Standard on Ratio Studies* (2013; rev. 2022). https://www.audits2.ga.gov/wp-content/uploads/2024/08/Standard_on_Ratio_Studies.pdf
23. IAAO. *Standard on Automated Valuation Models* (2018). https://www.iaao.org/wp-content/uploads/Standard_on_Automated_Valuation_Models.pdf
24. Kok, N., Koponen, E.-L., Martínez-Barbosa, C. (2017). Big Data in Real Estate? From Manual Appraisal to Automated Valuation. *Journal of Portfolio Management* 43(6):202-211. https://cris.maastrichtuniversity.nl/en/publications/big-data-in-real-estate-from-manual-appraisal-to-automated-valuat/
25. Hill, R. J., Scholz, M. (2018). Can Geospatial Data Improve House Price Indexes? A Hedonic Imputation Approach with Splines. *Review of Income and Wealth* 64(4):737-756. DOI 10.1111/roiw.12303. https://econpapers.repec.org/RePEc:bla:revinw:v:64:y:2018:i:4:p:737-756
26. Pace, R. K., Hayunga, D. (2020). Examining the Information Content of Residuals from Hedonic and Spatial Models Using Trees and Forests. *Journal of Real Estate Finance and Economics* 60(1):170-180. DOI 10.1007/s11146-019-09724-w. https://repository.lsu.edu/finance_pubs/59
27. Lundberg, S. M., Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions. *Advances in Neural Information Processing Systems* 30. https://papers.nips.cc/paper/7062-a-unified-approach-to-interpreting-model-predictions
28. Trindade Neves, F., Aparicio, M., de Castro Neto, M. (2024). The impacts of open data and eXplainable AI on real estate price predictions in smart cities. *Applied Sciences* 14(5):2209. DOI 10.3390/app14052209
29. Tarasov, I., Dessoulavy-Śliwiński, B. (2025). Machine learning and explainable AI for house price prediction (Warsaw, 10.827 transacciones de 2021). *Real Estate Management and Valuation*. DOI 10.2478/remav-2025-0003
30. European Banking Authority (2020). Guidelines on loan origination and monitoring, EBA/GL/2020/06, sección 7 y párr. 210. https://www.eba.europa.eu/regulation-and-policy/credit-risk/guidelines-on-loan-origination-and-monitoring
31. RICS (2021) *AVM Roadmap*; RICS (2022) *Automated valuation models (AVMs): implications for the profession and their clients* (insight paper, abril 2022); RICS *Red Book Global Standards* 2025, PS1. https://www.rics.org/profession-standards/rics-standards-and-guidance/sector-standards/valuation-standards/automated-valuation-models
32. Eurostat, ILO, IMF, OECD, UNECE, World Bank (2013). *Handbook on Residential Property Prices Indices (RPPIs)*. Luxemburgo: Publications Office of the EU. https://ec.europa.eu/eurostat/web/products-manuals-and-guidelines/-/ks-ra-12-022
