# Diagnóstico: ¿cuánto del sesgo en los económicos es real? ¿Es demasiado agresivo el corte de mercado? (26-12-2026)

Script `metodos/diagnostico_prb_universo.py` (solo lectura sobre `tasacion.duckdb`), pasos 1 y 2 del plan posterior a la revisión de
literatura (`docs/LITERATURA_2026-12.md`). No cambia ninguna fórmula.

## 1. El PRB medido contra el precio pagado está inflado; en casas de la RM es casi todo artefacto

El PRB (IAAO) mide si el ratio estimación/pagado cae cuando el valor sube. Medido contra el precio pagado, el ruido del propio precio
produce correlación negativa mecánica: una escritura con precio bajo por razones no de mercado aparece como «barata» y «sobreestimada»
a la vez. Se recalculó el PRB de cada método contra un valor independiente de esa escritura: **otra venta de mercado del mismo rol**
(≥ 1,5× avalúo, a ≤ 6 años), traída a la fecha con el índice regional de ventas repetidas. Intervalos bootstrap al 90 %, mismos sujetos.

| Celda | Método | PRB vs precio pagado | PRB vs otra venta del rol | n | Lectura |
|---|---|---|---|---|---|
| Casa económica RM | grilla puro mercado | −0,32 [−0,44, −0,20] | **+0,04 [−0,10, +0,19]** | 101 | el sesgo desaparece: era ruido del precio |
| Casa económica RM | ancla / costo / GBM | −0,44 / −0,44 / −0,44 | **0,00 / +0,01 / −0,05** | 101 | idem en todos los métodos |
| Casa general RM | grilla | −0,06 | −0,02 | 46 | sin sesgo |
| Casa económica regiones | grilla | −0,45 [−0,74, −0,21] | −0,17 [−0,44, +0,05] | 75 | queda algo, no concluyente |
| Casa general regiones | grilla | −0,20 | +0,15 [−0,11, +0,40] | 45 | sin sesgo claro |
| Depto económico RM | ancla | −0,30 [−0,37, −0,22] | **−0,16 [−0,27, −0,06]** | 123 | **sesgo real**, la mitad del medido |
| Depto económico regiones | ancla | −0,24 | **−0,11 [−0,20, −0,02]** | 53 | sesgo real |
| Depto general regiones | ancla | −0,13 | −0,09 [−0,15, −0,01] | 36 | sesgo leve real |
| Depto general RM | ancla | −0,03 | −0,01 | 32 | sin sesgo |

Mismo mensaje por quintiles: en casas, el ratio mediano del quintil barato es 1,22 medido por precio pagado y **1,07** medido por la otra
venta del rol; en deptos, 1,06 y 1,04.

Conclusión: **en casas de la RM no hay que corregir la regresividad**: una corrección bajaría las tasaciones de las casas baratas que
sí se pagan a valor de mercado. **En deptos económicos (RM y regiones) sí hay un sesgo real de −0,11 a −0,16**, y en casas económicas
de regiones probablemente, con pocos casos. Ahí aplica el paso 3 (penalización de regresividad o modelos por tramo asignados por precio
interpolado). Salvedades: n de 45 a 123 por celda; los sujetos con una segunda venta son los que se revendieron, no una muestra
aleatoria; el proxy también tiene ruido, pero independiente del precio que se evalúa, que es lo que importa.

## 2. El corte «precio ≥ 1,5× avalúo» está donde los precios empiezan a parecerse a los de las casas iguales

Base: 319.736 ventas de casas desde abril de 2022 con atributos y ubicación. Para 140.994 de ellas hay ≥ 3 **gemelas vecinas** (≤ 300 m,
mismo material y calidad, ±10 % de terreno y construcción, ±5 años, ±36 meses). Precio relativo = pagado / mediana de las gemelas
traídas a la fecha. 1,0 = pagó lo que pagan las iguales.

| Tramo precio/avalúo (RM) | n | precio relativo mediano | p25–p75 | dentro de ±20 % |
|---|---|---|---|---|
| < 0,95× | 5.817 | 0,37 | 0,23–0,55 | 9 % |
| ≈ 1× (al avalúo) | 5.378 | 0,59 | 0,48–0,74 | 19 % |
| 1,05–1,5× | 6.915 | 0,74 | 0,59–0,95 | 34 % |
| **1,5–2×** | 11.797 | **1,00** | 0,91–1,15 | **67 %** |
| 2–3× | 17.518 | 1,16 | 1,02–1,43 | 53 % |
| > 3× | 5.574 | 1,32 | 1,07–1,83 | 39 % |

Regiones, igual: 0,36 · 0,56 · 0,78 · **1,00** · 1,08 · 1,25. El umbral de 1,5× no estaba en la literatura, pero los datos lo
sostienen: es exactamente el punto donde la venta paga lo que pagan sus gemelas.

**Contra un filtro relativo al submercado sin avalúo** (estilo Cook County: |z| ≤ 2,5 del ln(precio/m²) dentro de comuna × año):

| | Corte actual (≥ 1,5× avalúo) | Filtro por desvíos sin avalúo |
|---|---|---|
| Excluye | 44 % de esta base (31 % tras las demás reglas) | 8 % |
| Ventas «normales» para su vecindario (0,8–1,25 de las gemelas) que bota | **17 %** (11.610 de 68.264) | 0,7 % |
| Ventas claramente anómalas (fuera de 0,6–1,6) que conserva | 40 % | **87 %** |

El filtro por desvíos no sirve aquí: como el 30–40 % de las escrituras no son de mercado, el centro robusto de cada comuna queda
contaminado y el filtro deja pasar casi todas las anómalas. El corte por avalúo elimina el 60 % de las anómalas al costo de botar un
17 % de ventas que parecen de mercado, concentradas en el tramo 1,05–1,5× (donde un tercio paga como sus gemelas).

**Lo que se puede recuperar:** en el tramo 1,05–1,5×, conservar la venta cuando su precio relativo a las gemelas está en 0,8–1,25
recuperaría unas 3.900 ventas en la RM y 6.900 en regiones (≈ 6 % del universo). Es una regla transparente («paga como las iguales»),
pero usa el precio de las vecinas, igual que hace Cook County. Decisión pendiente; no es urgente porque el universo actual ya pasa la vara.

## Qué cambia en el plan

1. Casas RM: no hay corrección de regresividad que hacer. El PRB que se publica debe medirse contra el proxy independiente, no contra
   el precio, y el arnés debería reportar ambos.
2. Deptos económicos (y casas económicas de regiones): el sesgo es real → paso 3 (penalización de regresividad / modelos por tramo).
3. Universo de mercado: se mantiene 1,5× como definición; la recuperación del tramo 1,05–1,5× por gemelas queda como opción.
