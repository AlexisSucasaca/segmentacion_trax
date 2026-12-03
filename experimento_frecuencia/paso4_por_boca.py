"""Paso 4: ¿conviene un intervalo distinto para las bocas que envejecen mas rapido (GO y LV)?

Compara A' (NEXT_MONTH mensual + FULL cada ku) con variantes que ademas recalculan solo GO y LV con mas
frecuencia. Mismos origenes comparables que el paso 3 (horizonte >= 12 meses).
Salida: resultados/por_boca_politicas.csv
"""
import numpy as np
import pandas as pd

import runner as r
import simulador as sim

RES = r.RAIZ / "resultados"
d = sim.cargar(r.RAIZ / "datos")
ORIG = [o for o in range(d.T) if d.T - 1 - o >= 12]
RAPIDAS = ("GO", "LV")

politicas = []
for ku in (3, 4):
    politicas.append(sim.Politica(f"A' ku={ku}", "A'", kc=1, ku=ku))
    for kb in (1, 2):
        politicas.append(sim.Politica(f"A' ku={ku} + GO/LV ku={kb}", "A'", kc=1, ku=ku, ku_bocas=(RAPIDAS, kb)))

filas = []
for pol in politicas:
    x = pd.concat([sim.simular(d, pol, o, por_boca=True) for o in ORIG], ignore_index=True)
    x = x[x["t"] > x["origen"]]
    meses = len(x) / len(ORIG)
    u = x[x["actualiza"]]
    fila = {"politica": pol.nombre,
            "error_medio": x["err"].mean(), "error_ub": x["err_ub"].mean(),
            "reclasificaciones_anio": x["cambia_asignados"].sum() / len(ORIG) / meses * 12,
            "ruido_3m": u["rec_revierte_3m"].sum() / u["rec_eval_3m"].sum()}
    fila.update({c: x[c].mean() for c in x.columns if c.startswith("err_") and c[4:] in d.vs2_nombres})
    filas.append(fila)

out = pd.DataFrame(filas)
out.to_csv(RES / "por_boca_politicas.csv", index=False)
pd.set_option("display.width", 220)
print((out.set_index("politica") * 100).round(2).to_string())
