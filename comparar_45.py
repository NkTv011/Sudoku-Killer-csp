"""Compara el resolutor con y sin la regla del 45 sobre un tablero. Uso: python comparar_45.py muy_dificil1.txt"""
import sys, time
from killer_sudoku_csp import KillerSudoku, load_cages, popcount

cages = load_cages(sys.argv[1])
for usar45 in (False, True):
    ks = KillerSudoku(cages, use_45=usar45)
    sols, _ = ks.solve(use_search=False)
    parcial = sols[0] if sols else ks.partial
    sin_fijar = sum(1 for d in parcial if popcount(d) > 1)
    ks2 = KillerSudoku(cages, use_45=usar45)
    t0 = time.time(); s2, nodos = ks2.solve(max_solutions=2); dt = time.time() - t0
    print(("CON" if usar45 else "SIN") + " regla del 45 | celdas sin fijar tras consistencia:", sin_fijar,
          "| nodos de busqueda:", nodos, "| soluciones:", len(s2), f"| tiempo: {dt:.3f}s")
