"""Genera el PPT (máx. 10 láminas) y el Word del análisis de estabilidad CMP.
Todas las cifras salen de resultados/*.csv y resultados/meta.json (los escribe estabilidad.py).
Los .pptx/.docx quedan solo en local (ver .gitignore).

Uso: python docs/generar_docs.py [--render]   (--render exporta PNG con PowerPoint/Word para revisión visual)
"""
import json
import pathlib
import sys

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import doc_kit as K  # noqa: E402
from doc_kit import GOLD, LIGHT, MUTED, NAVY, SLATE, TEAL, c, plt  # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parents[1]
RES, OUT = RAIZ / "resultados", RAIZ / "docs"
FUENTE = ("Fuente: FULL mensuales de producción 2026-01 a 2026-11 (experimento de frecuencia). "
          "Cohorte: clientes CMP asignados en enero 2026.")
GRIS = "9AA3AF"
MES = {"01": "ene", "02": "feb", "03": "mar", "04": "abr", "05": "may", "06": "jun", "07": "jul", "08": "ago",
       "09": "sep", "10": "oct", "11": "nov", "12": "dic"}


def n(x, d=0):
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "−")


def pc(x, d=1):
    return n(100 * x, d) + " %"


def mes(m):
    return MES[m[5:7]]


def R(nombre):
    return pd.read_csv(RES / f"{nombre}.csv")


meta = json.loads((RES / "meta.json").read_text(encoding="utf-8"))
cmpz = R("comparaciones")
res = R("resumen_k")
desf = R("desfase_mensual")
lag = R("robustez_distancia")
dist = R("distribucion_mensual")
boca = R("por_boca")
ubc = R("ub_cohorte_mensual")
mat = {e: pd.read_csv(RES / f"matriz_ene_nov_{e}.csv", index_col=0) for e in ("FULL", "REASSIGN")}

F = res[res.escenario == "FULL"].set_index("k")
X = res[res.escenario == "REASSIGN"].set_index("k")
M = meta["cortes"]
KS = list(range(1, len(M)))
k3, k6, k1 = F.loc[3], F.loc[6], F.loc[1]

# Costo-beneficio marginal: cambios por 100 clientes al año que se evitan por cada punto de desfase que se agrega
marg = []
for a, b in [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6)]:
    ahorro = F.loc[a, "cambios_por_100_clientes_al_anio"] - F.loc[b, "cambios_por_100_clientes_al_anio"]
    costo = 100 * (F.loc[b, "desfase_prom"] - F.loc[a, "desfase_prom"])
    marg.append({"de": a, "a": b, "ahorro": ahorro, "costo": costo, "ratio": ahorro / costo})
marg = pd.DataFrame(marg)

d_f = dist[dist.escenario == "FULL"].set_index("mes")
d_x = dist[dist.escenario == "REASSIGN"].set_index("mes")
oro_f = d_f.loc[M[-1], "Oro+"] / d_f.loc[M[0], "Oro+"] - 1
oro_x = d_x.loc[M[-1], "Oro+"] / d_x.loc[M[0], "Oro+"] - 1
ub_med = ubc.set_index("mes")["ub_mediana"]
ub_crec = ub_med[M[-1]] / ub_med[M[0]] - 1
c10f = cmpz[(cmpz.escenario == "FULL") & (cmpz.k == 10)].iloc[0]
c10x = cmpz[(cmpz.escenario == "REASSIGN") & (cmpz.k == 10)].iloc[0]
bo = boca.set_index(["escenario", "k", "boca"])["pct_cambia_prom"]
coh_seg = meta["cohorte_por_segmento_ene"]
coh_boca = meta["cohorte_por_boca"]
dif_fx = (F["pct_cambia_prom"] - X["pct_cambia_prom"]).abs().max()


def span_gaps(ch):
    """Une los puntos de una serie aunque haya meses vacíos (frecuencias que no ejecutan ese mes)."""
    e = ch._chartSpace.xpath(".//c:dispBlanksAs")
    if e:
        e[0].set("val", "span")


def etiquetar(ch, idx, vals, fmt, color=NAVY, size=11):
    from pptx.enum.chart import XL_LABEL_POSITION
    ser = ch.plots[0].series[idx]
    for j, v in enumerate(vals):
        if v is None:
            continue
        dl = ser.points[j].data_label
        dl.has_text_frame = True
        dl.text_frame.text = fmt(v)
        r = dl.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.name = K.PPt(size), K.BODY
        r.font.color.rgb = K.rgb(color)
        dl.position = XL_LABEL_POSITION.ABOVE


def serie_mensual(esc, k):
    """% que cambia frente a la ejecución anterior, ubicado en el mes de la ejecución (None si no ejecuta)."""
    s = cmpz[(cmpz.escenario == esc) & (cmpz.k == k)].set_index("a")["pct_cambia"]
    return [round(100 * s[m], 2) if m in s.index else None for m in M[1:]]


# ================================================================== PPT
D = K.Deck(FUENTE)

# 1 portada
s = D.title_slide("¿Cada cuánto actualizar la segmentación CMP?",
                  "Estabilidad de los segmentos con umbrales dinámicos (FULL) y fijos (REASSIGN), "
                  "frecuencias de 1 a 10 meses",
                  f"Cohorte de {n(meta['cohorte'])} clientes CMP (BO, PM, GO) asignados en enero 2026, seguidos hasta "
                  "noviembre 2026 · rama diego-cmp-estabilidad · 7 de diciembre de 2026")
D.notes(s, "Análisis aparte del experimento de frecuencia: solo CMP, una misma base de clientes (los que tenían segmento "
           "en enero 2026) y dos formas de recalcular. La pregunta es qué frecuencia da segmentos estables sin que "
           "queden viejos.")

# 2 respuesta
s = D.content("Actualizar cada 3 meses, con umbrales dinámicos, da la mejor estabilidad sin dejar segmentos viejos",
              kicker="Respuesta corta")
cards = [(pc(k3.pct_estable_prom), "clientes estables entre ejecuciones",
          f"Cambia {pc(k3.pct_cambia_prom)} por ejecución. Mensual: {pc(k1.pct_cambia_prom)}; "
          f"cada 6 meses: {pc(k6.pct_cambia_prom)}."),
         (n(k3.cambios_por_100_clientes_al_anio), "cambios al año por cada 100 clientes",
          f"Mensual serían {n(k1.cambios_por_100_clientes_al_anio)}; cada 6 meses, "
          f"{n(k6.cambios_por_100_clientes_al_anio)}."),
         (pc(k3.ida_vuelta_pct), "de los cambios se deshacen en la siguiente ejecución",
          f"El valor más bajo de todas las frecuencias. Mensual: {pc(k1.ida_vuelta_pct)}."),
         (pc(k3.desfase_prom), "clientes con segmento desactualizado (promedio)",
          f"Cada 6 meses sería {pc(k6.desfase_prom)}: el doble.")]
D.text(s, 0.6, 1.62, 12.1, 0.3, "Actualizando cada 3 meses (escenario FULL, umbrales dinámicos):", size=13, color=MUTED)
for i, (big, lab, sub) in enumerate(cards):
    D.stat(s, 0.6 + i * 3.08, 2.05, 2.85, 2.8, big, lab, sub, big_color=GOLD if i in (0, 3) else NAVY)
D.box(s, 0.6, 5.15, 12.1, 1.2, fill="FBF3DC")
D.text(s, 0.9, 5.28, 11.5, 1.0, [[("Umbrales: ", {"bold": True}),
                                    (f"los fijos no dan más estabilidad (la diferencia con los dinámicos es de "
                                     f"{n(100 * dif_fx, 1)} puntos o menos), pero inflan los segmentos altos: de enero a "
                                     f"noviembre los Oro+ crecen {pc(oro_x)} con umbrales fijos y {pc(oro_f)} con "
                                     "umbrales dinámicos. Conviene recalcularlos en cada ejecución.", {})]], size=15)
D.notes(s, "Cuatro números para recordar. Estabilidad: de cada 100 clientes, 93 conservan su segmento entre una "
           "ejecución trimestral y la siguiente. Cambios al año: actualizar cada mes produce 40 cambios por cada 100 "
           "clientes; cada 3 meses, 28. Idas y vueltas: de los clientes que cambian, 15 de cada 100 regresan a su "
           "segmento anterior en la siguiente ejecución, el valor más bajo de todas las frecuencias. Desfase: en un mes "
           "cualquiera, 3 de cada 100 clientes tienen un segmento distinto al que tendrían si se hubiera ejecutado ese "
           "mes; cada 6 meses serían 6 de cada 100.")

# 3 base y método
s = D.content("La base: 124.670 clientes CMP con segmento en enero 2026, recalculados con umbrales dinámicos y fijos",
              kicker="Base y método")
D.table(s, 0.6, 1.75, 5.6, [
    ["Paso", "Clientes"],
    ["Clientes CMP en el FULL de enero 2026", n(meta["cmp_ene_total"])],
    ["(−) Sin asignar (3 meses o menos con compra)", n(meta["cmp_ene_sin_asignar_excluidos"])],
    ["Cohorte analizada", n(meta["cohorte"])],
    ["   BO (incluye MM y AB)", n(coh_boca["BO"])],
    ["   PM", n(coh_boca["PM"])],
    ["   GO", n(coh_boca["GO"])],
], col_w=[4.1, 1.5], size=12, highlight_rows=(3,))
D.text(s, 0.6, 4.45, 5.6, 0.3, "Segmento en enero: " + " · ".join(f"{k} {n(v)}" for k, v in coh_seg.items()),
       size=12, color=MUTED)
D.bullets(s, 0.6, 4.95, 5.6, 1.9, [
    [("FULL (dinámicos): ", {"bold": True}), ("en cada ejecución se recalculan los umbrales (25/50/75 % de UB acumulada por boca × SAP).", {})],
    [("REASSIGN (fijos): ", {"bold": True}), ("se congelan los umbrales de enero y se reubica a cada cliente con su UB del momento.", {})],
], size=13, gap=4)
D.text(s, 6.7, 1.75, 6.0, 0.35, "Frecuencias simuladas: se ejecuta en enero y luego cada k meses", size=14, bold=True)
fila_k = [1, 2, 3, 4, 6, 10]
for r_, k in enumerate(fila_k):
    y = 2.3 + r_ * 0.55
    D.text(s, 6.7, y, 1.2, 0.4, f"Cada {k}", size=12, bold=True, anchor=K.MSO_ANCHOR.MIDDLE)
    for j in range(len(M)):
        D.box(s, 7.9 + j * 0.42, y + 0.05, 0.34, 0.3, fill=(GOLD if k == 3 else NAVY) if j % k == 0 else LIGHT,
              rounded=False)
for j, m in enumerate(M):
    D.text(s, 7.9 + j * 0.42, 2.3 + len(fila_k) * 0.55, 0.36, 0.3, mes(m), size=9, color=MUTED, align=K.PP_ALIGN.CENTER)
D.text(s, 6.7, 6.0, 6.0, 0.85, "Se compara cada ejecución con la anterior (ene→feb, ene→mar, ene→abr…). "
       "Cada 11 meses no se puede medir: caería en diciembre 2026, que aún no existe.", size=12, color=MUTED)
D.notes(s, "Tomamos una foto en enero 2026: todos los clientes CMP que tenían segmento. Sacamos a los Sin asignar porque "
           "todavía no tienen historia suficiente. A esos mismos clientes los seguimos mes a mes hasta noviembre. "
           "Dos escenarios: en FULL la vara (el umbral) se vuelve a medir cada vez; en REASSIGN la vara de enero se "
           "deja fija y solo se mira cuánto compró cada cliente. Las cajitas muestran en qué meses se ejecuta con cada "
           "frecuencia. Con frecuencias de 6 meses o más solo hay una comparación (enero contra el mes de la segunda "
           "ejecución), así que esos resultados se apoyan en un solo dato.")

# 4 mes a mes
s = D.content("Mes a mes el cambio es parejo: depende de cuánto tiempo pasó desde la ejecución anterior, no del mes",
              kicker="Resultados mes a mes")
cats = [mes(m) for m in M[1:]]
ks_m = [1, 2, 3, 6]
cols_m = [GRIS, TEAL, GOLD, NAVY]
for i, (esc, tit) in enumerate((("FULL", "Umbrales dinámicos (FULL)"), ("REASSIGN", "Umbrales fijos (REASSIGN)"))):
    ser = [(f"Cada {k}", serie_mensual(esc, k)) for k in ks_m]
    ch = D.line(s, 0.5 + i * 6.25, 1.7, 6.1, 4.25, cats, ser, colors=cols_m, num_fmt='0"%"', title=tit,
                widths=[1.5, 2, 3, 2])
    span_gaps(ch)
    ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 14
    etiquetar(ch, 2, ser[2][1], lambda v: n(v, 1) + " %", color=NAVY)
    etiquetar(ch, 0, [v if j in (0, 9) else None for j, v in enumerate(ser[0][1])], lambda v: n(v, 1) + " %",
              color=MUTED, size=10)
    etiquetar(ch, 3, ser[3][1], lambda v: n(v, 1) + " %", color=NAVY)
D.text(s, 0.6, 6.05, 12.1, 0.8, "Cada punto es el % de clientes que cambió de segmento frente a la ejecución anterior, "
       "en el mes en que se ejecuta. Cada línea es una frecuencia; la de cada 3 meses va en dorado. "
       f"Cada mes cambia entre {pc(cmpz[(cmpz.escenario == 'FULL') & (cmpz.k == 1)].pct_cambia.min())} y "
       f"{pc(cmpz[(cmpz.escenario == 'FULL') & (cmpz.k == 1)].pct_cambia.max())} (FULL).", size=12, color=MUTED)
D.notes(s, "Cómo leerlo: en abril, la línea dorada dice que el 7,2 % de los clientes tiene un segmento distinto al que "
           "tenía en la ejecución de enero. Las líneas están planas: no hay un mes especial donde todo se mueva. Lo que "
           "manda es cuánto tiempo pasó entre ejecuciones: cada mes ~3 %, cada 2 meses ~5 %, cada 3 meses ~7 %, cada "
           "6 meses ~12 %. Con umbrales fijos el dibujo es casi el mismo.")

# 5 resumen por k
s = D.content("Más tiempo entre ejecuciones, más clientes cambian en cada una: 3 % cada mes, 7 % cada 3, "
              "12 % cada 6",
              kicker="Estabilidad por frecuencia")
ser = [("Dinámicos (FULL)", [round(100 * F.loc[k, "pct_cambia_prom"], 2) for k in KS]),
       ("Fijos (REASSIGN)", [round(100 * X.loc[k, "pct_cambia_prom"], 2) for k in KS])]
ch = D.line(s, 0.5, 1.7, 6.6, 4.7, [f"{k}" for k in KS], ser, colors=[NAVY, GOLD], num_fmt='0"%"',
            title="% de clientes que cambia por ejecución, según cada cuántos meses se ejecuta", dashes=[False, True])
etiquetar(ch, 0, [v if k in (1, 3, 6, 10) else None for k, v in zip(KS, ser[0][1])], lambda v: n(v, 1) + " %")
filas = [["Cada", "Compara-\nciones", "Estable\ndinámicos", "Estable\nfijos"]]
for k in KS:
    filas.append([f"{k} {'mes' if k == 1 else 'meses'}", int(F.loc[k, "comparaciones"]), pc(F.loc[k, "pct_estable_prom"]),
                  pc(X.loc[k, "pct_estable_prom"])])
D.table(s, 7.5, 1.7, 5.2, filas, col_w=[1.25, 1.15, 1.4, 1.4], size=11, row_h=0.4, highlight_rows=(3,))
D.text(s, 7.5, 6.25, 5.2, 0.6, "Con 6 meses o más hay una sola comparación; el resultado es de un único dato.",
       size=11, color=MUTED)
D.notes(s, "Esta es la tabla que pidieron: por cada frecuencia, qué porcentaje de clientes se queda en su segmento entre "
           "una ejecución y la siguiente. Promediamos las comparaciones de cada frecuencia (cada 2 meses hay 5: "
           "ene→mar, mar→may, may→jul, jul→sep, sep→nov). Las dos líneas casi se tocan: fijar los umbrales no hace "
           "más estable la segmentación. El detalle de cada comparación está en el Word y en el Excel.")

# 6 cambios al año e idas y vueltas
s = D.content("Actualizar cada mes produce 40 cambios al año por cada 100 clientes; cada 3 meses, 28. "
              "Una parte son idas y vueltas", kicker="El costo de actualizar seguido")
ks6 = [1, 2, 3, 4, 5, 6]
D.bar(s, 0.5, 1.75, 6.2, 4.3, [f"Cada {k}" for k in ks6],
      [("Cambios al año por 100 clientes", [round(F.loc[k, "cambios_por_100_clientes_al_anio"], 1) for k in ks6])],
      colors=[NAVY], fmt=lambda v: n(v, 0), title="Cambios de segmento al año por cada 100 clientes (FULL)", legend=False)
pt = D.p.slides[-1].shapes[-1].chart.plots[0].series[0].points[2]
pt.format.fill.solid()
pt.format.fill.fore_color.rgb = K.rgb(GOLD)
ks5 = [1, 2, 3, 4, 5]
D.bar(s, 6.9, 1.75, 5.9, 4.3, [f"Cada {k}" for k in ks5],
      [("Dinámicos (FULL)", [round(100 * F.loc[k, "ida_vuelta_pct"], 1) for k in ks5]),
       ("Fijos (REASSIGN)", [round(100 * X.loc[k, "ida_vuelta_pct"], 1) for k in ks5])],
      colors=[NAVY, GOLD], fmt=lambda v: n(v, 1) + " %", title="% de cambios que se deshacen en la ejecución siguiente",
      gap=80)
D.text(s, 0.6, 6.15, 12.1, 0.7, "Cambios al año = % que cambia por ejecución × ejecuciones al año (12 / k). "
       "Ida y vuelta: el cliente cambia de segmento y en la ejecución siguiente regresa al que tenía. "
       "Solo se mide hasta 5 meses (hacen falta tres ejecuciones).", size=11, color=MUTED)
D.notes(s, "Izquierda: si se ejecuta cada mes, a lo largo de un año cada 100 clientes acumulan 40 cambios de segmento; "
           "cada 3 meses, 28. La caída fuerte está entre 1 y 3 meses; después baja poco. Derecha: de los clientes que "
           "cambian, qué parte vuelve a su segmento anterior en la siguiente ejecución. Cada mes, 1 de cada 5 cambios "
           "se deshace: es ruido. Cada 3 meses es el punto más bajo (15 %). Con 4 y 5 meses vuelve a subir, aunque "
           "ahí hay pocas comparaciones.")

# 7 equilibrio
s = D.content(f"Pasar de 3 a 6 meses ahorra solo {n(k3.cambios_por_100_clientes_al_anio - k6.cambios_por_100_clientes_al_anio)} "
              f"cambios al año por cada 100 clientes y duplica el desfase ({pc(k3.desfase_prom)} → {pc(k6.desfase_prom)})",
              kicker="Por qué 3 y no 4 o 6")
D.bar(s, 0.5, 1.75, 5.6, 4.3, [f"{int(r.de)}→{int(r.a)}" for r in marg.itertuples()],
      [("Cambios evitados por punto de desfase", [round(v, 1) for v in marg.ratio])],
      colors=[NAVY], fmt=lambda v: n(v, 1), legend=False,
      title="Cambios al año evitados por cada punto de desfase que se agrega")
ch = D.p.slides[-1].shapes[-1].chart
for j, col in enumerate([NAVY, NAVY, GRIS, GRIS, GRIS]):
    pt = ch.plots[0].series[0].points[j]
    pt.format.fill.solid()
    pt.format.fill.fore_color.rgb = K.rgb(col)
filas = [["Cada", "Cambios/año\npor 100", "Idas y\nvueltas", "Desfase\nclientes", "Desfase\nUB"]]
for k in [1, 2, 3, 4, 5, 6]:
    r = F.loc[k]
    filas.append([f"{k} {'mes' if k == 1 else 'meses'}", n(r.cambios_por_100_clientes_al_anio),
                  pc(r.ida_vuelta_pct) if pd.notna(r.ida_vuelta_pct) else "—", pc(r.desfase_prom), pc(r.desfase_ub_prom)])
D.table(s, 6.4, 1.75, 6.3, filas, col_w=[1.2, 1.35, 1.2, 1.25, 1.3], size=11, row_h=0.42, highlight_rows=(3,))
D.text(s, 6.4, 4.85, 6.3, 1.4, [[("Desfase: ", {"bold": True}),
                                  ("en un mes cualquiera, % de clientes cuyo segmento vigente difiere del que tendrían si "
                                   "se ejecutara ese mes. ", {}), ("Desfase UB: ", {"bold": True}),
                                  ("lo mismo, pesando a cada cliente por su UB.", {})]], size=11, color=MUTED)
D.text(s, 0.6, 6.15, 12.1, 0.7, f"Hasta 3 meses, cada punto de desfase evita {n(marg.ratio[1], 1)} a {n(marg.ratio[0], 1)} "
       f"cambios al año; desde ahí, entre {n(marg.ratio[2:].min(), 1)} y {n(marg.ratio[2:].max(), 1)}: espaciar más ya "
       "casi no compensa.", size=13, bold=True)
D.notes(s, "Aquí está el porqué de 3 meses. Espaciar las ejecuciones tiene un beneficio (menos cambios) y un costo "
           "(segmentos viejos). Las barras dicen cuántos cambios al año te ahorras por cada punto de desfase que "
           "aceptas. Pasar de 1 a 2 meses ahorra casi 5 cambios por punto; de 2 a 3, casi 3; de 3 a 4, solo 1,6; "
           "de 4 a 5, 2,1, y de 5 a 6, medio cambio. O sea: hasta 3 meses el canje conviene, después pagas mucho desfase "
           "por muy poca estabilidad. Además 3 meses tiene el menor % de idas y vueltas.")

# 8 fijos vs dinamicos
s = D.content(f"Con umbrales fijos los Oro+ crecen {pc(oro_x)} en 10 meses (con dinámicos, {pc(oro_f)}): "
              "el segmento deja de significar lo mismo", kicker="Umbrales fijos vs dinámicos")
ser = [("Dinámicos (FULL)", [round(100 * d_f.loc[m, "Oro+"] / d_f.loc[M[0], "Oro+"], 1) for m in M]),
       ("Fijos (REASSIGN)", [round(100 * d_x.loc[m, "Oro+"] / d_x.loc[M[0], "Oro+"], 1) for m in M])]
ch = D.line(s, 0.5, 1.7, 6.9, 4.4, [mes(m) for m in M], ser, colors=[NAVY, GOLD], num_fmt="0",
            title="Clientes Oro+ de la cohorte (enero = 100)", dashes=[False, True])
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 95, 125
etiquetar(ch, 0, [v if j == len(M) - 1 else None for j, v in enumerate(ser[0][1])], lambda v: n(v, 0))
etiquetar(ch, 1, [v if j == len(M) - 1 else None for j, v in enumerate(ser[1][1])], lambda v: n(v, 0))
D.table(s, 7.8, 1.75, 4.9, [
    ["Enero → noviembre", "Dinámicos", "Fijos"],
    ["Suben de segmento", pc(c10f.pct_sube), pc(c10x.pct_sube)],
    ["Bajan de segmento", pc(c10f.pct_baja), pc(c10x.pct_baja)],
    ["Clientes Oro+ en nov.", n(d_f.loc[M[-1], "Oro+"]), n(d_x.loc[M[-1], "Oro+"])],
], col_w=[2.3, 1.3, 1.3], size=12, row_h=0.42)
D.bullets(s, 7.8, 3.75, 4.9, 2.4, [
    f"La UB mediana de la cohorte subió {pc(ub_crec)} entre enero y noviembre.",
    "Con la vara fija, los clientes la superan y suben; con la vara dinámica, la vara sube con ellos.",
    f"Por ejecución, los fijos no son más estables: la diferencia es de {n(100 * dif_fx, 1)} puntos o menos.",
], size=13, gap=6)
D.notes(s, "Los umbrales fijos parecen atractivos porque 'no se mueven'. Pero los clientes sí se mueven: su UB creció. "
           "Con la vara fija, cada vez más clientes la superan: en noviembre habría un 22 % más de Oro+ que en enero, y "
           "por cada cliente que baja casi dos suben. Con umbrales dinámicos la proporción se mantiene y Oro+ sigue "
           "siendo 'los que más aportan de su boca y su distribuidor'. Y no se gana estabilidad: por ejecución cambian "
           "casi los mismos clientes en ambos escenarios.")

# 9 por boca
s = D.content("GO cambia casi el doble que BO y PM con cualquier frecuencia; 3 meses sirve para las tres bocas",
              kicker="Por boca")
kb = [1, 3, 6]
D.bar(s, 0.5, 1.75, 7.4, 4.4, ["BO", "PM", "GO"],
      [(f"Cada {k}", [round(100 * bo[("FULL", k, b)], 1) for b in ("BO", "PM", "GO")]) for k in kb],
      colors=[GRIS, GOLD, NAVY], fmt=lambda v: n(v, 1) + " %", title="% de clientes que cambia por ejecución (FULL)", gap=70)
D.table(s, 8.3, 1.75, 4.4, [["Boca", "Clientes", "Cada 3\nfijos"]] + [
    [b, n(coh_boca[b]), pc(bo[("REASSIGN", 3, b)])] for b in ("BO", "PM", "GO")],
    col_w=[1.2, 1.6, 1.6], size=12, row_h=0.45)
D.bullets(s, 8.3, 3.85, 4.4, 2.3, [
    "GO es la boca más chica y la más volátil.",
    "El orden entre frecuencias es el mismo en las tres bocas: no hace falta una frecuencia distinta por boca.",
], size=13, gap=6)
D.notes(s, "Mismo análisis separado por boca de enero. GO se mueve el doble: con actualización trimestral cambia el "
           "12 % de sus clientes por ejecución, contra 6 a 7 % en BO y PM. Pero el patrón es igual en las tres: más "
           "tiempo, más cambio, y la misma curva. Por eso una sola frecuencia para todo CMP es razonable; GO es la "
           "boca a vigilar.")

# 10 recomendacion
s = D.content("Recomendación: recalcular la segmentación CMP cada 3 meses, con umbrales dinámicos", kicker="Cierre")
D.bullets(s, 0.6, 1.8, 7.2, 4.4, [
    [("Cada 3 meses: ", {"bold": True}),
     (f"{pc(k3.pct_estable_prom)} de clientes estables por ejecución, el menor % de idas y vueltas "
      f"({pc(k3.ida_vuelta_pct)}) y desfase de {pc(k3.desfase_prom)}.", {})],
    [("No cada mes: ", {"bold": True}),
     (f"{n(k1.cambios_por_100_clientes_al_anio)} cambios al año por 100 clientes y 1 de cada 5 se deshace.", {})],
    [("No cada 6: ", {"bold": True}),
     (f"ahorra solo {n(k3.cambios_por_100_clientes_al_anio - k6.cambios_por_100_clientes_al_anio)} cambios al año "
      f"por 100 clientes y duplica el desfase.", {})],
    [("Umbrales dinámicos: ", {"bold": True}),
     ("los fijos no dan más estabilidad y en 10 meses inflan los Oro+.", {})],
], size=16, gap=10)
D.box(s, 8.2, 1.8, 4.5, 3.3, fill=LIGHT)
D.text(s, 8.45, 1.95, 4.0, 0.4, "Límites del análisis", size=15, bold=True)
D.bullets(s, 8.45, 2.45, 4.05, 2.6, [
    "11 meses de datos (ene–nov 2026): cada 6 meses o más se apoya en una sola comparación.",
    "Cohorte cerrada: no incluye clientes que entran después de enero.",
    "“Cambios al año” supone que el ritmo observado se repite todo el año.",
    "Cada 11 meses no es medible hasta tener diciembre 2026.",
], size=12, gap=5)
D.text(s, 0.6, 6.3, 12.1, 0.4, "Detalle de cada comparación, definiciones y archivos: ver el documento Word.",
       size=12, color=MUTED)
D.notes(s, "Cierre en una frase: cada 3 meses es donde la segmentación se mantiene estable sin quedarse vieja, y los "
           "umbrales se deben recalcular en cada ejecución. Los límites son honestos: tenemos 11 meses, así que las "
           "frecuencias largas se apoyan en un solo dato; y seguimos solo a los clientes que ya estaban en enero.")

assert D.n <= 10, D.n
PPTX = OUT / "CMP_estabilidad_presentacion.pptx"
D.save(PPTX)

# ================================================================== WORD
K.mpl_style()
W_ = K.Doc("¿Cada cuánto actualizar la segmentación CMP?",
           "Estabilidad de los segmentos con umbrales dinámicos (FULL) y fijos (REASSIGN)",
           "Rama diego-cmp-estabilidad · datos 2026-01 a 2026-11 · 7 de diciembre de 2026")

W_.h1("1. Resumen")
W_.callout("Conclusión", [
    [("Recalcular la segmentación CMP cada 3 meses, con umbrales dinámicos. ", {"bold": True}),
     (f"Con esa frecuencia el {pc(k3.pct_estable_prom)} de los clientes conserva su segmento entre ejecuciones, "
      f"se producen {n(k3.cambios_por_100_clientes_al_anio)} cambios al año por cada 100 clientes (mensual: "
      f"{n(k1.cambios_por_100_clientes_al_anio)}), solo el {pc(k3.ida_vuelta_pct)} de los cambios se deshace en la "
      f"ejecución siguiente (el mínimo) y el desfase promedio es {pc(k3.desfase_prom)} (cada 6 meses: "
      f"{pc(k6.desfase_prom)}).", {})],
    [(f"Los umbrales fijos no dan más estabilidad (diferencia máxima {n(100 * dif_fx, 1)} puntos por ejecución), pero "
      f"en 10 meses inflan los Oro+ en {pc(oro_x)} frente a {pc(oro_f)} con umbrales dinámicos.", {})],
])

W_.h1("2. Pregunta y base")
W_.p("Pregunta: ¿con qué frecuencia conviene actualizar la segmentación transaccional de CMP para que sea estable, "
     "y qué pasa si los umbrales se dejan fijos en lugar de recalcularse?")
W_.bullets([
    "Solo CMP: bocas BO (agrupa BO, MM y AB), PM y GO, según fn_vs2 y fn_universo de sql/00_ddl.sql. CMP no tiene Diamante.",
    "Base fija: los clientes CMP con segmento asignado (Oro+, Oro, Plata o Bronce) en el FULL de enero 2026. "
    "Se los sigue hasta noviembre 2026, último corte disponible.",
    "Se excluye “Sin asignar” (3 meses o menos con compra en la ventana de 12 meses).",
])
W_.table([["Paso", "Clientes"],
          ["Clientes CMP en el FULL de enero 2026", n(meta["cmp_ene_total"])],
          ["(−) Sin asignar", n(meta["cmp_ene_sin_asignar_excluidos"])],
          ["Cohorte analizada", n(meta["cohorte"])]]
         + [[f"   {b}", n(v)] for b, v in coh_boca.items()]
         + [[f"   {sg} en enero", n(v)] for sg, v in coh_seg.items()],
         widths_cm=[10, 4], highlight_rows=(3,), caption="Tabla 1. Construcción de la cohorte.")

W_.h1("3. Método")
W_.h2("3.1 Escenarios")
W_.bullets([
    [("FULL (umbrales dinámicos): ", {"bold": True}),
     ("en cada ejecución se recalculan los umbrales con la UB de 12 meses de todos los clientes (cortes de 25, 50 y "
      "75 % de UB acumulada por boca × SAP). El segmento de cada mes es el FULL de producción de ese corte, "
      "calculado en el experimento de frecuencia.", {})],
    [("REASSIGN (umbrales fijos): ", {"bold": True}),
     ("se congelan los umbrales del FULL de enero 2026 y en cada ejecución se reubica a todos los clientes con su UB "
      "del momento (misma lógica que 03_asignacion_incremental). Si un cliente queda sin umbral para su boca × SAP, "
      "conserva el segmento anterior, como en producción.", {})],
])
W_.p(f"Control: aplicar los umbrales de enero a la UB de enero reproduce el FULL de enero en el "
     f"{pc(meta['qa_reassign_reproduce_full_ene'], 2)} de los clientes.")
W_.h2("3.2 Frecuencias")
W_.p("Para cada k de 1 a 10 se ejecuta en enero y luego cada k meses (enero + k, enero + 2k… hasta noviembre), y se "
     "compara cada ejecución con la anterior: cada mes (ene→feb, feb→mar…), cada 2 meses (ene→mar, mar→may…), "
     "cada 3 meses (ene→abr, abr→jul, jul→oct), etc. Con datos hasta noviembre el salto máximo es de 10 meses "
     "(ene→nov): cada 11 meses caería en diciembre 2026, que aún no existe.")
W_.h2("3.3 Métricas")
W_.bullets([
    [("% estable / % cambia: ", {"bold": True}),
     ("entre los clientes con segmento asignado en las dos ejecuciones, qué parte conserva el segmento y qué parte "
      "sube o baja.", {})],
    [("Cambios al año por cada 100 clientes: ", {"bold": True}),
     ("% que cambia por ejecución × ejecuciones al año (12 / k) × 100. Supone que el ritmo observado se repite.", {})],
    [("Idas y vueltas: ", {"bold": True}),
     ("de los clientes que cambiaron en una ejecución, qué parte regresa a su segmento anterior en la siguiente. "
      "Necesita tres ejecuciones, por eso solo existe hasta k = 5.", {})],
    [("Desfase: ", {"bold": True}),
     ("cada mes, % de clientes cuyo segmento vigente (el de la última ejecución) difiere del que tendrían si se "
      "ejecutara ese mes, en el mismo escenario. Se promedia de febrero a noviembre. También se calcula pesando por UB.",
      {})],
])

W_.h1("4. Resultados mes a mes")
W_.p("Cada fila compara una ejecución con la anterior. Clientes = asignados en ambas ejecuciones.")
for esc, tit in (("FULL", "dinámicos (FULL)"), ("REASSIGN", "fijos (REASSIGN)")):
    t = cmpz[cmpz.escenario == esc]
    rows = [["Cada", "Compara", "Clientes", "Estable", "Cambia", "Sube", "Baja"]]
    for r in t.itertuples():
        rows.append([r.k, f"{mes(r.de)}→{mes(r.a)}", n(r.n_asignados_ambos), pc(r.pct_estable), pc(r.pct_cambia),
                     pc(r.pct_sube), pc(r.pct_baja)])
    W_.table(rows, widths_cm=[1.4, 2.6, 2.4, 2.5, 2.5, 2.5, 2.5], size=8.5,
             caption=f"Tabla {2 if esc == 'FULL' else 3}. Cada comparación, umbrales {tit}.")

fig, ax = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
for a, esc in zip(ax, ("FULL", "REASSIGN")):
    for k, col in zip(ks_m, cols_m):
        v = serie_mensual(esc, k)
        xs = [i for i, x in enumerate(v) if x is not None]
        a.plot(xs, [v[i] for i in xs], marker="o", color=c(col), lw=2.5 if k == 3 else 1.6, label=f"Cada {k}")
    a.set_xticks(range(len(cats)))
    a.set_xticklabels(cats)
    a.set_title("Umbrales dinámicos (FULL)" if esc == "FULL" else "Umbrales fijos (REASSIGN)")
    a.set_ylim(0, 14)
ax[0].set_ylabel("% que cambia vs ejecución anterior")
ax[1].legend(loc="upper right", ncol=2)
W_.figure(fig, caption="Figura 1. % de clientes que cambia frente a la ejecución anterior, en el mes de cada ejecución.")

W_.h1("5. Estabilidad por frecuencia")
rows = [["Cada", "Compar.", "Estable FULL", "Estable fijos", "Cambia FULL", "Cambia fijos", "Cambia FULL (UB)"]]
for k in KS:
    rows.append([k, int(F.loc[k, "comparaciones"]), pc(F.loc[k, "pct_estable_prom"]), pc(X.loc[k, "pct_estable_prom"]),
                 pc(F.loc[k, "pct_cambia_prom"]), pc(X.loc[k, "pct_cambia_prom"]), pc(F.loc[k, "pct_cambia_ub_prom"])])
W_.table(rows, widths_cm=[1.4, 1.8, 2.6, 2.6, 2.6, 2.6, 2.8], size=9, highlight_rows=(3,),
         caption="Tabla 4. Promedio de las comparaciones de cada frecuencia. “UB”: pesando a cada cliente por su UB.")
lf = lag[lag.escenario == "FULL"].set_index("distancia_meses")
W_.p([("Robustez. ", {"bold": True}),
      ("Si en lugar de anclar en enero se toman todos los pares de meses a la misma distancia (feb→may, mar→jun…), el "
       f"resultado casi no cambia: a 3 meses de distancia cambia en promedio el {pc(lf.loc[3, 'pct_cambia_prom'])} "
       f"(rango {pc(lf.loc[3, 'pct_cambia_min'])} a {pc(lf.loc[3, 'pct_cambia_max'])}); a 6 meses, "
       f"{pc(lf.loc[6, 'pct_cambia_prom'])}. Detalle en la hoja robustez_distancia del Excel.", {})])

W_.h1("6. Costo de actualizar seguido y elección de la frecuencia")
rows = [["Cada", "Cambios/año por 100", "Idas y vueltas", "Desfase", "Desfase UB", "Desfase máx."]]
for k in KS:
    r = F.loc[k]
    rows.append([k, n(r.cambios_por_100_clientes_al_anio, 1),
                 pc(r.ida_vuelta_pct) if pd.notna(r.ida_vuelta_pct) else "—", pc(r.desfase_prom),
                 pc(r.desfase_ub_prom), pc(r.desfase_max)])
W_.table(rows, widths_cm=[1.4, 3.4, 2.8, 2.6, 2.8, 2.8], size=9, highlight_rows=(3,),
         caption="Tabla 5. Escenario FULL (umbrales dinámicos). El escenario fijo está en el Excel (resumen_k).")
rows = [["Paso", "Cambios/año evitados por 100", "Puntos de desfase agregados", "Cambios evitados por punto"]]
for r in marg.itertuples():
    rows.append([f"{r.de}→{r.a} meses", n(r.ahorro, 1), n(r.costo, 2), n(r.ratio, 1)])
W_.table(rows, widths_cm=[3, 4.4, 4.4, 4.4], size=9.5,
         caption="Tabla 6. Lo que se gana y lo que se paga al espaciar las ejecuciones un mes más (FULL).")
W_.p(f"Criterio: espaciar las ejecuciones reduce los cambios pero deja segmentos más viejos. Hasta 3 meses, cada punto "
     f"de desfase que se acepta evita entre {n(marg.ratio[1], 1)} y {n(marg.ratio[0], 1)} cambios al año por cada 100 "
     f"clientes; desde 3 meses, entre {n(marg.ratio[2:].min(), 1)} y {n(marg.ratio[2:].max(), 1)}. "
     "Además, 3 meses tiene el menor porcentaje de idas y vueltas. Por eso 3 meses es el punto de equilibrio.")

W_.h1("7. Umbrales fijos frente a dinámicos")
rows = [["Mes", "Oro+ din.", "Oro+ fijos", "Oro din.", "Oro fijos", "Bronce din.", "Bronce fijos"]]
for m in M:
    rows.append([mes(m), n(d_f.loc[m, "Oro+"]), n(d_x.loc[m, "Oro+"]), n(d_f.loc[m, "Oro"]), n(d_x.loc[m, "Oro"]),
                 n(d_f.loc[m, "Bronce"]), n(d_x.loc[m, "Bronce"])])
W_.table(rows, widths_cm=[1.6, 2.4, 2.4, 2.4, 2.4, 2.6, 2.6], size=9,
         caption="Tabla 7. Clientes de la cohorte por segmento, ejecutando cada mes.")
W_.p(f"La UB mediana de la cohorte pasó de S/ {n(ub_med[M[0]])} en enero a S/ {n(ub_med[M[-1]])} en noviembre "
     f"({pc(ub_crec)}). Con umbrales fijos, más clientes superan la vara y suben: entre enero y noviembre sube el "
     f"{pc(c10x.pct_sube)} y baja el {pc(c10x.pct_baja)}; con umbrales dinámicos, {pc(c10f.pct_sube)} y "
     f"{pc(c10f.pct_baja)}.")
for esc, tit in (("FULL", "dinámicos (FULL)"), ("REASSIGN", "fijos (REASSIGN)")):
    mt = mat[esc].drop(columns=[x for x in ("Diamante",) if x in mat[esc].columns])
    W_.table([["Enero \\ noviembre"] + list(mt.columns)] + [[i] + [n(v) for v in r] for i, r in mt.iterrows()],
             widths_cm=[3.2] + [2.2] * len(mt.columns), size=9,
             caption=f"Tabla {8 if esc == 'FULL' else 9}. Segmento en enero frente a noviembre, umbrales {tit}.")

W_.h1("8. Por boca")
rows = [["Boca", "Clientes"] + [f"Cada {k} din." for k in (1, 2, 3, 4, 6)] + ["Cada 3 fijos"]]
for b in ("BO", "PM", "GO"):
    rows.append([b, n(coh_boca[b])] + [pc(bo[("FULL", k, b)]) for k in (1, 2, 3, 4, 6)] + [pc(bo[("REASSIGN", 3, b)])])
W_.table(rows, widths_cm=[1.4, 2.2, 2.1, 2.1, 2.1, 2.1, 2.1, 2.3], size=9,
         caption="Tabla 10. % que cambia por ejecución, según la boca de enero.")
W_.p("GO cambia casi el doble que BO y PM, pero el patrón entre frecuencias es el mismo en las tres bocas.")

W_.h1("9. Límites")
W_.bullets([
    "Once cortes (enero a noviembre 2026): las frecuencias de 6 meses o más se apoyan en una sola comparación; las "
    "idas y vueltas con k = 4 y 5, en una sola terna de ejecuciones.",
    "Cohorte cerrada: no incluye clientes que se incorporan después de enero; mide estabilidad de clientes existentes.",
    "Los cambios al año extrapolan el ritmo observado en 10 meses.",
    "El segmento “ideal” de cada mes es el FULL del experimento de frecuencia, que aplica una guarda a ratios "
    "extremos (|ratio| > 1000) en el paso 01.",
    "Cada 11 meses no es medible hasta tener el corte de diciembre 2026.",
])

W_.h1("10. Archivos y cómo reproducir")
W_.bullets([
    "estabilidad_cmp/estabilidad.py: lee los parquet locales del experimento de frecuencia (solo lectura, sin "
    "BigQuery) y escribe resultados/*.csv, meta.json y estabilidad_cmp.xlsx (solo agregados, sin códigos de cliente).",
    "estabilidad_cmp/docs/generar_docs.py: arma este documento y el PPT desde resultados/.",
    "Los parquet (ideal, resumen, umbrales) vienen del experimento de frecuencia (rama "
    "diego-frecuencia-actualizacion, carpeta experimento_frecuencia/datos) y contienen códigos de cliente: quedan en local.",
])
DOCX = OUT / "CMP_estabilidad_documento.docx"
W_.save(DOCX)
print("OK", PPTX, DOCX, "láminas:", D.n)

if "--render" in sys.argv:
    pags = K.render(PPTX, DOCX, OUT / "_render")
    print("páginas Word:", pags)
