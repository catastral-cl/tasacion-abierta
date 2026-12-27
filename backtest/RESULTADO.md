# Línea base: cómo tasan hoy las implementaciones que ya existían (25-12-2026)

Esto **no** es una comparación entre las fórmulas del diseño. Las cinco fórmulas (comparables con grilla, hedónico, costo, renta,
ancla fiscal) se construyen cada una con sus datos y se publican lado a lado (`docs/METODOS.md`). Lo que se midió aquí es el **punto
de partida**: las implementaciones que ya existían en la casa, todas variantes del enfoque de comparables, pasadas por el arnés común
de `backtest_comparables.py`. Sirve para saber desde dónde arrancamos y qué enseñan los datos.

Muestra: 1.600 ventas reales de vivienda (400 por celda: casa / departamento × RM / regiones), inscritas entre abril de 2025 y marzo
de 2026, con ratio venta/avalúo entre 0,6 y 3,0, un solo rol por escritura y superficie construida conocida. Cada venta se tasa **solo
con ventas anteriores a su fecha**, nunca con la propia. Pool: 1.315.007 ventas habitacionales F2890 desde 2019 con atributos del rol
(sin puntos imputados `csa_utm_pip`). Las reglas de cada implementación se copiaron de su código.

**El precio siempre es el de la transacción F2890**; el avalúo fiscal entra solo como atributo (filtro de mercado, regresor o ancla),
y es **el del semestre de cada venta** (serie SII 2018S1→2026S2, `--catastro`), convertido a UF con la UF del día de esa escritura.
Dato que salió al hacerlo: 453.053 de las 1.315.007 ventas (34 %) son de roles que **aún no estaban enrolados** en el semestre de su
inscripción (unidades nuevas); para ellas se usa el avalúo del primer semestre en que el rol aparece. Solo 353 quedan sin avalúo.
La corrida con el avalúo vigente 2026S2 para todas las ventas (`corrida_2026-12-25.log`) dio las mismas conclusiones, con 1 a 2 puntos
más de error en las implementaciones que usan el avalúo.

| Implementación | Qué hace |
|---|---|
| gt | mediana del UF/m² de las ventas del mismo grupo en 500–2.000 m y 36 meses × m² del sujeto; rango p25–p75 |
| gt_idx | gt con cada comparable traído a la fecha con el índice de ventas repetidas |
| casa | ½ precio implícito por m² + ½ precio implícito por ratio venta/avalúo, comparables de tamaño y avalúo parecidos; rango p10–p90 |
| hedónico | regresión local a 1 km (ln UF sobre ln m², año, tiempo, distancia); rango ± 0,674 σ |
| fiscal | avalúo del semestre × ratio venta/avalúo mediano de la comuna en 36 meses; rango p25–p75 del ratio |

## Resultados (error = |estimación / pagado − 1|; rango = el que publica cada implementación)

Corrida del 25-12 con los paquetes detectados en UF (ver abajo «Error corregido»).

| Celda | Implementación | Cobertura | Error mediano | Error p75 | Pagado dentro del rango | COD | PRD |
|---|---|---|---|---|---|---|---|
| Casa RM | **hedónico** | 95 % | **26,1 %** | 52,0 % | 50 % | 50 | 1,25 |
| | gt / fiscal | 100 % | 28,1 % | 55,8 % / 57,4 % | 50 % | 41 / 38 | 1,08 / 1,09 |
| | casa | 98 % | 28,7 % | 53,0 % | 81 % (p10–p90) | 38 | 1,08 |
| | gt_idx | 100 % | 29,4 % | 57,2 % | 51 % | 41 | 1,08 |
| Casa regiones | **casa** | 88 % | **27,8 %** | 52,5 % | 70 % | 40 | 1,16 |
| | hedónico | 81 % | 30,0 % | 62,7 % | 39 % | 48 | 1,28 |
| | gt_idx / fiscal / gt | 94–100 % | 31,9 % / 31,9 % / 32,0 % | 57–59 % | 40–45 % | 41–46 | 1,13–1,27 |
| Depto RM | **hedónico** | 99 % | **13,8 %** | 25,7 % | 48 % | 23 | 1,07 |
| | gt_idx | 100 % | 17,5 % | 33,2 % | 47 % | 29 | 1,09 |
| | casa | 100 % | 17,9 % | 31,6 % | 69 % | 28 | 1,09 |
| | gt | 100 % | 18,1 % | 33,1 % | 44 % | 29 | 1,09 |
| | fiscal | 100 % | 20,2 % | 32,4 % | 46 % | 27 | 1,06 |
| Depto regiones | **gt** | 100 % | **13,7 %** | 29,2 % | 44 % | 27 | 1,09 |
| | gt_idx | 100 % | 14,5 % | 30,8 % | 47 % | 27 | 1,09 |
| | hedónico | 98 % | 15,2 % | 30,2 % | 42 % | 27 | 1,07 |
| | casa | 100 % | 18,1 % | 28,5 % | 69 % | 26 | 1,09 |
| | fiscal | 100 % | 21,4 % | 34,5 % | 44 % | 29 | 1,08 |

Referencias: la IAAO pide COD ≤ 15 y PRD entre 0,98 y 1,03 para vivienda; Kok et al. 2017 reportan 9 % de error absoluto medio; el
16 % del método `casa` en Ñuñoa salió de 223 ventas de un barrio homogéneo, no de una muestra nacional.

**Error corregido.** La primera medición del día (error mediano 19–34 %, departamentos 25–29 % en la RM) detectaba los paquetes por
(comuna, fecha, `monto_pesos`), y el 52 % de las escrituras trae el monto solo en UF: la mitad de las ventas de un día quedaba marcada
como «paquete» y se perdía como comparable, y la UF del día (pesos / UF) quedaba nula. Con la llave en UF y una tabla diaria de UF
propia, los departamentos bajan a 14–18 % de error en las implementaciones de comparables; las casas no se mueven (26–32 %).

## Lo que enseña la línea base (y cómo lo recoge `docs/METODOS.md`)

1. **Ninguna implementación vieja llega a la vara en las cuatro celdas** (error mediano 14–32 %, COD 23–50). Los departamentos
   están cerca (13,7–18 %, COD 23–29); las casas, lejos (26–32 %, COD 38–50). Por eso cada fórmula se construye de nuevo con sus
   datos preparados, no se «elige» una de estas.
2. **El avalúo fiscal solo es un piso sólido**: cobertura 100 % y el p75 más bajo en casas, pero 4–8 puntos peor que los comparables
   en departamentos. → Es la primera tasación (ancla con corrección por tramo, METODOS §1) y regresor del hedónico (§2), no el método.
3. **La mediana de UF/m² en un radio ya compite en departamentos** (13,7–18 %) y falla en casas: le falta el ajuste por terreno, edad
   y calidad. → La grilla toma sus coeficientes del hedónico (METODOS §3).
4. **Una regresión local a 1 km gana en departamentos de la RM (13,8 %) y es la más inestable en casas** (p75 52–63 %, PRD 1,25–1,28).
   → El hedónico se ajusta por submercado con efectos fijos y encogimiento (METODOS §2).
5. **El índice de tiempo no cambia nada en 36 meses** (≈ 1 punto). → Se usa cuando la ventana supera 12 meses.
6. **Todas son regresivas** (PRD 1,06–1,28): sobrevaloran lo barato y subvaloran lo caro. Parte de ese PRD es ruido del propio precio
   (con COD alto el PRD se sesga hacia arriba), así que la verificación por fórmula usa además el PRB por submercado.
7. **Solo el rango p10–p90 del método `casa` está calibrado** (69–81 % de los pagos dentro). → Los rangos se calibran por cuantiles de
   residuos, nunca por ±σ.
8. **Las casas se miden sobre un universo recortado**: los sujetos y los comparables exigen ratio venta/avalúo 0,6–3,0, y en casas ese
   filtro bota el 30 % de las ventas (19 % por encima de 3). Lo que publique cada fórmula debe medirse también con la ventana ancha.

Vara para publicar cualquier fórmula: error mediano < 20 % y COD < 25 en cada celda, con el rango calibrado. Los resultados por sujeto
quedan en `bt_resultados` para auditar caso a caso. La primera tasación construida con estos datos (ancla fiscal) está en
`metodos/RESULTADO.md`.
