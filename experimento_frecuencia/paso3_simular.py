"""Paso 3: QA de la replica + simulacion de todas las politicas.

Salidas en resultados/ (solo agregados, sin codigos de cliente):
  qa_replica.csv            EVAL(u,u) con umbrales vs FULL u (debe coincidir ~100%)
  edad_ternas.csv           motor 1: error por (s, u, t)
  edad_ternas_vs2.csv       motor 1: error por (s, u, t, boca vs2)
  descomposicion.csv        cambio FULL u -> FULL t: por clientes vs por umbrales
  estacionario.csv          error medio por politica de calendario (kc, ku) en estado estacionario
  trayectorias.csv          motor 2: politica x origen x mes
  resumen_politicas.csv     motor 2 agregado (origenes con horizonte >= 12 meses)
"""
import time

import numpy as np
import pandas as pd

import runner as r
import simulador as sim

DATOS = r.RAIZ / "datos"
RES = r.RAIZ / "resultados"
RES.mkdir(exist_ok=True)
KS = (1, 2, 3, 4, 6, 9, 12)
HORIZONTE_MIN = 12          # origenes comparables: al menos 12 meses simulados despues del origen

t0 = time.time()
d = sim.cargar(DATOS)
print(f"cortes={d.T} ({str(d.cortes[0])[:10]} -> {str(d.cortes[-1])[:10]}) | clientes={d.N:,}", flush=True)

# ── QA de la replica: con los umbrales de su propio FULL, cada corte debe reproducirse ──
qa = []
for u in range(d.T):
    e = sim.resolver(sim.evaluar(d, u, u, forzar_umbrales=True), d.ideal[u])
    p = d.presente(u)
    qa.append({"corte": str(d.cortes[u])[:10], "n": int(p.sum()),
               "coincide": float((e[p] == d.ideal[u, p]).mean()),
               "coincide_sin_diamante": float((e[p] == d.ideal[u, p])[d.ideal[u, p] != 0].mean()),
               "n_sin_umbral": int((sim.evaluar(d, u, u, forzar_umbrales=True) == sim.SIN_UMBRAL).sum())})
qa = pd.DataFrame(qa)
qa.to_csv(RES / "qa_replica.csv", index=False)
print(qa.to_string(index=False), flush=True)

# ── Motor 1: edad ──
edad, edad_vs2, desc = sim.motor_edad(d)
edad.to_csv(RES / "edad_ternas.csv", index=False)
edad_vs2.to_csv(RES / "edad_ternas_vs2.csv", index=False)
desc.to_csv(RES / "descomposicion.csv", index=False)
print(f"motor edad: {len(edad)} ternas | {time.time() - t0:,.0f}s", flush=True)

est = []
for kc in KS:
    # ku = kc es B; ku > kc es C; el ku mas largo posible aproxima A (umbrales fijos todo el horizonte)
    candidatos = {k for k in (*KS, d.T - 1) if k >= kc and k % kc == 0}
    for ku in sorted(candidatos):
        for col in ("err", "err_ub", "err_asignados"):
            v, soporte = sim.error_estacionario(edad, kc, ku, col)
            est.append({"kc": kc, "ku": ku, "metrica": col, "error": v, "soporte_min": soporte})
pd.DataFrame(est).to_csv(RES / "estacionario.csv", index=False)

# ── Motor 2: trayectorias ──
politicas = (sim.politicas_calendario(KS) + sim.politicas_baseline()
             + sim.politicas_disparador(col="err") + sim.politicas_disparador(col="err_ub")
             + sim.politicas_disparador_incremental(col="err"))
tray = []
for pol in politicas:
    for o in range(d.T - 1):
        tray.append(sim.simular(d, pol, o))
tray = pd.concat(tray, ignore_index=True)
tray.to_csv(RES / "trayectorias.csv", index=False)
print(f"motor trayectorias: {len(politicas)} politicas | {time.time() - t0:,.0f}s", flush=True)

# ── Resumen comparable: origenes con horizonte >= HORIZONTE_MIN, meses posteriores al origen ──
orig_ok = [o for o in range(d.T) if d.T - 1 - o >= HORIZONTE_MIN]
x = tray[tray["origen"].isin(orig_ok) & (tray["t"] > tray["origen"])]
g = x.groupby(["politica", "familia"])
meses = g.size() / x.groupby(["politica", "familia"])["origen"].nunique()
upd = x[x["actualiza"]].groupby(["politica", "familia"])
por_origen = x.groupby(["politica", "familia", "origen"])["err"].mean().groupby(["politica", "familia"])
res = pd.DataFrame({
    "error_medio": g["err"].mean(),
    "error_ub": g["err_ub"].mean(),
    "error_existentes": g["err_existentes"].mean(),
    "error_asignados": g["err_asignados"].mean(),
    "error_desv_origenes": por_origen.std(),
    "error_p90": g["err"].quantile(0.9),
    "error_max": g["err"].max(),
    "dist_ordinal": g["dist_ord"].mean(),
    "deriva_mezcla_tvd": g["tvd_mezcla"].mean(),
    "actualizaciones_anio": g["actualiza"].sum() / g["origen"].nunique() / meses * 12,
    "recalculos_umbral_anio": g["recalcula_umbrales"].sum() / g["origen"].nunique() / meses * 12,
    "cambio_por_actualizacion": x[x["actualiza"]].groupby(["politica", "familia"])["cambia"].mean(),
    "cambio_asignados_por_act": x[x["actualiza"]].groupby(["politica", "familia"])["cambia_asignados"].mean(),
    "clientes_movidos_anio": g["cambia"].sum() / g["origen"].nunique() / meses * 12,
    "reclasificaciones_anio": g["cambia_asignados"].sum() / g["origen"].nunique() / meses * 12,
    "ping_pong": g["pp_revierten"].sum() / g["pp_cambiaron_antes"].sum().replace(0, np.nan),
    **{f"ruido_{h}m": upd[f"rec_revierte_{h}m"].sum() / upd[f"rec_eval_{h}m"].sum().replace(0, np.nan)
       for h in sim.HORIZONTES_RUIDO},
    **{f"confirma_{h}m": upd[f"rec_confirma_{h}m"].sum() / upd[f"rec_eval_{h}m"].sum().replace(0, np.nan)
       for h in sim.HORIZONTES_RUIDO},
}).reset_index()
pol_meta = pd.DataFrame([vars(p) for p in politicas]).rename(columns={"nombre": "politica"})
res = res.merge(pol_meta.drop(columns="familia"), on="politica", how="left")
res["origenes"] = len(orig_ok)
res.sort_values(["familia", "error_medio"]).to_csv(RES / "resumen_politicas.csv", index=False)
print(f"\nListo en {time.time() - t0:,.0f}s | origenes comparables: {orig_ok}", flush=True)
