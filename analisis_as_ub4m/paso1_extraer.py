"""Paso 1: extrae lo necesario para el analisis AS (GA, PA, LV) con UB de 4 meses. SOLO LECTURA.

Fuentes (no se escribe ninguna tabla):
  - dev_segmentacion_frecuencia.seg_base_cliente_mes, corte 2026-11 (ventana 2025-11 .. 2026-10). Es la base del
    experimento de frecuencia: logica de produccion (paso 01) + guarda |ratio| <= 1000 (corte 2026-07 contaminado).
  - dev_segmentacion_frecuencia.seg_segmentacion, corte 2026-11: FULL de 12 meses (control) con boca vs2 y SAP.
  - dev_segmentacion_frecuencia.src_sellout_agg (2024-08 .. 2026-10): para saber si el cliente compraba antes de 2026.
  - prod cr_segmentacion, periodo 2026-10: segmento oficial actual (solo lectura, filtro de particion).
Salida: analisis_as_ub4m/datos/*.parquet
"""
import pathlib

import db_dtypes  # noqa: F401  (dbdate en parquet)
from google.cloud import bigquery

RAIZ = pathlib.Path(__file__).resolve().parent
OUT = RAIZ / "datos"
OUT.mkdir(exist_ok=True)

client = bigquery.Client(project="acpe-dev-uc-sandbox-aa")
DS = "acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia"
OFICIAL = "acpe-prod-dlk-shrd-gld.delivery_cliente_gtm.cr_segmentacion"
CORTE = "2026-11-01"
PERIODO_OFICIAL = "2026-10-01"
AS = "('GA','PA','LV')"

# Universo de clientes: AS en el FULL de 12 meses (boca del historico) o AS en la oficial 2026-10.
UNIVERSO = f"""
univ AS (
  SELECT cod_cliente_dex AS dex FROM `{DS}.seg_segmentacion`
  WHERE fecha_corte = '{CORTE}' AND cod_grupo_precio_dex_vs2 IN {AS}
  UNION DISTINCT
  SELECT SAFE_CAST(cod_interlocutor AS INT64) FROM `{OFICIAL}`
  WHERE periodo = '{PERIODO_OFICIAL}' AND UPPER(cod_boca_salida) IN {AS}
)"""

CONSULTAS = {
    # cliente x mes (varias filas por SAP/grupo en la base -> se agregan en Python)
    "base_mes": f"""WITH {UNIVERSO}
        SELECT periodo, cod_cliente_dex AS dex, cod_cliente_alicorp_actual AS sap,
               cod_grupo_precio_dex AS grupo, SUM(vb) AS vb, SUM(ub) AS ub, SUM(ub_ajustada) AS ub_aj
        FROM `{DS}.seg_base_cliente_mes`
        WHERE fecha_corte = '{CORTE}' AND cod_cliente_dex IN (SELECT dex FROM univ)
        GROUP BY 1, 2, 3, 4""",
    # FULL 12 meses (todas las bocas: los umbrales se arman por boca vs2 x SAP)
    "seg12": f"""
        SELECT cod_cliente_dex AS dex, cod_cliente_alicorp_actual AS sap, cod_grupo_precio_dex AS grupo,
               cod_grupo_precio_dex_vs2 AS vs2, sum_vb, sum_ub_ajustada, meses_distintos, sin_asignar,
               des_segmentacion_transaccional AS seg12, des_segmento_regular AS seg12_regular, percentil_diamante
        FROM `{DS}.seg_segmentacion`
        WHERE fecha_corte = '{CORTE}' AND cod_grupo_precio_dex_vs2 IN {AS}""",
    "oficial": f"""
        SELECT cod_interlocutor, SAFE_CAST(cod_interlocutor AS INT64) AS dex, cod_boca_salida AS boca_oficial,
               des_segmento_transaccional AS seg_oficial, des_segmento_estrategica AS seg_estrategico
        FROM `{OFICIAL}`
        WHERE periodo = '{PERIODO_OFICIAL}' AND UPPER(cod_boca_salida) IN {AS}""",
    # primera y ultima compra en el sell-out disponible (2024-08 .. 2026-10), sin filtros del pipeline
    "sellout_hist": f"""WITH {UNIVERSO}
        SELECT SAFE_CAST(cod_cliente_dex AS INT64) AS dex,
               MIN(IF(mnt_venta_real_bruto > 0, periodo, NULL)) AS primera_compra,
               MIN(IF(mnt_venta_real_bruto > 0 AND periodo < '2026-01-01', periodo, NULL)) AS primera_compra_pre2026,
               COUNT(DISTINCT IF(mnt_venta_real_bruto > 0 AND periodo < '2026-01-01', periodo, NULL)) AS meses_pre2026,
               COUNT(DISTINCT IF(mnt_venta_real_bruto > 0 AND periodo >= '2026-01-01', periodo, NULL)) AS meses_2026_sellout
        FROM `{DS}.src_sellout_agg`
        WHERE SAFE_CAST(cod_cliente_dex AS INT64) IN (SELECT dex FROM univ)
        GROUP BY 1""",
}

cfg = bigquery.QueryJobConfig(maximum_bytes_billed=int(15e9),
                              labels={"pipeline": "segmentacion", "analisis": "as_ub4m", "paso": "p1"})
total = 0
for nombre, sql in CONSULTAS.items():
    job = client.query(sql, job_config=cfg)
    df = job.to_dataframe()
    total += job.total_bytes_billed or 0
    df.to_parquet(OUT / f"{nombre}.parquet", index=False)
    print(f"{nombre}: {len(df):,} filas | {(job.total_bytes_billed or 0) / 1e9:,.2f} GB", flush=True)
print(f"TOTAL facturado: {total / 1e9:,.2f} GB")
