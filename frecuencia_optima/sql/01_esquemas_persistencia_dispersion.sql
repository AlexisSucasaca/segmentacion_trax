-- Estabilidad CMP: con DEX vs sin DEX, persistencia tras un cambio (h = 1, 3, 6, 10) y dispersion.
-- Todo en BigQuery, sobre {{ ds }}.seg_resumen_cliente (insumo del FULL de cada corte). Solo CMP (BO, PM, GO).
-- Reemplazar {{ ds }} por acpe-dev-uc-sandbox-aa.dev_segmentacion (o el dataset donde esten los cortes ene-nov 2026).
-- Supuestos: fecha_corte = primer dia del mes; seg_resumen_cliente tiene un corte FULL por mes de 2026-01 a 2026-11.
-- NO PROBADO en BigQuery (sin acceso desde donde se escribio): correr por secciones y revisar la 0 y la 1b primero.
--
-- Esquemas (misma regla de 03_asignacion_full: percentil acumulado de UB ajustada, 25/50/75 %, meses_distintos <= 3 -> Sin asignar):
--   DEX   = percentil dentro de (vs2, SAP)   <- como produccion hoy
--   BOCA  = percentil dentro de (vs2)        <- sin DEX, un umbral por boca
--   TOTAL = percentil dentro de todo CMP     <- sin DEX ni boca

-- ============ 0. Disponibilidad de cortes ============
SELECT fecha_corte, COUNT(*) AS n_filas, COUNT(DISTINCT cod_cliente_alicorp_actual) AS n_dex
FROM `{{ ds }}.seg_resumen_cliente`
WHERE fecha_corte BETWEEN DATE '2026-01-01' AND DATE '2026-11-01'
  AND cod_grupo_precio_dex_vs2 IN ('BO','PM','GO')
GROUP BY 1 ORDER BY 1;

-- ============ 1. Tabla base: segmento por esquema y corte (formato largo) ============
CREATE TEMP FUNCTION seg_pct(p FLOAT64, meses INT64) AS (
  IF(meses <= 3, 'Sin asignar',
     CASE WHEN p <= 0.25 THEN '1 Oro+' WHEN p <= 0.50 THEN '2 Oro' WHEN p <= 0.75 THEN '3 Plata' ELSE '4 Bronce' END)
);

CREATE OR REPLACE TABLE `{{ ds }}.zz_estab_esquemas`
PARTITION BY fecha_corte
CLUSTER BY esquema, cod_cliente_dex AS
WITH r AS (
  SELECT fecha_corte, cod_cliente_dex, cod_grupo_precio_dex_vs2 AS vs2, cod_cliente_alicorp_actual AS sap,
         sum_ub_ajustada AS ub, meses_distintos, sin_asignar
  FROM `{{ ds }}.seg_resumen_cliente`
  WHERE fecha_corte BETWEEN DATE '2026-01-01' AND DATE '2026-11-01'
    AND cod_grupo_precio_dex_vs2 IN ('BO','PM','GO')
),
x AS (
  SELECT r.*,
    COUNT(*) OVER (PARTITION BY fecha_corte, vs2, sap) AS n_dex,
    SAFE_DIVIDE(
      SUM(IF(sin_asignar = 'Sin asignar', 0, ub)) OVER (PARTITION BY fecha_corte, vs2, sap
        ORDER BY ub DESC, cod_cliente_dex ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
      SUM(ub) OVER (PARTITION BY fecha_corte, vs2, sap)) AS p_dex,
    SAFE_DIVIDE(
      SUM(IF(sin_asignar = 'Sin asignar', 0, ub)) OVER (PARTITION BY fecha_corte, vs2
        ORDER BY ub DESC, cod_cliente_dex ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
      SUM(ub) OVER (PARTITION BY fecha_corte, vs2)) AS p_boca,
    SAFE_DIVIDE(
      SUM(IF(sin_asignar = 'Sin asignar', 0, ub)) OVER (PARTITION BY fecha_corte
        ORDER BY ub DESC, cod_cliente_dex ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
      SUM(ub) OVER (PARTITION BY fecha_corte)) AS p_tot
  FROM r
),
l AS (
  SELECT 'DEX'   AS esquema, fecha_corte, cod_cliente_dex, vs2, sap, n_dex, ub, p_dex  AS pct, seg_pct(p_dex,  meses_distintos) AS seg FROM x
  UNION ALL
  SELECT 'BOCA'  AS esquema, fecha_corte, cod_cliente_dex, vs2, sap, n_dex, ub, p_boca AS pct, seg_pct(p_boca, meses_distintos) AS seg FROM x
  UNION ALL
  SELECT 'TOTAL' AS esquema, fecha_corte, cod_cliente_dex, vs2, sap, n_dex, ub, p_tot  AS pct, seg_pct(p_tot,  meses_distintos) AS seg FROM x
)
SELECT l.*, CASE seg WHEN '1 Oro+' THEN 1 WHEN '2 Oro' THEN 2 WHEN '3 Plata' THEN 3 WHEN '4 Bronce' THEN 4 END AS rk
FROM l;

-- ============ 1b. QA: el esquema DEX debe reproducir el FULL de produccion ============
SELECT e.fecha_corte, COUNT(*) AS n, COUNTIF(e.seg = s.des_segmento_regular) / COUNT(*) AS pct_igual
FROM `{{ ds }}.zz_estab_esquemas` e
JOIN `{{ ds }}.seg_segmentacion` s USING (fecha_corte, cod_cliente_dex)
WHERE e.esquema = 'DEX' AND s.origen = 'FULL'
GROUP BY 1 ORDER BY 1;

-- ============ 2. Persistencia: que pasa h meses despues de que un cliente baja de segmento ============
-- Evento en t: rk(t) > rk(t-1) con rk(t-1) <= 3 (Oro+, Oro o Plata). Se sigue en t+h solo si t+h <= 2026-11.
-- Todos los meses sirven de origen: un cliente puede generar varios eventos (orígenes solapados).
CREATE OR REPLACE TABLE `{{ ds }}.zz_estab_persistencia` AS
WITH s AS (SELECT esquema, fecha_corte, cod_cliente_dex, seg, rk FROM `{{ ds }}.zz_estab_esquemas`),
ev AS (
  SELECT a.esquema, b.fecha_corte AS t, a.cod_cliente_dex, a.seg AS seg_ant, b.seg AS seg_act, a.rk AS rk_ant, b.rk AS rk_act
  FROM s a JOIN s b
    ON a.esquema = b.esquema AND a.cod_cliente_dex = b.cod_cliente_dex
   AND b.fecha_corte = DATE_ADD(a.fecha_corte, INTERVAL 1 MONTH)
  WHERE a.rk <= 3 AND b.rk > a.rk
),
h AS (SELECT h FROM UNNEST([1, 3, 6, 10]) AS h)
SELECT ev.esquema, ev.seg_ant, ev.seg_act, h.h,
  COUNT(*)                                                   AS n_eventos,
  COUNT(DISTINCT ev.t)                                       AS n_origenes,
  COUNTIF(f.rk <= ev.rk_ant)                  / COUNT(*)     AS pct_revierte,      -- vuelve al segmento previo o mejor
  COUNTIF(f.rk > ev.rk_ant AND f.rk < ev.rk_act) / COUNT(*)  AS pct_mejora_parcial,
  COUNTIF(f.rk = ev.rk_act)                   / COUNT(*)     AS pct_se_queda,
  COUNTIF(f.rk > ev.rk_act)                   / COUNT(*)     AS pct_cae_mas,
  COUNTIF(f.rk IS NULL)                       / COUNT(*)     AS pct_sin_asignar_o_no_compra
FROM ev CROSS JOIN h
LEFT JOIN s f ON f.esquema = ev.esquema AND f.cod_cliente_dex = ev.cod_cliente_dex
             AND f.fecha_corte = DATE_ADD(ev.t, INTERVAL h.h MONTH)
WHERE DATE_ADD(ev.t, INTERVAL h.h MONTH) <= DATE '2026-11-01'
GROUP BY 1, 2, 3, 4
ORDER BY 1, 2, 3, 4;

SELECT * FROM `{{ ds }}.zz_estab_persistencia` ORDER BY esquema, seg_ant, seg_act, h;

-- ============ 2b. Control en el borde Oro/Plata (regresion a la media) ============
-- "Cruzo": era Oro en t-1 y en t quedo con percentil en (0.50, 0.60].  "Control": Oro en t-1 y t, percentil en t en (0.40, 0.50].
-- Compara % que esta en Oro (o Oro+) en t+h. Si cruzo y control convergen, el cambio fue ruido de frontera.
WITH s AS (SELECT esquema, fecha_corte, cod_cliente_dex, seg, rk, pct FROM `{{ ds }}.zz_estab_esquemas`),
g AS (
  SELECT a.esquema, b.fecha_corte AS t, a.cod_cliente_dex,
         IF(b.pct > 0.50, 'cruzo (0.50-0.60]', 'control (0.40-0.50]') AS grupo
  FROM s a JOIN s b
    ON a.esquema = b.esquema AND a.cod_cliente_dex = b.cod_cliente_dex
   AND b.fecha_corte = DATE_ADD(a.fecha_corte, INTERVAL 1 MONTH)
  WHERE a.rk = 2 AND b.pct > 0.40 AND b.pct <= 0.60
),
h AS (SELECT h FROM UNNEST([1, 3, 6, 10]) AS h)
SELECT g.esquema, g.grupo, h.h, COUNT(*) AS n,
       COUNTIF(f.rk <= 2) / COUNT(*) AS pct_oro_o_mejor,
       COUNTIF(f.rk = 2)  / COUNT(*) AS pct_oro,
       COUNTIF(f.rk IS NULL) / COUNT(*) AS pct_sin_asignar_o_no_compra
FROM g CROSS JOIN h
LEFT JOIN s f ON f.esquema = g.esquema AND f.cod_cliente_dex = g.cod_cliente_dex
             AND f.fecha_corte = DATE_ADD(g.t, INTERVAL h.h MONTH)
WHERE DATE_ADD(g.t, INTERVAL h.h MONTH) <= DATE '2026-11-01'
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;

-- ============ 3. Estabilidad por frecuencia k, por esquema y tamano de DEX (+ rango entre origenes) ============
WITH s AS (SELECT esquema, fecha_corte, cod_cliente_dex, rk, n_dex FROM `{{ ds }}.zz_estab_esquemas`),
k AS (SELECT k FROM UNNEST([1, 3, 6, 10]) AS k),
p AS (
  SELECT a.esquema, k.k, a.fecha_corte AS origen,
         CASE WHEN a.n_dex < 50 THEN '1) <50' WHEN a.n_dex < 200 THEN '2) 50-199'
              WHEN a.n_dex < 1000 THEN '3) 200-999' ELSE '4) 1000+' END AS tam_dex,
         b.rk != a.rk AS cambia, b.rk < a.rk AS sube, b.rk > a.rk AS baja
  FROM s a CROSS JOIN k
  JOIN s b ON b.esquema = a.esquema AND b.cod_cliente_dex = a.cod_cliente_dex
          AND b.fecha_corte = DATE_ADD(a.fecha_corte, INTERVAL k.k MONTH)
  WHERE a.rk IS NOT NULL AND b.rk IS NOT NULL
)
-- 3a. global por esquema y k, con dispersion entre origenes
SELECT esquema, k, COUNT(*) AS n_pares, COUNT(DISTINCT origen) AS n_origenes,
       COUNTIF(cambia) / COUNT(*) AS pct_cambia, COUNTIF(sube) / COUNT(*) AS pct_sube, COUNTIF(baja) / COUNT(*) AS pct_baja
FROM p GROUP BY 1, 2 ORDER BY 1, 2;

-- (correr aparte) 3b. por tamano de DEX
-- SELECT esquema, k, tam_dex, COUNT(*) AS n_pares, COUNTIF(cambia) / COUNT(*) AS pct_cambia FROM p GROUP BY 1,2,3 ORDER BY 3,1,2;
-- (correr aparte) 3c. rango entre origenes: calcular pct_cambia por (esquema, k, origen) y sacar MIN/MAX/STDDEV.

-- ============ 4. Dispersion ============
-- 4a. Homogeneidad: dispersion de UB dentro de cada segmento (por esquema), promedio de los cortes
WITH d AS (
  SELECT esquema, fecha_corte, seg, COUNT(*) AS n, AVG(ub) AS media, STDDEV(ub) AS sd,
         APPROX_QUANTILES(ub, 100)[OFFSET(25)] AS p25, APPROX_QUANTILES(ub, 100)[OFFSET(50)] AS p50,
         APPROX_QUANTILES(ub, 100)[OFFSET(75)] AS p75
  FROM `{{ ds }}.zz_estab_esquemas` WHERE rk IS NOT NULL GROUP BY 1, 2, 3
)
SELECT esquema, seg, AVG(n) AS n_prom, AVG(SAFE_DIVIDE(sd, media)) AS cv_prom,
       AVG(SAFE_DIVIDE(p75 - p25, p50)) AS iqr_sobre_mediana_prom
FROM d GROUP BY 1, 2 ORDER BY 2, 1;

-- 4b. Cuanto significa "Oro" en UB segun la DEX: dispersion de la UB mediana del segmento entre DEX (corte 2026-11)
WITH m AS (
  SELECT esquema, seg, sap, vs2, COUNT(*) AS n, APPROX_QUANTILES(ub, 100)[OFFSET(50)] AS ub_mediana
  FROM `{{ ds }}.zz_estab_esquemas`
  WHERE fecha_corte = DATE '2026-11-01' AND rk IS NOT NULL GROUP BY 1, 2, 3, 4 HAVING COUNT(*) >= 5
)
SELECT esquema, seg, COUNT(*) AS n_dex, SAFE_DIVIDE(STDDEV(ub_mediana), AVG(ub_mediana)) AS cv_entre_dex,
       MIN(ub_mediana) AS min_mediana, MAX(ub_mediana) AS max_mediana
FROM m GROUP BY 1, 2 ORDER BY 2, 1;

-- ============ 5. Cuanto cambia la segmentacion por quitar la DEX (corte 2026-11) ============
-- 5a. distribucion de segmentos por tamano de DEX, DEX vs TOTAL: ¿las DEX chicas quedan casi todas en Bronce?
SELECT esquema,
       CASE WHEN n_dex < 50 THEN '1) <50' WHEN n_dex < 200 THEN '2) 50-199' WHEN n_dex < 1000 THEN '3) 200-999' ELSE '4) 1000+' END AS tam_dex,
       seg, COUNT(*) AS n,
       COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY esquema,
         CASE WHEN n_dex < 50 THEN '1) <50' WHEN n_dex < 200 THEN '2) 50-199' WHEN n_dex < 1000 THEN '3) 200-999' ELSE '4) 1000+' END) AS pct
FROM `{{ ds }}.zz_estab_esquemas`
WHERE fecha_corte = DATE '2026-11-01' AND esquema IN ('DEX', 'BOCA', 'TOTAL')
GROUP BY 1, 2, 3 ORDER BY 2, 1, 3;

-- 5b. matriz de cambio de segmento DEX -> BOCA y DEX -> TOTAL (clientes que cambiarian solo por quitar la DEX)
SELECT a.seg AS seg_dex, b.esquema AS vs_esquema, b.seg AS seg_alt, COUNT(*) AS n
FROM `{{ ds }}.zz_estab_esquemas` a
JOIN `{{ ds }}.zz_estab_esquemas` b
  ON b.fecha_corte = a.fecha_corte AND b.cod_cliente_dex = a.cod_cliente_dex AND b.esquema IN ('BOCA', 'TOTAL')
WHERE a.esquema = 'DEX' AND a.fecha_corte = DATE '2026-11-01'
GROUP BY 1, 2, 3 ORDER BY 2, 1, 3;
