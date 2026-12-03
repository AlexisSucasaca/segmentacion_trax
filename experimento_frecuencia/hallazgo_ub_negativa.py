"""SKUs con UB negativa mes a mes, 2026 (canal DEX / PEN / grupo de precio D1, mismo filtro que los ratios del paso 01).

Entrada (descargada en solo lectura, carpeta datos/):
  kpi_sku_dex_mes_2026.parquet  cr_contabilidad_gestion_kpi agregado por (periodo, material, DEX, familia, categoria)
  cr_material.parquet           maestro de materiales
  dex_dim.parquet               cr_cliente_alicorp (nombre y region del DEX)
Salida: hallazgos/ub_negativa_sku_2026.xlsx  (no versionado)
"""
from pathlib import Path

import db_dtypes  # noqa: F401  (tipo fecha de BigQuery en parquet)
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
SALIDA = RAIZ / "hallazgos" / "ub_negativa_sku_2026.xlsx"
SALIDA.parent.mkdir(exist_ok=True)

# ── Datos ────────────────────────────────────────────────────────────────────
k = pd.read_parquet(DATOS / "kpi_sku_dex_mes_2026.parquet")
mat = pd.read_parquet(DATOS / "cr_material.parquet")
dex = pd.read_parquet(DATOS / "dex_dim.parquet")
for c in ("venta_bruta", "utilidad_bruta", "comision_dex", "volumen"):
    k[c] = k[c].astype(float)
k["mes"] = pd.to_datetime(k["periodo"].astype(str)).dt.strftime("%Y-%m")
MESES = sorted(k["mes"].unique())

mat = mat.rename(columns={"des_material_historico": "descripcion", "des_familia": "familia",
                          "des_categoria": "categoria", "des_negocio": "negocio",
                          "des_estado_material": "estado_material"})
mat_cols = ["cod_material", "descripcion", "familia", "categoria", "negocio", "estado_material"]

# Familia/categoria por SKU: la combinacion con mas venta absoluta en el anio (un SKU puede traer varias)
fc = (k.assign(abs_vb=k["venta_bruta"].abs())
       .groupby(["cod_material", "cod_familia", "cod_categoria"])["abs_vb"].sum().reset_index()
       .sort_values("abs_vb", ascending=False).drop_duplicates("cod_material")[["cod_material", "cod_familia", "cod_categoria"]])


def tipo_ub_negativa(venta, ub):
    return np.select(
        [venta <= 0, venta < 1, ub < -venta],
        ["1 Sin venta (venta <= 0)", "2 Venta casi cero (< S/1)", "3 Perdida mayor a la venta"],
        "4 Margen negativo con venta")


# SKU x mes (total canal DEX)
sm = (k.groupby(["mes", "cod_material"])
       .agg(venta=("venta_bruta", "sum"), ub=("utilidad_bruta", "sum"), volumen=("volumen", "sum"),
            dex_total=("sap_dex", "nunique"))
       .reset_index())
dex_neg = (k[k["utilidad_bruta"] < 0].groupby(["mes", "cod_material"])["sap_dex"].nunique()
           .rename("dex_ub_neg").reset_index())
sm = sm.merge(dex_neg, on=["mes", "cod_material"], how="left").fillna({"dex_ub_neg": 0})
neg = sm[sm["ub"] < 0].copy()
neg["tipo"] = tipo_ub_negativa(neg["venta"].to_numpy(), neg["ub"].to_numpy())
neg = (neg.merge(fc, on="cod_material", how="left").merge(mat[mat_cols], on="cod_material", how="left")
          .fillna({"descripcion": "(no esta en cr_material)"})
          .sort_values(["mes", "ub"]))

# Matriz SKU x mes: SKUs con UB < 0 en al menos un mes; UB de todos los meses
skus_neg = neg["cod_material"].unique()
matriz = (sm[sm["cod_material"].isin(skus_neg)]
          .pivot_table(index="cod_material", columns="mes", values="ub", aggfunc="sum")
          .reindex(columns=MESES).reset_index())
matriz = (matriz.merge(fc, on="cod_material", how="left").merge(mat[mat_cols], on="cod_material", how="left")
                .fillna({"descripcion": "(no esta en cr_material)"}))
matriz["_orden"] = matriz[MESES].clip(upper=0).sum(axis=1)
matriz = matriz.sort_values("_orden").drop(columns="_orden")

# Detalle SKU x DEX x mes con UB < 0
det = k[k["utilidad_bruta"] < 0].copy()
det = (det.merge(dex.drop_duplicates("sap_dex"), on="sap_dex", how="left")
          .merge(mat[["cod_material", "descripcion"]], on="cod_material", how="left")
          .fillna({"descripcion": "(no esta en cr_material)", "nom_cliente": "(no esta en cr_cliente_alicorp)"})
          .sort_values(["mes", "utilidad_bruta"]))

# ── Excel ────────────────────────────────────────────────────────────────────
F = "Arial"
H_FONT = Font(name=F, bold=True, color="FFFFFF")
H_FILL = PatternFill("solid", fgColor="1F4E78")
BASE = Font(name=F)
NEG_FILL = PatternFill("solid", fgColor="F8D7DA")
NUM = "#,##0;(#,##0);-"
NUM2 = "#,##0.00;(#,##0.00);-"
PCT = "0.0%;(0.0%);-"

wb = Workbook()


def escribir(ws, df, formatos, anchos=None):
    ws.append(list(df.columns))
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and np.isnan(v)) else v for v in row])
    for c in ws[1]:
        c.font, c.fill = H_FONT, H_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for col_idx, col in enumerate(df.columns, start=1):
        letra = get_column_letter(col_idx)
        fmt = formatos.get(col)
        for cell in ws[letra][1:]:
            cell.font = BASE
            if fmt:
                cell.number_format = fmt
        ws.column_dimensions[letra].width = (anchos or {}).get(col, max(12, min(45, len(str(col)) + 4)))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


# Hoja: SKU x mes (UB < 0)
ws = wb.active
ws.title = "SKU x mes"
cols = ["mes", "cod_material", "descripcion", "cod_familia", "familia", "cod_categoria", "categoria",
        "negocio", "estado_material", "venta", "ub", "margen", "tipo", "dex_ub_neg", "dex_total", "volumen"]
neg_x = neg.assign(margen=None)[cols].rename(columns={
    "venta": "Venta bruta (S/)", "ub": "UB (S/)", "margen": "Margen UB / venta",
    "dex_ub_neg": "DEX con UB < 0", "dex_total": "DEX con movimiento", "volumen": "Volumen"})
escribir(ws, neg_x, {"Venta bruta (S/)": NUM2, "UB (S/)": NUM2, "Margen UB / venta": PCT, "Volumen": NUM2},
         {"descripcion": 42, "familia": 26, "categoria": 26, "tipo": 28, "estado_material": 30})
c_v, c_u, c_m = (get_column_letter(neg_x.columns.get_loc(n) + 1) for n in ("Venta bruta (S/)", "UB (S/)", "Margen UB / venta"))
for r in range(2, ws.max_row + 1):
    ws[f"{c_m}{r}"] = f'=IF({c_v}{r}>0,{c_u}{r}/{c_v}{r},"")'
    ws[f"{c_m}{r}"].number_format = PCT
    ws[f"{c_m}{r}"].font = BASE
N_SM = ws.max_row
col_tipo = get_column_letter(neg_x.columns.get_loc("tipo") + 1)

# Hoja: Matriz SKU (UB de cada mes, SKUs con algun mes negativo)
wm = wb.create_sheet("Matriz SKU")
mcols = ["cod_material", "descripcion", "cod_familia", "familia", "categoria", "estado_material", *MESES]
mx = matriz[mcols].copy()
mx["Meses con UB < 0"] = None
mx["UB negativa acumulada (S/)"] = None
mx["UB total 2026 (S/)"] = None
escribir(wm, mx, {**{m: NUM for m in MESES}, "UB negativa acumulada (S/)": NUM, "UB total 2026 (S/)": NUM},
         {"descripcion": 42, "familia": 26, "categoria": 26, "estado_material": 30})
c_ini = get_column_letter(mcols.index(MESES[0]) + 1)
c_fin = get_column_letter(mcols.index(MESES[-1]) + 1)
base_col = len(mcols)
for r in range(2, wm.max_row + 1):
    rng = f"{c_ini}{r}:{c_fin}{r}"
    for j, f in enumerate((f'=COUNTIF({rng},"<0")', f'=SUMIF({rng},"<0")', f"=SUM({rng})"), start=1):
        cell = wm.cell(row=r, column=base_col + j, value=f)
        cell.font = BASE
        cell.number_format = "0" if j == 1 else NUM
wm.conditional_formatting.add(f"{c_ini}2:{c_fin}{wm.max_row}",
                              CellIsRule(operator="lessThan", formula=["0"], fill=NEG_FILL))

# Hoja: Detalle DEX
wd = wb.create_sheet("Detalle DEX")
dcols = ["mes", "sap_dex", "nom_cliente", "des_region", "cod_material", "descripcion", "cod_familia",
         "cod_categoria", "venta_bruta", "utilidad_bruta", "comision_dex", "volumen"]
dx = det[dcols].rename(columns={"nom_cliente": "DEX", "des_region": "Region", "venta_bruta": "Venta bruta (S/)",
                                "utilidad_bruta": "UB (S/)", "comision_dex": "Comision DEX (S/)", "volumen": "Volumen"})
dx["Margen UB / venta"] = None
escribir(wd, dx, {"Venta bruta (S/)": NUM2, "UB (S/)": NUM2, "Comision DEX (S/)": NUM2, "Volumen": NUM2},
         {"DEX": 40, "descripcion": 42})
cv, cu, cm = (get_column_letter(dx.columns.get_loc(n) + 1) for n in ("Venta bruta (S/)", "UB (S/)", "Margen UB / venta"))
for r in range(2, wd.max_row + 1):
    wd[f"{cm}{r}"] = f'=IF({cv}{r}>0,{cu}{r}/{cv}{r},"")'
    wd[f"{cm}{r}"].number_format = PCT
    wd[f"{cm}{r}"].font = BASE

# Hoja: Resumen mensual (formulas sobre 'SKU x mes'; SKUs con movimiento = dato de entrada)
wr = wb.create_sheet("Resumen mensual", 0)
skus_mes = sm.groupby("mes")["cod_material"].nunique()
tipos = ["1 Sin venta (venta <= 0)", "2 Venta casi cero (< S/1)", "3 Perdida mayor a la venta", "4 Margen negativo con venta"]
enc = ["Mes", "SKUs con movimiento", "SKUs con UB < 0", "% SKUs con UB < 0", "UB negativa (S/)", *[f"SKUs tipo {t}" for t in tipos]]
wr.append(enc)
rng_mes = f"'SKU x mes'!$A$2:$A${N_SM}"
rng_ub = f"'SKU x mes'!${c_u}$2:${c_u}${N_SM}"
rng_tipo = f"'SKU x mes'!${col_tipo}$2:${col_tipo}${N_SM}"
for i, m in enumerate(MESES, start=2):
    wr.append([m, int(skus_mes[m]), f"=COUNTIF({rng_mes},A{i})", f"=IF(B{i}>0,C{i}/B{i},0)",
               f"=SUMIF({rng_mes},A{i},{rng_ub})",
               *[f'=COUNTIFS({rng_mes},A{i},{rng_tipo},"{t}")' for t in tipos]])
tot = len(MESES) + 2
wr.append(["Total 2026", None, f"=SUM(C2:C{tot - 1})", None, f"=SUM(E2:E{tot - 1})",
           *[f"=SUM({get_column_letter(6 + j)}2:{get_column_letter(6 + j)}{tot - 1})" for j in range(len(tipos))]])
for c in wr[1]:
    c.font, c.fill = H_FONT, H_FILL
    c.alignment = Alignment(wrap_text=True, vertical="center")
for row in wr.iter_rows(min_row=2):
    for c in row:
        c.font = Font(name=F, bold=row[0].row == tot)
    row[1].number_format = NUM
    row[2].number_format = NUM
    row[3].number_format = PCT
    row[4].number_format = NUM
    for c in row[5:]:
        c.number_format = NUM
wr.column_dimensions["A"].width = 12
for j in range(2, len(enc) + 1):
    wr.column_dimensions[get_column_letter(j)].width = 18
wr.row_dimensions[1].height = 45
wr.freeze_panes = "B2"
nota = tot + 2
for i, linea in enumerate([
    "Notas",
    "Fuente: cr_contabilidad_gestion_kpi (prod, solo lectura), periodos 2026-01 a 2026-10 (nov y dic aun sin datos con este filtro).",
    "Filtro: des_cluster_canal = 'DEX', cod_moneda = 'PEN', cod_grupo_precio = 'D1' (el mismo de los ratios de la segmentacion).",
    "UB = SUM(mnt_utilidad_bruta) del SKU en todo el canal DEX del mes. 'SKUs con movimiento' = SKUs con al menos una fila en el mes (dato de la extraccion).",
    "Tipos: 1 sin venta (solo ajustes); 2 venta < S/1; 3 perdida mayor que la venta (UB < -venta); 4 margen negativo con venta normal.",
    "Los tipos 1-3 son los que generan ratios absurdos en la segmentacion (ej. SAP 1000009493 fam B91/cat 097 en el corte 2026-07).",
    "Alerta: en ene-26 los codigos 8326946 / 8326949 / 8326950 (fam B70-B71, cat 046, sin maestro) suman +111 MM de UB con ~S/9 mil de venta.",
    "Alerta: en jul-26 y oct-26 aparecen 200+ codigos de cliente con forma de cliente final clasificados como canal DEX.",
], start=nota):
    c = wr.cell(row=i, column=1, value=linea)
    c.font = Font(name=F, bold=(i == nota), italic=(i != nota))

wb.save(SALIDA)
print(f"{SALIDA} | SKU-mes con UB<0: {len(neg):,} | SKUs distintos: {len(skus_neg):,} | detalle DEX: {len(det):,}")
