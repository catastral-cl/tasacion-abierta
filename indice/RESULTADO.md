# Resultado de la corrida del 25-12-2026 (cuarta versión del día: paquetes y UF del día en UF)

Fuente: 3.004.682 escrituras F2890 desde 2018-01-01 (corte 2026-03-31); 231.785 sin monto en UF ni UF imputable y 1.820 duplicados
exactos fuera → 2.771.077 ventas. Pares consecutivos del mismo rol: 297.310. Usados: 155.792.

| Excluidos | Pares | Por qué |
|---|---|---|
| Intervalo < 180 días | 61.598 | reinscripciones y correcciones, no dos precios de mercado |
| Cambio de composición del paquete (n ≤ 3) | 31.305 | un depto solo contra depto + estacionamiento no es el mismo bien |
| Primera venta de una unidad nueva (copropiedad) | 19.253 | precio de promesa; ver la prueba abajo |
| Ratio > 3 o < 1/3 | 29.362 | remodelación, error o venta no de mercado |

## Dos reglas se decidieron con el IPV a la vista, y dos errores se corrigieron

**1. Paquetes.** El detector (mismo comuna + fecha + monto en más de un rol) también atrapa los lotes de unidades iguales de un
proyecto nuevo inscritas el mismo día al mismo precio, y las transferencias de vivienda social a valor nominal (en Santa Juana, 275
de 284 ventas de departamentos son grupos a 53 u 89 UF). Un n > 3 se trata como lote, no como paquete (`--paquete chico`); la pareja
n = 2–3 se exige igual en las dos ventas. Medido antes de la corrección por UF (abajo), la regla estricta daba 3,4 % de diferencia
media con el IPV nacional y esta 1,9 %; no se volvió a medir la estricta.

**2. Primera venta de una unidad nueva.** En la Región Metropolitana la serie de departamentos iba plana mientras el IPV subía.
Hipótesis: el departamento nuevo se inscribe al entregarse, a un precio pactado en promesa dos o tres años antes. Prueba
(`prueba_promesa.py`, repetida sobre los datos corregidos): dividir los 27.885 pares de departamentos de la RM con año de
construcción según la edad del rol en la primera venta.

| Grupo | Pares | Índice 2025Q4 (2018Q1 = 100) | IPV departamentos 2025Q4 |
|---|---|---|---|
| Primera venta con ≤ 2 años desde la construcción | 10.516 | 78,5 | 121,0 |
| Primera venta con ≥ 3 años (reventa a reventa) | 17.369 | 120,2 | 121,0 |

Confirmada: la primera venta de una unidad nueva no es un precio de mercado de su fecha de inscripción. La regla se aplica solo a
copropiedad; en casas la misma exclusión **empeora** el ajuste y no se aplica. Lo publicado es lo que mejor cuadra con la fuente
independiente, y la regla queda escrita con su contraprueba.

**Error corregido 1 (región).** La primera corrida del día tomó como RM solo las comunas con código SII 13xxx; la RM va de 13000 a
16999 (54 comunas). La «divergencia de la RM» que se reportó entonces estaba medida sobre Santiago, Estación Central, Independencia
y vecinas, donde los departamentos sí cayeron en UF. La región sale ahora de `comunas_region.csv` (tabla SII → región, en el repo).

**Error corregido 2 (monto en pesos).** El 52 % de las escrituras desde 2018 (1.562.168 de 3.004.682) trae el monto **solo en UF**,
sin pesos. Las tres primeras corridas detectaban paquetes por (comuna, fecha, `monto_pesos`): todas las ventas sin pesos de un mismo
día y comuna caían en un mismo «paquete» falso, y la UF del día calculada como pesos / UF quedaba nula para la mitad de las ventas.
Ahora la llave del paquete es (comuna, fecha, UF redondeada a 2 decimales) y la UF del día sale de una tabla diaria propia
(`tf_uf_dia`: mediana de pesos / UF por fecha, guarda 20.000–60.000). En el índice el efecto fue pequeño (155.998 → 155.792 pares;
nacional 3,1 % → 3,3 %), porque los pares ya exigían el mismo n en las dos ventas; en la línea base de tasación fue grande
(`backtest/RESULTADO.md`).

## Series publicadas: 115 (nacional ×3, 16 regiones ×1–3 según pares, 75 comunas con ≥ 600 pares)

| Serie propia | Contra | Trimestres | Dif. media | Dif. máxima |
|---|---|---|---|---|
| Nacional, todos | IPV general | 33 | 3,3 % | 5,9 % |
| Nacional, H en copropiedad | IPV departamentos | 33 | 1,6 % | 5,6 % |
| Nacional, H sin copropiedad | IPV casas | 33 | 3,4 % | 8,9 % |
| RM, todos | IPV RM | 33 | 3,0 % | 8,7 % |

Nacional «todos», base 2018Q1 = 100: 2020Q4 114,6 (IPV 114,0) · 2022Q4 120,8 (114,5) · 2024Q4 127,0 (121,2) · 2025Q4 130,1 (122,8) ·
2026Q1 128,2 con error estándar 0,9 % y 3.638 pares. La serie propia corre por encima del IPV desde 2022: los pares que sobreviven los
filtros son reventas de inmuebles usados, y el IPV incluye vivienda nueva con estratificación. Es una diferencia de universo, no de
cálculo, y se declara.

Comunas con más pares: Las Condes 5.708 (+13,9 % desde 2018), Santiago 2.871 (+25,3 %), La Serena 2.838 (+30,6 %), Coquimbo 2.833
(+39,4 %), Puente Alto 2.749 (+25,4 %), Talca 2.691 (+37,4 %).

## Dónde está

Base de salida en la VPS de datos (`tasacion.duckdb`: `vr_ventas`, `vr_pares`, `vr_indice`, `vr_resumen`, `vr_validacion`); corrida
en 9 s. No se tocó ninguna base existente.
