# Tasación abierta

Parte del [Espacio abierto](https://github.com/catastral-cl/espacio-abierto) de [catastral.cl](https://catastral.cl).
**En línea (beta)** en [lab.catastral.cl/tasacion](https://lab.catastral.cl/tasacion) desde el 27-12-2026; diseño aprobado el 25-12-2026.

Una tasación cuyo cálculo se puede leer de punta a punta: fórmulas de la literatura aplicadas al caso chileno, con la fuente
de cada término, los comparables que usó y los que descartó, y un error medido contra ventas reales. Frente a las tasaciones
de caja negra del mercado, que cuestan caro y no explican nada.

Principio: **la fórmula no es el secreto; la evidencia sí.** Lo que nadie publica es qué comparables usó y con qué ajustes.

| Carpeta | Contenido |
|---|---|
| `docs/DISENO.md` | El diseño: los cuatro enfoques (comparables, hedónico, costo, renta), cada fórmula con sus fuentes (32, de 1963 a 2025), la frontera actual (ML explicable, EBA, RICS), el tratamiento de los datos fuente por fuente con cifras medidas, el contrato de transparencia y el protocolo de medición |
| `docs/METODOS.md` | Por fórmula: qué tabla se prepara para ella, cómo se corre, qué correcciones tiene permitidas y qué pruebas dicen que está bien aplicada; reconciliación y orden de construcción |
| `indice/` | Índice de precios por ventas repetidas (Bailey-Muth-Nourse / Case-Shiller) sobre las compraventas F2890, validado contra el IPV del Banco Central. Resultados en `indice/RESULTADO.md` |
| `backtest/` | Arnés de medición (§5) y **línea base**: las implementaciones de comparables que ya existían, medidas sobre 1.600 ventas reales (error mediano 14–32 %). `backtest/RESULTADO.md` |
| `metodos/tasador.py` | El tasador público: la misma fórmula de `tasar_rol.py` como módulo que carga los modelos y los pools una vez y responde por rol (casa por grilla de comparables, depto por ancla fiscal con tramos, oferta publicada como cifra aparte). Reproduce `tasar_rol.py` al 1e-15 en la fórmula pura |
| `etl/build_tasacion_publica.py` | Arma la base compacta que sirve la aplicación (roles casa/depto con sus atributos, pools de ventas, avisos agregados, modelos, error por celda, metadatos); solo lee las bases de investigación |
| `api/tasacion_api.py` | API pública (`/api/tasacion/rol/{comuna}/{manzana}/{predio}`, `/meta`, `/salud`): dos cifras con su error por celda, cuota por IP y día; la búsqueda por dirección la hace la API de la ficha |
| `web/` | La página `lab.catastral.cl/tasacion`: comuna + dirección o rol → fórmula pura y con oferta, cada una con su error, rango y comparables; el método y la tabla de errores al pie |
| `deploy.sh` | Publica web y API (`DEPLOY_HOST=usuario@servidor ./deploy.sh [--solo-web\|--solo-api]`); la base compacta se copia aparte |
| `metodos/` | Las tasaciones, una por fórmula y por tipo, cada una sobre su propio dataset: `insumos.py` (capa de hechos `tf_*`), `datasets.py` (un `td_<formula>` con su embudo y sus sujetos de prueba), `ancla_fiscal.py --tipo casa\|depto`, `costo_casa.py` con `res143.py` (Res. 143/2021 publicada como tablas). Resultados en `metodos/RESULTADO.md` |

## Qué viene

1. ~~Línea base de las implementaciones existentes~~ hecha el 25-12 (`backtest/RESULTADO.md`).
2. ~~Capa de hechos, un dataset por fórmula, ancla por tipo, costo de casas, segmento económico~~ hechos el 25-12 (`metodos/RESULTADO.md`): **deptos RM 14,7 % y COD 24,5 (pasa la vara)**, deptos regiones 18,0 %, casas 21–27 % (costo Res. 143 calibrado empata a la ancla), económico 15–32 %. Hallazgo: el 12 % de las casas se escritura al avalúo fiscal y se excluye.
3. ~~Hedónico de casas y grilla de comparables de casas~~ hechos el 25-12: la **grilla de vecinos es la mejor fórmula de casas** (RM 19,0 %, regiones 21,7 %, económico 23–28 %; COD 42–55, aún sobre la vara). Hallazgo: los atributos fiscales no agregan nada sobre el avalúo.
4. ~~Piso de ruido y techo de caja negra~~ hechos el 25-12: un gradient boosting con todas las variables empata a la grilla (±1 punto); dos casas usadas iguales de la misma villa difieren 30 % al escriturarse, así que la grilla ya está en el piso de lo que el catastro permite. Para bajar de 20 % hay que traer la oferta publicada, no otro modelo. **La grilla rinde igual sin el avalúo como variable** (18,8 % RM, 21,2 % regiones): la fórmula de casas es puro mercado (vecinos vendidos, ajustados por construcción, terreno, edad, calidad y material, variables elegidas con un lasso): **18,0 % RM, 20,5 % regiones**; el avalúo queda solo como filtro de ventas no de mercado. La oferta publicada como insumo espera escrituras posteriores a marzo de 2026. Tres redes neuronales (MLP con embeddings, red de vecinos con atención) quedan 2 a 5 puntos por encima de la grilla.
5. ~~Universo de venta de mercado~~ hecho el 26-12: el 31 % de las escrituras de casas (precio < 1,5× avalúo) no son precios de mercado y producían toda la cola del error. Sin ellas, **casa RM 11,7 % y COD 14,0 (pasa la vara del proyecto y la de IAAO)**, casa regiones 12,8 %, económica 15–20 %. Era limpieza, no modelo.
6. ~~Universo de mercado para deptos, F2890 abierto del SII, oferta publicada~~ hechos el 26-12: escrituras recargadas hasta octubre de 2026 desde el portal de transparencia del SII; **deptos RM ancla 14,1 % y COD 15,1 (pasa IAAO)**; casas estables en 12 % sobre ventas de 2026 que no existían al diseñar; la oferta publicada cubre el 2,4 % de las ventas y rinde 9–11 % donde existe: afina, no reemplaza.
7. Revisión de literatura y concursos públicos (`docs/LITERATURA_2026-12.md`, 26-12): lo prioritario para el PRB es penalizar la regresividad al entrenar (Cook County, −49 % de PRB) o modelos por cuantil asignados por precio interpolado (NYC), tras medir cuánto del PRB es ruido del precio; para atípicas, kriging de residuos y selección de comparables aprendida.
8. ~~Diagnóstico del PRB y del universo~~ hecho el 26-12 (`docs/DIAGNOSTICO_PRB_UNIVERSO_2026-12-26.md`): medido contra otra venta del mismo rol, **el sesgo de las casas económicas de la RM desaparece (era ruido del precio)**; en deptos económicos queda un sesgo real de −0,11 a −0,16. El corte 1,5× avalúo coincide con el punto donde las ventas pagan lo que pagan sus gemelas (tramo 1,5–2×: 1,00, 67 % dentro de ±20 %); un filtro por desvíos sin avalúo deja pasar el 87 % de las anómalas. La recuperación «paga como sus gemelas de mercado» (`--recuperar-gemelas`) suma 1 % al universo y no mueve el error (11.ª corrida).
9. ~~Corrección de regresividad~~ medida el 26-12 (12.ª corrida): tramos por precio interpolado del edificio mejoran la precisión de todos los deptos (hasta 2 puntos); la penalización lleva el PRB real del económico de regiones a −0,03 y el de la RM a −0,09 con costo de error. Decidido el 26-12: tramos en todas las celdas, λ=30 solo en el económico de regiones (`ancla_depto_pub`).
10. ~~Rango de la grilla~~ corregido el 26-12: era la dispersión de los vecinos (cubría el 46 %); ahora predicción conforme escalada, cobertura 75–80 % (13.ª corrida).
11. ~~Comparación externa~~ hecha el 26-12 (14.ª corrida): el detalle queda fuera de este repositorio; lo que se traslada es el registro prospectivo (16.ª corrida) como prueba justa, sin hoja de respuestas para nadie.
12. ~~Oferta publicada como insumo~~ hecha el 26-12 (16.ª corrida, `metodos/oferta_insumo.py`): avisos vecinos aportan 0–1,4 puntos; el **aviso propio baja el error de casas de 10 % a 4,7 %** (RM) donde la propiedad está publicada (16 % de las ventas hoy, más cuando la captura cubra un año). Integrado al tasador en vivo (`tasar_rol.py`) como cifra separada y declarada.
13. ~~Dos arneses~~ hecho el 26-12 (17.ª corrida): el arnés fijo de 1.600 quedó congelado por llave natural para comparar versiones; la cifra publicada sale del **arnés móvil** de los últimos 12 meses (66.553 ventas, `bt_movil`, por semestre). Medida y cerrada la **fuga del índice** (0,3–0,7 puntos en casas; la grilla usa el índice vintage).
14. ~~Histórico de avisos~~ revisado el 26-12 (18.ª corrida): no hay fuente externa con historia; se recuperó un snapshot propio de la RM de mayo de 2026 (149 mil avisos) y la cobertura del aviso propio en casas RM subió de 4 % a 9 % (error con oferta 11,4 → 11,0 %). Medido y **descartado** el emparejamiento aviso–unidad en deptos: la dispersión pedido/cierre es ~10 % aunque sea el mismo departamento (`metodos/diag_propio_unidad.py`).
15. ~~Publicación~~ hecha el 27-12: **lab.catastral.cl/tasacion (beta)** sirve las dos cifras por rol con su error por celda (ventana móvil de 12 meses), rango, comparables y motivo cuando no hay tasación; 6,1 millones de roles tasables; 30 tasaciones por IP y día. El servicio B completó el registro prospectivo de la RM el 27-12 (152 de 153).
16. ~~Embudo en la página~~ hecho el 27-12: la API (`comparables`, `oferta_detalle`) y la página muestran las ventas que usó la fórmula (casas: cuántas había en el radio y por qué se descartaron, tabla con monto inscrito, llevado a hoy, distancia y peso; deptos: las ventas del edificio o de los 300 m con UF/m² inscrito y a hoy) y el resumen de la oferta publicada. Enlace recíproco con la ficha del predio.
17. Casas nuevas, hedónico de deptos por edificio, índice de ventas repetidas desde 2001 (`docs/METODOS.md` §7). Refrescar la base compacta con cada corte nuevo del F2890 y de avisos.

Sin personas: ni dueño, ni RUT, ni contactos. El predio es la unidad. Lo publicado es un valor de referencia con su evidencia,
no una tasación certificada.

## Licencia

Código MIT (`LICENSE`). Los resultados agregados (índices, errores) se publican con la misma licencia; los datos de origen son
públicos del SII y del Banco Central.
