"""Paso 1: segmentacion FULL de produccion en cada corte mensual del rango.

Cada FULL mensual es a la vez:
  * la "verdad ideal" del mes (segmentacion recalculada con la informacion mas fresca), y
  * la fuente de umbrales / UB por cliente para simular las politicas A, A', B, C y D.

Uso:  python paso1_correr_fulls.py [desde] [hasta]     (por defecto 2025-08-01 .. 2026-11-01)
Es reanudable: salta los cortes que ya tienen umbrales en el dataset del experimento.
"""
import sys
import time

import runner as r

DESDE = sys.argv[1] if len(sys.argv) > 1 else "2025-08-01"
HASTA = sys.argv[2] if len(sys.argv) > 2 else "2026-11-01"
LOG = r.RAIZ / "logs" / "paso1_fulls.jsonl"
LOG.parent.mkdir(exist_ok=True)

r.asegurar_dataset_y_ddl()
cortes = r.meses(DESDE, HASTA)
print(f"dataset={r.DS} | cortes={len(cortes)} ({cortes[0]} → {cortes[-1]})", flush=True)

total_gb, t0 = 0.0, time.time()
for c in cortes:
    if r.full_hecho(c):
        print(f"  -- {c} ya existe, se salta", flush=True)
        continue
    total_gb += r.correr_full(c, LOG)

print(f"\nListo: {total_gb:,.1f} GB facturados en {(time.time() - t0) / 60:,.1f} min", flush=True)
