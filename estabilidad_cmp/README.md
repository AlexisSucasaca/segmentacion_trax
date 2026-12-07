# Estabilidad de la segmentación CMP según la frecuencia de actualización

**Pregunta:** si la segmentación CMP se recalcula cada k meses (k = 1..10), ¿qué % de clientes cambia de segmento entre una ejecución y la siguiente? Se compara con umbrales dinámicos (FULL) y fijos (REASSIGN).

**Respuesta:** cada 3 meses, con umbrales dinámicos.

| Cada | % que cambia por ejecución | Cambios/año por 100 clientes | Idas y vueltas | Desfase |
|---|---|---|---|---|
| 1 mes | 3,3 % | 40 | 20,4 % | 0,0 % |
| 3 meses | 7,0 % | 28 | 15,0 % | 3,0 % |
| 6 meses | 12,1 % | 24 | — | 5,9 % |

Los umbrales fijos no dan más estabilidad (0,7 puntos o menos de diferencia por ejecución). En cambio, en 10 meses los Oro+ crecen 22,5 % con umbrales fijos, frente a 4,4 % con dinámicos.

## Base
- **Solo CMP:** bocas vs2 BO (incluye MM y AB), PM y GO.
- **Clientes:** 124.670 con segmento asignado en el FULL de enero 2026. Se excluyen 8.492 "Sin asignar".
- **Periodo:** seguimiento hasta noviembre 2026. "Cada 11 meses" no se puede medir: caería en diciembre 2026.
- **FULL:** segmento del FULL de producción de cada corte.
- **REASSIGN:** umbrales del FULL de enero aplicados a la UB de cada corte, con la misma lógica que `03_asignacion_incremental`.

## Archivos
- `estabilidad.py`: lee en local los parquet del experimento de frecuencia (`--datos`). Por defecto usa `../segmentacion_trax/experimento_frecuencia/datos`, de la rama `diego-frecuencia-actualizacion`. Es solo lectura y no usa BigQuery. Escribe en `resultados/`:
  - `resultados/*.csv` y `meta.json`, versionados (solo agregados, sin códigos de cliente);
  - `estabilidad_cmp.xlsx`, que queda en local.
- `docs/generar_docs.py`: arma el PPT (10 láminas) y el Word desde `resultados/`. Con `--render`, exporta PNG para revisión visual. Los `.pptx` y `.docx` quedan en local.

```
python estabilidad.py
python docs/generar_docs.py --render
```
