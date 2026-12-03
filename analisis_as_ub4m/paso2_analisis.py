"""Paso 2: umbrales con UB de 4 meses (AS = GA, PA, LV) aplicados a clientes con < 6 meses de compra en 2026.

Definiciones (acordadas con el usuario 2026-12-03):
  - Segmento actual = oficial cr_segmentacion periodo 2026-10 ('Por definir' = 'Sin asignar' del pipeline).
  - Universo = clientes con boca oficial GA/PA/LV y 1..5 meses con compra en 2026 (ene..oct, base del pipeline).
    Se separa 'nuevo 2026' (sin compra en el sell-out 2024-08..2025-12) de 'recurrente' (compraba antes).
  - UB4 = UB ajustada 2026-07..2026-10 (los 4 ultimos meses cerrados).
  - Umbrales 4m = misma logica del FULL de produccion (paso 03/04), pero sobre UB4 de TODOS los clientes AS:
      regular por (boca vs2, SAP), percentil acumulado 25/50/75 %, sin contar a los 'Sin asignar' en el acumulado;
      'Sin asignar' en 4m = menos de MIN_MESES_4M meses con compra en la ventana de 4 meses;
      Diamante por SAP con GA+PA+LV agrupados, percentil acumulado <= 10 %.
    Los clientes del universo se asignan con esos umbrales (como REASSIGN: fn_asignar_seg + min_diamante).
  - Control = FULL de 12 meses del mismo corte (2026-11) -> separa el efecto ventana 4m del efecto desactualizacion.
  - Volatilidad = desviacion estandar y CV de la venta bruta mensual desde el 1er mes con compra de 2026 hasta 2026-10
    (meses sin compra cuentan como 0). Prueba de 'compra aislada': se quita el mes pico de la ventana 4m, se reescala
    a 4 meses (x 4/3) y se vuelve a asignar; si el cambio se mantiene, no depende de una sola compra.
Salida: resultados/*.csv
"""
import pathlib
import sys

import db_dtypes  # noqa: F401  (dbdate en parquet)
import numpy as np
import pandas as pd

RAIZ = pathlib.Path(__file__).resolve().parent
D, RES = RAIZ / "datos", RAIZ / "resultados"
RES.mkdir(exist_ok=True)

MIN_MESES_4M = int(sys.argv[1]) if len(sys.argv) > 1 else 2
P_DIAMANTE = 0.10
AS = ["GA", "PA", "LV"]
V4 = pd.date_range("2026-07-01", "2026-10-01", freq="MS")
ANIO = pd.date_range("2026-01-01", "2026-10-01", freq="MS")
ORDEN = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Por definir"]
RANGO = {s: i for i, s in enumerate(ORDEN[:-1])}

b = pd.read_parquet(D / "base_mes.parquet")
b["periodo"] = pd.to_datetime(b["periodo"])
s12 = pd.read_parquet(D / "seg12.parquet")
of = pd.read_parquet(D / "oficial.parquet")
h = pd.read_parquet(D / "sellout_hist.parquet")

# ---------------- matriz cliente x mes ----------------
ub = b.pivot_table(index="dex", columns="periodo", values="ub_aj", aggfunc="sum")
vb = b.pivot_table(index="dex", columns="periodo", values="vb", aggfunc="sum")
activo = b.assign(x=1).pivot_table(index="dex", columns="periodo", values="x", aggfunc="max").fillna(0)
for m in ANIO:
    for t in (ub, vb, activo):
        if m not in t.columns:
            t[m] = np.nan
ub4 = ub[V4].fillna(0).sum(axis=1)
meses4 = activo[V4].sum(axis=1)
meses26 = activo[ANIO].sum(axis=1)
sap = b.groupby("dex")["sap"].first()


def asignar(u, mop, mo, mp, mb):
    """fn_asignar_seg de produccion (vectorizada)."""
    out = np.full(len(u), "4 Bronce", dtype=object)
    sin = np.isnan(mop) & np.isnan(mo) & np.isnan(mp) & np.isnan(mb)
    res = np.full(len(u), None, dtype=object)
    for umbral, seg in ((mop, "1 Oro+"), (mo, "2 Oro"), (mp, "3 Plata"), (mb, "4 Bronce")):
        ok = pd.isna(res) & ~np.isnan(umbral) & (u >= umbral)
        res[ok] = seg
    for umbral, seg in ((mb, "4 Bronce"), (mp, "3 Plata"), (mo, "2 Oro")):
        ok = pd.isna(res) & ~np.isnan(umbral)
        res[ok] = seg
    res[pd.isna(res)] = "1 Oro+"
    res[sin] = "4 Bronce"
    out[:] = res
    return out


# ---------------- umbrales 4m sobre todos los clientes AS ----------------
pob = s12[["dex", "vs2"]].copy()
pob["sap"] = pob["dex"].map(sap)
pob["ub4"] = pob["dex"].map(ub4).fillna(0)
pob["meses4"] = pob["dex"].map(meses4).fillna(0)
pob = pob[pob["meses4"] > 0].copy()                       # sin compra en la ventana 4m = fuera del FULL de 4m
pob["sin_asignar"] = pob["meses4"] < MIN_MESES_4M
pob = pob.sort_values(["vs2", "sap", "ub4", "dex"], ascending=[True, True, False, True])
pob["acum"] = pob["ub4"].where(~pob["sin_asignar"], 0).groupby([pob["vs2"], pob["sap"]]).cumsum()
pob["total"] = pob.groupby(["vs2", "sap"])["ub4"].transform("sum")
pob["pct"] = np.where(pob["sin_asignar"], 0, pob["acum"] / pob["total"])
pob["seg_reg"] = np.select([pob["sin_asignar"], pob["pct"] <= .25, pob["pct"] <= .5, pob["pct"] <= .75],
                           ["Por definir", "1 Oro+", "2 Oro", "3 Plata"], "4 Bronce")
umb = (pob[pob["seg_reg"] != "Por definir"]
       .groupby(["vs2", "sap", "seg_reg"])["ub4"].min().unstack("seg_reg")
       .reindex(columns=["1 Oro+", "2 Oro", "3 Plata", "4 Bronce"]))
umb.columns = ["m_oro_plus", "m_oro", "m_plata", "m_bronce"]
# Diamante: GA+PA+LV agrupados por SAP, todos los clientes (incluidos sin asignar), percentil <= 10 %
pd_ = pob.sort_values(["sap", "ub4", "dex"], ascending=[True, False, True]).copy()
pd_["pct_d"] = pd_.groupby("sap")["ub4"].cumsum() / pd_.groupby("sap")["ub4"].transform("sum")
umb_d = pd_[pd_["pct_d"] <= P_DIAMANTE].groupby("sap")["ub4"].min().rename("m_diamante")

# Mismo proceso con UB de 12 meses (control de que la replica reproduce el FULL de 12m)
umb12 = (s12[s12["seg12_regular"].isin(["1 Oro+", "2 Oro", "3 Plata", "4 Bronce"])]
         .groupby(["vs2", "sap", "seg12_regular"])["sum_ub_ajustada"].min().unstack()
         .reindex(columns=["1 Oro+", "2 Oro", "3 Plata", "4 Bronce"]))
umb12.columns = ["m_oro_plus", "m_oro", "m_plata", "m_bronce"]

# ---------------- universo ----------------
of["boca"] = of["boca_oficial"].str.upper()
u = of[["dex", "boca", "seg_oficial", "seg_estrategico"]].copy()
u["meses26"] = u["dex"].map(meses26).fillna(0).astype(int)
excl_sin_compra_2026 = int((u["meses26"] == 0).sum())
u = u[(u["meses26"] >= 1) & (u["meses26"] <= 5)].copy()
u = u.merge(s12[["dex", "vs2", "seg12", "meses_distintos"]], on="dex", how="left")
u["vs2_umb"] = u["vs2"].fillna(u["boca"])
u["sap"] = u["dex"].map(sap)
u["ub4"] = u["dex"].map(ub4).fillna(0)
u["meses4"] = u["dex"].map(meses4).fillna(0).astype(int)
hh = h.set_index("dex")
u["tipo"] = np.where(u["dex"].map(hh["primera_compra_pre2026"]).notna(), "Recurrente", "Nuevo 2026")
u["primer_mes_2026"] = u["dex"].map(activo[ANIO].idxmax(axis=1))
u["antig_2026"] = ((pd.Timestamp("2026-10-01").year - u["primer_mes_2026"].dt.year) * 12
                   + 10 - u["primer_mes_2026"].dt.month + 1)        # meses desde el 1er mes con compra de 2026
u["seg12"] = u["seg12"].replace({"Sin asignar": "Por definir"})


def segmentar(df, col_ub, umbrales, umbrales_d):
    k = df[["vs2_umb", "sap"]].apply(tuple, axis=1)
    t = umbrales.reindex(pd.MultiIndex.from_tuples(k, names=["vs2", "sap"]))
    seg = asignar(df[col_ub].to_numpy(float), t["m_oro_plus"].to_numpy(float), t["m_oro"].to_numpy(float),
                  t["m_plata"].to_numpy(float), t["m_bronce"].to_numpy(float))
    md = df["sap"].map(umbrales_d).to_numpy(float)
    seg = np.where(~np.isnan(md) & (df[col_ub].to_numpy(float) >= md), "0 Diamante", seg)
    sin_umb = t["m_oro_plus"].isna().to_numpy() & t["m_bronce"].isna().to_numpy()
    return np.where(sin_umb, "Sin umbral", seg)


u["seg4m"] = segmentar(u, "ub4", umb, umb_d)

# prueba de compra aislada: quitar el mes pico de la ventana 4m y reescalar a 4 meses
ub_v4 = ub.reindex(u["dex"])[V4].fillna(0)
u["pico_share"] = (ub_v4.max(axis=1) / ub_v4.sum(axis=1).where(ub_v4.sum(axis=1) > 0)).to_numpy()
u["ub4_sin_pico"] = ((ub_v4.sum(axis=1) - ub_v4.max(axis=1)) * 4 / 3).to_numpy()
u["seg4m_sin_pico"] = segmentar(u, "ub4_sin_pico", umb, umb_d)

# volatilidad de compras mensuales (venta bruta) desde el 1er mes con compra de 2026
vv = vb.reindex(u["dex"])[ANIO].fillna(0).to_numpy()
desde = (u["primer_mes_2026"].dt.month - 1).to_numpy()
mask = np.arange(len(ANIO))[None, :] >= desde[:, None]
x = np.where(mask, vv, np.nan)
u["vb_media"] = np.nanmean(x, axis=1)
u["vb_sd"] = np.nanstd(x, axis=1, ddof=0)
u["vb_cv"] = u["vb_sd"] / u["vb_media"].where(u["vb_media"] > 0)
u["n_meses_span"] = mask.sum(axis=1)


def direccion(a, b_):
    if a == b_:
        return "Se mantiene"
    if a == "Por definir":
        return "Sale de Por definir"
    if b_ in ("Por definir", "Sin umbral"):
        return "Sin segmento 4m"
    return "Sube" if RANGO[b_] < RANGO[a] else "Baja"


u["dir_vs_oficial"] = [direccion(a, c) for a, c in zip(u["seg_oficial"], u["seg4m"])]
u["dir_sin_pico"] = [direccion(a, c) for a, c in zip(u["seg_oficial"], u["seg4m_sin_pico"])]
u["cambio_robusto"] = (u["dir_vs_oficial"] != "Se mantiene") & (u["dir_sin_pico"] == u["dir_vs_oficial"])
u["dir_vs_full12"] = [direccion(a, c) if isinstance(a, str) else "Sin FULL 12m" for a, c in zip(u["seg12"], u["seg4m"])]
u["grupo_actual"] = np.where(u["seg_oficial"] == "Por definir", "Hoy Por definir", "Hoy con segmento")
u["cv_banda"] = pd.cut(u["vb_cv"], [-np.inf, .5, 1, np.inf], labels=["Estable (CV ≤ 0,5)", "Moderado (0,5–1)", "Volátil (CV > 1)"])
u.loc[u["n_meses_span"] < 2, "cv_banda"] = np.nan

u.to_csv(RES / f"clientes_min{MIN_MESES_4M}.csv", index=False)
umb.reset_index().to_csv(RES / f"umbrales_4m_min{MIN_MESES_4M}.csv", index=False)

# ---------------- salida en consola ----------------
pd.set_option("display.width", 250)
print(f"== MIN_MESES_4M = {MIN_MESES_4M}")
print(f"Oficial AS 2026-10: {len(of):,} | sin compra 2026 (excluidos): {excl_sin_compra_2026:,} | universo (<6 meses 2026): {len(u):,}")
print("Universo por boca/tipo/grupo:\n", pd.crosstab([u["boca"], u["tipo"]], u["grupo_actual"], margins=True))
print("Sin umbral para su (boca, SAP):", (u["seg4m"] == "Sin umbral").sum())

# control de la replica: con UB de 12 meses y umbrales del FULL 12m se recupera el seg12 regular de los asignados
chk = s12[s12["seg12_regular"].isin(RANGO)].copy()
chk["vs2_umb"] = chk["vs2"]
chk["seg_rep"] = asignar(chk["sum_ub_ajustada"].to_numpy(float),
                         *[umb12.reindex(pd.MultiIndex.from_frame(chk[["vs2", "sap"]]))[c].to_numpy(float)
                           for c in ["m_oro_plus", "m_oro", "m_plata", "m_bronce"]])
print(f"QA replica fn_asignar_seg sobre FULL 12m: {(chk['seg_rep'] == chk['seg12_regular']).mean():.4%} coincide")

cols = [c for c in ORDEN + ["Sin umbral"] if c in set(u["seg4m"])]
mat = pd.crosstab(u["seg_oficial"], u["seg4m"]).reindex(index=ORDEN, columns=cols, fill_value=0)
print("\nMatriz oficial (filas) -> 4m (columnas), todo el universo:\n", mat)
for bo in AS:
    print(f"\n{bo}:\n", pd.crosstab(u.loc[u.boca == bo, "seg_oficial"], u.loc[u.boca == bo, "seg4m"])
          .reindex(index=ORDEN, columns=cols, fill_value=0))
res = (u.groupby(["grupo_actual", "boca"])
       .apply(lambda g: pd.Series({"clientes": len(g),
                                   "cambia": (g.dir_vs_oficial != "Se mantiene").mean(),
                                   "sube": (g.dir_vs_oficial == "Sube").mean(),
                                   "baja": (g.dir_vs_oficial == "Baja").mean(),
                                   "robusto_de_los_que_cambian": g.loc[g.dir_vs_oficial != "Se mantiene", "cambio_robusto"].mean(),
                                   "ub4_total": g.ub4.sum()}), include_groups=False))
print("\nResumen:\n", res.round(3))
print("\nDireccion vs oficial por tipo:\n", pd.crosstab([u.grupo_actual, u.tipo], u.dir_vs_oficial, margins=True))
print("\nDireccion vs FULL 12m mismo corte (efecto puro de la ventana):\n", pd.crosstab(u.grupo_actual, u.dir_vs_full12, margins=True))
cam = u[(u.grupo_actual == "Hoy con segmento") & (u.dir_vs_oficial != "Se mantiene")]
print("\nHoy con segmento y cambian: CV por banda:\n", cam.cv_banda.value_counts(dropna=False))
print("pico_share mediana:", cam.pico_share.median().round(3), "| robustos:", cam.cambio_robusto.mean().round(3))
print(cam.groupby("dir_vs_oficial")[["vb_media", "vb_sd", "vb_cv", "pico_share"]].median().round(2))
print("\nUB4 del universo / UB4 total AS:", round(u.ub4.sum() / pob.ub4.sum(), 4))
