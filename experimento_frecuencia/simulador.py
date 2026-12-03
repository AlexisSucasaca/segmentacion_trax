"""Motor de simulacion de politicas de actualizacion de la segmentacion.

Replica en numpy la logica de produccion para reevaluar clientes con umbrales congelados
(sql/03_asignacion_incremental.sql + fn_asignar_seg de sql/00_ddl.sql) y usa cada FULL mensual
(sql/03_asignacion_full.sql) como la segmentacion "ideal" de ese mes.

Codigos de segmento: 0 Diamante, 1 Oro+, 2 Oro, 3 Plata, 4 Bronce, 5 Sin asignar.
  -1 = cliente ausente en ese corte;  6 = sin umbrales para su (boca, SAP) -> se resuelve con el segmento previo.

Notacion de cortes: indices 0..T-1 (mensuales).  EVAL(s, u) = clientes con datos del corte u evaluados con
los umbrales calculados en el FULL del corte s (s <= u).  EVAL(u, u) = FULL de u.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

SEGMENTOS = ["0 Diamante", "1 Oro+", "2 Oro", "3 Plata", "4 Bronce", "Sin asignar"]
COD = {s: i for i, s in enumerate(SEGMENTOS)}
SIN_ASIG, SIN_UMBRAL, AUSENTE = 5, 6, -1
GRUPOS_DIAMANTE = {"PA", "LV", "GA"}
HORIZONTES_RUIDO = (3, 6)


# ─────────────────────────────────────────────────────────────────────────────
# Datos
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Datos:
    cortes: list                     # fechas de corte ordenadas
    clientes: np.ndarray             # cod_cliente_dex por indice
    ideal: np.ndarray                # (T, N) int8   segmento FULL del corte
    ub: np.ndarray                   # (T, N) float  UB ajustada de la ventana
    vs2: np.ndarray                  # (T, N) int16  boca vs2 codificada (-1 ausente)
    sap: np.ndarray                  # (T, N) int32  SAP codificado (-1 ausente)
    sin_asignar: np.ndarray          # (T, N) bool   <= 3 meses con venta
    vs2_nombres: list
    sap_nombres: list
    umbrales: dict = field(default_factory=dict)   # s -> DataFrame (vs2c, sapc, min_*)
    umb_diam: dict = field(default_factory=dict)   # s -> array por sapc con min_diamante (nan si no hay)
    es_diam: np.ndarray | None = None              # (n_vs2,) bool: vs2 en grupos Diamante

    @property
    def T(self): return len(self.cortes)

    @property
    def N(self): return len(self.clientes)

    def presente(self, t): return self.ideal[t] >= 0


def cargar(carpeta: Path) -> Datos:
    res = pd.read_parquet(carpeta / "resumen.parquet")
    ide = pd.read_parquet(carpeta / "ideal.parquet")
    umb = pd.read_parquet(carpeta / "umbrales.parquet")
    umd = pd.read_parquet(carpeta / "umbrales_diamante.parquet")

    for nombre, df in (("resumen", res), ("ideal", ide)):
        dup = df.duplicated(["fecha_corte", "cod_cliente_dex"]).sum()
        if dup:
            raise ValueError(f"{nombre}: {dup} filas duplicadas por (corte, cliente)")
    faltan = set(map(tuple, ide[["fecha_corte", "cod_cliente_dex"]].to_numpy())) ^ \
        set(map(tuple, res[["fecha_corte", "cod_cliente_dex"]].to_numpy()))
    if faltan:
        raise ValueError(f"resumen e ideal no tienen los mismos (corte, cliente): {len(faltan)} diferencias")
    desconocidos = set(ide["seg"].unique()) - set(SEGMENTOS)
    if desconocidos:
        raise ValueError(f"Segmentos no reconocidos en ideal: {desconocidos}")

    cortes = sorted(res["fecha_corte"].unique())
    t_de = {c: i for i, c in enumerate(cortes)}
    clientes = np.array(sorted(set(res["cod_cliente_dex"]) | set(ide["cod_cliente_dex"])), dtype=np.int64)
    i_de = pd.Series(np.arange(len(clientes)), index=clientes)
    vs2_nombres = sorted(set(res["vs2"].dropna()) | set(umb["vs2"].dropna()))
    sap_nombres = sorted(set(res["sap"].dropna()) | set(umb["sap"].dropna()) | set(umd["sap"].dropna()))
    vs2_de = {v: i for i, v in enumerate(vs2_nombres)}
    sap_de = {v: i for i, v in enumerate(sap_nombres)}

    T, N = len(cortes), len(clientes)
    ideal = np.full((T, N), AUSENTE, np.int8)
    ub = np.full((T, N), np.nan)
    vs2 = np.full((T, N), -1, np.int16)
    sap = np.full((T, N), -1, np.int32)
    sin_asignar = np.zeros((T, N), bool)

    t_res = res["fecha_corte"].map(t_de).to_numpy()
    i_res = i_de[res["cod_cliente_dex"]].to_numpy()
    ub[t_res, i_res] = res["ub"].to_numpy(float)
    vs2[t_res, i_res] = res["vs2"].map(vs2_de).fillna(-1).to_numpy(np.int16)
    sap[t_res, i_res] = res["sap"].map(sap_de).fillna(-1).to_numpy(np.int32)
    sin_asignar[t_res, i_res] = res["sin_asignar"].to_numpy(bool)

    t_ide = ide["fecha_corte"].map(t_de).to_numpy()
    i_ide = i_de[ide["cod_cliente_dex"]].to_numpy()
    ideal[t_ide, i_ide] = ide["seg"].map(COD).to_numpy(np.int8)

    d = Datos(cortes, clientes, ideal, ub, vs2, sap, sin_asignar, vs2_nombres, sap_nombres)
    d.es_diam = np.array([v.upper() in GRUPOS_DIAMANTE for v in vs2_nombres])

    umb = umb.assign(vs2c=umb["vs2"].map(vs2_de), sapc=umb["sap"].map(sap_de))
    for c, g in umb.groupby("fecha_corte"):
        d.umbrales[t_de[c]] = g[["vs2c", "sapc", "min_oro_plus", "min_oro", "min_plata", "min_bronce"]]
    for c, g in umd.groupby("fecha_corte"):
        arr = np.full(len(sap_nombres), np.nan)
        arr[g["sap"].map(sap_de).to_numpy()] = g["min_diamante"].to_numpy(float)
        d.umb_diam[t_de[c]] = arr
    return d


# ─────────────────────────────────────────────────────────────────────────────
# Evaluacion con umbrales congelados (replica de 03_asignacion_incremental, modo REASSIGN)
# ─────────────────────────────────────────────────────────────────────────────
def fn_asignar_seg(ub, m_op, m_o, m_p, m_b):
    """Version vectorizada de fn_asignar_seg (00_ddl.sql). Comparaciones con NaN = FALSE, igual que NULL."""
    out = np.full(ub.shape, 1, np.int8)                       # ELSE '1 Oro+'
    out[~np.isnan(m_o)] = 2
    out[~np.isnan(m_p)] = 3
    out[~np.isnan(m_b)] = 4
    out[ub >= m_b] = 4
    out[ub >= m_p] = 3
    out[ub >= m_o] = 2
    out[ub >= m_op] = 1
    todos_nulos = np.isnan(m_op) & np.isnan(m_o) & np.isnan(m_p) & np.isnan(m_b)
    out[todos_nulos] = 4
    return out


def evaluar(d: Datos, s: int, u: int, con_diamante: bool = True, forzar_umbrales: bool = False) -> np.ndarray:
    """EVAL(s, u): segmento de cada cliente del corte u con los umbrales del FULL s.
    Devuelve codigos 0-5, SIN_UMBRAL (6) o AUSENTE (-1).
    forzar_umbrales=True aplica los umbrales aun con s == u (QA: debe reproducir el FULL)."""
    if s == u and con_diamante and not forzar_umbrales:
        return d.ideal[u].copy()
    out = np.full(d.N, AUSENTE, np.int8)
    pres = d.presente(u)
    idx = np.flatnonzero(pres)
    claves = pd.DataFrame({"vs2c": d.vs2[u, idx], "sapc": d.sap[u, idx]})
    m = claves.merge(d.umbrales[s], on=["vs2c", "sapc"], how="left", indicator=True, validate="many_to_one")
    ub = d.ub[u, idx]
    seg = fn_asignar_seg(ub, *(m[c].to_numpy(float) for c in ("min_oro_plus", "min_oro", "min_plata", "min_bronce")))
    sin_umbral = (m["_merge"] == "left_only").to_numpy()             # = u.cod_cliente_alicorp_actual IS NULL
    seg = np.where(sin_umbral, SIN_UMBRAL, seg)
    seg = np.where(d.sin_asignar[u, idx], SIN_ASIG, seg)           # 'Sin asignar' no se marca como sin umbral
    if con_diamante and s in d.umb_diam:
        vs2c = d.vs2[u, idx]
        en_grupo = np.where(vs2c >= 0, d.es_diam[np.clip(vs2c, 0, None)], False)
        sapc = d.sap[u, idx]
        min_d = np.where(sapc >= 0, d.umb_diam[s][np.clip(sapc, 0, None)], np.nan)
        seg = np.where(en_grupo & (ub >= min_d), 0, seg)            # Diamante tiene prioridad (como en REASSIGN)
    out[idx] = seg
    return out


def resolver(e: np.ndarray, previo: np.ndarray) -> np.ndarray:
    """SIN_UMBRAL -> conserva el segmento previo asignado (0-4) o 'Sin asignar' (sin_umbral_conservar = TRUE)."""
    r = e.copy()
    m = r == SIN_UMBRAL
    r[m] = np.where((previo[m] >= 0) & (previo[m] <= 4), previo[m], SIN_ASIG)
    return r


def vigente_para(held: np.ndarray, pres_t: np.ndarray) -> np.ndarray:
    """Segmento 'publicado' que ve cada cliente del ideal t: si no estaba en la segmentacion vigente -> Sin asignar."""
    h = held[pres_t]
    return np.where(h >= 0, h, SIN_ASIG)


def metricas_error(d: Datos, held: np.ndarray, t: int) -> dict:
    pres = d.presente(t)
    h = vigente_para(held, pres)
    i = d.ideal[t, pres]
    w = np.nan_to_num(np.clip(d.ub[t, pres], 0, None))
    dif = h != i
    ambos = (h <= 4) & (i <= 4)
    existentes = held[pres] >= 0                                    # ya estaban en la segmentacion vigente
    return {
        "n": int(pres.sum()),
        "err": float(dif.mean()),
        "err_existentes": float(dif[existentes].mean()) if existentes.any() else np.nan,
        "err_ub": float((dif * w).sum() / w.sum()) if w.sum() > 0 else np.nan,
        "err_asignados": float(dif[i <= 4].mean()),                 # solo clientes que el ideal asigna
        "dist_ord": float(np.abs(h[ambos].astype(int) - i[ambos]).mean()) if ambos.any() else np.nan,
        "tvd_mezcla": float(0.5 * np.abs(np.bincount(h, minlength=6) / len(h)
                                         - np.bincount(i, minlength=6) / len(i)).sum()),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Motor 1: edad de umbrales x edad de clientes (estado estacionario)
# ─────────────────────────────────────────────────────────────────────────────
def motor_edad(d: Datos) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Para cada terna s <= u <= t: segmentacion vigente = EVAL(s, u); se compara con el ideal de t.
    d1 = u - s (antiguedad de los umbrales al evaluar clientes), d2 = t - u (antiguedad de la evaluacion).
    Ademas, por par (u, t): cuanto se explica solo por movimiento de clientes (umbrales fijos)."""
    filas, filas_vs2 = [], []
    T = d.T
    evals = {}
    for s in range(T):
        for u in range(s, T):
            e = evaluar(d, s, u)
            n_su = int((e == SIN_UMBRAL).sum())
            evals[(s, u)] = e
            held = resolver(e, d.ideal[s])
            for t in range(u, T):
                pres = d.presente(t)
                m = metricas_error(d, held, t)
                filas.append({"s": s, "u": u, "t": t, "d1": u - s, "d2": t - u, "n_sin_umbral": n_su, **m})
                # dispersion por boca vs2
                h = vigente_para(held, pres)
                dif = (h != d.ideal[t, pres]).astype(float)
                g = d.vs2[t, pres].astype(int)
                ok = g >= 0
                n_g = np.bincount(g[ok], minlength=len(d.vs2_nombres))
                e_g = np.bincount(g[ok], weights=dif[ok], minlength=len(d.vs2_nombres))
                for k, nombre in enumerate(d.vs2_nombres):
                    if n_g[k]:
                        filas_vs2.append({"s": s, "u": u, "t": t, "d1": u - s, "d2": t - u,
                                          "vs2": nombre, "n": int(n_g[k]), "err": e_g[k] / n_g[k]})
    edad = pd.DataFrame(filas)

    # Descomposicion (umbrales del FULL u fijos): FULL u vs EVAL(u, t) = solo movimiento de clientes;
    # EVAL(u, t) vs FULL t = solo movimiento de umbrales.
    desc = []
    for u in range(T):
        for t in range(u + 1, T):
            pres = d.presente(t) & d.presente(u)
            e_ut = resolver(evals[(u, t)], d.ideal[u])
            desc.append({
                "u": u, "t": t, "a": t - u, "n_comunes": int(pres.sum()),
                "cambio_total": float((d.ideal[u, pres] != d.ideal[t, pres]).mean()),
                "cambio_por_clientes": float((d.ideal[u, pres] != e_ut[pres]).mean()),
                "cambio_por_umbrales": float((e_ut[pres] != d.ideal[t, pres]).mean()),
            })
    return edad, pd.DataFrame(filas_vs2), pd.DataFrame(desc)


def error_estacionario(edad: pd.DataFrame, kc: int, ku: int, col: str = "err") -> tuple[float, int]:
    """Error medio por mes en un ciclo de ku meses: clientes reevaluados cada kc, umbrales recalculados cada ku.
    Promedia E(d1, d2) sobre las posiciones del ciclo. Devuelve (error, min de ternas que respaldan una celda)."""
    E = edad.groupby(["d1", "d2"])[col].agg(["mean", "size"])
    vals, soporte = [], []
    for m in range(ku):
        d1, d2 = m - m % kc, m % kc
        if (d1, d2) not in E.index:
            return np.nan, 0
        vals.append(E.loc[(d1, d2), "mean"])
        soporte.append(E.loc[(d1, d2), "size"])
    return float(np.mean(vals)), int(min(soporte))


# ─────────────────────────────────────────────────────────────────────────────
# Motor 2: trayectorias (politicas dependientes de la historia, cambios y ping-pong)
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Politica:
    nombre: str
    familia: str          # A, A', B, C, D
    kc: int | None = None      # cada cuantos meses se reevaluan clientes
    ku: int | None = None      # cada cuantos meses se recalculan umbrales (None = nunca en el horizonte)
    tau: float | None = None   # D: umbral de deriva que dispara la actualizacion
    tau_col: str = "err"
    # A': recalculo adicional solo para algunas bocas vs2, p. ej. (("GO", "LV"), 2). Los umbrales son por
    # (boca vs2, SAP), asi que recalcular una boca no altera las demas (aprox.: Diamante agrupa PA/LV/GA).
    ku_bocas: tuple | None = None


def error_por_boca(d: Datos, held: np.ndarray, t: int) -> dict:
    pres = d.presente(t)
    dif = (vigente_para(held, pres) != d.ideal[t, pres]).astype(float)
    g = d.vs2[t, pres].astype(int)
    ok = g >= 0
    n = np.bincount(g[ok], minlength=len(d.vs2_nombres))
    e = np.bincount(g[ok], weights=dif[ok], minlength=len(d.vs2_nombres))
    return {f"err_{v}": e[i] / n[i] for i, v in enumerate(d.vs2_nombres) if n[i]}


def simular(d: Datos, pol: Politica, o: int, por_boca: bool = False) -> pd.DataFrame:
    """Simula la politica desde el origen o (FULL en o) hasta el ultimo corte."""
    held = d.ideal[o].copy()                 # en el origen se publica un FULL
    vs2_held = d.vs2[o].copy()
    s_cur = o
    ultimo_cambio = None                     # (previo, nuevo) de la ultima actualizacion, para ping-pong
    filas = [{"t": o, "edad": 0, "actualiza": True, "recalcula_umbrales": True, **metricas_error(d, held, o)}]
    for t in range(o + 1, d.T):
        pres = d.presente(t)
        m_t = t - o
        nuevo, recalc = None, False

        if pol.familia == "D":
            if metricas_error(d, held, t)[pol.tau_col] > pol.tau:
                nuevo, recalc = d.ideal[t].copy(), True
        elif pol.familia in ("A'", "D'"):
            if pol.familia == "A'" and pol.ku and m_t % pol.ku == 0:
                nuevo, recalc = d.ideal[t].copy(), True
            else:   # NEXT_MONTH: solo 'Sin asignar', nuevos y cambios de boca; no evalua Diamante
                e = resolver(evaluar(d, s_cur, t, con_diamante=False), held)
                prev_asig = (held >= 0) & (held <= 4)
                cambio_boca = vs2_held != d.vs2[t]
                diam_sale = (held == 0) & ~np.where(d.vs2[t] >= 0, d.es_diam[np.clip(d.vs2[t], 0, None)], False)
                reeval = pres & (~prev_asig | (cambio_boca & (held != 0)) | diam_sale)
                nuevo = held.copy()
                nuevo[reeval] = e[reeval]
                if pol.ku_bocas and m_t % pol.ku_bocas[1] == 0:
                    codigos = [d.vs2_nombres.index(b) for b in pol.ku_bocas[0] if b in d.vs2_nombres]
                    sub = pres & np.isin(d.vs2[t], codigos)
                    nuevo[sub] = d.ideal[t, sub]
                # D': incorporacion mensual + FULL solo si la segmentacion resultante se desvia mas de tau del ideal
                if pol.familia == "D'":
                    tentativo = held.copy()
                    tentativo[pres] = nuevo[pres]
                    if metricas_error(d, tentativo, t)[pol.tau_col] > pol.tau:
                        nuevo, recalc = d.ideal[t].copy(), True
        else:       # calendario: A, B, C
            if m_t % pol.kc == 0:
                if pol.ku and m_t % pol.ku == 0:
                    nuevo, recalc = d.ideal[t].copy(), True
                else:
                    nuevo = resolver(evaluar(d, s_cur, t), held)

        fila = {"t": t, "actualiza": nuevo is not None, "recalcula_umbrales": recalc}
        if nuevo is not None:
            publicado = held.copy()
            publicado[pres] = nuevo[pres]               # ausentes en t conservan su segmento (como en produccion)
            comunes = pres & (held >= 0)
            cambia = comunes & (publicado != held)
            asig = comunes & (held <= 4) & (publicado <= 4)
            reclasif = cambia & asig                    # cambio entre segmentos asignados (el que mueve la gestion comercial)
            fila.update({
                "n_comunes": int(comunes.sum()),
                "cambia": float(cambia.sum() / max(comunes.sum(), 1)),
                "cambia_asignados": float(reclasif.sum() / max(asig.sum(), 1)),
                "n_reclasif": int(reclasif.sum()),
            })
            # Senal vs ruido: a h meses, ¿el ideal confirma la reclasificacion o vuelve al segmento anterior?
            for h in HORIZONTES_RUIDO:
                if t + h < d.T:
                    fut = d.ideal[t + h]
                    fila[f"rec_eval_{h}m"] = int((reclasif & (fut >= 0)).sum())
                    fila[f"rec_confirma_{h}m"] = int((reclasif & (fut == publicado)).sum())
                    fila[f"rec_revierte_{h}m"] = int((reclasif & (fut == held)).sum())
            if ultimo_cambio is not None:
                p0, n0 = ultimo_cambio
                cambio_ant = (n0 != p0) & (p0 >= 0) & (n0 >= 0) & pres
                revierte = cambio_ant & (publicado == p0)
                fila.update({"pp_cambiaron_antes": int(cambio_ant.sum()), "pp_revierten": int(revierte.sum())})
            ultimo_cambio = (held.copy(), publicado.copy())
            held = publicado
            vs2_held = np.where(pres, d.vs2[t], vs2_held)
            if recalc:
                s_cur = t
        fila["edad_umbrales"] = t - s_cur
        fila.update(metricas_error(d, held, t))
        if por_boca:
            fila.update(error_por_boca(d, held, t))
        filas.append(fila)
    df = pd.DataFrame(filas)
    df.insert(0, "origen", o)
    df.insert(0, "politica", pol.nombre)
    df.insert(1, "familia", pol.familia)
    return df


def politicas_calendario(ks=(1, 2, 3, 4, 6, 9, 12)) -> list[Politica]:
    pols = []
    for kc in ks:
        pols.append(Politica(f"A kc={kc}", "A", kc=kc, ku=None))                  # umbrales fijos
        pols.append(Politica(f"B k={kc}", "B", kc=kc, ku=kc))                     # recalculo completo
        for ku in ks:
            if ku > kc and ku % kc == 0:
                pols.append(Politica(f"C kc={kc} ku={ku}", "C", kc=kc, ku=ku))    # hibrida
    return pols


def politicas_baseline(kus=(None, 2, 3, 4, 6, 9, 12)) -> list[Politica]:
    """A': NEXT_MONTH mensual (incorporacion de nuevos y 'Sin asignar') + FULL cada ku meses (None = nunca)."""
    return [Politica(f"A' ku={'nunca' if ku is None else ku}", "A'", kc=1, ku=ku) for ku in kus]


def politicas_disparador(taus=(0.01, 0.02, 0.03, 0.05, 0.075, 0.10, 0.15, 0.20), col="err") -> list[Politica]:
    """D: sin incorporacion mensual; FULL cuando la segmentacion vigente se desvia mas de tau del ideal."""
    return [Politica(f"D tau={t:.3f} ({col})", "D", tau=t, tau_col=col) for t in taus]


def politicas_disparador_incremental(taus=(0.02, 0.03, 0.04, 0.05, 0.06, 0.075, 0.10, 0.125, 0.15),
                                     col="err") -> list[Politica]:
    """D': NEXT_MONTH mensual + FULL cuando la desviacion supera tau."""
    return [Politica(f"D' tau={t:.3f} ({col})", "D'", kc=1, tau=t, tau_col=col) for t in taus]
