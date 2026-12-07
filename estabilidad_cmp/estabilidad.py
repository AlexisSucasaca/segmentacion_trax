"""Estabilidad de la segmentación CMP según la frecuencia de actualización.

Pregunta: si la segmentación se recalcula cada k meses (k = 1..10), ¿qué % de clientes cambia de segmento
entre una ejecución y la siguiente? Se mide con umbrales dinámicos (FULL) y con umbrales fijos (REASSIGN).

Base
  - Solo CMP: bocas vs2 BO, PM, GO (BO agrupa BO, MM, AB; fn_vs2 / fn_universo de sql/00_ddl.sql).
  - Cohorte fija: clientes CMP con segmento asignado (Oro+, Oro, Plata o Bronce) en el FULL de 2026-01.
    Se excluye "Sin asignar". Se siguen hasta el corte 2026-11 (último disponible).
  - Ejecuciones: 2026-01, 2026-01 + k, 2026-01 + 2k, ... (<= 2026-11). Con datos hasta noviembre el
    salto máximo es 10 meses (ene -> nov); k = 11 caería en diciembre 2026, que aún no existe.

Escenarios
  - FULL (umbrales dinámicos): en cada ejecución se recalculan los umbrales. Segmento = FULL del corte
    (ideal.parquet, mismo pipeline que producción).
  - REASSIGN (umbrales fijos): se congelan los umbrales del FULL de 2026-01 y en cada ejecución se
    reevalúa a todos los clientes con su UB del momento (misma lógica que 03_asignacion_incremental).

Fuente (solo lectura, local): parquet del experimento de frecuencia (rama diego-frecuencia-actualizacion,
carpeta experimento_frecuencia/datos). No consulta ni escribe BigQuery.
Salidas: resultados/*.csv y resultados/estabilidad_cmp.xlsx, solo agregados (sin códigos de cliente).

Uso: python estabilidad.py [--datos RUTA]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent
DATOS_DEF = RAIZ.parents[1] / "segmentacion_trax" / "experimento_frecuencia" / "datos"
SALIDA = RAIZ / "resultados"

CMP = ["BO", "PM", "GO"]
MES_INI, MES_FIN = "2026-01", "2026-11"
SEG = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Sin asignar"]
NOMBRE = ["Diamante", "Oro+", "Oro", "Plata", "Bronce", "Sin asignar"]
COD = {s: i for i, s in enumerate(SEG)}
SIN_ASIG, SIN_UMBRAL, AUSENTE = 5, 6, -1
GRUPOS_DIAMANTE = {"PA", "LV", "GA"}


# ── Lógica de producción (copiada de experimento_frecuencia/simulador.py) ─────
def fn_asignar_seg(ub, m_op, m_o, m_p, m_b):
    """fn_asignar_seg de 00_ddl.sql, vectorizada. Comparaciones con NaN = FALSE, igual que NULL."""
    out = np.full(ub.shape, 1, np.int8)
    out[~np.isnan(m_o)] = 2
    out[~np.isnan(m_p)] = 3
    out[~np.isnan(m_b)] = 4
    out[ub >= m_b] = 4
    out[ub >= m_p] = 3
    out[ub >= m_o] = 2
    out[ub >= m_op] = 1
    out[np.isnan(m_op) & np.isnan(m_o) & np.isnan(m_p) & np.isnan(m_b)] = 4
    return out


def resolver(e, previo):
    """Sin umbral para su (boca, SAP) -> conserva el segmento previo (sin_umbral_conservar = TRUE)."""
    r = e.copy()
    m = r == SIN_UMBRAL
    r[m] = np.where((previo[m] >= 0) & (previo[m] <= 4), previo[m], SIN_ASIG)
    return r


# ── Carga ───────────────────────────────────────────────────────────────────
def cargar(carpeta: Path):
    res = pd.read_parquet(carpeta / "resumen.parquet")
    ide = pd.read_parquet(carpeta / "ideal.parquet", columns=["fecha_corte", "cod_cliente_dex", "seg"])
    umb = pd.read_parquet(carpeta / "umbrales.parquet")
    umd = pd.read_parquet(carpeta / "umbrales_diamante.parquet")
    for df in (res, ide, umb, umd):
        df["mes"] = pd.to_datetime(df["fecha_corte"]).dt.strftime("%Y-%m")
    meses = [m for m in sorted(res["mes"].unique()) if MES_INI <= m <= MES_FIN]
    res = res[res["mes"].isin(meses)]
    ide = ide[ide["mes"].isin(meses)]
    for nombre, df in (("resumen", res), ("ideal", ide)):
        if df.duplicated(["mes", "cod_cliente_dex"]).any():
            raise ValueError(f"{nombre}: duplicados por (corte, cliente)")
    if set(ide["seg"].unique()) - set(SEG):
        raise ValueError("segmentos no reconocidos")

    # Cohorte: CMP asignado en 2026-01
    ene = res[res["mes"] == MES_INI].merge(ide[ide["mes"] == MES_INI], on=["mes", "cod_cliente_dex"],
                                           validate="one_to_one")
    coh = ene[ene["vs2"].isin(CMP) & ene["seg"].isin(SEG[1:5])]
    clientes = np.sort(coh["cod_cliente_dex"].to_numpy(np.int64))
    i_de = pd.Series(np.arange(len(clientes)), index=clientes)

    T, N = len(meses), len(clientes)
    t_de = {m: i for i, m in enumerate(meses)}
    ideal = np.full((T, N), AUSENTE, np.int8)
    ub = np.full((T, N), np.nan)
    vs2 = np.full((T, N), "", object)
    sap = np.full((T, N), "", object)
    sin_asig = np.zeros((T, N), bool)

    r = res[res["cod_cliente_dex"].isin(i_de.index)]
    t, i = r["mes"].map(t_de).to_numpy(), i_de[r["cod_cliente_dex"]].to_numpy()
    ub[t, i] = r["ub"].to_numpy(float)
    vs2[t, i] = r["vs2"].fillna("").to_numpy()
    sap[t, i] = r["sap"].fillna("").to_numpy()
    sin_asig[t, i] = r["sin_asignar"].fillna(False).to_numpy(bool)
    g = ide[ide["cod_cliente_dex"].isin(i_de.index)]
    ideal[g["mes"].map(t_de).to_numpy(), i_de[g["cod_cliente_dex"]].to_numpy()] = g["seg"].map(COD).to_numpy(np.int8)

    umb_ene = umb[umb["mes"] == MES_INI]
    umd_ene = umd[umd["mes"] == MES_INI].set_index("sap")["min_diamante"]
    return dict(meses=meses, N=N, ideal=ideal, ub=ub, vs2=vs2, sap=sap, sin_asig=sin_asig,
                umb_ene=umb_ene, umd_ene=umd_ene, umb=umb[umb["mes"].isin(meses)],
                boca_ene=vs2[0].copy(), n_jan_cmp_total=int(ene["vs2"].isin(CMP).sum()),
                n_jan_cmp_sin_asig=int((ene["vs2"].isin(CMP) & (ene["seg"] == "Sin asignar")).sum()))


def evaluar_fijos(d, t, forzar=False):
    """Segmento en el corte t con los umbrales fijos de 2026-01 (REASSIGN). Códigos 0-5, 6 sin umbral, -1 ausente."""
    if t == 0 and not forzar:
        return d["ideal"][0].copy()
    out = np.full(d["N"], AUSENTE, np.int8)
    idx = np.flatnonzero(d["ideal"][t] >= 0)
    k = pd.DataFrame({"vs2": d["vs2"][t, idx], "sap": d["sap"][t, idx]})
    m = k.merge(d["umb_ene"][["vs2", "sap", "min_oro_plus", "min_oro", "min_plata", "min_bronce"]],
                on=["vs2", "sap"], how="left", indicator=True, validate="many_to_one")
    u = d["ub"][t, idx]
    s = fn_asignar_seg(u, *(m[c].to_numpy(float) for c in ("min_oro_plus", "min_oro", "min_plata", "min_bronce")))
    s = np.where((m["_merge"] == "left_only").to_numpy(), SIN_UMBRAL, s)
    s = np.where(d["sin_asig"][t, idx], SIN_ASIG, s)
    # Diamante solo aplica si el cliente pasó a una boca AS (PA, LV, GA); en CMP no existe
    en_grupo = np.isin(d["vs2"][t, idx], list(GRUPOS_DIAMANTE))
    min_d = pd.Series(d["sap"][t, idx]).map(d["umd_ene"]).to_numpy(float)
    s = np.where(en_grupo & (u >= min_d), 0, s)
    out[idx] = s
    return out


# ── Métricas ────────────────────────────────────────────────────────────────
def comparar(a, b, ub_b=None):
    """Cambios entre dos ejecuciones, sobre la cohorte."""
    asig_a, asig_b = (a >= 0) & (a <= 4), (b >= 0) & (b <= 4)
    ambos = asig_a & asig_b
    est = ambos & (a == b)
    sube = ambos & (b < a)
    baja = ambos & (b > a)
    n = int(ambos.sum())
    fila = {
        "n_asignados_ambos": n,
        "estable": int(est.sum()), "sube": int(sube.sum()), "baja": int(baja.sum()),
        "pct_estable": est.sum() / n, "pct_cambia": (sube | baja).sum() / n,
        "pct_sube": sube.sum() / n, "pct_baja": baja.sum() / n,
        "salto_2_o_mas": int((ambos & (np.abs(b.astype(int) - a) >= 2)).sum()),
        "pasa_a_sin_asignar": int((asig_a & (b == SIN_ASIG)).sum()),
        "deja_de_comprar": int((asig_a & (b == AUSENTE)).sum()),
        "regresa_asignado": int((~asig_a & asig_b).sum()),
    }
    if ub_b is not None:
        w = np.nan_to_num(np.clip(ub_b[ambos], 0, None))
        fila["pct_cambia_ub"] = float((w * (a[ambos] != b[ambos])).sum() / w.sum())
    return fila


def cadena(d, escenario, runs):
    """Segmento publicado en cada ejecución de la lista runs (índices de corte)."""
    out, prev = {}, None
    for t in runs:
        if escenario == "FULL":
            s = d["ideal"][t].copy()
        else:
            e = evaluar_fijos(d, t)
            s = resolver(e, prev if prev is not None else d["ideal"][0])
        out[t] = s
        prev = s
    return out


def main(carpeta: Path):
    d = cargar(carpeta)
    M, T, N = d["meses"], len(d["meses"]), d["N"]
    print(f"Cortes {M[0]}..{M[-1]} ({T}); cohorte CMP asignada en {MES_INI}: {N:,}")

    # QA: con los umbrales de enero aplicados a enero se reproduce el FULL de enero
    qa = evaluar_fijos(d, 0, forzar=True)
    coincide = float((qa == d["ideal"][0]).mean())
    print(f"QA REASSIGN(ene, ene) vs FULL ene: {coincide:.4%} coincide")
    assert coincide > 0.999, "la réplica de umbrales no reproduce el FULL de enero"

    # Cadenas mensuales de cada escenario (referencia del desfase)
    mensual = {e: cadena(d, e, list(range(T))) for e in ("FULL", "REASSIGN")}

    filas_cmp, filas_res, filas_lag, filas_dist, filas_desf = [], [], [], [], []
    for esc in ("FULL", "REASSIGN"):
        for k in range(1, T):
            runs = list(range(0, T, k))
            ch = cadena(d, esc, runs)
            comps = []
            for a, b in zip(runs[:-1], runs[1:]):
                f = {"escenario": esc, "k": k, "de": M[a], "a": M[b], **comparar(ch[a], ch[b], d["ub"][b])}
                comps.append(f)
            filas_cmp += comps
            # Ida y vuelta: cambió en una ejecución y en la siguiente vuelve a su segmento anterior
            pp_n = pp_v = 0
            for a, b, c in zip(runs[:-2], runs[1:-1], runs[2:]):
                x, y, z = ch[a], ch[b], ch[c]
                cambio = (x >= 0) & (x <= 4) & (y >= 0) & (y <= 4) & (x != y) & (z >= 0) & (z <= 4)
                pp_n += int(cambio.sum())
                pp_v += int((cambio & (z == x)).sum())
            # Desfase: cada mes, segmento vigente (última ejecución) vs el que daría ejecutar ese mes
            ref = mensual[esc]
            desf = []
            for m in range(1, T):
                ult = max(r for r in runs if r <= m)
                h, i = ch[ult], ref[m]
                ok = (h >= 0) & (h <= 4) & (i >= 0) & (i <= 4)
                w = np.nan_to_num(np.clip(d["ub"][m][ok], 0, None))
                desf.append({"escenario": esc, "k": k, "mes": M[m], "edad_meses": m - ult,
                             "pct_desfase": float((h[ok] != i[ok]).mean()),
                             "pct_desfase_ub": float((w * (h[ok] != i[ok])).sum() / w.sum())})
            filas_desf += desf
            dfc = pd.DataFrame(comps)
            filas_res.append({
                "escenario": esc, "k": k, "ejecuciones": len(runs), "comparaciones": len(comps),
                "pct_cambia_prom": dfc["pct_cambia"].mean(), "pct_estable_prom": dfc["pct_estable"].mean(),
                "pct_cambia_ub_prom": dfc["pct_cambia_ub"].mean(),
                "pct_sube_prom": dfc["pct_sube"].mean(), "pct_baja_prom": dfc["pct_baja"].mean(),
                "cambios_por_100_clientes_al_anio": dfc["pct_cambia"].mean() * 12 / k * 100,
                "ida_vuelta_pct": pp_v / pp_n if pp_n else np.nan, "ida_vuelta_base": pp_n,
                "desfase_prom": float(np.mean([x["pct_desfase"] for x in desf])),
                "desfase_ub_prom": float(np.mean([x["pct_desfase_ub"] for x in desf])),
                "desfase_max": float(np.max([x["pct_desfase"] for x in desf])),
            })
        # Robustez: todos los pares de cortes a distancia L (no solo los anclados en enero)
        ref = mensual[esc]
        for L in range(1, T):
            v = [comparar(ref[a], ref[a + L])["pct_cambia"] for a in range(0, T - L)]
            filas_lag.append({"escenario": esc, "distancia_meses": L, "pares": len(v),
                              "pct_cambia_prom": float(np.mean(v)), "pct_cambia_min": float(np.min(v)),
                              "pct_cambia_max": float(np.max(v))})
        # Distribución mensual de la cohorte en el escenario (ejecución mensual)
        for m in range(T):
            s = ref[m]
            cnt = {NOMBRE[c]: int((s == c).sum()) for c in range(6)}
            cnt["No compra (sin UB 12m)"] = int((s == AUSENTE).sum())
            filas_dist.append({"escenario": esc, "mes": M[m], **cnt})

    # UB de la cohorte mes a mes (clientes con compra en la ventana de 12 meses)
    ub_coh = []
    for m in range(T):
        v = d["ub"][m][d["ideal"][m] >= 0]
        ub_coh.append({"mes": M[m], "clientes_con_ub": int(len(v)), "ub_mediana": float(np.median(v)),
                       "ub_total": float(v.sum())})
    ub_coh = pd.DataFrame(ub_coh)

    # Umbrales CMP mes a mes (mediana por boca entre SAP) para explicar la diferencia entre escenarios
    u = d["umb"][d["umb"]["vs2"].isin(CMP)]
    umb_mes = (u.groupby(["vs2", "mes"])[["min_oro_plus", "min_oro", "min_plata"]].median().reset_index())

    # Por boca CMP (k = 1 y k = 3, FULL y REASSIGN), boca de enero
    filas_boca = []
    for esc in ("FULL", "REASSIGN"):
        for k in (1, 2, 3, 4, 6):
            runs = list(range(0, T, k))
            ch = cadena(d, esc, runs)
            for b in CMP:
                sel = d["boca_ene"] == b
                v = [comparar(ch[a][sel], ch[c][sel])["pct_cambia"] for a, c in zip(runs[:-1], runs[1:])]
                filas_boca.append({"escenario": esc, "k": k, "boca": b, "clientes": int(sel.sum()),
                                   "pct_cambia_prom": float(np.mean(v))})

    # Matriz ene -> nov por escenario
    mats = {}
    for esc in ("FULL", "REASSIGN"):
        a, b = mensual[esc][0], mensual[esc][T - 1]
        lab_a = pd.Series(a).map(dict(enumerate(NOMBRE)))
        lab_b = pd.Series(b).map({**dict(enumerate(NOMBRE)), -1: "No compra"})
        mats[esc] = pd.crosstab(lab_a, lab_b).reindex(index=NOMBRE[1:5],
                                                      columns=NOMBRE + ["No compra"]).fillna(0).astype(int)

    SALIDA.mkdir(exist_ok=True)
    out = {
        "comparaciones": pd.DataFrame(filas_cmp), "resumen_k": pd.DataFrame(filas_res),
        "desfase_mensual": pd.DataFrame(filas_desf), "robustez_distancia": pd.DataFrame(filas_lag),
        "distribucion_mensual": pd.DataFrame(filas_dist), "umbrales_cmp_mediana": umb_mes,
        "por_boca": pd.DataFrame(filas_boca), "ub_cohorte_mensual": ub_coh,
    }
    for nombre, df in out.items():
        df.to_csv(SALIDA / f"{nombre}.csv", index=False, encoding="utf-8")
    for esc, mt in mats.items():
        mt.to_csv(SALIDA / f"matriz_ene_nov_{esc}.csv", encoding="utf-8")
    meta = {"cortes": M, "cohorte": N, "cmp_ene_total": d["n_jan_cmp_total"],
            "cmp_ene_sin_asignar_excluidos": d["n_jan_cmp_sin_asig"], "qa_reassign_reproduce_full_ene": coincide,
            "cohorte_por_boca": {b: int((d["boca_ene"] == b).sum()) for b in CMP},
            "cohorte_por_segmento_ene": {NOMBRE[c]: int((d["ideal"][0] == c).sum()) for c in range(1, 5)}}
    (SALIDA / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    with pd.ExcelWriter(SALIDA / "estabilidad_cmp.xlsx") as xw:
        for nombre, df in out.items():
            df.to_excel(xw, sheet_name=nombre[:31], index=False)
        for esc, mt in mats.items():
            mt.to_excel(xw, sheet_name=f"matriz_ene_nov_{esc}")

    pd.set_option("display.width", 250)
    print(json.dumps(meta, ensure_ascii=False))
    print(out["resumen_k"].round(4).to_string(index=False))
    print(out["comparaciones"][["escenario", "k", "de", "a", "n_asignados_ambos", "pct_estable", "pct_cambia",
                                "pct_sube", "pct_baja"]].round(4).to_string(index=False))
    print(out["robustez_distancia"].round(4).to_string(index=False))
    print(out["distribucion_mensual"].to_string(index=False))
    print(out["por_boca"].round(4).to_string(index=False))
    for esc, mt in mats.items():
        print(esc); print(mt.to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", type=Path, default=DATOS_DEF)
    main(ap.parse_args().datos)
