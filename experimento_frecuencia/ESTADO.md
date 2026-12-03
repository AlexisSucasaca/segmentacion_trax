# Experimento: frecuencia óptima de actualización de la segmentación — estado

Última actualización: 2026-12-03. Rama `diego-frecuencia-actualizacion` (subida solo como rama; nunca a main).

## Hecho
- **Datos:** 16 FULL de producción (cortes 2025-08 → 2026-11) en `acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia`. Es un dataset aislado: no se tocó ninguna tabla existente. Costo ≈ 140 GB.
  - Paso 0: pre-agregado de KPI y sell-out (`paso0_preagregar.py`).
  - Paso 1: FULL por corte (`paso1_correr_fulls.py`). El paso 01 usa una copia con guarda |ratio| > 1000 (ver `sql/01_base_cliente_mes.sql`).
- **Descarga local:** `paso2_descargar.py` → `datos/` (no versionado).
- **Simulación:** `paso3_simular.py` + `simulador.py` → `resultados/`.
  - QA: la réplica en numpy de la lógica de umbrales reproduce el FULL de producción al 100 % en los 16 cortes.
  - 60 políticas: A, A′, B, C, D y D′, con k = 1, 2, 3, 4, 6, 9 y 12.
- **Hallazgo pedido:** SKU con UB negativa en 2026 → `hallazgos/ub_negativa_sku_2026.xlsx` (script `hallazgo_ub_negativa.py`).

## Conclusión (validada 2026-12-03)
- **Estructura ganadora: A′** = incorporación mensual (`NEXT_MONTH` como hoy) + FULL cada k meses.
  - Domina a B con el mismo k: menos error, la misma o menor cantidad de reclasificaciones y menos ruido.
- **D′ (disparador) equivale a A′:** τ = 6 % reproduce exactamente A′ con k = 3. La deriva crece de forma regular, así que un calendario basta.
- **Curva de A′ al alargar k:**

  | k | Error medio | Ruido a 3 meses |
  |---|---|---|
  | 1 | 0 % | 22,9 % |
  | 2 | 1,7 % | 17,3 % |
  | 3 | 2,9 % | 14,6 % |
  | 4 | 3,9 % | 13,0 % |
  | 6 | 5,6 % | 11,4 % |
  | 12 | 9,7 % | 11,4 % |

  - Ruido a 3 meses = reclasificaciones que el ideal revierte dentro de 3 meses.
  - **El ruido cae fuerte hasta k = 3–4 y luego se aplana, mientras el error sigue creciendo ~1 punto por mes → codo en 3–4 meses.**
- **Práctica actual** (A′ sin recalcular nunca): 12,6 % de error en promedio, 21,7 % ponderado por UB.
- **Por qué:**
  1. Los umbrales se mueven poco: solo 8 puntos de cambio a 12 meses. Los clientes se mueven mucho: 22 puntos.
  2. El 19 % de las reclasificaciones mensuales se revierte al mes siguiente (ruido de borde de la ventana móvil).
  3. El cambio de "Sin asignar" a asignado (2 puntos por mes) es mecánico, por la regla de ≤ 3 meses, y se resuelve con la incorporación mensual.

## Reglas de selección (hecho 2026-12-02, familia A′)
- **R1 Codo** (ruido evitado por punto de error que se agrega al alargar k):
  - k = 2 → 3,3; k = 3 → 2,3; k = 4 → 1,5; k = 6 → 0,9; k = 9 → 0,4.
  - Pasado k = 4, cada punto de error compra menos de 1 punto de ruido evitado → **k = 4**.
- **R2 Tolerancia** (k más largo que la cumple):

  | Error máximo | En clientes | Ponderado por UB |
  |---|---|---|
  | 3 % | 3 | 2 |
  | 5 % | **4** | **3** |
  | 7,5 % | 6 | 4 |

- **R3 Pérdida** = error + λ × (reclasificaciones ruidosas por cliente al año):
  - λ = 1 → k = 3 (2 con UB).
  - λ = 2 → k = 4.
  - λ ≤ 0,5 → k = 1–2; λ = 4 → k = 9.
- **Convergencia: 3–4 meses.** El criterio ponderado por UB empuja a 3.
- **Robustez por boca:** el error a 3 meses es 10–12 % en BO, GA y PM, 14 % en PA y **20–21 % en GO y LV**, que envejecen 2 veces más rápido.
  - Su cambio es señal, no ruido: revierte a 3 meses 22–24 %, igual que el resto.
  - `paso4_por_boca.py`: A′ k=3 + GO/LV cada 2 meses baja su error de 4,7 % a 1,8 % (GO) y de 4,2 % a 1,7 % (LV), sin tocar las demás bocas → **recomendación opcional**.

## Recomendación final
1. Mantener `NEXT_MONTH` mensual (incorporación).
2. Pasar el FULL de cada 6 a cada 3 meses (A′ k=3): error 2,9 % (4,8 % por UB) frente a 5,6 % (9,5 %) hoy.
   - Práctica actual confirmada por el usuario (2026-12-03): UB de 12 meses, FULL cada 6 meses, cada mes solo se incorporan los nuevos = A′ k=6.
   - Costo: el ruido a 3 meses sube de 11,4 % a 14,6 %, y los reclasificados por año de 21,2 % a 27,7 %. Con recálculo mensual el ruido sería 22,9 %.
3. Opcional: GO y LV cada 2 meses.
4. Agregar a producción la guarda |ratio| ≤ 1000 del paso 01.

## Entregables
- **Informe para Alexis** (artefacto privado; compartir desde claude.ai): https://claude.ai/artifact/6V78KjRTn4XiXadXvPSSvF
  - Datos: `paso5_datos_informe.py` → `resultados/informe/*.json` (subidos como archivos fijos).
  - Copia de la página: `informe/index.html` (solo local, no se versiona desde 2026-12-03).
- **PPT y Word explicativos** (solo local, no se versionan): `docs/generar_docs.py` los genera en `docs/` desde `resultados/informe/*.json`.
- Excel de SKU con UB negativa 2026: `hallazgos/ub_negativa_sku_2026.xlsx`.

## Falta
1. **Commit en la rama** cuando el usuario lo pida (no empujar).
2. Opcional: llevar la guarda de ratios a producción (decisión de Alexis).

## Bocas (vs2)
BO = Bodega, GO = Golosinera, PM = Puesto de mercado, LV = Lavandería, PA = Panadería, GA = Gastronomía.

## Supuestos a declarar en el informe
- `unificar_nodos = False`: la tabla de nodos solo tiene datos de 2026-10; afecta a 26 clientes.
- El filtro `activos` usa el estado actual del cliente, lo que introduce un sesgo de supervivencia.
- A′ aproxima la reevaluación por cambio de boca como "cambió su grupo vs2".
- El ideal de referencia es el FULL de cada mes, no la segmentación oficial.
- La guarda de ratios solo excluye la combinación SAP 1000009493 / B91 / 097 en 2026-07.
