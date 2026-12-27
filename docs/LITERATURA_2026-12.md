# Qué dice la literatura moderna y los concursos públicos sobre cómo mejorar el método (26-12-2026)

Revisión hecha el 26-12-2026 sobre los dos problemas abiertos tras la décima corrida (`metodos/RESULTADO.md`): sesgo vertical en el
segmento económico (PRB −0,12 a −0,25: se sobreestiman las viviendas baratas) y casas atípicas (> 3× avalúo) subestimadas un 23 %.
Las cifras son las que reportan las fuentes; donde no se encontró el dato se dice.

## Concursos públicos de predicción de precios: qué es transferible

| Hallazgo | Cifra | Transferible | Fuente |
|---|---|---|---|
| Concurso de un AVM estadounidense (2019): ganó un ensamble de modelos poco correlacionados + limpieza de outliers + datos externos de ubicación (ruido vial, agua, tiempos de viaje) | +13 % sobre el AVM del organizador | Sí: ensamble grilla + ancla + GBM con pesos aprendidos; variables externas de entorno | comunicado del organizador |
| Ames House Prices: Lasso/ElasticNet en logs (CV 0,112) rinde igual o mejor que GBM (0,117); el stacking más replicado mejora 1,6 % | marginal | Confirma que lo lineal en logs compite con GBM y que apilar da poco | soluciones públicas del concurso |
| Concurso de precios de vivienda de Moscú (2017): ~10 % de precios «anormales» (ventas bajo el precio natural); el ganador trató el target, no el modelo | — | Sí: la limpieza de no mercado pesa más que el algoritmo (coincide con la 9.ª corrida) | presentación del ganador |
| AVM neuronal de un proveedor estadounidense: un modelo nacional único supera a ensambles locales; intervalo por regresión cuantílica y **se suprime el valor cuando el intervalo es muy ancho** | sin cifra | Sí la abstención: no publicar tasación cuando p25–p75 supera un umbral | blog técnico del proveedor |

No transferible: dormitorios, baños, fotos y texto de aviso (no están en el SII). No existe concurso público con escrituras chilenas; lo
latinoamericano son avisos.

## Cinco técnicas, por impacto esperado

1. **Penalizar la regresividad al entrenar** (Acevedo, Lu, Wagner, Sparer, nov-2026, arXiv 2611.27009; adoptado por el Assessor de Cook
   County): penalización a la covarianza entre error log y precio log en LightGBM; el PRB cae 49 % en test y 39 % en ventas 2025 con R²
   estable y RMSE +3 %. Equivale a una pérdida ponderada por observación: se puede publicar como pesos por tramo. **Ataca el PRB.**
2. **Modelos por cuantil asignados por precio interpolado espacialmente** (Quintos, NYC Dept. of Finance): cada predio se asigna a una
   regresión p25/p50/p70 según el precio que interpola su vecindario (no el de venta, así sirve para no vendidos). Correlación ratio–precio
   −44 % → −8 %, PRD pasa IAAO, COD 11,6 → 12,5. Es el ancla fiscal con coeficientes por tramo: fórmula publicable. **Ataca el PRB.**
3. **Medir cuánto del PRB es artefacto antes de corregir** (Amornsiripanitch, NBER; borrador IAAO 2025 de ratio studies): la regresividad
   medida contra el precio de venta está inflada por el ruido del propio precio (de −0,31 a −0,12 con variables instrumentales; ~60 % era
   atenuación). Berry (26 M ventas) sostiene que parte sobrevive. Para nosotros: estimar el PRB con un proxy independiente del precio (la
   segunda venta del mismo rol, o el precio interpolado del vecindario) y no corregir lo que es ruido.
4. **Kriging de residuos sobre el modelo** (Cellmer y Kobylińska, REMV 2025): sumar el residuo krigeado del vecindario mejora todos los
   modelos (XGBoost MAPE 10,9 → 10,3; OLS 14,9 → 13,5). Transparente: «ajuste de barrio = media ponderada de los errores de las ventas
   cercanas». **Ataca atípicas y económicos.**
5. **Selección de comparables aprendida** (EREA, mar-2026, arXiv 2603.12986): aprende qué comparables recuperar; error mediano 5–28 % menor
   que XGBoost (Porto Alegre 12,4 → 8,9; São Paulo 11,9 → 10,1) con menos parámetros que las redes de atención. Para la grilla: reemplazar
   la gaussiana fija de 400 m por pesos aprendidos de distancia, terreno y calidad, y publicar la función. **Ataca atípicas.**

Complementos: variables censales de manzana (Smith, Harvey, Berry, Goldin, Ho, FAccT 2026, arXiv 2605.15020) ganan sobre todo en los
quintiles extremos y bajan la tasación de las baratas; conformal prediction espacial (arXiv 2312.06531) da intervalos con cobertura nominal.

## Limpieza de transacciones no de mercado: qué hacen otros

- NY State: excluye precio ≤ US$10, > 1 año entre contrato y venta; ratios solo con precio > US$10.000.
- Cook County (`ccao-data/model-sales-val`): marca por desvíos estándar del log-precio y del precio/m² por zona, tipo y ventana; apellido
  común comprador-vendedor; comprador corporativo; reventa corta; isolation forest. Excluye ~7 % de las ventas.
- IAAO 2026 (Standard on Ratio Studies, apéndice C): recorte de ratios a 1,5 × IQR.
- Banco Central (IPV, estudios 107/139): limpieza revisada 2019 y 2021; filtros exactos no publicados en la página.

**Nuestro corte «precio ≥ 1,5× avalúo» no aparece en ninguna fuente.** Excluye el 26–31 % (Cook County, 7 %). Es defendible porque sale
de las gemelas, pero conviene contrastarlo con un filtro relativo al submercado (desvíos del log-precio/m² por zona y ventana) y medir
cuántas ventas verdaderas de mercado estamos botando.

## Precisión de referencia

| Proveedor | Error mediano | Dentro de ±10 % |
|---|---|---|
| AVM estadounidense 1, on-market / off-market | 1,8 % / 7,2 % | ~62 % off-market |
| AVM estadounidense 2, on / off (dic-2026) | 2,0 % / 8,0 % | 92 % / 58 % |
| AVM estadounidense 3 (ago-2026) | 2,5 % / 6,8 % | no publicado |
| IAAO residencial | COD 5–15, PRB ±0,05, PRD 0,98–1,03 | — |

El comparable honesto para nuestro 12 % sin aviso es el off-market (7–8 %, con dormitorios, baños y fotos).

## Qué no vale la pena

- Más redes o stacking sobre las mismas variables (Ames: −1,6 %; nuestras redes no superaron la grilla).
- GWR/MGWR como reemplazo de la grilla: evidencia antigua y de una ciudad; sin comparaciones 2022–2026 contra GBM o comparables.
- Calibración isotónica post-hoc por tramo: sobreajusta y necesita un set aparte; 1 y 2 son más defendibles.
- Perseguir el 2 % de los AVM on-market: es on-market, usa el precio de lista.
