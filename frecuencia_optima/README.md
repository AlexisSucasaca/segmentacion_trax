# Frecuencia óptima de actualización de la segmentación CMP

## Pregunta
¿Cada cuánto conviene recalcular la segmentación transaccional CMP (BO, PM, GO) y cuándo vale la pena el cambio?
La estabilidad (% que cambia) no basta: crece mecánicamente con el intervalo entre ejecuciones. Hay que medir si un cambio de segmento es **real** (persiste) o **ruido** (revierte), y a qué plazo se puede confiar en él.

## Preguntas concretas
1. **Persistencia:** cuando un cliente baja de segmento (p. ej. Oro → Plata), ¿qué pasa a **1, 3, 6 y 10 meses**? (revierte, se queda, cae más, deja de comprar). 10 meses es el máximo con datos ene–nov 2026.
2. **Con DEX vs sin DEX:** hoy los umbrales son un percentil acumulado de UB ajustada (25/50/75 %) por **(boca vs2 × SAP/DEX)**. ¿Conviene una segmentación sin DEX?
   - `DEX`: percentil por (vs2, SAP), como producción
   - `BOCA`: percentil por vs2
   - `TOTAL`: un solo percentil para todo CMP
3. **Dispersión:** homogeneidad de UB dentro de cada segmento, qué significa "Oro" en UB según la DEX, y variación entre orígenes.

## Método
- **Evento:** cliente con segmento Oro+, Oro o Plata en t-1 que baja en t. Se sigue en t+h (h = 1, 3, 6, 10) si t+h ≤ 2026-11. Todos los meses sirven de origen (eventos solapados).
- **Control en el borde (regresión a la media):** Oro que cruzó el 50 % (percentil en (0.50, 0.60]) frente a Oro que quedó justo antes (percentil en (0.40, 0.50]).
- **Estabilidad por k:** % que cambia a 1, 3, 6 y 10 meses por esquema y por tamaño de DEX.
- **Lectura del óptimo:** el plazo donde la reversión ya es baja y el comportamiento se parece al segmento nuevo; si no, histéresis o disparadores en vez de calendario fijo.

## Archivos
- `sql/01_esquemas_persistencia_dispersion.sql`: script de BigQuery sobre `seg_resumen_cliente`. Deja `zz_estab_esquemas` y `zz_estab_persistencia` en el dataset. Reemplazar `{{ ds }}` por el dataset de los cortes.

## Orden de ejecución
0. Disponibilidad de cortes ene–nov 2026.
1. Tabla base por esquema. **1b (QA):** el esquema DEX debe reproducir `des_segmento_regular` del FULL de producción (~100 %); si no, no seguir.
2. Persistencia (2) y control en el borde (2b).
3. Estabilidad por k, por esquema y tamaño de DEX.
4. Dispersión. 5. Diferencias por quitar la DEX.

## Estado
- Script **no probado** en BigQuery todavía.
- Supuestos por confirmar: `fecha_corte` es el primer día del mes y existe un corte FULL mensual en `seg_resumen_cliente`.
- Los resultados se versionan solo como agregados (sin códigos de cliente) en `resultados/`.

## Relación con otras ramas
`diego-cmp-estabilidad` mide estabilidad por frecuencia k con umbrales dinámicos vs fijos. Esta rama es independiente y se enfoca en persistencia tras el cambio, con DEX vs sin DEX y dispersión.
