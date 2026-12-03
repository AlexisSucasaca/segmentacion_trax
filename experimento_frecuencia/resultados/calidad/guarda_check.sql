-- Cuantas combinaciones (sap, fam, cat) excluiria la guarda |r_ub| o |r_ub_aj| > 1000 en cada corte
WITH cortes AS (SELECT c AS corte FROM UNNEST(GENERATE_DATE_ARRAY('2025-08-01', '2026-11-01', INTERVAL 1 MONTH)) c),
r AS (
  SELECT c.corte,
         SAFE_DIVIDE(SUM(mnt_utilidad_bruta), SUM(mnt_venta_bruta)) r_ub,
         SAFE_DIVIDE(SUM(mnt_utilidad_bruta) - SUM(mnt_comision_dex), SUM(mnt_venta_bruta)) r_ub_aj
  FROM `acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia.src_kpi_agg` k
  JOIN cortes c ON k.periodo >= DATE_SUB(c.corte, INTERVAL 12 MONTH) AND k.periodo < c.corte
  GROUP BY c.corte, REGEXP_REPLACE(CAST(k.cod_cliente AS STRING), r'\.0$', ''),
           COALESCE(CAST(k.cod_familia AS STRING), '<NULL>'), COALESCE(CAST(k.cod_categoria AS STRING), '<NULL>')
  HAVING SUM(mnt_venta_bruta) > 0 AND SUM(mnt_utilidad_bruta) < SUM(mnt_venta_bruta)
     AND SUM(mnt_utilidad_bruta) <> 0 AND SUM(num_volumen) > 0
)
SELECT corte, COUNTIF(ABS(r_ub) > 1000 OR ABS(r_ub_aj) > 1000) excluidos, MAX(ABS(r_ub)) max_abs_r_ub, MAX(ABS(r_ub_aj)) max_abs_r_ub_aj
FROM r GROUP BY 1 ORDER BY 1
