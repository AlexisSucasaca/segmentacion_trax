"""Paso 0: pre-agrega KPI (ratios) y sell-out UNA sola vez, en el dataset del experimento.

El paso 01 de produccion solo SUMA estas fuentes por (periodo, cliente, familia, categoria, grupo),
asi que leer una copia ya agregada por mes da exactamente el mismo resultado y evita re-escanear
las vistas de prod en cada corte (~31 GB/corte -> ~120 GB una sola vez).

Las tablas conservan los nombres de columna que lee sql/01_base_cliente_mes.sql (los filtros del KPI
quedan como constantes), para correr el SQL de produccion sin modificarlo.
Solo LEE de prod; escribe unicamente en el dataset del experimento.

Rango = union de las ventanas de 12 meses de los cortes 2025-08 .. 2026-11  ->  [2024-08-01, 2026-11-01)
"""
import time

from google.cloud import bigquery

import runner as r

P_INI, P_FIN = "2024-08-01", "2026-11-01"

KPI_AGG = f"{r.DS}.src_kpi_agg"
SELLOUT_AGG = f"{r.DS}.src_sellout_agg"

SQL_KPI = f"""
CREATE OR REPLACE TABLE `{KPI_AGG}`
PARTITION BY periodo
AS
SELECT
  periodo, cod_cliente, cod_familia, cod_categoria,
  'DEX' AS des_cluster_canal, 'PEN' AS cod_moneda, 'D1' AS cod_grupo_precio,
  SUM(mnt_utilidad_bruta) AS mnt_utilidad_bruta,
  SUM(mnt_venta_bruta)    AS mnt_venta_bruta,
  SUM(mnt_comision_dex)   AS mnt_comision_dex,
  SUM(num_volumen)        AS num_volumen
FROM `{r.SRC_KPI_PROD}`
WHERE periodo >= '{P_INI}' AND periodo < '{P_FIN}'
  AND des_cluster_canal = 'DEX' AND cod_moneda = 'PEN' AND cod_grupo_precio = 'D1'
GROUP BY 1, 2, 3, 4
"""

SQL_SELLOUT = f"""
CREATE OR REPLACE TABLE `{SELLOUT_AGG}`
PARTITION BY periodo
AS
SELECT
  periodo, cod_cliente_dex, cod_cliente_alicorp_actual, cod_familia, cod_categoria,
  cod_grupo_precio_dex, des_grupo_precio_dex,
  SUM(mnt_venta_real_bruto) AS mnt_venta_real_bruto
FROM `{r.SRC_SELLOUT_PROD}`
WHERE periodo >= '{P_INI}' AND periodo < '{P_FIN}'
GROUP BY 1, 2, 3, 4, 5, 6, 7
"""

# Control de cuadre: totales de la fuente vs. copia agregada (deben ser identicos)
SQL_CUADRE = f"""
SELECT 'kpi' AS fuente,
  (SELECT SUM(mnt_venta_bruta) FROM `{KPI_AGG}`) AS total_agg,
  (SELECT COUNT(DISTINCT periodo) FROM `{KPI_AGG}`) AS meses
UNION ALL
SELECT 'sellout',
  (SELECT SUM(mnt_venta_real_bruto) FROM `{SELLOUT_AGG}`),
  (SELECT COUNT(DISTINCT periodo) FROM `{SELLOUT_AGG}`)
"""

TOPES_GB = {"kpi": 115, "sellout": 20}

for nombre, sql in (("kpi", SQL_KPI), ("sellout", SQL_SELLOUT)):
    t0 = time.time()
    job = r.client.query(sql, job_config=bigquery.QueryJobConfig(
        maximum_bytes_billed=int(TOPES_GB[nombre] * 1e9),
        labels={"pipeline": "segmentacion", "experimento": "frecuencia", "paso": "p0"}))
    job.result()
    print(f"{nombre}: {(job.total_bytes_billed or 0) / 1e9:,.1f} GB | {time.time() - t0:,.0f}s", flush=True)

for fila in r.client.query(SQL_CUADRE).result():
    print(dict(fila.items()))
