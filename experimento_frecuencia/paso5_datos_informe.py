"""Paso 5: arma los datasets (JSON {rows, meta}) del informe a partir de resultados/ y datos/.

Cada archivo lleva en meta el codigo de este script, para que el lector vea como se obtuvo cada cifra.
Salida: resultados/informe/*.json  (solo agregados, sin codigos de cliente)
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import simulador as sim

RAIZ = Path(__file__).resolve().parent
RES = RAIZ / "resultados"
OUT = RES / "informe"
OUT.mkdir(exist_ok=True)
CODIGO = Path(__file__).read_text(encoding="utf-8")


def guardar(nombre, df, entrada):
    df = df.replace({np.nan: None})
    rows = [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()} for r in df.to_dict("records")]
    meta = [{"label": "paso5_datos_informe.py", "value": CODIGO, "type": "code", "lang": "python"},
            {"label": "Entrada", "value": entrada}]
    (OUT / f"{nombre}.json").write_text(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False), encoding="utf-8")
    print(f"{nombre}: {len(rows)} filas")


d = sim.cargar(RAIZ / "datos")
I, T = d.ideal, d.T

# 1) Curva de desactualizacion: FULL de u mirado a u+a, y descomposicion clientes vs umbrales
edad = pd.read_csv(RES / "edad_ternas.csv")
desc = pd.read_csv(RES / "descomposicion.csv")
b = edad[edad.d1 == 0].groupby("d2").agg(error_segmentacion_fija=("err", "mean"), pares=("err", "size"))
a = edad[edad.d2 == 0].groupby("d1").agg(error_umbrales_fijos=("err", "mean"))
dc = desc.groupby("a")[["cambio_total", "cambio_por_clientes", "cambio_por_umbrales"]].mean()
curva = (b.join(a).join(dc).reset_index().rename(columns={"d2": "meses"}).fillna({"cambio_total": 0,
         "cambio_por_clientes": 0, "cambio_por_umbrales": 0}))
guardar("curva_desactualizacion", curva, "resultados/edad_ternas.csv, resultados/descomposicion.csv (16 FULL mensuales 2025-08..2026-11)")

# 2) Composicion del cambio mensual y persistencia de reclasificaciones
comp, pers = [], []
for t in range(1, T):
    x, y = I[t - 1], I[t]
    c = (x >= 0) & (y >= 0)
    n = c.sum()
    asig = c & (x <= 4) & (y <= 4)
    comp.append({"cambia": ((x != y) & c).sum() / n, "incorporacion": (c & (x == 5) & (y <= 4)).sum() / n,
                 "salida_a_sin_asignar": (c & (x <= 4) & (y == 5)).sum() / n,
                 "reclasif_un_nivel": (asig & (np.abs(x.astype(int) - y) == 1)).sum() / n,
                 "reclasif_dos_o_mas": (asig & (np.abs(x.astype(int) - y) >= 2)).sum() / n})
    ch = asig & (x != y)
    for h in range(1, 12):
        if t + h < T:
            f = I[t + h]
            ok = ch & (f >= 0)
            pers.append({"meses_despues": h, "evaluados": ok.sum(), "confirma": (ok & (f == y)).sum(),
                         "revierte": (ok & (f == x)).sum()})
guardar("composicion_cambio", pd.DataFrame([pd.DataFrame(comp).mean()]), "datos/ideal.parquet (FULL mensuales)")
p = pd.DataFrame(pers).groupby("meses_despues").sum().reset_index()
p["pct_confirma"] = p.confirma / p.evaluados
p["pct_revierte"] = p.revierte / p.evaluados
guardar("persistencia", p[["meses_despues", "evaluados", "pct_confirma", "pct_revierte"]],
        "datos/ideal.parquet (FULL mensuales)")

# 3) Politicas simuladas
r = pd.read_csv(RES / "resumen_politicas.csv")
r["k"] = np.where(r.familia == "A'", r.ku, np.where(r.familia.isin(["A", "B", "C"]), r.kc, np.nan))
nombres = {"A": "A · umbrales fijos", "A'": "A′ · incorporación mensual + recálculo cada k",
           "B": "B · recálculo completo cada k", "C": "C · híbrida", "D": "D · disparador",
           "D'": "D′ · incorporación mensual + disparador"}
r["metodo"] = r.familia.map(nombres)
# clave simple para marcar filas en la pagina: A' ku=3 -> Ap_ku3, D tau=0.050 (err) -> D_tau0050_err
r["clave"] = (r.politica.str.replace("'", "p", regex=False).str.replace(r"[()]", "", regex=True)
              .str.replace(".", "", regex=False).str.replace("=", "", regex=False).str.replace(" ", "_", regex=False))
assert r.clave.is_unique
cols = ["clave", "politica", "familia", "metodo", "k", "ku", "tau", "error_medio", "error_ub", "error_desv_origenes",
        "actualizaciones_anio", "recalculos_umbral_anio", "reclasificaciones_anio", "ruido_3m", "confirma_3m"]
guardar("politicas", r[cols], "resultados/resumen_politicas.csv (60 politicas x 4 origenes con horizonte >= 12 meses)")

# 4) Reglas de seleccion sobre A' (k=1 = FULL mensual)
ap = r[r.familia == "A'"].copy()
ap["k"] = ap.ku.fillna(99)
c = pd.concat([r[r.politica == "B k=1"].assign(k=1), ap]).set_index("k").sort_index()
c = c[c.index < 99]
reglas = []
dd = c[["error_medio", "ruido_3m"]].diff().iloc[1:]
codo = (-dd.ruido_3m / dd.error_medio)
k_codo = int(codo[codo >= 1].index.max())
reglas.append({"regla": "Codo", "criterio": "Alargar k mientras cada punto de error evite >= 1 punto de ruido",
               "metrica": "clientes", "k": k_codo})
for tol in (0.05,):
    for col, lab in (("error_medio", "clientes"), ("error_ub", "UB")):
        reglas.append({"regla": "Tolerancia", "criterio": f"Error medio <= {tol:.0%}", "metrica": lab,
                       "k": int(c[c[col] <= tol].index.max())})
c["rec_ruidosas"] = c.ruido_3m * c.reclasificaciones_anio
for lam in (1, 2):
    for col, lab in (("error_medio", "clientes"), ("error_ub", "UB")):
        reglas.append({"regla": "Pérdida combinada", "criterio": f"error + {lam} × reclasificaciones ruidosas",
                       "metrica": lab, "k": int((c[col] + lam * c.rec_ruidosas).idxmin())})
reglas = pd.DataFrame(reglas)
reglas.insert(0, "id", [f"r{i + 1}" for i in range(len(reglas))])
guardar("reglas", reglas, "resultados/resumen_politicas.csv (familia A')")
guardar("codo", pd.DataFrame({"k": codo.index.astype(int), "ruido_evitado_por_punto_error": codo.values}),
        "resultados/resumen_politicas.csv (familia A')")

# 5) Por boca
sr = pd.read_csv(RES / "por_boca_senal_ruido.csv")
v = pd.read_csv(RES / "edad_ternas_vs2.csv")
e3 = v[(v.d1 == 0) & (v.d2 == 3)].groupby("vs2").err.mean().rename("error_a_3_meses")
pb = pd.read_csv(RES / "por_boca_politicas.csv").set_index("politica")
boca = sr.set_index("vs2").join(e3)
boca["error_aprima_k3"] = [pb.loc["A' ku=3", f"err_{b}"] for b in boca.index]
boca["error_aprima_k3_golv2"] = [pb.loc["A' ku=3 + GO/LV ku=2", f"err_{b}"] for b in boca.index]
boca = boca.reset_index().rename(columns={"reclasif_mensual_%": "reclasif_mensual", "onboarding_mensual_%": "incorporacion_mensual",
                                         "revierte_3m_%": "revierte_3m", "reclasif_persistente_%": "reclasif_persistente"})
for col in ("reclasif_mensual", "incorporacion_mensual", "revierte_3m", "reclasif_persistente"):
    boca[col] = boca[col] / 100
nombres_boca = {"BO": "Bodega", "GO": "Golosinera", "PM": "Puesto de mercado", "GA": "Gastronomía",
                "PA": "Panadería", "LV": "Lavandería"}
boca["boca"] = boca.vs2.map(nombres_boca).fillna(boca.vs2)
guardar("por_boca", boca.sort_values("error_a_3_meses", ascending=False),
        "resultados/por_boca_senal_ruido.csv, edad_ternas_vs2.csv, por_boca_politicas.csv")
pbt = pb.reset_index()[["politica", "error_medio", "error_ub", "reclasificaciones_anio", "ruido_3m"]]
guardar("por_boca_politicas", pbt, "resultados/por_boca_politicas.csv")

# 6) Calidad de datos
#   a) corte 2026-07 antes y despues de la guarda: Oro+ por corte segun el log del paso 1 (primera corrida = sin guarda)
log = [json.loads(l) for l in (RAIZ / "logs" / "paso1_fulls.jsonl").read_text(encoding="utf-8").splitlines()]
full = [x for x in log if x["paso"] == "03_asignacion_full"]
vistos, filas = set(), []
for x in full:
    corte = x["p_corte"][:7]
    filas.append({"corte": corte, "corrida": "con guarda" if corte in vistos else "original",
                  "oro_plus": x["metricas"]["n_oro_plus"], "clientes": x["metricas"]["n_filas"]})
    vistos.add(corte)
oro = pd.DataFrame(filas)
oro = oro[(oro.corrida == "original") | (oro.corte == "2026-07")]
guardar("calidad_oro_plus", oro, "logs/paso1_fulls.jsonl (metricas del paso 03 por corte)")
#   b) el ratio que lo causo y el peso de los ratios extremos por corte
cal = RES / "calidad"
guardar("calidad_ratio", pd.read_csv(cal / "ratio_outlier.csv").query("corte == '2026-07-01' and fam == 'B91'"),
        "resultados/calidad/ratio_outlier.sql sobre src_kpi_agg (SAP 1000009493)")
ext = pd.read_csv(cal / "ratios_extremos.csv")
ext["pct_ub_extremos"] = ext.ub_por_extremos / ext.ub_total
ext["corte"] = ext.corte.str[:7]
guardar("calidad_ratios_extremos", ext[["corte", "n_ratios_extremos", "r_min", "r_max", "pct_ub_extremos"]],
        "resultados/calidad/ratios_extremos.sql sobre src_kpi_agg y src_sellout_agg")
#   c) SKUs con UB negativa en 2026 (canal DEX / PEN / D1)
import db_dtypes  # noqa: F401,E402
k = pd.read_parquet(RAIZ / "datos" / "kpi_sku_dex_mes_2026.parquet")
k["ub"] = k.utilidad_bruta.astype(float)
k["mes"] = pd.to_datetime(k.periodo.astype(str)).dt.strftime("%Y-%m")
sm = k.groupby(["mes", "cod_material"]).ub.sum().reset_index()
ubn = sm.groupby("mes").agg(skus=("ub", "size"), skus_ub_negativa=("ub", lambda s: int((s < 0).sum())),
                            ub_negativa=("ub", lambda s: float(s[s < 0].sum()))).reset_index()
ubn["pct_skus_ub_negativa"] = ubn.skus_ub_negativa / ubn.skus
guardar("calidad_ub_negativa", ubn, "datos/kpi_sku_dex_mes_2026.parquet (cr_contabilidad_gestion_kpi, 2026-01..2026-10)")
#   d) ajustes de enero 2026: materiales 8326945/46/49/50 (fam B70/B71, cat 046, sin maestro).
#      Se separa la UB cargada a SAP de DEX que entran a la segmentacion de la cargada a otros codigos
#      (con forma de cliente final), que no cruzan con el sell-out. Solo agregados: sin codigos de cliente.
AJUSTES = ["8326945", "8326946", "8326949", "8326950"]
sap_seg = set(pd.read_parquet(RAIZ / "datos" / "resumen.parquet").sap.astype(str).str.zfill(10))
for c in ("venta_bruta",):
    k[c] = k[c].astype(float)
k["material"] = k.cod_material.str.lstrip("0")
k["en_segmentacion"] = k.sap_dex.astype(str).str.zfill(10).isin(sap_seg)
aj = k[k.material.isin(AJUSTES)]
ene = aj[aj.mes == "2026-01"]
resto = aj[aj.mes != "2026-01"]


def resumen_ajuste(x, r, nombre):
    return {"material": nombre, "familia": "/".join(sorted(x.cod_familia.unique())),
            "categoria": "/".join(sorted(x.cod_categoria.unique())),
            "codigos": int(x.sap_dex.nunique()), "codigos_en_segmentacion": int(x[x.en_segmentacion].sap_dex.nunique()),
            "venta_enero": float(x.venta_bruta.sum()), "ub_enero": float(x.ub.sum()),
            "ub_enero_en_segmentacion": float(x[x.en_segmentacion].ub.sum()),
            "ub_enero_otros_codigos": float(x[~x.en_segmentacion].ub.sum()),
            "ub_mensual_feb_oct": float(r.ub.sum() / r.mes.nunique())}


filas = [resumen_ajuste(ene[ene.material == m], resto[resto.material == m], m) for m in AJUSTES]
filas.append(resumen_ajuste(ene, resto, "Total"))
guardar("calidad_ajustes_enero", pd.DataFrame(filas),
        "datos/kpi_sku_dex_mes_2026.parquet (KPI 2026, canal DEX / PEN / D1) y datos/resumen.parquet (SAP de la segmentacion)")

# 7) Alcance del experimento
qa = pd.read_csv(RES / "qa_replica.csv")
alcance = pd.DataFrame([{"cortes": T, "primer_corte": str(d.cortes[0])[:7], "ultimo_corte": str(d.cortes[-1])[:7],
                         "clientes_distintos": d.N, "clientes_ultimo_corte": int(d.presente(T - 1).sum()),
                         "politicas": int(r.politica.nunique()), "coincidencia_replica_min": float(qa.coincide.min())}])
guardar("alcance", alcance, "datos/*.parquet, resultados/qa_replica.csv")
