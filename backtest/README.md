# Arnés de medición y línea base

Arnés común para medir cualquier tasación sobre la misma muestra de ventas reales (DISENO.md §5): tasa cada venta de prueba con
ventas anteriores a su fecha y compara con el precio pagado. Métricas: cobertura, error mediano y p75, pagado dentro del rango,
COD y PRD (IAAO). El avalúo fiscal de cada venta es el del semestre de su fecha (`--catastro`, serie SII), en UF del día de la escritura.

`backtest_comparables.py` mide la **línea base**: las implementaciones de comparables que ya existían en la casa. Resultados en
`RESULTADO.md`; detalle por sujeto en la tabla `bt_resultados`. Cada fórmula nueva (`docs/METODOS.md`) se mide con este mismo arnés.

```
python3 backtest/backtest_comparables.py --out <tasacion.duckdb> --predios <predios.parquet> --catastro <catastro.duckdb> [--por-celda 400]
```
Requiere que `indice/ventas_repetidas.py` haya corrido antes sobre la misma base (usa `vr_ventas` y `vr_indice`).
