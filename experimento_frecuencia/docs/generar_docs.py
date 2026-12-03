"""Genera el PPT y el Word del experimento de frecuencia. Todas las cifras salen de resultados/informe/*.json
(los mismos datasets del informe publicado, que pasaron QA).

Uso: python docs/generar_docs.py [--render]   (--render exporta PNG con PowerPoint/Word para revision visual)
"""
import json
import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import doc_kit as K  # noqa: E402
from doc_kit import GOLD, LIGHT, MUTED, NAVY, SLATE, TEAL, c, plt  # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parents[1]
INF, OUT = RAIZ / "resultados" / "informe", RAIZ / "docs"
FUENTE = "Fuente: backtest de 16 FULL de producción (cortes 2025-08 a 2026-11) en dev_segmentacion_frecuencia. Experimento de frecuencia."
RED = "A23B2A"


def n(x, d=0):
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "\u2212")  # signo menos: no parte la linea


def pc(x, d=1):
    return n(100 * x, d) + " %"


def L(nombre):
    return pd.DataFrame(json.load(open(INF / f"{nombre}.json", encoding="utf-8"))["rows"])


pol = L("politicas").set_index("clave")
curva = L("curva_desactualizacion")
pers = L("persistencia")
comp = L("composicion_cambio").iloc[0]
codo = L("codo").set_index("k")["ruido_evitado_por_punto_error"]
reglas = L("reglas")
boca = L("por_boca")
bpol = L("por_boca_politicas").set_index("politica")
oro = L("calidad_oro_plus")
ubneg = L("calidad_ub_negativa")
ratio = L("calidad_ratio").iloc[0]
ajus = L("calidad_ajustes_enero")
alc = L("alcance").iloc[0]

P = lambda k: pol.loc[k]  # noqa: E731
hoy, rec, mens = P("Ap_ku6"), P("Ap_ku3"), P("B_k1")
c12 = curva.set_index("meses").loc[12]
oro_orig = oro[oro.corrida == "original"].set_index("corte")["oro_plus"]
oro_guarda = int(oro.loc[oro.corrida == "con guarda", "oro_plus"].iloc[0])
tot_aj = ajus[ajus.material == "Total"].iloc[0]
ks = [1, 2, 3, 4, 6, 9, 12]
ap = pd.DataFrame([P("B_k1") if k == 1 else P(f"Ap_ku{k}") for k in ks], index=ks)
b_ = boca.set_index("vs2")

# ================================================================== PPT
D = K.Deck(FUENTE)
s = D.title_slide("¿Cada cuánto actualizar la segmentación transaccional?",
                  "Backtest con la lógica de producción: 16 cortes mensuales y 60 políticas de actualización",
                  "Experimento de frecuencia · rama diego-frecuencia-actualizacion · datos 2025-08 a 2026-11 · 3 de diciembre de 2026")
D.notes(s, "Pedido de Alexis Sucasaca: determinar con datos cada cuánto conviene recalcular la segmentación de segmentacion_trax y justificar por qué.")

# 2 respuesta
s = D.content("Recalcular cada 3 meses en vez de cada 6 reduce a la mitad los clientes con segmento desactualizado",
              kicker="Respuesta corta")
cards = [(pc(rec.error_medio), "clientes con segmento desactualizado",
          f"Hoy: {pc(hoy.error_medio)}. Se reduce a la mitad."),
         (pc(rec.error_ub), "lo mismo, ponderado por UB",
          f"Hoy: {pc(hoy.error_ub)}. Los clientes de más valor también mejoran."),
         (pc(rec.ruido_3m), "costo: ruido a 3 meses",
          f"Hoy: {pc(hoy.ruido_3m)}. Cambios que se deshacen; mensual sería {pc(mens.ruido_3m)}."),
         (pc(rec.reclasificaciones_anio), "clientes reclasificados por año",
          f"Hoy: {pc(hoy.reclasificaciones_anio)}. Mensual sería {pc(mens.reclasificaciones_anio)}.")]
D.text(s, 0.6, 1.62, 12.1, 0.3, "Recalculando cada 3 meses (con incorporación mensual):", size=13, color=MUTED)
for i, (big, lab, sub) in enumerate(cards):
    D.stat(s, 0.6 + i * 3.08, 2.05, 2.85, 2.8, big, lab, sub, big_color=GOLD if i < 2 else NAVY)
D.box(s, 0.6, 5.15, 12.1, 1.15, fill="FBF3DC")
D.text(s, 0.9, 5.3, 11.5, 0.9, [[("Recomendación: ", {"bold": True}),
                                   ("mantener la incorporación mensual de clientes nuevos (NEXT_MONTH) y pasar el recálculo completo (FULL) de cada 6 a cada 3 meses. "
                                    "Recalcular cada mes sería perseguir ruido.", {})]], size=15)

# 3 como funciona hoy
s = D.content("Hoy: UB de 12 meses, recálculo completo cada 6 meses e incorporación mensual de nuevos", kicker="Contexto")
D.text(s, 0.6, 1.75, 6.4, 0.4, "Calendario de actualización", size=16, bold=True)
for row, (lab, fulls) in enumerate((("Hoy (cada 6 meses)", {0, 6}), ("Propuesta (cada 3 meses)", {0, 3, 6, 9}))):
    y = 2.4 + row * 1.5
    D.text(s, 0.6, y, 2.3, 0.6, lab, size=14, bold=True, anchor=K.MSO_ANCHOR.MIDDLE)
    for m in range(12):
        D.box(s, 2.95 + m * 0.34, y + 0.08, 0.29, 0.45, fill=GOLD if m in fulls else NAVY, rounded=False)
    D.text(s, 2.95, y + 0.65, 4.1, 0.4, f"{len(fulls)} FULL al año · los demás meses, NEXT_MONTH", size=12, color=MUTED)
D.box(s, 2.95, 5.45, 0.25, 0.25, fill=GOLD, rounded=False)
D.text(s, 3.3, 5.42, 1.5, 0.3, "FULL", size=12, color=MUTED)
D.box(s, 4.3, 5.45, 0.25, 0.25, fill=NAVY, rounded=False)
D.text(s, 4.65, 5.42, 2.2, 0.3, "NEXT_MONTH", size=12, color=MUTED)
D.bullets(s, 7.5, 1.8, 5.2, 4.8, [
    [("FULL: ", {"bold": True}), ("se reordena a todos los clientes por UB de 12 meses y se fijan umbrales nuevos (25/50/75 % de UB acumulada, por boca × SAP; Diamante en AS).", {})],
    [("NEXT_MONTH: ", {"bold": True}), ("con los umbrales congelados, solo se incorporan los clientes nuevos y los que salen de “Sin asignar”; al resto no se lo toca.", {})],
    [("La pregunta: ", {"bold": True}), ("¿cada cuántos meses conviene el FULL? Muy seguido publica cambios que no duran; muy espaciado deja segmentos viejos.", {})],
], size=15)

# 4 como medimos
s = D.content("Cómo lo medimos: se reprodujo un año y medio de producción y se simularon 60 políticas", kicker="Método")
pasos = [("16 FULL reales", f"Se corrió la segmentación de producción para cada mes de {alc.primer_corte} a {alc.ultimo_corte}, en un dataset aislado."),
         ("Un ideal por mes", "El FULL de cada mes es la segmentación “correcta” de ese mes."),
         ("60 políticas", "Se simuló qué habría publicado cada política (A, A′, B, C, D, D′ con k = 1 a 12 meses)."),
         ("3 métricas", "Error frente al ideal, ruido (cambios que se deshacen) y reclasificaciones por año.")]
for i, (t, d) in enumerate(pasos):
    x = 0.6 + i * 3.08
    D.circle_num(s, x, 1.85, 0.6, i + 1)
    D.text(s, x, 2.65, 2.85, 0.5, t, size=17, bold=True)
    D.text(s, x, 3.2, 2.85, 1.8, d, size=14, color=SLATE)
D.box(s, 0.6, 4.9, 12.1, 1.35, fill=LIGHT)
D.text(s, 0.85, 5.03, 11.6, 1.15, [[("Control: ", {"bold": True}), (
    f"la réplica en Python de la asignación con umbrales congelados reproduce el FULL de producción al {pc(alc.coincidencia_replica_min, 0)} en los 16 cortes. "
    f"Se evaluaron {n(alc.clientes_distintos)} clientes distintos. No se tocó ninguna tabla existente.", {})]], size=14)

# 5 politicas
s = D.content("Qué políticas se compararon", kicker="Método")
D.table(s, 0.6, 1.75, 12.1, [
    ["Política", "Qué hace", "Ejemplo"],
    ["A · umbrales fijos", "Los umbrales no se recalculan nunca; los clientes se reevalúan cada k meses", "Reevaluar cada 3 meses"],
    ["A′ · mensual + FULL cada k", "Proceso mensual de hoy (NEXT_MONTH) y recálculo completo cada k meses", "Hoy = A′ con k = 6"],
    ["B · FULL cada k", "Recálculo completo cada k meses, sin proceso mensual: los nuevos esperan", "FULL trimestral solo"],
    ["C · híbrida", "Clientes reevaluados cada kc meses y umbrales cada ku", "Clientes mensual, umbrales trimestral"],
    ["D / D′ · disparador", "FULL cuando la deriva supera un umbral τ (D′ con proceso mensual)", "τ = 6 %"],
], col_w=[3.0, 6.6, 2.5], size=14, row_h=0.62)
D.text(s, 0.6, 5.7, 12.1, 0.8, "k = 1, 2, 3, 4, 6, 9 y 12 meses; τ de 1 % a 20 %. Las comparaciones usan los arranques con al menos 12 meses de horizonte.",
       size=13, color=MUTED)

# 6 curva
s = D.content("La segmentación se desactualiza porque se mueven los clientes, no tanto los umbrales",
              kicker="Hallazgo 1 · por qué envejece")
cv = curva[curva.meses <= 12]
D.line(s, 0.6, 1.7, 7.8, 4.9, [str(m) for m in cv.meses],
       [("Cambio total", list(cv.cambio_total.round(4))), ("Solo por clientes", list(cv.cambio_por_clientes.round(4))),
        ("Solo por umbrales", list(cv.cambio_por_umbrales.round(4)))],
       colors=[NAVY, TEAL, GOLD], num_fmt="0%", widths=[2.75, 2.25, 2.25])
D.text(s, 0.6, 6.55, 7.8, 0.3, "Eje horizontal: meses transcurridos desde un FULL. % de clientes con segmento distinto.", size=11, color=MUTED)
for i, (big, lab) in enumerate(((pc(c12.cambio_total), "de los clientes cambia de segmento en 12 meses"),
                                (pc(c12.cambio_por_clientes), "cambia si solo se reevalúa a los clientes"),
                                (pc(c12.cambio_por_umbrales), "cambia si solo se recalculan los umbrales"))):
    y = 1.75 + i * 1.6
    D.box(s, 8.75, y, 3.95, 1.42, fill=LIGHT)
    D.text(s, 9.0, y + 0.15, 3.5, 0.6, big, size=28, bold=True, color=[NAVY, TEAL, GOLD][i], font=K.HEAD)
    D.text(s, 9.0, y + 0.8, 3.5, 0.6, lab, size=13)
D.notes(s, "Compara cada FULL con el de k meses después, promediando todos los pares de cortes. Lo que hay que capturar es el movimiento de los clientes: los umbrales resisten bien el tiempo.")

# 7 ruido
s = D.content("Una de cada cinco reclasificaciones mensuales se deshace al mes siguiente", kicker="Hallazgo 2 · el costo de actualizar seguido")
pv = pers[pers.meses_despues <= 6]
D.bar(s, 0.6, 1.7, 7.0, 4.9, [f"{m} {'mes' if m == 1 else 'meses'}" for m in pv.meses_despues],
      [("% que vuelve al segmento anterior", list(pv.pct_revierte.round(4)))], colors=[NAVY], fmt=pc, gap=70)
D.text(s, 0.6, 6.55, 7.0, 0.3, "Reclasificaciones mensuales entre segmentos asignados, según meses desde el cambio.", size=11, color=MUTED)
D.table(s, 8.0, 1.85, 4.7, [["Cada mes cambia de segmento", pc(comp.cambia)],
                            ["Salen de “Sin asignar” (mecánico)", pc(comp.incorporacion)],
                            ["Pasan a un segmento vecino", pc(comp.reclasif_un_nivel)],
                            ["Saltan dos niveles o más", pc(comp.reclasif_dos_o_mas, 2)]],
        col_w=[3.4, 1.3], size=13, row_h=0.5)
D.text(s, 8.0, 4.15, 4.7, 2.3, ["Los cambios ocurren en el borde entre segmentos, donde la ventana móvil de 12 meses hace oscilar a los clientes.",
                                "Actualizar cada mes publicaría cambios que no duran."], size=13, color=MUTED)

# 8 trade-off
s = D.content("Hasta 3–4 meses, cada punto de error que se acepta elimina varios de ruido", kicker="Hallazgo 3 · el punto de equilibrio")
labs = [("1" if k == 1 else str(k)) + (" (hoy)" if k == 6 else "") + (" ★" if k == 3 else "") for k in ks]
D.line(s, 0.6, 1.7, 7.8, 4.9, labs, [("Error (desactualizados)", list(ap.error_medio.round(4))),
                                     ("Ruido a 3 meses", list(ap.ruido_3m.round(4)))],
       colors=[NAVY, RED], num_fmt="0%", widths=[2.75, 2.75])
D.text(s, 0.6, 6.55, 7.8, 0.3, "Eje horizontal: meses entre recálculos completos, con incorporación mensual (A′). ★ = recomendado.", size=11, color=MUTED)
D.table(s, 8.75, 1.85, 3.95, [["Alargar el intervalo", "Ruido evitado por punto de error"]] +
        [[f"{a} → {b} meses", n(codo.loc[b], 1)] for a, b in ((1, 2), (2, 3), (3, 4), (4, 6), (6, 9))],
        col_w=[2.0, 1.95], size=13, row_h=0.5, highlight_rows=(2,))
D.text(s, 8.75, 5.05, 3.95, 1.4, "Pasado k = 4, cada punto de error compra menos de un punto de ruido. Hoy (6 meses) ya está pasado ese punto.",
       size=13, color=MUTED)

# 9 metodos
s = D.content("Con la misma frecuencia, la incorporación mensual con recálculo trimestral domina", kicker="Hallazgo 4 · comparación de métodos")
filas = [("A′ · mensual + FULL cada 3 (recomendado)", "Ap_ku3"), ("A′ · mensual + FULL cada 6 (hoy)", "Ap_ku6"),
         ("B · FULL cada 3, sin mensual", "B_k3"), ("A · umbrales fijos, clientes cada 3", "A_kc3"),
         ("C · clientes cada mes, umbrales cada 3", "C_kc1_ku3"), ("D′ · disparador τ = 6 %", "Dp_tau0060_err"),
         ("Recalcular todo cada mes", "B_k1"), ("A′ sin FULL nunca (referencia)", "Ap_kununca")]
rows = [["Política", "Error", "Error por UB", "Reclasif./año", "Ruido 3m", "FULL/año"]]
for lab, k in filas:
    r = P(k)
    rows.append([lab, pc(r.error_medio), pc(r.error_ub), pc(r.reclasificaciones_anio), pc(r.ruido_3m), n(r.recalculos_umbral_anio, 1)])
D.table(s, 0.6, 1.75, 12.1, rows, col_w=[4.9, 1.4, 1.5, 1.6, 1.4, 1.3], size=13, row_h=0.47, highlight_rows=(1,))
D.text(s, 0.6, 6.1, 12.1, 0.6, f"C baja el error pero reclasifica al {pc(P('C_kc1_ku3').reclasificaciones_anio, 0)} de los clientes al año, con {pc(P('C_kc1_ku3').ruido_3m, 0)} de ruido. D′ con τ = 6 % recalcula justo cada 3 meses: da lo mismo que el calendario.",
       size=13, color=MUTED)

# 10 reglas
s = D.content("Tres reglas de decisión distintas apuntan a 3–4 meses", kicker="Hallazgo 5 · cómo se elige el óptimo")
rows = [["Regla", "Criterio", "Error medido en", "Meses óptimos"]]
for _, r in reglas.iterrows():
    rows.append([r.regla, r.criterio.replace("<=", "≤").replace(">=", "≥").replace("5%", "5 %"),
                 "clientes" if r.metrica == "clientes" else "UB", str(r.k)])
D.table(s, 0.6, 1.75, 8.3, rows, col_w=[2.0, 4.3, 1.1, 0.9], size=12, row_h=0.5,
        cell_fill=lambda i, j: "FBF3DC" if j == 3 and rows[i][3] in ("3", "4") else None)
D.bullets(s, 9.3, 1.8, 3.4, 4.8, [
    "El criterio no se fijó de antemano: se probaron tres reglas para ver si coincidían.",
    "Todas caen entre 2 y 4 meses; casi todas en 3 o 4.",
    "Ponderar por UB empuja a 3: es la opción robusta.",
], size=14)
D.text(s, 0.6, 5.95, 8.3, 0.6, "Reclasificaciones ruidosas = reclasificaciones por cliente al año × % que se revierte en 3 meses.", size=12, color=MUTED)

# 11 bocas
s = D.content("Golosinera y Lavandería se desactualizan casi el doble de rápido, y no es ruido", kicker="Hallazgo 6 · por boca")
bo = boca.sort_values("error_a_3_meses", ascending=False)
D.bar(s, 0.6, 1.7, 7.0, 4.9, list(bo.boca), [("Error 3 meses después de un FULL", list(bo.error_a_3_meses.round(4)))],
      colors=[NAVY], fmt=pc, gap=60)
D.text(s, 0.6, 6.55, 7.0, 0.3, "% de clientes con segmento distinto 3 meses después de un recálculo completo.", size=11, color=MUTED)
D.table(s, 8.0, 1.85, 4.7, [["", "Golosinera", "Lavandería"],
                            ["Se revierte en 3 meses", pc(b_.loc["GO", "revierte_3m"]), pc(b_.loc["LV", "revierte_3m"])],
                            ["Error · todas cada 3", pc(b_.loc["GO", "error_aprima_k3"]), pc(b_.loc["LV", "error_aprima_k3"])],
                            ["Error · GO y LV cada 2", pc(b_.loc["GO", "error_aprima_k3_golv2"]), pc(b_.loc["LV", "error_aprima_k3_golv2"])]],
        col_w=[2.2, 1.25, 1.25], size=13, row_h=0.5, highlight_rows=(3,))
D.text(s, 8.0, 4.15, 4.7, 2.3, [f"Se revierten como las demás bocas (Bodega {pc(b_.loc['BO', 'revierte_3m'])}): el cambio extra es real.",
                                "Recalcular solo esas dos cada 2 meses baja su error sin tocar al resto."], size=13, color=MUTED)

# 12 calidad oro+
s = D.content("Hallazgo de calidad: un ratio contable mal formado reclasificó a miles de clientes", kicker="Calidad de datos")
D.line(s, 0.6, 1.7, 7.6, 4.9, list(oro_orig.index), [("Clientes Oro+ por corte", [int(v) for v in oro_orig.values])],
       colors=[RED], num_fmt=K.MILES, legend=False)
D.text(s, 0.6, 6.55, 7.6, 0.3, "Clientes en Oro+ en cada FULL, sin la guarda.", size=11, color=MUTED)
D.bullets(s, 8.6, 1.8, 4.1, 4.9, [
    [("Corte 2026-07: ", {"bold": True}), (f"Oro+ saltó a {n(oro_orig.loc['2026-07'])}, frente a {n(oro_orig.loc['2026-06'])} el mes anterior.", {})],
    [("Causa: ", {"bold": True}), (f"familia B91 de un DEX de Cusco con venta de S/ {n(ratio.vb, 2)} y utilidad de S/ {n(ratio.ubr, 2)}: ratio {n(ratio.r_ub_aj)}.", {})],
    "Pasa todos los filtros del paso 01, vuelve negativa la UB del grupo y empuja a sus clientes a Oro+.",
    [("Con guarda |ratio| ≤ 1.000: ", {"bold": True}), (f"vuelve a {n(oro_guarda)}. En los demás cortes no excluye nada.", {})],
], size=14)

# 13 kpi 2026
s = D.content("Otros hallazgos del KPI 2026: UB negativa frecuente y ajustes atípicos en enero", kicker="Calidad de datos")
rows = [["Mes", "SKU", "Con UB negativa", "%"]] + [[r.mes, n(r.skus), n(r.skus_ub_negativa), pc(r.pct_skus_ub_negativa, 0)]
                                                   for r in ubneg.itertuples()]
D.table(s, 0.6, 1.75, 5.6, rows, col_w=[1.4, 1.2, 1.8, 1.2], size=12, row_h=0.4)
D.bullets(s, 6.7, 1.8, 6.0, 4.9, [
    f"Cada mes entre {pc(ubneg.pct_skus_ub_negativa.min(), 0)} y {pc(ubneg.pct_skus_ub_negativa.max(), 0)} de los SKU cierran con UB negativa (canal DEX, PEN, D1).",
    [("Enero 2026: ", {"bold": True}), (f"cuatro materiales sin maestro (familias B70 y B71) cargaron S/ {n(tot_aj.ub_enero / 1e6, 1)} MM de UB neta con solo S/ {n(tot_aj.venta_enero)} de venta.", {})],
    f"El resto del año esos materiales suman unos S/ {n(tot_aj.ub_mensual_feb_oct)} de UB al mes.",
    [("No afecta la segmentación: ", {"bold": True}), (f"esa UB quedó en {int(tot_aj.codigos)} códigos de cliente y ninguno es SAP de DEX de la segmentación. Sí distorsiona cualquier lectura de rentabilidad del canal.", {})],
], size=14)

# 14 recomendacion
s = D.content("Recomendación", kicker="Cierre")
bloques = [("Mantener", ["Proceso mensual NEXT_MONTH: incorpora nuevos y a los que salen de “Sin asignar”."]),
           ("Cambiar", [f"FULL de cada 6 a cada 3 meses: error {pc(hoy.error_medio)} → {pc(rec.error_medio)}.",
                        f"Costo: ruido {pc(hoy.ruido_3m)} → {pc(rec.ruido_3m)}."]),
           ("Opcional", ["Golosinera y Lavandería cada 2 meses."]),
           ("Corregir", ["Guarda |ratio| ≤ 1.000 en el paso 01 antes de cualquier recálculo."])]
for i, (t, items) in enumerate(bloques):
    x = 0.6 + i * 3.08
    D.box(s, x, 1.8, 2.85, 3.0, fill=LIGHT)
    D.circle_num(s, x + 0.25, 2.05, 0.55, i + 1, fill=GOLD if i == 1 else NAVY)
    D.text(s, x + 0.95, 2.12, 1.8, 0.5, t, size=18, bold=True)
    D.bullets(s, x + 0.25, 2.85, 2.4, 2.4, items, size=14)
D.text(s, 0.6, 5.15, 12.1, 0.7, "Decisión de Alexis: frecuencia del FULL, si aplicar la opción por boca y si llevar la guarda de ratios a producción.",
       size=14, color=MUTED)

# 15 supuestos
s = D.content("Anexo: supuestos y alcance", kicker="Anexo")
D.bullets(s, 0.6, 1.7, 12.1, 5.2, [
    [("Ideal de referencia: ", {"bold": True}), ("el FULL de cada mes, no la segmentación oficial. Los nuevos que una política aún no segmentó cuentan como “Sin asignar”.", {})],
    [("Ruido: ", {"bold": True}), ("una reclasificación publicada es ruido si, 3 meses después, el ideal devolvió al cliente a su segmento anterior.", {})],
    [("Nodos: ", {"bold": True}), ("sin unificación de nodos (la tabla solo tiene 2026-10, con 26 registros).", {})],
    [("Activos: ", {"bold": True}), ("el filtro usa el estado actual del cliente, lo que excluye en cortes pasados a clientes hoy inactivos (sesgo de supervivencia).", {})],
    [("Cambio de boca: ", {"bold": True}), ("en A′ se aproxima como “cambió su grupo vs2”.", {})],
    [("GO/LV cada 2 meses: ", {"bold": True}), ("aproximación para Lavandería, que comparte Diamante con Panadería y Gastronomía.", {})],
    [("Guarda de ratios: ", {"bold": True}), ("el paso 01 del experimento descarta |ratio| > 1.000; solo excluye la combinación del corte 2026-07.", {})],
], size=14, gap=6)

# 16 archivos
s = D.content("Anexo: datos, costo y archivos", kicker="Anexo")
D.table(s, 0.6, 1.75, 12.1, [
    ["Paso", "Qué hace"],
    ["paso0_preagregar.py", "Pre-agrega KPI y sell-out una sola vez en el dataset del experimento"],
    ["paso1_correr_fulls.py", "Corre el FULL de producción para los 16 cortes (con la guarda de ratios)"],
    ["paso2_descargar.py", "Descarga resúmenes, umbrales e ideal a datos/"],
    ["paso3_simular.py + simulador.py", "Simula las 60 políticas y calcula error, ruido y reclasificaciones"],
    ["paso4_por_boca.py", "Variante con Golosinera y Lavandería cada 2 meses"],
    ["paso5_datos_informe.py", "Arma los datasets del informe (resultados/informe/*.json)"],
], col_w=[3.6, 8.5], size=13, row_h=0.47)
D.bullets(s, 0.6, 5.3, 12.1, 1.4, [
    "Dataset aislado: acpe-dev-uc-sandbox-aa.dev_segmentacion_frecuencia. Costo ≈ 140 GB. No se tocó ninguna tabla existente.",
    "Informe interactivo: https://claude.ai/artifact/6V78KjRTn4XiXadXvPSSvF · Excel de SKU con UB negativa: hallazgos/ub_negativa_sku_2026.xlsx.",
], size=13)
D.save(OUT / "Frecuencia_presentacion.pptx")

# ================================================================== WORD
K.mpl_style()
W_ = K.Doc("¿Cada cuánto actualizar la segmentación transaccional?",
           "Experimento de frecuencia de actualización de segmentacion_trax: método, resultados y recomendación",
           "Rama diego-frecuencia-actualizacion · cortes 2025-08 a 2026-11 · documento generado el 3 de diciembre de 2026")

W_.h1("1. Resumen")
W_.callout("La respuesta", [
    [("Recomendación: ", {"bold": True}), ("mantener la incorporación mensual (NEXT_MONTH) y pasar el recálculo completo (FULL) de cada 6 a cada 3 meses.", {})],
    [("Qué gana: ", {"bold": True}), (f"los clientes con segmento desactualizado bajan de {pc(hoy.error_medio)} a {pc(rec.error_medio)} ({pc(hoy.error_ub)} a {pc(rec.error_ub)} ponderado por UB).", {})],
    [("Qué cuesta: ", {"bold": True}), (f"el ruido a 3 meses sube de {pc(hoy.ruido_3m)} a {pc(rec.ruido_3m)} y los reclasificados por año de {pc(hoy.reclasificaciones_anio)} a {pc(rec.reclasificaciones_anio)}. Recalcular cada mes llevaría el ruido a {pc(mens.ruido_3m)}.", {})],
    [("Opcional: ", {"bold": True}), ("Golosinera y Lavandería cada 2 meses. Y agregar al paso 01 una guarda de ratios extremos.", {})],
])
W_.p("El documento explica qué se preguntó, cómo se armó el experimento, qué salió y por qué la respuesta es 3 meses. Está pensado para entender el trabajo completo sin leer el código.")

W_.h1("2. Contexto: cómo se actualiza hoy la segmentación")
W_.bullets([
    [("FULL (recálculo completo). ", {"bold": True}), ("Se ordena a todos los clientes por su UB ajustada de 12 meses dentro de cada boca × SAP y se corta en 25/50/75 % de la UB acumulada (Oro+, Oro, Plata, Bronce). En AS (Gastronomía, Panadería, Lavandería) el top 10 % por SAP es Diamante. Los mínimos de cada segmento quedan como umbrales.", {})],
    [("NEXT_MONTH (proceso mensual). ", {"bold": True}), ("Con los umbrales del último FULL congelados, solo se incorporan los clientes nuevos y los que salen de “Sin asignar” (clientes con 3 meses o menos de compra). Al resto no se lo toca.", {})],
    [("Práctica actual (dicha por el usuario). ", {"bold": True}), ("UB anual, FULL cada 6 meses y NEXT_MONTH los demás meses. En el experimento es la política A′ con k = 6.", {})],
])
W_.p("La tensión es clara: un FULL muy frecuente publica cambios que luego se deshacen y obliga a reclasificar clientes seguido; uno muy espaciado deja a muchos clientes en un segmento que ya no les corresponde.")

W_.h1("3. Diseño del experimento")
W_.h2("3.1 Datos")
W_.p(f"Se corrió la segmentación FULL de producción (los mismos SQL, parámetros y compuertas) para cada mes de {alc.primer_corte} a {alc.ultimo_corte}: {int(alc.cortes)} cortes. Se hizo en un dataset aislado del sandbox (dev_segmentacion_frecuencia), sin tocar tablas existentes, con un costo de unos 140 GB. El primer corte posible lo fija el histórico de bocas (cr_cliente_dex_historico empieza en 2025-07). En total hay {n(alc.clientes_distintos)} clientes distintos; el último corte tiene {n(alc.clientes_ultimo_corte)}.")
W_.h2("3.2 La referencia ideal")
W_.p("El FULL de cada mes se toma como la segmentación “correcta” de ese mes. Para cada política se reconstruye qué segmento habría publicado mes a mes y se compara con el ideal.")
W_.h2("3.3 Políticas simuladas")
W_.table([["Política", "Qué hace"],
          ["A · umbrales fijos", "Los umbrales del primer FULL no se recalculan; los clientes se reevalúan cada k meses"],
          ["A′ · mensual + FULL cada k", "El proceso mensual de hoy más un recálculo completo cada k meses (hoy: k = 6)"],
          ["B · FULL cada k", "Recálculo completo cada k meses sin proceso mensual: los nuevos esperan al siguiente FULL"],
          ["C · híbrida", "Clientes reevaluados cada kc meses (REASSIGN) y umbrales recalculados cada ku"],
          ["D · disparador", "FULL solo cuando la deriva frente al ideal supera un umbral τ"],
          ["D′ · mensual + disparador", "Igual que D, con el proceso mensual de incorporación"]],
         widths_cm=[4.6, 11.8], caption="Tabla 1. Políticas. Se probaron k = 1, 2, 3, 4, 6, 9 y 12 meses y τ de 1 % a 20 %: 60 políticas en total.")
W_.h2("3.4 Métricas")
W_.bullets([
    [("Error: ", {"bold": True}), ("% de clientes cuyo segmento publicado difiere del ideal de ese mes (promedio mensual en horizontes de 12 a 15 meses). Los nuevos que la política aún no segmentó cuentan como “Sin asignar”. También se mide ponderado por UB.", {})],
    [("Ruido a 3 meses: ", {"bold": True}), ("% de las reclasificaciones publicadas que el ideal deshace dentro de 3 meses (el cliente vuelve a su segmento anterior).", {})],
    [("Reclasificados por año: ", {"bold": True}), ("% de clientes que cambian de segmento asignado en un año.", {})],
])
W_.h2("3.5 Control de calidad")
W_.p(f"La reasignación con umbrales congelados (la lógica de REASSIGN y NEXT_MONTH) se replicó en Python. Aplicada con los umbrales de su propio corte reproduce el FULL de producción con una coincidencia mínima de {pc(alc.coincidencia_replica_min, 0)} en los 16 cortes.")

W_.h1("4. Resultados")
W_.h2("4.1 Por qué se desactualiza: se mueven los clientes, no los umbrales")
W_.p(f"Comparando cada FULL con el de 12 meses después, el {pc(c12.cambio_total)} de los clientes cambió de segmento. Si se mantienen los umbrales y solo se reevalúa a los clientes, cambia el {pc(c12.cambio_por_clientes)}; si se mantienen los clientes y solo se recalculan los umbrales, apenas el {pc(c12.cambio_por_umbrales)}. Los umbrales resisten bien el paso del tiempo: lo que hay que capturar es el movimiento de los clientes.")
fig, ax = plt.subplots(figsize=(7.5, 3.1))
for col, lab, colr in (("cambio_total", "Cambio total", NAVY), ("cambio_por_clientes", "Solo por clientes", TEAL),
                       ("cambio_por_umbrales", "Solo por umbrales", GOLD)):
    ax.plot(cv.meses, cv[col], marker="o", ms=4, lw=2, color=c(colr), label=lab)
ax.yaxis.set_major_formatter(lambda v, _: pc(v, 0))
ax.set_xlabel("Meses desde un FULL")
ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
ax.set_title("% de clientes con segmento distinto", pad=26)
W_.figure(fig, 16, "Figura 1. Curva de desactualización (promedio de todos los pares de cortes). La curva congela toda la segmentación, sin proceso mensual; por eso el error de las políticas es menor.")

W_.h2("4.2 El costo de actualizar seguido: ruido")
W_.p(f"Cada mes cambia de segmento el {pc(comp.cambia)} de los clientes. De eso, {pc(comp.incorporacion)} son clientes que salen de “Sin asignar” al cumplir 4 meses con compra (un flujo mecánico que el proceso mensual ya resuelve) y {pc(comp.reclasif_un_nivel)} son reclasificaciones a un segmento vecino; los saltos de dos niveles o más son apenas {pc(comp.reclasif_dos_o_mas, 2)}.")
W_.p(f"Esas reclasificaciones ocurren en el borde entre segmentos, donde la ventana móvil de 12 meses hace oscilar a los clientes: el {pc(pers.pct_revierte.iloc[0])} vuelve a su segmento anterior al mes siguiente y el {pc(pers.pct_revierte.iloc[2])} dentro de 3 meses. Después la reversión crece despacio: es el movimiento normal de cualquier cliente.")
W_.table([["Meses después del cambio"] + [str(m) for m in pv.meses_despues],
          ["% que vuelve al segmento anterior"] + [pc(v) for v in pv.pct_revierte]],
         widths_cm=[5.2] + [1.85] * 6, caption="Tabla 2. Persistencia de las reclasificaciones mensuales.")

W_.h2("4.3 El punto de equilibrio entre error y ruido")
W_.p("Con incorporación mensual y FULL cada k meses (A′), el error crece de forma casi lineal con k mientras el ruido cae rápido al principio y luego se aplana.")
fig, ax = plt.subplots(figsize=(7.5, 3.1))
ax.axvspan(1.7, 3.3, color=c("FBF3DC"), zorder=0)   # k = 3 y 4 (posiciones 2 y 3)
ax.plot(range(len(ks)), ap.error_medio, marker="o", lw=2, color=c(NAVY), label="Error (desactualizados)")
ax.plot(range(len(ks)), ap.ruido_3m, marker="o", lw=2, color=c(RED), label="Ruido a 3 meses")
ax.axvline(4, color=c(MUTED), ls="--", lw=1)
ax.text(4.05, 0.215, "hoy", color=c(MUTED), fontsize=9)
ax.set_xticks(range(len(ks)), [str(k) for k in ks])
ax.set_xlabel("Meses entre recálculos completos (A′)")
ax.yaxis.set_major_formatter(lambda v, _: pc(v, 0))
ax.legend(ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
ax.set_title("Error y ruido según la frecuencia del FULL", pad=26)
W_.figure(fig, 16, "Figura 2. Banda: zona recomendada (3–4 meses). Línea punteada: práctica actual (6 meses).")
W_.table([["k (meses)"] + [str(k) for k in ks],
          ["Error"] + [pc(v) for v in ap.error_medio],
          ["Error por UB"] + [pc(v) for v in ap.error_ub],
          ["Ruido a 3 meses"] + [pc(v) for v in ap.ruido_3m],
          ["Reclasificados por año"] + [pc(v) for v in ap.reclasificaciones_anio]],
         widths_cm=[4.3] + [1.73] * 7, caption="Tabla 3. Familia A′ (k = 1 equivale a recalcular todo cada mes).")
W_.p(f"Pasar de 2 a 3 meses evita {n(codo.loc[3], 1)} puntos de ruido por cada punto de error que se agrega; de 3 a 4 meses, {n(codo.loc[4], 1)}; de 4 a 6 meses, solo {n(codo.loc[6], 1)}. Desde ahí, alargar el intervalo cuesta más error del que ahorra en ruido: la práctica actual ya está pasado ese punto.")

W_.h2("4.4 Comparación de métodos")
W_.table(rows_m := [["Política", "Error", "Error por UB", "Reclasif./año", "Ruido 3m", "FULL/año"]] +
         [[lab, pc(P(k).error_medio), pc(P(k).error_ub), pc(P(k).reclasificaciones_anio), pc(P(k).ruido_3m),
           n(P(k).recalculos_umbral_anio, 1)] for lab, k in filas],
         widths_cm=[6.0, 1.9, 2.1, 2.2, 2.0, 2.2], highlight_rows=(1,), caption="Tabla 4. Políticas representativas.")
W_.p(f"Con la misma frecuencia de 3 meses, incorporar mensualmente (A′) deja {pc(P('Ap_ku3').error_medio)} de error, frente a {pc(P('B_k3').error_medio)} si se recalcula todo pero los nuevos esperan (B) y {pc(P('A_kc3').error_medio)} si los umbrales nunca se recalculan (A). Reevaluar a todos cada mes con umbrales trimestrales (C) baja el error a {pc(P('C_kc1_ku3').error_medio)}, pero reclasifica al {pc(P('C_kc1_ku3').reclasificaciones_anio, 0)} de los clientes al año con {pc(P('C_kc1_ku3').ruido_3m, 0)} de ruido. El disparador (D′) no mejora al calendario: la deriva crece tan regular que, con τ = 6 %, recalcula justo cada 3 meses y da el mismo resultado.")

W_.h2("4.5 Reglas de decisión")
W_.p("El criterio de óptimo no se fijó de antemano: se aplicaron tres reglas sobre la familia A′, cada una con el error medido por clientes y ponderado por UB, para ver si coincidían.")
W_.table([["Regla", "Criterio", "Error medido en", "Meses óptimos"]] +
         [[r.regla, r.criterio.replace("<=", "≤").replace(">=", "≥").replace("5%", "5 %"), "clientes" if r.metrica == "clientes" else "UB", str(r.k)]
          for r in reglas.itertuples()],
         widths_cm=[3.4, 8.0, 2.6, 2.4], caption="Tabla 5. Reclasificaciones ruidosas = reclasificaciones por cliente al año × % que se revierte en 3 meses.")
W_.p("Todas las variantes caen entre 2 y 4 meses, y casi todas en 3 o 4; solo la pérdida combinada con peso 1 ponderada por UB da 2. Ponderar por UB empuja a 3, que es la opción robusta.")

W_.h2("4.6 Por boca")
W_.table([["Boca", "Clientes (prom.)", "Reclasif. mensual", "Se revierte en 3m", "Error a 3 meses", "Error A′ k=3", "Error con GO/LV cada 2"]] +
         [[r.boca, n(r.clientes_prom), pc(r.reclasif_mensual), pc(r.revierte_3m), pc(r.error_a_3_meses), pc(r.error_aprima_k3), pc(r.error_aprima_k3_golv2)]
          for r in bo.itertuples()],
         widths_cm=[3.2, 2.2, 2.2, 2.2, 2.2, 2.0, 2.4], caption="Tabla 6. Error a 3 meses = % de clientes con segmento distinto 3 meses después de un FULL.")
W_.p(f"Tres meses después de un recálculo, Golosinera tiene {pc(b_.loc['GO', 'error_a_3_meses'])} de clientes desactualizados y Lavandería {pc(b_.loc['LV', 'error_a_3_meses'])}, frente a {pc(b_.loc['BO', 'error_a_3_meses'])} en Bodega. Sus reclasificaciones se revierten en la misma proporción que las demás, así que el cambio extra es real. Recalcular solo esas dos bocas cada 2 meses baja su error promedio de {pc(b_.loc['GO', 'error_aprima_k3'])} a {pc(b_.loc['GO', 'error_aprima_k3_golv2'])} en Golosinera y de {pc(b_.loc['LV', 'error_aprima_k3'])} a {pc(b_.loc['LV', 'error_aprima_k3_golv2'])} en Lavandería.")

W_.h1("5. Hallazgos de calidad de datos")
W_.h2("5.1 Un ratio mal formado reclasificó a miles de clientes")
W_.p(f"En el corte 2026-07 los clientes Oro+ saltaron a {n(oro_orig.loc['2026-07'])}, frente a {n(oro_orig.loc['2026-06'])} el mes anterior. La causa: en la ventana de ese corte, la familia B91 (Amaras Amor de Verano, categoría Productos para Peinar) de un DEX de Cusco acumuló una venta de S/ {n(ratio.vb, 2)} y una utilidad de S/ {n(ratio.ubr, 2)}. Su ratio de utilidad, {n(ratio.r_ub_aj)}, pasa todos los filtros del paso 01, vuelve negativa la UB de todo el grupo de ese DEX y empuja a sus clientes a Oro+. Con una guarda de |ratio| ≤ 1.000 el corte vuelve a {n(oro_guarda)} clientes Oro+; en los demás cortes esa guarda no excluye nada.")
fig, ax = plt.subplots(figsize=(7.5, 2.8))
ax.plot(list(oro_orig.index), oro_orig.values, marker="o", ms=4, lw=2, color=c(RED))
ax.scatter(["2026-07"], [oro_guarda], color=c(TEAL), zorder=3, label="2026-07 con guarda")
ax.yaxis.set_major_formatter(lambda v, _: n(v))
ax.legend(loc="upper left")
plt.xticks(rotation=45, fontsize=8)
ax.set_title("Clientes Oro+ por corte")
W_.figure(fig, 16, "Figura 3. El salto de 2026-07 desaparece con la guarda de ratios.")
W_.h2("5.2 Otros hallazgos del KPI 2026")
W_.p(f"En el canal DEX (PEN, grupo de precio D1), cada mes entre {pc(ubneg.pct_skus_ub_negativa.min(), 0)} y {pc(ubneg.pct_skus_ub_negativa.max(), 0)} de los SKU cierran con UB negativa.")
W_.table([["Mes", "SKU con movimiento", "SKU con UB negativa", "% de SKU", "UB negativa (S/)"]] +
         [[r.mes, n(r.skus), n(r.skus_ub_negativa), pc(r.pct_skus_ub_negativa), n(r.ub_negativa)] for r in ubneg.itertuples()],
         widths_cm=[2.4, 3.4, 3.6, 2.6, 4.4], caption="Tabla 7. SKU con UB negativa por mes (detalle en hallazgos/ub_negativa_sku_2026.xlsx).")
W_.p(f"En enero, cuatro materiales sin maestro (familias B70 y B71) cargaron S/ {n(tot_aj.ub_enero)} de UB neta con solo S/ {n(tot_aj.venta_enero)} de venta; el resto del año esos mismos materiales suman unos S/ {n(tot_aj.ub_mensual_feb_oct)} de UB al mes. Esa UB quedó en {int(tot_aj.codigos)} códigos de cliente y ninguno es SAP de DEX de la segmentación: no la afecta, porque no cruza con el sell-out, pero distorsiona cualquier lectura de rentabilidad del canal DEX.")
W_.table([["Material", "Familia", "Venta enero (S/)", "UB enero (S/)", "UB mensual feb–oct (S/)"]] +
         [[r.material, r.familia, n(r.venta_enero), n(r.ub_enero), n(r.ub_mensual_feb_oct)] for r in ajus.itertuples()],
         widths_cm=[2.6, 2.4, 3.4, 4.2, 3.8], bold_last=True, caption="Tabla 8. Ajustes de enero de 2026.")

W_.h1("6. Recomendación")
W_.bullets([
    [("Mantener ", {"bold": True}), ("el proceso mensual NEXT_MONTH: incorpora nuevos y a los que salen de “Sin asignar” sin reclasificar al resto.", {})],
    [("Pasar el FULL de cada 6 a cada 3 meses. ", {"bold": True}), (f"Error {pc(hoy.error_medio)} → {pc(rec.error_medio)} ({pc(hoy.error_ub)} → {pc(rec.error_ub)} por UB). Costo: ruido {pc(hoy.ruido_3m)} → {pc(rec.ruido_3m)} y reclasificados por año {pc(hoy.reclasificaciones_anio)} → {pc(rec.reclasificaciones_anio)}.", {})],
    [("Opcional: ", {"bold": True}), ("Golosinera y Lavandería cada 2 meses.", {})],
    [("Agregar la guarda |ratio| ≤ 1.000 al paso 01 ", {"bold": True}), ("antes de cualquier recálculo.", {})],
], numbered=True)

W_.h1("7. Supuestos y limitaciones")
W_.bullets([
    "El ideal es el FULL de cada mes, no la segmentación oficial publicada.",
    "Sin unificación de nodos: la tabla de nodos solo tiene el periodo 2026-10 (26 registros).",
    "El filtro de clientes activos usa el estado actual, lo que excluye en cortes pasados a clientes hoy inactivos (sesgo de supervivencia). No cambia la comparación: todas las políticas se evalúan sobre la misma población.",
    "En A′ la reevaluación por cambio de boca se aproxima como “cambió su grupo vs2”.",
    "Recalcular solo Golosinera y Lavandería es una aproximación para Lavandería, que comparte el cálculo de Diamante con Panadería y Gastronomía.",
    "Con 16 cortes, los intervalos largos (9 y 12 meses) se evalúan con menos arranques.",
])

W_.h1("8. Glosario")
W_.table([["Término", "Significado"],
          ["FULL", "Recálculo completo: se reordenan todos los clientes y se fijan umbrales nuevos"],
          ["NEXT_MONTH", "Proceso mensual: incorpora nuevos y a los que salen de “Sin asignar” con umbrales congelados"],
          ["REASSIGN", "Reasigna a todos los clientes con umbrales congelados"],
          ["UB ajustada", "Utilidad bruta del cliente calculada con los ratios de KPI por familia y categoría"],
          ["Boca (vs2)", "BO Bodega, GO Golosinera, PM Puesto de mercado, GA Gastronomía, PA Panadería, LV Lavandería"],
          ["Error", "% de clientes con segmento publicado distinto del ideal del mes"],
          ["Ruido a 3 meses", "% de reclasificaciones que el ideal deshace dentro de 3 meses"],
          ["k", "Meses entre actualizaciones"], ["τ", "Umbral de deriva que dispara un FULL (políticas D y D′)"]],
         widths_cm=[3.4, 13.0])

W_.h1("9. Cómo reproducirlo")
W_.bullets(["paso0_preagregar.py: pre-agrega KPI y sell-out una sola vez.",
            "paso1_correr_fulls.py: corre los 16 FULL en dev_segmentacion_frecuencia.",
            "paso2_descargar.py: descarga resúmenes, umbrales e ideal a datos/.",
            "paso3_simular.py y simulador.py: simulan las 60 políticas.",
            "paso4_por_boca.py: variante por boca.",
            "paso5_datos_informe.py: datasets del informe; docs/generar_docs.py: este documento y la presentación."])
W_.save(OUT / "Frecuencia_documento.docx")
print("ok", {k: round(float(v), 4) for k, v in (("hoy", hoy.error_medio), ("rec", rec.error_medio))})

if "--render" in sys.argv:
    print("paginas word:", K.render(OUT / "Frecuencia_presentacion.pptx", OUT / "Frecuencia_documento.docx", OUT / "_render"))
