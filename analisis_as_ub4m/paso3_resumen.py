"""Paso 3: tablas finales + Excel. Lee resultados/clientes_min{1,2,4}.csv (paso 2). Escenario principal: min 2 meses."""
import pathlib

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

RES = pathlib.Path(__file__).resolve().parent / "resultados"
ORDEN = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Por definir"]
COLS4 = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Sin umbral"]
BOCAS = {"GA": "Gastronomía", "PA": "Panadería", "LV": "Lavandería"}
TOTAL_AS_OFICIAL = 55_637            # cr_segmentacion 2026-10, boca GA/PA/LV (paso 1)
u = pd.read_csv(RES / "clientes_min2.csv")
u["boca_nom"] = u["boca"].map(BOCAS)
pob_ub4_total = None


def resumen(g):
    c = g[g.grupo_actual == "Hoy con segmento"]
    p = g[g.grupo_actual == "Hoy Por definir"]
    sube = c[c.dir_vs_oficial == "Sube"]
    return pd.Series({
        "Clientes < 6 meses 2026": len(g),
        "Con segmento hoy": len(c),
        "Se mantiene": (c.dir_vs_oficial == "Se mantiene").sum(),
        "Sube": len(sube),
        "Baja": (c.dir_vs_oficial == "Baja").sum(),
        "Sin umbral 4m": (c.dir_vs_oficial == "Sin segmento 4m").sum(),
        "% cambia (con segmento)": (c.dir_vs_oficial != "Se mantiene").mean(),
        "Sube: nuevos 2026": (sube.tipo == "Nuevo 2026").sum(),
        "Sube: mediana CV": sube.vb_cv.median(),
        "Sube: % se sostiene sin el mes pico": sube.cambio_robusto.mean(),
        "Por definir hoy": len(p),
        "Por definir → Plata o más": p.seg4m.isin(["0 Diamante", "1 Oro+", "2 Oro", "3 Plata"]).sum(),
        "Por definir → Bronce": (p.seg4m == "4 Bronce").sum(),
    })


tab = pd.concat([u.groupby("boca_nom").apply(resumen, include_groups=False).T,
                 resumen(u).rename("Total AS")], axis=1)[["Gastronomía", "Panadería", "Lavandería", "Total AS"]]

# sensibilidad a la regla de meses minimos de la base de umbrales
sens = []
for k in (1, 2, 4):
    x = pd.read_csv(RES / f"clientes_min{k}.csv")
    c = x[x.grupo_actual == "Hoy con segmento"]
    p = x[x.grupo_actual == "Hoy Por definir"]
    sens.append({"Meses mínimos con compra en la ventana de 4m (base de umbrales)": k,
                 "Sube": (c.dir_vs_oficial == "Sube").sum(), "Baja": (c.dir_vs_oficial == "Baja").sum(),
                 "% cambia (con segmento)": (c.dir_vs_oficial != "Se mantiene").mean(),
                 "Por definir → Plata o más": p.seg4m.isin(["0 Diamante", "1 Oro+", "2 Oro", "3 Plata"]).sum(),
                 "Cambios / clientes AS oficiales": ((c.dir_vs_oficial != "Se mantiene").sum()) / TOTAL_AS_OFICIAL})
sens = pd.DataFrame(sens)

# volatilidad de los que cambian (con segmento hoy)
c = u[(u.grupo_actual == "Hoy con segmento") & (u.dir_vs_oficial != "Se mantiene")]
vol = pd.crosstab(c.dir_vs_oficial, c.cv_banda.fillna("Sin datos (1 mes)"), margins=True, margins_name="Total")
med = c.groupby("dir_vs_oficial")[["vb_media", "vb_sd", "vb_cv", "pico_share"]].median()
med.columns = ["Venta mensual media (mediana, S/)", "Desv. estándar (mediana, S/)", "CV (mediana)",
               "Peso del mes pico en la UB 4m (mediana)"]
ctrl = u[u.grupo_actual == "Hoy con segmento"]
med.loc["Se mantiene (referencia)"] = [ctrl.loc[ctrl.dir_vs_oficial == "Se mantiene", "vb_media"].median(),
                                       ctrl.loc[ctrl.dir_vs_oficial == "Se mantiene", "vb_sd"].median(),
                                       ctrl.loc[ctrl.dir_vs_oficial == "Se mantiene", "vb_cv"].median(),
                                       ctrl.loc[ctrl.dir_vs_oficial == "Se mantiene", "pico_share"].median()]
ctrl_dir = pd.crosstab(u.grupo_actual, u.dir_vs_full12, margins=True, margins_name="Total")

mats = {"Total AS": pd.crosstab(u.seg_oficial, u.seg4m)}
for b, n in BOCAS.items():
    mats[n] = pd.crosstab(u.loc[u.boca == b, "seg_oficial"], u.loc[u.boca == b, "seg4m"])
mats = {k: m.reindex(index=ORDEN, columns=COLS4, fill_value=0) for k, m in mats.items()}

det = u[u.dir_vs_oficial != "Se mantiene"][[
    "dex", "boca_nom", "tipo", "meses26", "meses4", "seg_oficial", "seg4m", "dir_vs_oficial", "seg4m_sin_pico",
    "cambio_robusto", "ub4", "pico_share", "vb_media", "vb_sd", "vb_cv", "cv_banda", "seg12"]].copy()
det.columns = ["Cliente DEX", "Boca", "Tipo", "Meses con compra 2026", "Meses con compra jul–oct",
               "Segmento oficial 2026-10", "Segmento con UB 4m", "Dirección", "Segmento 4m sin el mes pico",
               "Cambio se sostiene sin el mes pico", "UB 4m (S/)", "Peso del mes pico", "Venta mensual media (S/)",
               "Desv. estándar venta (S/)", "CV venta", "Banda CV", "Segmento FULL 12m mismo corte"]
det = det.sort_values(["Dirección", "Boca", "UB 4m (S/)"], ascending=[True, True, False])

nota = pd.DataFrame({"Definición": [
    "Universo: clientes con boca oficial GA, PA o LV en cr_segmentacion 2026-10 y entre 1 y 5 meses con compra en 2026 (ene–oct).",
    "Nuevo 2026 = sin compra en el sell-out entre 2024-08 y 2025-12. Recurrente = compraba antes de 2026.",
    "Segmento actual = oficial 2026-10 ('Por definir' equivale a 'Sin asignar' del pipeline).",
    "UB 4m = UB ajustada de jul–oct 2026, con la base del pipeline (paso 01) y la guarda |ratio| ≤ 1000.",
    "Umbrales 4m = lógica del FULL de producción sobre la UB 4m de todos los clientes AS: por boca y SAP, percentil acumulado 25/50/75 %; Diamante por SAP con GA+PA+LV juntos, top 10 %.",
    "En la base de umbrales, 'Sin asignar' = menos de 2 meses con compra en jul–oct (proporcional a la regla de ≥ 4 de 12 meses). Sensibilidad con 1 y 4 meses.",
    "Sin umbral 4m = su combinación boca × SAP no tiene clientes con compra en jul–oct, así que no hay umbrales.",
    "CV = desviación estándar / media de la venta bruta mensual, desde su primer mes con compra de 2026 hasta oct-26 (meses sin compra = 0).",
    "Prueba de compra aislada: se quita el mes de mayor UB de jul–oct, se reescala a 4 meses (× 4/3) y se reasigna. Si la subida se mantiene, no depende de una sola compra.",
    "Control: FULL de 12 meses con los mismos datos (corte 2026-11) para separar el efecto de la ventana del efecto de desactualización.",
]})

out = RES / "as_ub4m_resultados.xlsx"
with pd.ExcelWriter(out, engine="openpyxl") as xw:
    tab.to_excel(xw, sheet_name="Resumen")
    fila = 0
    for k, m in mats.items():
        pd.DataFrame({f"{k}: oficial 2026-10 (filas) → UB 4m (columnas)": []}).to_excel(xw, sheet_name="Matrices", startrow=fila, index=False)
        m.to_excel(xw, sheet_name="Matrices", startrow=fila + 1)
        fila += len(m) + 4
    vol.to_excel(xw, sheet_name="Volatilidad")
    med.to_excel(xw, sheet_name="Volatilidad", startrow=len(vol) + 3)
    sens.to_excel(xw, sheet_name="Sensibilidad", index=False)
    ctrl_dir.to_excel(xw, sheet_name="Control FULL 12m")
    det.to_excel(xw, sheet_name="Clientes que cambian", index=False)
    nota.to_excel(xw, sheet_name="Definiciones", index=False)
    pct = {"% cambia (con segmento)", "Sube: % se sostiene sin el mes pico", "Cambios / clientes AS oficiales"}
    for ws in xw.book.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                cell.font = Font(name="Arial", size=10, bold=cell.font.bold)
        for col in range(1, ws.max_column + 1):
            ws.column_dimensions[get_column_letter(col)].width = 16
        ws.column_dimensions["A"].width = 44
        for cell in ws[1]:
            cell.fill = PatternFill("solid", fgColor="DDE4EE")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws = xw.book["Resumen"]
    for row in ws.iter_rows(min_row=2):
        fmt = "0.0%" if row[0].value in pct else ("0.00" if "CV" in str(row[0].value) else "#,##0")
        for cell in row[1:]:
            cell.number_format = fmt
    ws = xw.book["Sensibilidad"]
    for r in range(2, ws.max_row + 1):
        for col in (4, 6):
            ws.cell(r, col).number_format = "0.0%"
    ws = xw.book["Clientes que cambian"]
    for r in range(2, ws.max_row + 1):
        for col in (11, 13, 14):
            ws.cell(r, col).number_format = "#,##0.00"
        ws.cell(r, 12).number_format = "0%"
        ws.cell(r, 15).number_format = "0.00"
    ws.freeze_panes = "A2"
    ws = xw.book["Definiciones"]
    ws.column_dimensions["A"].width = 160

pd.set_option("display.width", 250)
print(tab.to_string())
print(sens.to_string())
print(vol.to_string())
print(med.round(2).to_string())
print(ctrl_dir.to_string())
print("->", out)
