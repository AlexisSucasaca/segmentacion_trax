"""Paso 2: descarga a parquet local (solo lectura del dataset del experimento) lo necesario para simular.

  resumen.parquet    UB ajustada, boca vs2, SAP y estado 'Sin asignar' por (corte, cliente)   <- seg_resumen_cliente
  ideal.parquet      segmentacion FULL de cada corte (la "verdad ideal" del mes)              <- seg_segmentacion
  umbrales.parquet   min de UB por segmento regular por (corte, boca vs2, SAP)                <- seg_umbrales
  umbrales_diamante.parquet  min de UB Diamante por (corte, SAP)                               <- seg_umbrales_diamante

Los datos tienen codigos de cliente: la carpeta datos/ esta en .gitignore y no se versiona.
"""
import runner as r

DATOS = r.RAIZ / "datos"
DATOS.mkdir(exist_ok=True)

CONSULTAS = {
    "resumen": f"""
        SELECT fecha_corte, cod_cliente_dex, cod_grupo_precio_dex, cod_grupo_precio_dex_vs2 AS vs2,
               cod_cliente_alicorp_actual AS sap, sum_ub_ajustada AS ub, meses_distintos,
               sin_asignar = 'Sin asignar' AS sin_asignar
        FROM `{r.DS}.seg_resumen_cliente`""",
    "ideal": f"""
        SELECT fecha_corte, cod_cliente_dex, des_segmentacion_transaccional AS seg,
               des_segmento_regular AS seg_regular, percentil, percentil_diamante
        FROM `{r.DS}.seg_segmentacion`""",
    "umbrales": f"""
        SELECT fecha_corte, cod_grupo_precio_dex_vs2 AS vs2, cod_cliente_alicorp_actual AS sap,
               total_clientes_activos, total_ub_ajustada,
               min_oro_plus, min_oro, min_plata, min_bronce
        FROM `{r.DS}.seg_umbrales`""",
    "umbrales_diamante": f"""
        SELECT fecha_corte, cod_cliente_alicorp_actual AS sap, total_clientes, min_diamante
        FROM `{r.DS}.seg_umbrales_diamante`""",
}

for nombre, sql in CONSULTAS.items():
    df = r.client.query(sql).result().to_dataframe(create_bqstorage_client=True)
    df["fecha_corte"] = df["fecha_corte"].astype("datetime64[ns]")
    df.to_parquet(DATOS / f"{nombre}.parquet", index=False)
    print(f"{nombre}: {len(df):,} filas, cortes={df['fecha_corte'].nunique()}", flush=True)
