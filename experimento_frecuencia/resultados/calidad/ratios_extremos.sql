-- Por corte: ratios r_ub_aj extremos (|r| > 1) y la UB que generan en el sell-out de la ventana
WITH cortes AS (
  SELECT c AS corte FROM UNNEST(GENERATE_DATE_ARRAY('2025-08-01', '2026-11-01', INTERVAL 1 MONTH)) c
),
ratios AS (
  SELECT c.corte,
         REGEXP_REPLACE(CAST(k.cod_cliente AS STRING), r'\.0$', '') sap,
         COALESCE(CAST(k.cod_familia AS STRING), '<NULL>') fam, COALESCE(CAST(k.cod_categoria AS STRING), '<NULL>') cat,
         SUM(k.mnt_venta_bruta) vb_kpi,
         SAFE_DIVIDE(SUM(k.mnt_utilidad_bruta) - SUM(k.mnt_comision_dex), SUM(k.mnt_venta_bruta)) r
  FROM `acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia.src_kpi_agg` k
  JOIN cortes c ON k.periodo >= DATE_SUB(c.corte, INTERVAL 12 MONTH) AND k.periodo < c.corte
  GROUP BY 1, 2, 3, 4
  HAVING SUM(k.mnt_venta_bruta) > 0 AND SUM(k.mnt_utilidad_bruta) < SUM(k.mnt_venta_bruta)
     AND SUM(k.mnt_utilidad_bruta) <> 0 AND SUM(k.num_volumen) > 0
),
so AS (
  SELECT c.corte, REGEXP_REPLACE(CAST(s.cod_cliente_alicorp_actual AS STRING), r'\.0$', '') sap,
         COALESCE(CAST(s.cod_familia AS STRING), '<NULL>') fam, COALESCE(CAST(s.cod_categoria AS STRING), '<NULL>') cat,
         SUM(s.mnt_venta_real_bruto) vb, COUNT(DISTINCT s.cod_cliente_dex) n_cli
  FROM `acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia.src_sellout_agg` s
  JOIN cortes c ON s.periodo >= DATE_SUB(c.corte, INTERVAL 12 MONTH) AND s.periodo < c.corte
  GROUP BY 1, 2, 3, 4
)
SELECT r.corte,
       COUNTIF(ABS(r.r) > 1) AS n_ratios_extremos,
       MIN(r.r) AS r_min, MAX(r.r) AS r_max,
       SUM(IF(ABS(r.r) > 1, so.vb * r.r, 0)) AS ub_por_extremos,
       SUM(so.vb * r.r) AS ub_total,
       SUM(IF(ABS(r.r) > 1, so.n_cli, 0)) AS clientes_expuestos
FROM ratios r LEFT JOIN so USING (corte, sap, fam, cat)
GROUP BY 1 ORDER BY 1
