-- Ratios del SAP 1000009493 por ventana (misma formula que el paso 01), cortes 2026-06 / 2026-07 / 2026-08
WITH v AS (
  SELECT DATE '2026-06-01' AS corte UNION ALL SELECT DATE '2026-07-01' UNION ALL SELECT DATE '2026-08-01'
),
r AS (
  SELECT v.corte, CAST(k.cod_familia AS STRING) fam, CAST(k.cod_categoria AS STRING) cat,
         SUM(mnt_venta_bruta) vb, SUM(mnt_utilidad_bruta) ubr, SUM(mnt_comision_dex) com, SUM(num_volumen) vol,
         SAFE_DIVIDE(SUM(mnt_utilidad_bruta) - SUM(mnt_comision_dex), SUM(mnt_venta_bruta)) AS r_ub_aj
  FROM `acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia.src_kpi_agg` k
  JOIN v ON k.periodo >= DATE_SUB(v.corte, INTERVAL 12 MONTH) AND k.periodo < v.corte
  WHERE REGEXP_REPLACE(CAST(k.cod_cliente AS STRING), r'\.0$', '') = '1000009493'
  GROUP BY 1, 2, 3
  HAVING SUM(mnt_venta_bruta) > 0 AND SUM(mnt_utilidad_bruta) < SUM(mnt_venta_bruta)
     AND SUM(mnt_utilidad_bruta) <> 0 AND SUM(num_volumen) > 0
)
SELECT * FROM r WHERE ABS(r_ub_aj) > 2 ORDER BY corte, ABS(r_ub_aj) DESC
