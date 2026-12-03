"""Genera el PPT y el Word del analisis AS con UB de 4 meses. Todas las cifras salen de resultados/ y datos/.

Uso: python docs/generar_docs.py [--render]   (--render exporta PNG con PowerPoint/Word para revision visual)
"""
import pathlib
import sys

import db_dtypes  # noqa: F401
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import doc_kit as K  # noqa: E402
from doc_kit import GOLD, LIGHT, MUTED, NAVY, SLATE, TEAL, WHITE, c, plt  # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parents[1]
RES, DAT, OUT = RAIZ / "resultados", RAIZ / "datos", RAIZ / "docs"
BOCAS = {"GA": "Gastronomía", "PA": "Panadería", "LV": "Lavandería"}
ORDEN = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Por definir"]
COLS4 = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Sin umbral"]
TOTAL_AS = 55_637
SIN_COMPRA_2026 = 8_453
FUENTE = "Fuente: base del pipeline (corte 2026-11, guarda de ratios) y cr_segmentacion 2026-10. Análisis AS con UB de 4 meses."


def n(x, d=0):
    """Formato peruano: 12.345,6"""
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def pc(x, d=1):
    return n(100 * x, d) + "\u00a0%"


# ------------------------------------------------------------------ datos
u = pd.read_csv(RES / "clientes_min2.csv")
u["boca_nom"] = u["boca"].map(BOCAS)
cs = u[u.grupo_actual == "Hoy con segmento"]
pdf_ = u[u.grupo_actual == "Hoy Por definir"]
cam = cs[cs.dir_vs_oficial != "Se mantiene"]
sube, baja, sinu = (cs[cs.dir_vs_oficial == d] for d in ("Sube", "Baja", "Sin segmento 4m"))
mant = cs[cs.dir_vs_oficial == "Se mantiene"]
plata_mas = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata"]
pd_up = pdf_[pdf_.seg4m.isin(plata_mas)]
ub4_univ = u.ub4.sum()

b = pd.read_parquet(DAT / "base_mes.parquet")
b["periodo"] = pd.to_datetime(b["periodo"])
s12 = pd.read_parquet(DAT / "seg12.parquet")
v4 = b[b.periodo >= "2026-07-01"]
ub4_as_total = v4[v4.dex.isin(s12.dex)].ub_aj.sum()
vb = b.pivot_table(index="dex", columns="periodo", values="vb", aggfunc="sum").fillna(0)
ES = {"Jan": "ene", "Feb": "feb", "Mar": "mar", "Apr": "abr", "May": "may", "Jun": "jun", "Jul": "jul",
      "Aug": "ago", "Sep": "set", "Oct": "oct", "Nov": "nov", "Dec": "dic"}
meses_lbl = [ES[m[:3]] + m[3:] for m in [d.strftime("%b-%y") for d in vb.columns]]
serie = {k: vb.reindex(g.dex).fillna(0).mean().to_numpy() for k, g in
         (("Suben", sube), ("Bajan", baja), ("Se mantienen", mant))}

up_share = (sube.ub4.sum() + pd_up.ub4.sum()) / ub4_univ
sens = []
for k in (1, 2, 4):
    x = pd.read_csv(RES / f"clientes_min{k}.csv")
    xc, xp = x[x.grupo_actual == "Hoy con segmento"], x[x.grupo_actual == "Hoy Por definir"]
    sens.append((k, (xc.dir_vs_oficial == "Sube").sum(), (xc.dir_vs_oficial == "Baja").sum(),
                 (xc.dir_vs_oficial != "Se mantiene").mean(), xp.seg4m.isin(plata_mas).sum(),
                 (xc.dir_vs_oficial != "Se mantiene").sum() / TOTAL_AS))
ctrl = cs.dir_vs_full12.value_counts()


def por_boca(g):
    gc = g[g.grupo_actual == "Hoy con segmento"]
    gp = g[g.grupo_actual == "Hoy Por definir"]
    return dict(total=len(g), con=len(gc), mant=(gc.dir_vs_oficial == "Se mantiene").sum(),
                sube=(gc.dir_vs_oficial == "Sube").sum(), baja=(gc.dir_vs_oficial == "Baja").sum(),
                sinu=(gc.dir_vs_oficial == "Sin segmento 4m").sum(), pct=(gc.dir_vs_oficial != "Se mantiene").mean(),
                pdef=len(gp), pd_up=gp.seg4m.isin(plata_mas).sum(), nuevos=(g.tipo == "Nuevo 2026").sum(),
                recur=(g.tipo == "Recurrente").sum())


PB = {nom: por_boca(u[u.boca == k]) for k, nom in BOCAS.items()}
PB["Total AS"] = por_boca(u)
mat = pd.crosstab(u.seg_oficial, u.seg4m).reindex(index=ORDEN, columns=COLS4, fill_value=0)
cvb = pd.crosstab(cam.dir_vs_oficial, cam.cv_banda.fillna("Sin datos")).reindex(
    index=["Sube", "Baja", "Sin segmento 4m"],
    columns=["Estable (CV ≤ 0,5)", "Moderado (0,5–1)", "Volátil (CV > 1)", "Sin datos"], fill_value=0)
med = {d: g[["vb_media", "vb_sd", "vb_cv", "pico_share"]].median() for d, g in
       (("Suben", sube), ("Bajan", baja), ("Sin umbral 4m", sinu), ("Se mantienen", mant))}

K_ = dict(cambian=len(cam), con=len(cs), sube=len(sube), baja=len(baja), sinu=len(sinu),
          sube_nuevos=(sube.tipo == "Nuevo 2026").sum(), sube_4m=(sube.meses4 == 4).sum(),
          cv_sube=sube.vb_cv.median(), cv_mant=mant.vb_cv.median(), rob=sube.cambio_robusto.mean(),
          baja_rec=(baja.tipo == "Recurrente").sum(), baja_0=(baja.meses4 == 0).sum(),
          pdef=len(pdf_), pd_up=len(pd_up), pd_bronce=(pdf_.seg4m == "4 Bronce").sum(), univ=len(u))
K_["suben_total"] = K_["sube"] + K_["pd_up"]
print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in K_.items()}, "up_share", round(up_share, 3),
      "ub4 univ/AS", round(ub4_univ / ub4_as_total, 4), "up/AS", round((sube.ub4.sum() + pd_up.ub4.sum()) / ub4_as_total, 4))

# ================================================================== PPT
D = K.Deck(FUENTE)
s = D.title_slide("Clientes nuevos de AS: ¿cambia su segmento si los umbrales se calculan con 4 meses de UB?",
                  "Gastronomía, Panadería y Lavandería · clientes con menos de 6 meses de compra en 2026",
                  "Análisis aparte · rama diego-as-ub4m · datos hasta octubre de 2026 · 3 de diciembre de 2026")
D.notes(s, "Análisis pedido como estudio aparte del experimento de frecuencia. Compara el segmento oficial de octubre de 2026 con el que tendría cada cliente si los umbrales se calcularan con la UB de julio a octubre.")

# 2. respuesta corta
s = D.content("Para AS en su conjunto no es material; para los nuevos que crecen, sí corrige un sesgo",
              kicker="Respuesta corta")
cards = [
    (pc(K_["cambian"] / TOTAL_AS), "de los clientes AS cambia de segmento",
     f"{n(K_['cambian'])} de {n(TOTAL_AS)} clientes AS oficiales."),
    (pc(K_["cambian"] / K_["con"], 0), "de los nuevos con segmento cambia",
     f"{n(K_['cambian'])} de {n(K_['con'])}. Lavandería {pc(PB['Lavandería']['pct'], 0)}, Panadería {pc(PB['Panadería']['pct'], 0)}, Gastronomía {pc(PB['Gastronomía']['pct'], 0)}."),
    (n(K_["suben_total"]), "clientes suben de nivel",
     f"{n(K_['sube'])} con segmento suben y {n(K_['pd_up'])} de “Por definir” pasarían a Plata o más."),
    (pc(up_share, 0), "de la UB jul–oct de los nuevos",
     f"está en esos {n(K_['suben_total'])} clientes. Son cambios sostenidos, no compras sueltas."),
]
for i, (big, lab, sub) in enumerate(cards):
    D.stat(s, 0.6 + i * 3.08, 1.85, 2.85, 2.9, big, lab, sub, big_color=GOLD if i >= 2 else NAVY)
D.box(s, 0.6, 5.1, 12.1, 1.15, fill="FBF3DC")
D.text(s, 0.9, 5.25, 11.5, 0.9, [
    [("Lectura: ", {"bold": True}), ("la UB anual suma solo los meses en que el cliente existió, así que un cliente nuevo que ya compra como un Plata u Oro queda en Bronce. "
                                      "Para corregirlo basta una regla para nuevos; no hace falta cambiar la ventana de toda la segmentación.", {})]],
       size=15)
D.notes(s, "Los cuatro números del análisis. 0,8 % mide el impacto sobre toda la segmentación AS. 15 % mide el impacto dentro del grupo que se estudió. 634 = 216 que suben + 418 que hoy están en Por definir y caerían en Plata o más.")

# 3. por que
s = D.content("Por qué la UB anual subestima a los clientes nuevos", kicker="El problema")
D.text(s, 0.6, 1.7, 6.0, 0.4, "Misma compra mensual, distinta UB anual", size=16, bold=True)
for row, (lab, activos, txt) in enumerate((("Cliente antiguo", 12, "UB anual = 12 meses × S/ 500 = S/ 6.000"),
                                           ("Cliente nuevo", 4, "UB anual = 4 meses × S/ 500 = S/ 2.000"))):
    y = 2.35 + row * 1.35
    D.text(s, 0.6, y, 1.9, 0.5, lab, size=14, bold=True, anchor=K.MSO_ANCHOR.MIDDLE)
    for m in range(12):
        D.box(s, 2.55 + m * 0.33, y + 0.05, 0.28, 0.4, fill=NAVY if m >= 12 - activos else "D5DBE5", rounded=False)
    D.text(s, 2.55, y + 0.55, 4.2, 0.4, txt, size=12, color=MUTED)
D.text(s, 2.55, 5.0, 1.5, 0.3, "nov-25", size=11, color=MUTED)
D.text(s, 5.15, 5.0, 1.3, 0.3, "oct-26", size=11, color=MUTED, align=K.PP_ALIGN.RIGHT)
D.bullets(s, 7.3, 1.75, 5.4, 4.6, [
    [("Hoy: ", {"bold": True}), ("la segmentación ordena a todos por UB de 12 meses y corta en 25/50/75 % de la UB acumulada, por boca y SAP.", {})],
    [("El nuevo compite con desventaja: ", {"bold": True}), ("con 4 meses de historia suma un tercio de lo que sumaría un antiguo con la misma compra.", {})],
    [("Con 1 a 3 meses ", {"bold": True}), ("queda en “Por definir” (regla de ≤ 3 meses).", {})],
    [("La prueba: ", {"bold": True}), ("calcular los umbrales con la UB de los últimos 4 meses (jul–oct), donde nuevos y antiguos se miden en la misma ventana.", {})],
], size=15)
D.notes(s, "Ejemplo ilustrativo con cifras redondas (S/ 500 al mes), no un cliente real.")

# 4. que hicimos
s = D.content("Qué hicimos, paso a paso", kicker="Método")
pasos = [("Universo", f"Clientes con boca oficial GA, PA o LV y 1 a 5 meses con compra en 2026: {n(K_['univ'])}."),
         ("UB de 4 meses", "UB ajustada de jul–oct 2026 de todos los clientes AS, con la base del pipeline."),
         ("Umbrales nuevos", "Misma lógica del FULL: por boca × SAP, cortes 25/50/75 %; Diamante = top 10 % por SAP."),
         ("Comparar", "Segmento con UB 4m vs. segmento oficial de oct-26: matriz de transición total y por boca."),
         ("¿Real o aislado?", "Desviación estándar y CV de la compra mensual, y reasignación sin el mes pico.")]
for i, (t, d) in enumerate(pasos):
    x = 0.6 + i * 2.45
    D.circle_num(s, x, 1.85, 0.6, i + 1)
    D.text(s, x, 2.65, 2.25, 0.5, t, size=17, bold=True)
    D.text(s, x, 3.2, 2.25, 2.4, d, size=14, color=SLATE)
D.box(s, 0.6, 4.85, 12.1, 1.05, fill=LIGHT)
D.text(s, 0.85, 4.98, 11.6, 0.85, [[("Control: ", {"bold": True}),
                                     ("además se comparó contra un FULL de 12 meses con los mismos datos, para separar el efecto de la ventana del de la desactualización de la oficial. "
                                      "Solo se leyeron datos (2,3 GB); no se escribió ninguna tabla.", {})]], size=14)

# 5. universo
s = D.content(f"A quién miramos: {n(K_['univ'])} clientes con menos de 6 meses de compra en 2026", kicker="Universo")
cats = ["Gastronomía", "Panadería", "Lavandería"]
D.bar(s, 0.6, 1.7, 7.0, 4.9, cats, [("Con segmento hoy", [PB[x]["con"] for x in cats]),
                                     ("“Por definir” hoy", [PB[x]["pdef"] for x in cats])],
      colors=[NAVY, "9AA3AF"], stacked=True, gap=70, fmt=n)
D.table(s, 8.0, 1.85, 4.7, [["", "Clientes"],
                            ["Nuevos 2026 (sin compra antes)", n(PB["Total AS"]["nuevos"])],
                            ["Recurrentes (compraban antes)", n(PB["Total AS"]["recur"])],
                            ["Con segmento hoy", n(K_["con"])],
                            ["En “Por definir” hoy", n(K_["pdef"])],
                            ["Total universo", n(K_["univ"])]], col_w=[3.3, 1.4], size=13, bold_last=True, row_h=0.42)
D.text(s, 8.0, 4.6, 4.7, 1.9, [f"Quedan fuera {n(SIN_COMPRA_2026)} clientes AS oficiales sin ninguna compra en 2026.",
                               "“Por definir” = clientes con 1 a 3 meses de compra en la ventana de 12 meses."],
       size=13, color=MUTED)

# 6. matriz
s = D.content("Matriz de transición: la mayoría se queda donde está; los cambios van hacia Plata y Oro",
              kicker="Resultado · total AS")
hdr = ["Oficial ↓ / 4m →"] + [x.replace("0 ", "").replace("1 ", "").replace("2 ", "").replace("3 ", "").replace("4 ", "") for x in COLS4] + ["Total"]
rows = [hdr]
for seg in ORDEN:
    r = mat.loc[seg]
    rows.append([seg.split(" ", 1)[1] if seg[0].isdigit() else seg] + [n(v) for v in r] + [n(r.sum())])
tot = mat.sum()
rows.append(["Total"] + [n(v) for v in tot] + [n(tot.sum())])
mat_rows = [list(r) for r in rows]
diag = {(i + 1, i + 1) for i in range(5)}


def fill_mat(i, j):
    if (i, j) in diag:
        return "D9E2F0"
    if i == 6 and 1 <= j <= 5:
        return "FBF3DC"
    if 1 <= i <= 6 and 1 <= j <= 5 and i != 7:
        if j < i and mat.iloc[i - 1, j - 1] > 0:
            return "E6F2EA"
        if j > i and i <= 5 and mat.iloc[i - 1, j - 1] > 0:
            return "F8E5E1"
    return None


D.table(s, 0.6, 1.75, 8.4, rows, col_w=[2.0, 1.15, 0.85, 0.85, 0.85, 0.95, 0.95, 0.8], size=13, bold_last=True,
        row_h=0.48, cell_fill=fill_mat)
D.bullets(s, 9.3, 1.8, 3.4, 4.8, [
    [("Azul: ", {"bold": True}), ("se mantiene.", {})],
    [("Verde: ", {"bold": True}), ("sube con UB de 4 meses.", {})],
    [("Rosado: ", {"bold": True}), ("baja.", {})],
    [("Dorado: ", {"bold": True}), ("sale de “Por definir”.", {})],
    f"De Bronce suben {n(mat.loc['4 Bronce', ['1 Oro+', '2 Oro', '3 Plata']].sum())} a Plata u Oro.",
    f"De “Por definir”, {n(K_['pd_up'])} irían a Plata o más y {n(K_['pd_bronce'])} a Bronce.",
], size=14)
D.notes(s, "Filas = segmento oficial de octubre de 2026. Columnas = segmento con umbrales de 4 meses. 'Sin umbral' = su combinación boca × SAP no tiene clientes con compra en jul–oct.")

# 7. por boca
s = D.content("Por boca: Lavandería y Panadería cambian más que Gastronomía", kicker="Resultado · por boca")
D.bar(s, 0.6, 1.7, 7.2, 4.9, cats, [("Suben", [PB[x]["sube"] / PB[x]["con"] for x in cats]),
                                     ("Bajan", [PB[x]["baja"] / PB[x]["con"] for x in cats]),
                                     ("Sin umbral 4m", [PB[x]["sinu"] / PB[x]["con"] for x in cats])],
      colors=[TEAL, "A23B2A", "9AA3AF"], gap=80, overlap=-10, fmt=pc)
rows = [["", "GA", "PA", "LV", "Total"],
        ["Con segmento hoy"] + [n(PB[x]["con"]) for x in cats + ["Total AS"]],
        ["Suben"] + [n(PB[x]["sube"]) for x in cats + ["Total AS"]],
        ["Bajan"] + [n(PB[x]["baja"]) for x in cats + ["Total AS"]],
        ["Sin umbral 4m"] + [n(PB[x]["sinu"]) for x in cats + ["Total AS"]],
        ["% que cambia"] + [pc(PB[x]["pct"]) for x in cats + ["Total AS"]],
        ["“Por definir” → Plata+"] + [n(PB[x]["pd_up"]) for x in cats + ["Total AS"]]]
D.table(s, 8.1, 1.85, 4.6, rows, col_w=[1.8, 0.65, 0.65, 0.65, 0.85], size=12, row_h=0.45, highlight_rows=(5,))
D.text(s, 8.1, 5.25, 4.6, 1.3, "Porcentajes sobre los clientes que hoy tienen segmento en cada boca.", size=12, color=MUTED)

# 8. real o aislado
s = D.content("Las subidas son reales: compra que crece desde junio y se sostiene", kicker="¿Cambio real o compra aislada?")
D.line(s, 0.6, 1.7, 7.6, 4.9, meses_lbl, [(k, list(np.round(v, 0))) for k, v in serie.items()],
       colors=[TEAL, "A23B2A", "9AA3AF"], num_fmt=K.MILES, widths=[2.75, 2.75, 1.75], dashes=[False, False, True])
D.text(s, 0.6, 6.55, 7.6, 0.3, "Venta bruta mensual promedio por cliente (S/), clientes que hoy tienen segmento.", size=11, color=MUTED)
st = [(f"{n(K_['sube_4m'])} de {n(K_['sube'])}", "de los que suben compraron los 4 meses de jul–oct"),
      (n(K_["cv_sube"], 2), f"CV mediano de los que suben, frente a {n(K_['cv_mant'], 2)} de los que se mantienen"),
      (pc(K_["rob"], 0), "de las subidas se mantiene aunque se quite el mes de mayor compra")]
for i, (big, lab) in enumerate(st):
    y = 1.75 + i * 1.6
    D.box(s, 8.55, y, 4.15, 1.42, fill=LIGHT)
    D.text(s, 8.8, y + 0.15, 3.7, 0.6, big, size=26, bold=True, color=TEAL, font=K.HEAD)
    D.text(s, 8.8, y + 0.78, 3.7, 0.6, lab, size=13, color=NAVY)
D.notes(s, "Los que bajan vienen cayendo desde diciembre de 2025: es declive, no ruido. CV = desviación estándar / media de la compra mensual desde el primer mes de compra en 2026 (meses sin compra = 0).")

# 9. SD y CV
s = D.content("Desviación estándar y CV: quiénes cambian por volumen sostenido y quiénes por caída",
              kicker="Volatilidad de los que cambian")
rows = [["", "Estable: CV ≤ 0,5", "Moderado: 0,5–1", "Volátil: CV > 1", "Sin datos", "Total"]]
for d, lab in (("Sube", "Suben"), ("Baja", "Bajan"), ("Sin segmento 4m", "Sin umbral 4m")):
    r = cvb.loc[d]
    rows.append([lab] + [n(v) for v in r] + [n(r.sum())])
D.table(s, 0.6, 1.75, 7.6, rows, col_w=[1.7, 1.45, 1.4, 1.35, 0.9, 0.8], size=13, row_h=0.5)
rows = [["Mediana", "Venta mensual (S/)", "Desv. estándar (S/)", "CV", "Peso del mes pico"]]
for k_, m in med.items():
    rows.append([k_, n(m.vb_media), n(m.vb_sd), n(m.vb_cv, 2), "—" if np.isnan(m.pico_share) else pc(m.pico_share, 0)])
D.table(s, 0.6, 4.05, 7.6, rows, col_w=[1.7, 1.6, 1.7, 1.0, 1.6], size=13, row_h=0.5, highlight_rows=(1,))
D.bullets(s, 8.6, 1.8, 4.1, 4.9, [
    [("Suben: ", {"bold": True}), (f"{n(cvb.loc['Sube'].iloc[:2].sum())} de {n(K_['sube'])} con CV ≤ 1. Compran más y de forma regular.", {})],
    [("Bajan: ", {"bold": True}), (f"CV alto porque dejan de comprar: {n(K_['baja_rec'])} de {n(K_['baja'])} son recurrentes y {n(K_['baja_0'])} no compraron en jul–oct.", {})],
    [("Sin umbral: ", {"bold": True}), ("dejaron de comprar en julio y su boca × SAP ya no tiene clientes.", {})],
    [("Referencia: ", {"bold": True}), (f"los que se mantienen tienen CV {n(K_['cv_mant'], 2)}; un CV alto es normal en clientes chicos.", {})],
], size=14)

# 10. por definir
s = D.content(f"“Por definir”: {n(K_['pd_up'])} de {n(K_['pdef'])} ya calificarían a Plata o más", kicker="Clientes de 1 a 3 meses")
segs = ["Diamante", "Oro+", "Oro", "Plata"]
D.bar(s, 0.6, 1.7, 7.0, 4.9, segs, [(x, [int(((pdf_.boca_nom == x) & (pdf_.seg4m == sg)).sum()) for sg in plata_mas])
                                     for x in cats], colors=[NAVY, GOLD, TEAL], fmt=lambda v: n(v) if v else "", overlap=-10,
      gap=60)
D.bullets(s, 8.0, 1.8, 4.7, 4.8, [
    f"Hoy {n(K_['pdef'])} clientes nuevos están en “Por definir” porque tienen 1 a 3 meses de compra.",
    f"Con UB de 4 meses, {n(K_['pd_bronce'])} ({pc(K_['pd_bronce'] / K_['pdef'], 0)}) irían a Bronce: el cambio es solo de etiqueta.",
    f"{n(K_['pd_up'])} irían a Plata o más: Plata {n((pdf_.seg4m == '3 Plata').sum())}, Oro {n((pdf_.seg4m == '2 Oro').sum())}, Oro+ {n((pdf_.seg4m == '1 Oro+').sum())}, Diamante {n((pdf_.seg4m == '0 Diamante').sum())}.",
    "Asignarlos supone cambiar también la regla de ≤ 3 meses: es una decisión aparte.",
], size=14)

# 11. control y sensibilidad
s = D.content("El efecto viene de la ventana; la regla de meses mínimos lo mueve, pero no lo vuelve material",
              kicker="Control y sensibilidad")
D.text(s, 0.6, 1.7, 5.6, 0.4, "Control: contra un FULL de 12 meses con los mismos datos", size=15, bold=True)
D.table(s, 0.6, 2.2, 5.6, [["Clientes con segmento hoy", "vs. oficial", "vs. FULL 12m"],
                           ["Suben", n(K_["sube"]), n(ctrl.get("Sube", 0))],
                           ["Bajan", n(K_["baja"]), n(ctrl.get("Baja", 0))]],
        col_w=[2.6, 1.5, 1.5], size=13, row_h=0.48)
D.text(s, 0.6, 3.8, 5.6, 1.8, "Casi las mismas subidas: el sesgo es de la UB anual, no de que la oficial esté desactualizada.",
       size=13, color=MUTED)
D.text(s, 6.6, 1.7, 6.1, 0.4, "Sensibilidad: meses mínimos para entrar a la base de umbrales", size=15, bold=True)
rows = [["Meses mín. (de 4)", "Suben", "Bajan", "% cambia", "PD → Plata+", "Cambios / AS"]]
for k, su, ba, pct, pdu, tot in sens:
    rows.append([f"{k}{' (principal)' if k == 2 else ''}", n(su), n(ba), pc(pct), n(pdu), pc(tot)])
D.table(s, 6.6, 2.2, 6.1, rows, col_w=[1.55, 0.8, 0.8, 0.95, 1.05, 0.95], size=12, row_h=0.48, highlight_rows=(2,))
D.text(s, 6.6, 4.3, 6.1, 2.0, ["Con 4 de 4 meses salen los intermitentes de la base, los umbrales bajan y las subidas se duplican.",
                               "Aun así, los cambios no llegan al 1,5 % de AS."], size=13, color=MUTED)

# 12. conclusion
s = D.content("Conclusión y qué decidir", kicker="Cierre")
bloques = [("¿Es material?", [f"No para AS en total: cambia el {pc(K_['cambian'] / TOTAL_AS)} de los clientes.",
                               f"Sí dentro de los nuevos: cambia el {pc(K_['cambian'] / K_['con'], 0)} de los que tienen segmento."]),
           ("¿Qué corrige?", [f"{n(K_['sube'])} clientes que suben con compra sostenida ({n(K_['sube_nuevos'])} nuevos de 2026).",
                               f"{n(K_['pd_up'])} “Por definir” que ya compran como Plata o más."]),
           ("Opciones", ["Regla para nuevos: evaluarlos con UB de 4 meses.",
                         "Mantener la ventana de 12 meses para el resto.",
                         "Decidir aparte si se cambia la regla de ≤ 3 meses."])]
for i, (t, items) in enumerate(bloques):
    x = 0.6 + i * 4.1
    D.box(s, x, 1.8, 3.85, 3.2, fill=LIGHT)
    D.circle_num(s, x + 0.3, 2.05, 0.55, i + 1, fill=GOLD if i < 2 else NAVY)
    D.text(s, x + 1.0, 2.1, 2.7, 0.5, t, size=18, bold=True)
    D.bullets(s, x + 0.3, 2.85, 3.35, 3.0, items, size=14)
D.text(s, 0.6, 5.3, 12.1, 0.5, "No medido: el efecto de la ventana de 4 meses sobre los clientes antiguos.", size=13, color=MUTED)

# 13. anexo definiciones
s = D.content("Anexo: definiciones", kicker="Anexo")
D.bullets(s, 0.6, 1.7, 12.1, 5.2, [
    [("Universo: ", {"bold": True}), ("boca oficial GA, PA o LV en cr_segmentacion 2026-10 y 1 a 5 meses con compra en ene–oct 2026.", {})],
    [("Nuevo 2026 / Recurrente: ", {"bold": True}), ("sin / con compra en el sell-out entre ago-24 y dic-25.", {})],
    [("Segmento actual: ", {"bold": True}), ("oficial de oct-26. “Por definir” equivale a “Sin asignar” del pipeline.", {})],
    [("UB de 4 meses: ", {"bold": True}), ("UB ajustada de jul–oct 2026 (base del paso 01 con la guarda |ratio| ≤ 1000).", {})],
    [("Umbrales 4m: ", {"bold": True}), ("FULL sobre UB 4m de todos los clientes AS: por boca × SAP, 25/50/75 %; Diamante por SAP con GA+PA+LV, top 10 %; base sin clientes con < 2 meses de compra en jul–oct.", {})],
    [("Sin umbral 4m: ", {"bold": True}), ("su boca × SAP no tiene clientes con compra en jul–oct.", {})],
    [("CV: ", {"bold": True}), ("desviación estándar / media de la venta bruta mensual desde el primer mes de compra de 2026 (meses sin compra = 0).", {})],
    [("Prueba sin mes pico: ", {"bold": True}), ("se quita el mes de mayor UB de jul–oct, se reescala × 4/3 y se reasigna.", {})],
], size=14, gap=6)

# 14. anexo fuentes
s = D.content("Anexo: fuentes, control de calidad y archivos", kicker="Anexo")
D.table(s, 0.6, 1.75, 12.1, [
    ["Fuente", "Uso", "Acceso"],
    ["dev_segmentacion_frecuencia.seg_base_cliente_mes (corte 2026-11)", "UB y venta mensual por cliente", "Lectura"],
    ["dev_segmentacion_frecuencia.seg_segmentacion (corte 2026-11)", "FULL 12 meses (control), boca y SAP", "Lectura"],
    ["dev_segmentacion_frecuencia.src_sellout_agg (ago-24 a oct-26)", "Nuevo 2026 vs. recurrente", "Lectura"],
    ["prod cr_segmentacion (periodo 2026-10)", "Segmento oficial actual", "Lectura"],
], col_w=[6.0, 4.3, 1.8], size=13, row_h=0.5)
D.bullets(s, 0.6, 4.6, 12.1, 2.2, [
    "QA: la réplica de la asignación reproduce el 100 % del FULL de 12 meses; la UB de la base cuadra con la segmentación (dif. < 1e-10).",
    "Costo: 2,3 GB leídos. Ninguna tabla escrita. Código en analisis_as_ub4m/ (paso1 a paso3) y Excel con el detalle por cliente.",
], size=14)

D.save(OUT / "AS_UB4m_presentacion.pptx")

# ================================================================== WORD
K.mpl_style()
W_ = K.Doc("Clientes nuevos de AS con umbrales de UB de 4 meses",
           "Qué pasaría con el segmento de los clientes de Gastronomía, Panadería y Lavandería con menos de 6 meses de compra en 2026",
           "Análisis aparte · rama diego-as-ub4m · datos hasta octubre de 2026 · documento generado el 3 de diciembre de 2026")

W_.h1("1. Resumen")
W_.callout("La respuesta en tres líneas", [
    [("No es material para AS en su conjunto: ", {"bold": True}), (f"cambian {n(K_['cambian'])} de {n(TOTAL_AS)} clientes ({pc(K_['cambian'] / TOTAL_AS)}).", {})],
    [("Sí corrige un sesgo en los nuevos: ", {"bold": True}), (f"cambia el {pc(K_['cambian'] / K_['con'], 0)} de los nuevos que ya tienen segmento, y {n(K_['suben_total'])} clientes suben de nivel con compra sostenida.", {})],
    [("Qué hacer: ", {"bold": True}), ("una regla para clientes nuevos basta; no hace falta cambiar la ventana de 12 meses de toda la segmentación.", {})],
])
W_.p("Este documento explica, paso a paso, qué se preguntó, cómo se calculó y qué salió. Está escrito para entender el análisis completo sin tener que leer el código.")

W_.h1("2. Cómo funciona hoy la segmentación transaccional")
W_.p("Para entender el análisis hay que tener presentes cuatro reglas del pipeline de producción (segmentacion_trax):")
W_.bullets([
    [("UB anual. ", {"bold": True}), ("Cada cliente se mide por la suma de su utilidad bruta ajustada (UB) de los últimos 12 meses.", {})],
    [("Umbrales por boca × SAP. ", {"bold": True}), ("Dentro de cada combinación de boca (grupo vs2) y distribuidor (SAP) se ordenan los clientes de mayor a menor UB y se acumula la UB. El que entra hasta el 25 % acumulado es Oro+, hasta 50 % Oro, hasta 75 % Plata y el resto Bronce. El mínimo de UB de cada segmento queda como umbral.", {})],
    [("Diamante (solo AS). ", {"bold": True}), ("Gastronomía, Panadería y Lavandería se juntan por SAP y el top 10 % de UB acumulada pasa a Diamante, con prioridad sobre lo anterior.", {})],
    [("“Sin asignar” / “Por definir”. ", {"bold": True}), ("Un cliente con 3 meses o menos de compra en la ventana no recibe segmento.", {})],
])
W_.p("El problema que motiva el análisis: un cliente nuevo con 4 o 5 meses de historia compite con su UB de 4 o 5 meses contra clientes antiguos que suman 12. Aunque compre lo mismo cada mes, su UB anual es menor y cae en un segmento más bajo.")
fig, ax = plt.subplots(figsize=(7.5, 1.9))
for row, (lab, act) in enumerate((("Cliente antiguo", 12), ("Cliente nuevo", 4))):
    for m in range(12):
        ax.add_patch(plt.Rectangle((m, 1 - row), 0.85, 0.6, color=c(NAVY) if m >= 12 - act else c("D5DBE5")))
    ax.text(-0.3, 1.3 - row, lab, ha="right", va="center", fontsize=10, color=c(NAVY), fontweight="bold")
    ax.text(12.3, 1.3 - row, f"UB anual = {act} × S/ 500 = S/ {n(act * 500)}", va="center", fontsize=10, color=c(MUTED))
ax.set_xlim(-3.5, 19)
ax.set_ylim(-0.2, 1.8)
ax.axis("off")
W_.figure(fig, 16, "Figura 1. Ejemplo ilustrativo (cifras redondas, no un cliente real): misma compra mensual, distinta UB anual.")

W_.h1("3. La pregunta y las definiciones acordadas")
W_.p("Pregunta: si los umbrales se calcularan con la UB de los últimos 4 meses, ¿en qué segmento caerían los clientes AS con menos de 6 meses de compra en 2026, cuántos cambian respecto de su segmento actual y el cambio es real o se debe a una compra aislada?")
W_.table([["Tema", "Definición usada", "Por qué"],
          ["Alcance", "Solo AS: Gastronomía (GA), Panadería (PA) y Lavandería (LV)", "Pedido del análisis"],
          ["Segmento actual", "Oficial de cr_segmentacion, periodo 2026-10", "Elegido por el usuario: es lo que el cliente tiene hoy"],
          ["“Menos de 6 meses”", "1 a 5 meses con compra entre ene y oct de 2026", "El usuario indicó “solo del 2026”"],
          ["Nuevo vs. recurrente", "Nuevo 2026 = sin compra en el sell-out entre ago-24 y dic-25", "Separa nuevos reales de intermitentes"],
          ["Clientes en “Por definir”", "Se incluyen, pero se reportan aparte", "Elegido por el usuario"],
          ["Ventana de 4 meses", "jul–oct 2026 (últimos 4 meses cerrados)", "Mismo periodo para todos"]],
         widths_cm=[3.4, 7.0, 6.0])

W_.h1("4. Datos utilizados")
W_.p("Solo se leyeron datos (2,3 GB en BigQuery). No se escribió ni modificó ninguna tabla.")
W_.table([["Tabla", "Qué aporta"],
          ["dev_segmentacion_frecuencia.seg_base_cliente_mes, corte 2026-11", "UB ajustada y venta bruta por cliente y mes (nov-25 a oct-26), con la lógica del paso 01 de producción y la guarda |ratio| ≤ 1000 que corrige el ratio contaminado de jul-26"],
          ["dev_segmentacion_frecuencia.seg_segmentacion, corte 2026-11", "FULL de 12 meses con boca vs2 y SAP de cada cliente (control y población para los umbrales)"],
          ["dev_segmentacion_frecuencia.src_sellout_agg", "Sell-out desde ago-24 para saber si el cliente compraba antes de 2026"],
          ["cr_segmentacion (prod), periodo 2026-10", "Segmento oficial actual y boca oficial"]], widths_cm=[6.6, 9.8])
W_.h3("Control de calidad de los datos")
W_.bullets([f"La oficial de oct-26 tiene {n(TOTAL_AS)} clientes AS, sin duplicados ni códigos nulos.",
            "La base tiene una fila por cliente y mes, un solo SAP y un solo grupo por cliente.",
            "La UB anual que sale de la base cuadra al centavo con la del FULL (diferencia < 1e-10).",
            "La boca oficial y la del histórico coinciden en 47.221 de 47.225 clientes.",
            "La réplica en Python de la asignación de segmentos reproduce el 100 % del FULL de 12 meses."])

W_.h1("5. Método, paso a paso")
W_.bullets([
    [("Universo. ", {"bold": True}), (f"Clientes con boca oficial GA, PA o LV y 1 a 5 meses con compra en 2026: {n(K_['univ'])}. Se excluyen {n(SIN_COMPRA_2026)} sin ninguna compra en 2026.", {})],
    [("UB de 4 meses. ", {"bold": True}), ("Para todos los clientes AS se suma la UB ajustada de jul a oct de 2026.", {})],
    [("Umbrales de 4 meses. ", {"bold": True}), ("Se repite exactamente la lógica del FULL de producción, pero con la UB de 4 meses: por boca × SAP, cortes al 25/50/75 % de la UB acumulada, y Diamante por SAP con el top 10 %. Para la base de umbrales no se cuentan los clientes con menos de 2 meses de compra en jul–oct (es la misma proporción que la regla actual de al menos 4 de 12 meses).", {})],
    [("Asignación. ", {"bold": True}), ("Cada cliente del universo recibe el segmento que le toca con su UB de 4 meses y esos umbrales (igual que el modo REASSIGN del pipeline).", {})],
    [("Comparación. ", {"bold": True}), ("Se compara con el segmento oficial de oct-26: matriz de transición total y por boca.", {})],
    [("Volatilidad. ", {"bold": True}), ("Para los que cambian se calcula la desviación estándar y el coeficiente de variación (CV = desviación / media) de la venta bruta mensual, desde su primer mes de compra de 2026 hasta oct-26, contando como 0 los meses sin compra.", {})],
    [("Prueba de compra aislada. ", {"bold": True}), ("Se quita el mes de mayor UB de jul–oct, se reescala a 4 meses (× 4/3) y se vuelve a asignar. Si el cliente sigue subiendo, el cambio no depende de una sola compra.", {})],
    [("Control. ", {"bold": True}), ("Se repite la comparación contra un FULL de 12 meses con los mismos datos, para separar el efecto de la ventana del de la desactualización de la oficial.", {})],
], numbered=True)

W_.h1("6. Resultados")
W_.h2("6.1 El universo")
W_.table([["", "Gastronomía", "Panadería", "Lavandería", "Total"],
          ["Clientes con < 6 meses de compra en 2026"] + [n(PB[x]["total"]) for x in cats + ["Total AS"]],
          ["Nuevos 2026"] + [n(PB[x]["nuevos"]) for x in cats + ["Total AS"]],
          ["Recurrentes"] + [n(PB[x]["recur"]) for x in cats + ["Total AS"]],
          ["Con segmento hoy"] + [n(PB[x]["con"]) for x in cats + ["Total AS"]],
          ["En “Por definir” hoy"] + [n(PB[x]["pdef"]) for x in cats + ["Total AS"]]],
         widths_cm=[6.0, 2.6, 2.6, 2.6, 2.6], caption="Tabla 1. Universo del análisis por boca.")
W_.h2("6.2 Matriz de transición")
W_.p("Filas: segmento oficial de oct-26. Columnas: segmento que tendría con los umbrales de 4 meses. La diagonal son los que se mantienen.")
W_.table(mat_rows, widths_cm=[3.4, 1.7, 1.6, 1.6, 1.7, 1.8, 2.0, 1.6], size=9, bold_last=True,
         caption="Tabla 2. Matriz de transición, total AS.")
for k_, nom in BOCAS.items():
    m = pd.crosstab(u.loc[u.boca == k_, "seg_oficial"], u.loc[u.boca == k_, "seg4m"]).reindex(index=ORDEN, columns=COLS4, fill_value=0)
    rr = [hdr[:-1]] + [[seg.split(" ", 1)[1] if seg[0].isdigit() else seg] + [n(v) for v in m.loc[seg]] for seg in ORDEN]
    W_.h3(nom)
    W_.table(rr, widths_cm=[3.4, 1.8, 1.8, 1.8, 1.9, 2.0, 2.2], size=9)
W_.h2("6.3 Cuántos cambian, por boca")
W_.table([["Clientes que hoy tienen segmento", "Gastronomía", "Panadería", "Lavandería", "Total"],
          ["Con segmento hoy"] + [n(PB[x]["con"]) for x in cats + ["Total AS"]],
          ["Se mantienen"] + [n(PB[x]["mant"]) for x in cats + ["Total AS"]],
          ["Suben"] + [n(PB[x]["sube"]) for x in cats + ["Total AS"]],
          ["Bajan"] + [n(PB[x]["baja"]) for x in cats + ["Total AS"]],
          ["Sin umbral de 4 meses"] + [n(PB[x]["sinu"]) for x in cats + ["Total AS"]],
          ["% que cambia"] + [pc(PB[x]["pct"]) for x in cats + ["Total AS"]]],
         widths_cm=[6.0, 2.6, 2.6, 2.6, 2.6], highlight_rows=(6,), caption="Tabla 3. Cambios por boca.")
fig, ax = plt.subplots(figsize=(7.5, 3.2))
xx = np.arange(3)
for i, (lab, key, col) in enumerate((("Suben", "sube", TEAL), ("Bajan", "baja", "A23B2A"), ("Sin umbral 4m", "sinu", "9AA3AF"))):
    vals = [PB[x][key] / PB[x]["con"] for x in cats]
    bars = ax.bar(xx + (i - 1) * 0.26, vals, 0.24, color=c(col), label=lab)
    for bb, v in zip(bars, vals):
        ax.text(bb.get_x() + bb.get_width() / 2, v + 0.003, pc(v), ha="center", fontsize=8, color=c(NAVY))
ax.set_xticks(xx, cats)
ax.yaxis.set_major_formatter(lambda v, _: pc(v, 0))
ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
ax.set_title("% de los clientes con segmento que cambia, por boca", pad=26)
W_.figure(fig, 15, "Figura 2. Lavandería y Panadería cambian más que Gastronomía.")

W_.h2("6.4 ¿Cambio real o compra aislada?")
W_.p([("Los que suben ", {"bold": True}), (f"son en su mayoría nuevos de 2026 ({n(K_['sube_nuevos'])} de {n(K_['sube'])}). Su compra promedio crece desde junio y se mantiene cerca de S/ 2.000 al mes de jul a oct. {n(K_['sube_4m'])} compraron los 4 meses, su CV mediano es {n(K_['cv_sube'], 2)} (los que se mantienen tienen {n(K_['cv_mant'], 2)}) y el {pc(K_['rob'], 0)} sigue subiendo aunque se le quite el mes de mayor compra. Es volumen real.", {})])
W_.p([("Los que bajan ", {"bold": True}), (f"son casi todos recurrentes ({n(K_['baja_rec'])} de {n(K_['baja'])}) que vienen cayendo desde dic-25; {n(K_['baja_0'])} no compraron nada en jul–oct. Su CV es alto porque dejan de comprar, no por una compra suelta: es declive.", {})])
W_.p([("Los que se quedan sin umbral ", {"bold": True}), (f"({n(K_['sinu'])}) dejaron de comprar en julio y en su combinación boca × SAP ya no hay clientes con compra, así que no hay umbral con el que evaluarlos.", {})])
fig, ax = plt.subplots(figsize=(7.5, 3.2))
for (k_, v), col, ls in zip(serie.items(), (TEAL, "A23B2A", "9AA3AF"), ("-", "-", "--")):
    ax.plot(meses_lbl, v, marker="o", ms=4, color=c(col), ls=ls, lw=2, label=k_)
ax.yaxis.set_major_formatter(lambda v, _: n(v))
ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
ax.set_title("Venta bruta mensual promedio por cliente (S/)", pad=26)
plt.xticks(rotation=0, fontsize=8)
W_.figure(fig, 16, "Figura 3. Clientes que hoy tienen segmento, según la dirección de su cambio.")
rr = [["Dirección", "Estable (CV ≤ 0,5)", "Moderado (0,5–1)", "Volátil (CV > 1)", "Sin datos", "Total"]]
for d, lab in (("Sube", "Suben"), ("Baja", "Bajan"), ("Sin segmento 4m", "Sin umbral 4m")):
    r = cvb.loc[d]
    rr.append([lab] + [n(v) for v in r] + [n(r.sum())])
W_.table(rr, widths_cm=[3.4, 3.0, 2.9, 2.9, 2.0, 2.2], caption="Tabla 4. Clientes que cambian según su CV.")
rr = [["Mediana", "Venta mensual (S/)", "Desv. estándar (S/)", "CV", "Peso del mes pico en la UB 4m"]]
for k_, m in med.items():
    rr.append([k_, n(m.vb_media), n(m.vb_sd), n(m.vb_cv, 2), "—" if np.isnan(m.pico_share) else pc(m.pico_share, 0)])
W_.table(rr, widths_cm=[3.4, 3.0, 3.0, 2.0, 5.0], caption="Tabla 5. Medianas de compra y volatilidad.")

W_.h2("6.5 Los clientes en “Por definir”")
W_.p(f"Hoy {n(K_['pdef'])} clientes del universo están en “Por definir” porque tienen 1 a 3 meses de compra. Si se les aplicaran los umbrales de 4 meses, {n(K_['pd_bronce'])} ({pc(K_['pd_bronce'] / K_['pdef'], 0)}) irían a Bronce, lo que solo cambia la etiqueta, y {n(K_['pd_up'])} irían a Plata o más. Asignarlos implicaría cambiar también la regla de ≤ 3 meses, que es una decisión distinta.")
W_.table([["Segmento con UB 4m", "Gastronomía", "Panadería", "Lavandería", "Total"]] +
         [[sg.split(" ", 1)[1]] + [n(((pdf_.boca_nom == x) & (pdf_.seg4m == sg)).sum()) for x in cats] + [n((pdf_.seg4m == sg).sum())]
          for sg in ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce"]] +
         [["Sin umbral"] + [n(((pdf_.boca_nom == x) & (pdf_.seg4m == "Sin umbral")).sum()) for x in cats] + [n((pdf_.seg4m == "Sin umbral").sum())]],
         widths_cm=[4.4, 3.0, 3.0, 3.0, 3.0], caption="Tabla 6. A dónde irían los “Por definir”.")

W_.h2("6.6 Control y sensibilidad")
W_.p(f"Control: contra un FULL de 12 meses calculado con los mismos datos suben {n(ctrl.get('Sube', 0))} y bajan {n(ctrl.get('Baja', 0))} (contra la oficial: {n(K_['sube'])} y {n(K_['baja'])}). Como las cifras son casi iguales, el efecto viene de usar 4 meses en lugar de 12 y no de que la oficial esté desactualizada.")
rr = [["Meses mínimos en jul–oct para la base", "Suben", "Bajan", "% que cambia", "“Por definir” → Plata+", "Cambios / AS"]]
for k, su, ba, pct, pdu, tot in sens:
    rr.append([f"{k}{' (principal)' if k == 2 else ''}", n(su), n(ba), pc(pct), n(pdu), pc(tot)])
W_.table(rr, widths_cm=[4.6, 1.8, 1.8, 2.4, 3.2, 2.6], highlight_rows=(2,), caption="Tabla 7. Sensibilidad a la regla de meses mínimos de la base de umbrales.")
W_.p("Es la decisión de diseño que más mueve el resultado: si solo entran a la base los clientes que compraron los 4 meses, salen los intermitentes, los umbrales bajan y las subidas se duplican. Aun así, los cambios quedan por debajo del 1,5 % de los clientes AS.")

W_.h1("7. Conclusión")
W_.bullets([
    [("¿Es material? ", {"bold": True}), (f"Para la segmentación AS en su conjunto, no: cambia el {pc(K_['cambian'] / TOTAL_AS)} de los clientes. Dentro de los clientes nuevos, sí: cambia el {pc(K_['cambian'] / K_['con'], 0)}.", {})],
    [("¿Qué corrige? ", {"bold": True}), (f"{n(K_['sube'])} clientes que suben con compra sostenida y {n(K_['pd_up'])} en “Por definir” que ya compran como Plata o más. Juntos tienen el {pc(up_share, 0)} de la UB de jul–oct del universo.", {})],
    [("¿Qué no es? ", {"bold": True}), ("Las bajadas no son ruido: son clientes recurrentes que están dejando de comprar.", {})],
    [("Opción que se desprende: ", {"bold": True}), ("evaluar a los clientes nuevos con su UB de 4 meses y mantener la ventana de 12 meses para el resto. Cambiar la regla de ≤ 3 meses es una decisión aparte.", {})],
    [("Lo que no cubre: ", {"bold": True}), ("no se midió qué pasaría con los clientes antiguos si toda la segmentación usara 4 meses.", {})],
])

W_.h1("8. Glosario")
W_.table([["Término", "Significado"],
          ["UB ajustada", "Utilidad bruta del cliente calculada con los ratios de KPI por familia y categoría (paso 01 del pipeline)"],
          ["FULL", "Recálculo completo: se reordenan todos los clientes y se fijan umbrales nuevos"],
          ["REASSIGN", "Se reasignan todos los clientes con umbrales ya fijados"],
          ["Boca (vs2)", "Grupo de precio: GA Gastronomía, PA Panadería, LV Lavandería (AS); BO, PM y GO en el resto"],
          ["SAP", "Código del distribuidor (DEX) al que compra el cliente"],
          ["Por definir / Sin asignar", "Cliente con 3 meses o menos de compra en la ventana: no recibe segmento"],
          ["CV", "Coeficiente de variación = desviación estándar / media. Cuanto más alto, más irregular la compra"],
          ["Matriz de transición", "Tabla que cruza el segmento de hoy con el segmento nuevo"]], widths_cm=[4.0, 12.4])

W_.h1("9. Cómo reproducirlo")
W_.bullets(["paso1_extraer.py: lectura de BigQuery a datos/ (no versionado).",
            "paso2_analisis.py [meses_min]: umbrales, asignación, volatilidad y prueba sin mes pico → resultados/clientes_min{k}.csv.",
            "paso3_resumen.py: tablas y resultados/as_ub4m_resultados.xlsx (incluye el detalle por cliente).",
            "docs/generar_docs.py: este documento y la presentación."])
W_.save(OUT / "AS_UB4m_documento.docx")
print("ok")

if "--render" in sys.argv:
    print("paginas word:", K.render(OUT / "AS_UB4m_presentacion.pptx", OUT / "AS_UB4m_documento.docx", OUT / "_render"))
