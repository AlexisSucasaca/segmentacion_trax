"""Runner del experimento de frecuencia de actualizacion.

Reutiliza los SQL de produccion (../sql/*.sql) SIN modificarlos: misma plantilla {{ }}, mismos
parametros @ y mismas compuertas que orquestador.ipynb, pero escribiendo en un dataset aislado
(dev_segmentacion_frecuencia) para no pisar las tablas seg_* de los cortes reales.
"""
import re
import json
import time
import datetime as dt
import warnings
from pathlib import Path

from google.cloud import bigquery

warnings.filterwarnings("ignore")

RAIZ = Path(__file__).resolve().parent
SQL_PROD = RAIZ.parent / "sql"
SQL_EXP = RAIZ / "sql"

# ── Parametros (reglas de produccion; ver README para las diferencias) ──────
PROJECT = "acpe-dev-uc-sandbox-aa"
DATASET = "dev_segmentacion_frecuencia"
LOCATION = "US"
DS = f"{PROJECT}.{DATASET}"

PARAMS = dict(
    p_diamante=0.10,
    grupos_diamante=["PA", "LV", "GA"],
    boca_desde_historico=True,
    unificar_nodos=False,          # gtm_cliente_nodo solo trae 2026-10: con TRUE la compuerta 00d falla antes de esa fecha
    sin_umbral_conservar=True,
    permitir_sin_golosineros=False,
    min_match_vb=0.80,
    max_gb=40,                     # tope duro por paso (el 01 factura ~9.5 GB)
)

# Fuentes pesadas de prod (solo lectura). El paso 0 las pre-agrega una vez en el dataset del experimento
# y el pipeline lee esas copias (mismas columnas, mismas sumas): ver paso0_preagregar.py.
SRC_KPI_PROD = "acpe-prod-dlk-shrd-gld.delivery_contabilidad_gestion.cr_contabilidad_gestion_kpi"
SRC_SELLOUT_PROD = "acpe-prod-dlk-shrd-gld.delivery_reporte_comercial.cr_venta_sell_out"

CTX = dict(
    ds=DS,
    src_kpi=f"{DS}.src_kpi_agg",
    src_sellout=f"{DS}.src_sellout_agg",
    src_cliente_dex_hist="acpe-prod-dlk-shrd-gld.delivery_modelo_dimensional.cr_cliente_dex_historico",
    src_cliente_alicorp="acpe-prod-dlk-shrd-gld.delivery_modelo_dimensional.cr_cliente_alicorp",
    src_cliente="acpe-prod-dlk-shrd-gld.gld_cliente.dex_cliente",
    src_odoo="acpe-prod-dlk-shrd-gld.gld_cliente.odoo_mk_dex_cliente",
    src_estrategica_fuente="acpe-prod-uc-ml.delivery_gtm.dex_b2b_cmp_segmentacion_estrategica",
    src_estrategica=f"{DS}.seg_estrategica",
    src_nodo="acpe-prod-dlk-shrd-gld.gld_cliente.gtm_cliente_nodo",
    src_prev_oficial="acpe-prod-dlk-shrd-gld.delivery_cliente_gtm.cr_segmentacion",
    out_tabla_alterna=f"{DS}.seg_tabla_alterna_estrategica_transaccional",
    grupos_diamante=", ".join(f"'{g}'" for g in PARAMS["grupos_diamante"]),
    prev_tabla=f"{DS}.seg_segmentacion",
)

PIPELINE_FULL = ["00b_snapshot_estrategica", "00d_mapa_nodo", "01_base_cliente_mes",
                 "02_resumen_cliente", "03_asignacion_full", "04_umbrales"]

# Pasos que usan la copia del experimento (sql/ de esta carpeta) en lugar del SQL de produccion.
# 01: agrega una guarda de ratios extremos (|r| > 1000); ver el encabezado del archivo.
SQL_COPIA_EXPERIMENTO = {"01_base_cliente_mes"}


def ruta_sql(paso: str) -> Path:
    return (SQL_EXP if paso in SQL_COPIA_EXPERIMENTO else SQL_PROD) / f"{paso}.sql"

PTYPES = {"p_corte": "DATE", "p_prev": "DATE", "p_umb": "DATE", "solo_sin_asignar": "BOOL",
          "p_diamante": "FLOAT64", "boca_desde_historico": "BOOL", "unificar_nodos": "BOOL",
          "sin_umbral_conservar": "BOOL", "respetar_diamante_base": "BOOL",
          "completar_con_oficial": "BOOL", "derivar_boca_por_grupo": "BOOL"}

client = bigquery.Client(project=PROJECT)


def render(sql: str, extra: dict | None = None) -> str:
    ctx = {**CTX, **(extra or {})}

    def rep(m):
        k = m.group(1)
        if k not in ctx:
            raise KeyError(f"Variable de plantilla no definida: {k}")
        return str(ctx[k])
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", rep, sql)


def valores(p_corte: dt.date) -> dict:
    return {
        "p_corte": p_corte, "p_prev": None, "p_umb": None, "solo_sin_asignar": False,
        "p_diamante": float(PARAMS["p_diamante"]),
        "boca_desde_historico": PARAMS["boca_desde_historico"],
        "unificar_nodos": PARAMS["unificar_nodos"],
        "sin_umbral_conservar": PARAMS["sin_umbral_conservar"],
        "respetar_diamante_base": True, "completar_con_oficial": True, "derivar_boca_por_grupo": True,
    }


def cfg(sql: str, vals: dict, etiqueta: str = "full") -> bigquery.QueryJobConfig:
    usados = sorted(set(re.findall(r"@(\w+)", sql)))
    qp = [bigquery.ScalarQueryParameter(n, PTYPES[n], vals[n]) for n in usados]
    return bigquery.QueryJobConfig(
        query_parameters=qp,
        maximum_bytes_billed=int(PARAMS["max_gb"] * 1024**3),
        labels={"pipeline": "segmentacion", "experimento": "frecuencia", "paso": etiqueta},
    )


# ── Compuertas (mismas reglas que el notebook para los pasos de FULL) ───────
def _g00b(m): return PARAMS["permitir_sin_golosineros"] or m["n_golosineros"] > 0
def _g00d(m): return m["n_cadenas"] == 0 and (not PARAMS["unificar_nodos"] or m["n_filas"] > 0)
def _g01(m): return m["n_clientes"] > 0 and (m["pct_match_vb"] or 0) >= PARAMS["min_match_vb"]
def _g02(m): return m["n_clientes"] > 0
def _g03(m): return m["n_filas"] > 0 and m["n_sin_segmento"] == 0
def _g04(m): return m["n_filas"] > 0


GATES = {"00b_snapshot_estrategica": _g00b, "00d_mapa_nodo": _g00d, "01_base_cliente_mes": _g01,
         "02_resumen_cliente": _g02, "03_asignacion_full": _g03, "04_umbrales": _g04}


def asegurar_dataset_y_ddl():
    ds = bigquery.Dataset(DS)
    ds.location = LOCATION
    ds.description = "Experimento: frecuencia optima de actualizacion de la segmentacion transaccional"
    client.create_dataset(ds, exists_ok=True)
    client.query(render((SQL_PROD / "00_ddl.sql").read_text(encoding="utf-8"))).result()


def correr_sql(ruta: Path, vals: dict, etiqueta: str, extra_ctx: dict | None = None):
    sql = render(ruta.read_text(encoding="utf-8"), extra_ctx)
    t0 = time.time()
    job = client.query(sql, job_config=cfg(sql, vals, etiqueta))
    filas = list(job.result())
    m = dict(filas[0].items()) if filas else {}
    gb = (job.total_bytes_billed or 0) / 1e9
    return m, gb, time.time() - t0


def full_hecho(p_corte: dt.date) -> bool:
    q = f"SELECT COUNT(*) n FROM `{DS}.seg_umbrales` WHERE fecha_corte = @c"
    job = client.query(q, job_config=bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("c", "DATE", p_corte)]))
    return list(job.result())[0].n > 0


def correr_full(p_corte: dt.date, log_path: Path) -> float:
    """Corre el pipeline FULL de produccion para un corte. Devuelve GB facturados."""
    vals = valores(p_corte)
    total = 0.0
    for paso in PIPELINE_FULL:
        m, gb, secs = correr_sql(ruta_sql(paso), vals, paso[:3])
        total += gb
        ok = GATES[paso](m)
        linea = {"p_corte": str(p_corte), "paso": paso, "ok": ok, "gb": round(gb, 2),
                 "secs": round(secs, 1), "metricas": m}
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, default=str, ensure_ascii=False) + "\n")
        print(f"  {'OK ' if ok else 'XX '} {p_corte} {paso}: {gb:,.2f} GB {secs:,.0f}s", flush=True)
        if not ok:
            raise RuntimeError(f"Compuerta no superada en {paso} ({p_corte}): {m}")
    return total


def meses(desde: str, hasta: str) -> list[dt.date]:
    d = dt.date.fromisoformat(desde)
    h = dt.date.fromisoformat(hasta)
    out = []
    while d <= h:
        out.append(d)
        d = dt.date(d.year + (d.month // 12), d.month % 12 + 1, 1)
    return out
