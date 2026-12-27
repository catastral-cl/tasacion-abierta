# Índice de precios por ventas repetidas

`ventas_repetidas.py` construye el índice de precios de inmuebles a partir de los pares de ventas del mismo rol en las compraventas
F2890 (inscripciones de los Conservadores informadas al SII), con el método de Bailey, Muth y Nourse (1963) y la ponderación de
Case y Shiller (1989). Lee la base de escrituras en solo lectura y el parquet nacional de predios 2026S2; escribe una base nueva.

Reglas de datos (`docs/DISENO.md` §3): ventas desde 2018, 30–200.000 UF, sin duplicados exactos; un paquete (mismo comuna + fecha +
monto en más de un rol) solo forma par si se vendió con el mismo número de roles las dos veces, y un n > 3 se trata como lote de
unidades iguales de un proyecto, no como paquete (`--paquete chico`, elegido con el IPV a la vista: ver `RESULTADO.md`); pares con
intervalo ≥ 180 días; en copropiedad, la primera venta de una unidad nueva (≤ 2 años desde la construcción) no forma par
(precio de promesa, probado en `prueba_promesa.py`); los pares con ratio > 3 o < 1/3 se marcan anómalos y no entran.
La región sale de `comunas_region.csv` (los códigos SII de la RM van de 13000 a 16999).

Series: nacional, por región y por comuna con ≥ 600 pares; segmentos «todos», «H en copropiedad» (≈ departamentos) y «H sin
copropiedad» (≈ casas), separados por el bien común del rol porque el SII no distingue casa de departamento en el destino.

Validación: contra el IPV del Banco Central (mismo trimestre, ambas series rebasadas a 2018Q1 = 100). El IPV se construye con la
misma fuente F2890 por estratificación mixta; la diferencia entre ambos mide cuánto cambia el resultado por el método.

```
python3 indice/ventas_repetidas.py --escrituras <escrituras.duckdb> --predios <predios.parquet> --ipv <ipv.json> --out <salida.duckdb>
```
