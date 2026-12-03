# AS (GA, PA, LV): umbrales con UB de 4 meses para clientes con menos de 6 meses en 2026

Rama `diego-as-ub4m` (sale de `diego` = `main` f5eff2b). Análisis aparte del experimento de frecuencia. Fecha: 2026-12-03.

## Pregunta
Si los umbrales de segmentación se calcularan con la UB de los últimos 4 meses (y no con la UB anual), ¿cambia el segmento de los clientes AS que tienen menos de 6 meses de compra en 2026? ¿El impacto es material?

## Conclusión
**Para la segmentación AS en su conjunto, el impacto no es material:**
- De los 55.637 clientes AS oficiales, cambian 427 de los que ya tienen segmento (0,8 %).
- Suben 216 (0,4 %).

**Para los clientes nuevos, el efecto es real y está concentrado:**
- **Cambia el 15 % de los que hoy tienen segmento** (2.865).
  - Lavandería: 21 %. Panadería: 19 %. Gastronomía: 12 %.
- **Las subidas son cambios reales, no compras aisladas.**
  - De las 216 subidas, 186 son clientes nuevos de 2026.
  - Su compra crece desde junio y se sostiene en unos S/ 2.000 al mes entre julio y octubre.
  - 178 de los 216 compraron los 4 meses. La mediana del CV es 0,50, frente a 1,11 en los que mantienen su segmento.
  - El 64 % sostiene la subida aunque se quite su mes pico.
  - La UB anual los subestima porque suma solo los meses en que existieron.
- **De los 5.550 clientes en "Por definir", 418 caerían en Plata o más** (302 Plata, 93 Oro, 21 Oro+, 2 Diamante). El 92 % iría a Bronce.
- **Las subidas y los "Por definir" que pasarían a Plata o más suman unos 630 clientes:**
  - Concentran la mitad de la UB de julio a octubre del universo (S/ 1,5 MM de S/ 3,1 MM).
  - Son alrededor del 2,7 % de la UB de 4 meses de AS.
- **Las bajadas (146) son recurrentes en declive, no ruido:**
  - 130 compraban antes de 2026.
  - Su venta cae de unos S/ 1.900 al mes a fines de 2025 a entre S/ 250 y S/ 530 al mes de julio a octubre.
  - 52 no compraron nada entre julio y octubre.
- **El efecto se debe a la ventana de 4 meses, no a la desactualización de la oficial:**
  - Contra un FULL de 12 meses con los mismos datos suben 181, casi lo mismo que contra la oficial.

**Lectura:** el sesgo está en cómo la UB anual trata a los clientes nuevos que crecen. Para corregirlo bastaría una regla específica para clientes nuevos; no hace falta cambiar la ventana de toda la segmentación. Este análisis no midió el efecto de la ventana de 4 meses sobre los clientes antiguos.

## Resultados por boca (escenario principal)

| | Gastronomía | Panadería | Lavandería | Total AS |
|---|---|---|---|---|
| Clientes con < 6 meses de compra en 2026 | 5.130 | 1.335 | 1.950 | 8.415 |
| Con segmento hoy | 1.781 | 513 | 571 | 2.865 |
| Suben | 83 | 48 | 85 | 216 |
| Bajan | 77 | 37 | 32 | 146 |
| Sin umbral de 4 meses | 46 | 14 | 5 | 65 |
| % que cambia (con segmento) | 11,6 % | 19,3 % | 21,4 % | 14,9 % |
| En "Por definir" hoy | 3.349 | 822 | 1.379 | 5.550 |
| De "Por definir" a Plata o más | 178 | 94 | 146 | 418 |

Las matrices de transición completas (total y por boca), la volatilidad, el control y el detalle por cliente están en `resultados/as_ub4m_resultados.xlsx`.

## Sensibilidad
La base de umbrales es la regla que más mueve el resultado. Hay que definir desde cuántos meses con compra en la ventana de 4 meses un cliente entra al cálculo:

| Meses mínimos | Suben | Bajan | % que cambia (con segmento) | De "Por definir" a Plata o más | Cambios / AS oficial |
|---|---|---|---|---|---|
| 1 | 214 | 146 | 14,8 % | 407 | 0,8 % |
| **2 (principal)** | **216** | **146** | **14,9 %** | **418** | **0,8 %** |
| 4 | 478 | 126 | 23,7 % | 1.021 | 1,2 % |

Con 4 de 4 meses los umbrales bajan, porque salen los clientes intermitentes, y las subidas se duplican. Aun así, los cambios no llegan al 1,5 % del total AS.

## Definiciones
- **Universo:**
  - Clientes con boca oficial GA, PA o LV en `cr_segmentacion` 2026-10 y entre 1 y 5 meses con compra en 2026 (enero a octubre).
  - Se excluyen los 8.453 clientes sin compras en 2026.
  - "Nuevo 2026": sin compras en el sell-out entre 2024-08 y 2025-12. "Recurrente": compraba antes.
- **Segmento actual:** el oficial de 2026-10. "Por definir" equivale a "Sin asignar" del pipeline.
- **UB de 4 meses:**
  - UB ajustada de julio a octubre de 2026.
  - Sale de la base del pipeline (paso 01, corte 2026-11 del dataset `dev_segmentacion_frecuencia`), con la guarda |ratio| ≤ 1000.
- **Umbrales de 4 meses:** la misma lógica del FULL de producción, aplicada a la UB de 4 meses de todos los clientes AS.
  - **Segmentos regulares:** por boca × SAP, con percentil acumulado de 25, 50 y 75 %.
  - **"Sin asignar" en la base:** menos de 2 meses con compra entre julio y octubre. Es la proporción de la regla actual (al menos 4 de 12 meses).
  - **Diamante:** por SAP, con GA, PA y LV juntos; entra el top 10 % de UB acumulada.
  - **Asignación:** los clientes del universo se asignan con estos umbrales, igual que el modo REASSIGN.
- **Sin umbral de 4 meses:** su combinación de boca × SAP no tiene ningún cliente con compras entre julio y octubre.
- **Volatilidad:**
  - Desviación estándar y CV de la venta bruta mensual, desde su primer mes con compra de 2026 hasta octubre.
  - Los meses sin compra cuentan como 0.
  - Bandas: estable (CV ≤ 0,5), moderado (0,5 a 1) y volátil (más de 1).
- **Prueba de compra aislada:** se quita el mes de mayor UB entre julio y octubre, se reescala a 4 meses (× 4/3) y se vuelve a asignar.
- **QA:**
  - La réplica de `fn_asignar_seg` con los umbrales del FULL de 12 meses reproduce el 100 % de los segmentos del FULL.
  - La UB de la base cuadra con `seg_segmentacion` (diferencia < 1e-10).
  - Hay una fila por cliente y mes, sin duplicados en la oficial.

## Scripts
- `paso1_extraer.py`: solo lectura. Fuentes: el dataset del experimento (base, FULL 12m y sell-out) y la tabla oficial 2026-10 de prod. Costo: 2,3 GB. No escribe ninguna tabla.
- `paso2_analisis.py [meses_min]`: umbrales de 4 meses, asignación, volatilidad y prueba de compra aislada → `resultados/clientes_min{k}.csv`.
- `paso3_resumen.py`: tablas finales y `resultados/as_ub4m_resultados.xlsx`.
- `docs/generar_docs.py [--render]`: PPT y Word explicativos en `docs/`, armados con las cifras de `resultados/`.

**Solo en local:** no se versionan los archivos con códigos de cliente (`resultados/clientes_min*.csv` y el Excel) ni el PPT y el Word. Para regenerarlos se corre `paso1` → `paso2` (con 1, 2 y 4) → `paso3` → `docs/generar_docs.py`.
