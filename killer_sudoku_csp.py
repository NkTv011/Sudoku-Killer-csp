#!/usr/bin/env python3
"""
Killer Sudoku 9x9 como CSP: consistencia (propagacion) + busqueda (backtracking).

Modelo
------
Variables : 81 celdas X[r][c], r,c en 0..8
Dominios  : {1..9}  (representados como mascara de bits, bit v-1 = valor v)
Restricciones:
  R1. all-different en cada fila, columna y caja 3x3 (27 unidades)
  R2. cada jaula (cage): all-different entre sus celdas y suma = objetivo
  R3. (redundantes / implicadas) regla del 45: para regiones formadas por
      filas, columnas o cajas completas, las celdas "innies" y "outies"
      tienen una suma conocida. Se agregan como restricciones de suma extra.

Consistencia
------------
  - Arco-consistencia sobre all-different (eliminacion de valores fijados
    en los pares de celdas vinculadas) + "hidden singles" por unidad.
  - Consistencia de arco generalizada (GAC) para las restricciones de suma:
    un valor v de una celda se conserva solo si existe una asignacion
    distinta (all-different) del resto de celdas de la jaula con la suma
    objetivo.
Busqueda
--------
  - Backtracking con heuristica MRV (menor dominio) y desempate por grado,
    propagando consistencia tras cada decision (MAC).
"""
import sys
import json
import time
import random
from functools import lru_cache

ALL = 0b111111111  # valores 1..9

# ----------------------------------------------------------------- utilidades
def bits(m):
    """Lista de valores contenidos en la mascara m."""
    return [v + 1 for v in range(9) if m >> v & 1]


def popcount(m):
    return bin(m).count("1")


def rc(i):
    return divmod(i, 9)


# ----------------------------------------------------------------- unidades
def build_units():
    units = []
    for r in range(9):
        units.append([r * 9 + c for c in range(9)])
    for c in range(9):
        units.append([r * 9 + c for r in range(9)])
    for br in range(3):
        for bc in range(3):
            units.append([(br * 3 + r) * 9 + bc * 3 + c
                          for r in range(3) for c in range(3)])
    return units


UNITS = build_units()
PEERS = [set() for _ in range(81)]
for u in UNITS:
    for a in u:
        for b in u:
            if a != b:
                PEERS[a].add(b)
PEERS = [sorted(p) for p in PEERS]
UNITS_OF = [[u for u in UNITS if i in u] for i in range(81)]


# ------------------------------------------- consistencia de restricciones suma
@lru_cache(maxsize=400000)
def _sum_support(doms, target, alldiff):
    """
    GAC para sum(cells) == target. doms es una tupla de mascaras.
    Devuelve tupla de mascaras podadas o None si no hay solucion.
    """
    n = len(doms)
    supported = [0] * n
    # orden por dominio pequeno para podar antes
    order = sorted(range(n), key=lambda i: popcount(doms[i]))
    # cotas minimas/maximas de las celdas restantes (suffix)
    mins = [min(bits(doms[i])) if doms[i] else 0 for i in order]
    maxs = [max(bits(doms[i])) if doms[i] else 0 for i in order]
    suf_min = [0] * (n + 1)
    suf_max = [0] * (n + 1)
    for k in range(n - 1, -1, -1):
        suf_min[k] = suf_min[k + 1] + mins[k]
        suf_max[k] = suf_max[k + 1] + maxs[k]
    assign = [0] * n
    found = False

    def dfs(k, remaining, used):
        nonlocal found
        if k == n:
            if remaining == 0:
                found = True
                for j in range(n):
                    supported[order[j]] |= 1 << (assign[j] - 1)
                return True
            return False
        if remaining < suf_min[k] or remaining > suf_max[k]:
            return False
        ok = False
        d = doms[order[k]]
        for v in range(1, 10):
            if not (d >> (v - 1) & 1):
                continue
            if alldiff and (used >> v & 1):
                continue
            assign[k] = v
            if dfs(k + 1, remaining - v, used | (1 << v)):
                ok = True
        return ok

    dfs(0, target, 0)
    if not found:
        return None
    return tuple(supported)


class Contradiction(Exception):
    pass


# ----------------------------------------------------------------- el CSP
class KillerSudoku:
    def __init__(self, cages, use_45=True):
        """cages: lista de (suma, [celdas (r,c) ...])"""
        self.cages = []
        seen = set()
        for s, cells in cages:
            idx = tuple(r * 9 + c for r, c in cells)
            for i in idx:
                assert i not in seen, f"celda repetida {rc(i)}"
                seen.add(i)
            self.cages.append((s, idx))
        assert len(seen) == 81, f"las jaulas cubren {len(seen)} celdas, no 81"
        assert sum(s for s, _ in self.cages) == 405, "la suma total debe ser 405"
        # restricciones de suma: (celdas, objetivo, alldiff?)
        self.sums = []
        for s, idx in self.cages:
            self.sums.append((idx, s, True))
        if use_45:
            self.sums.extend(self._derive_45())
        # indice celda -> restricciones de suma
        self.sums_of = [[] for _ in range(81)]
        for k, (cells, _, _) in enumerate(self.sums):
            for c in cells:
                self.sums_of[c].append(k)
        self.nodes = 0

    # -- regla del 45 (innies / outies) sobre bandas de filas, columnas y cajas
    def _derive_45(self):
        regions = []
        for k in (1, 2, 3):
            for start in range(0, 10 - k):
                regions.append({r * 9 + c for r in range(start, start + k) for c in range(9)})
                regions.append({r * 9 + c for c in range(start, start + k) for r in range(9)})
        for br in range(3):  # bandas de cajas
            for k in (1, 2):
                for s in range(0, 4 - k):
                    regions.append({r * 9 + c for r in range(br * 3, br * 3 + 3)
                                    for c in range(s * 3, (s + k) * 3)})
                    regions.append({r * 9 + c for c in range(br * 3, br * 3 + 3)
                                    for r in range(s * 3, (s + k) * 3)})
        out = []
        seen = set()
        for R in regions:
            area_sum = 45 * (len(R) // 9)
            inside = [(s, idx) for s, idx in self.cages if set(idx) <= R]
            cross = [(s, idx) for s, idx in self.cages
                     if set(idx) & R and not set(idx) <= R]
            innies = sorted(R - {c for _, idx in inside for c in idx})
            tot_in = sum(s for s, _ in inside)
            if 0 < len(innies) <= 4:
                key = (tuple(innies), area_sum - tot_in)
                if key not in seen:
                    seen.add(key)
                    out.append((tuple(innies), area_sum - tot_in, self._same_unit(innies)))
            outies = sorted({c for _, idx in cross for c in idx} - R)
            tot_cov = sum(s for s, _ in inside + cross)
            if 0 < len(outies) <= 4:
                t = tot_cov - area_sum
                key = (tuple(outies), t)
                if key not in seen and t > 0:
                    seen.add(key)
                    out.append((tuple(outies), t, self._same_unit(outies)))
        return out

    @staticmethod
    def _same_unit(cells):
        s = set(cells)
        return any(s <= set(u) for u in UNITS)

    # ------------------------------------------------------------ propagacion
    def propagate(self, dom, queue):
        """Propaga hasta punto fijo. dom se modifica in situ. Lanza Contradiction."""
        queue = set(queue)
        while queue:
            changed = set()
            # (1) all-different: celdas con valor unico eliminan el valor de pares
            for i in queue:
                if dom[i] == 0:
                    raise Contradiction
            work = list(queue)
            queue = set()
            for i in work:
                if popcount(dom[i]) == 1:
                    m = dom[i]
                    for p in PEERS[i]:
                        if dom[p] & m:
                            dom[p] &= ~m
                            if dom[p] == 0:
                                raise Contradiction
                            changed.add(p)
            # (2) hidden singles por unidad
            for u in UNITS:
                seen_once = 0
                seen_twice = 0
                for i in u:
                    d = dom[i]
                    seen_twice |= seen_once & d
                    seen_once |= d
                if seen_once != ALL:
                    raise Contradiction
                only = seen_once & ~seen_twice
                if only:
                    for i in u:
                        h = dom[i] & only
                        if h and dom[i] != h:
                            if popcount(h) > 1:
                                raise Contradiction
                            dom[i] = h
                            changed.add(i)
            # (3) restricciones de suma
            todo = set()
            for i in set(work) | changed:
                todo.update(self.sums_of[i])
            for k in todo:
                cells, target, alldiff = self.sums[k]
                cur = tuple(dom[c] for c in cells)
                res = _sum_support(cur, target, alldiff)
                if res is None:
                    raise Contradiction
                for c, new in zip(cells, res):
                    nd = dom[c] & new
                    if nd != dom[c]:
                        if nd == 0:
                            raise Contradiction
                        dom[c] = nd
                        changed.add(c)
            queue = changed
        return dom

    def initial(self):
        dom = [ALL] * 81
        self.propagate(dom, range(81))
        return dom

    # --------------------------------------------------------------- busqueda
    def solve(self, max_solutions=1, use_search=True):
        """Devuelve (lista de soluciones, nodos_de_busqueda)."""
        self.nodes = 0
        sols = []
        try:
            dom = self.initial()
        except Contradiction:
            return sols, 0
        if all(popcount(d) == 1 for d in dom):
            return [dom], 0
        if not use_search:
            self.partial = dom
            return sols, 0
        self._search(dom, sols, max_solutions)
        return sols, self.nodes

    def _search(self, dom, sols, max_solutions):
        if len(sols) >= max_solutions:
            return
        # MRV con desempate por grado (numero de restricciones de suma)
        best = None
        best_key = None
        for i in range(81):
            n = popcount(dom[i])
            if n > 1:
                key = (n, -len(self.sums_of[i]))
                if best_key is None or key < best_key:
                    best, best_key = i, key
        if best is None:
            sols.append(list(dom))
            return
        for v in bits(dom[best]):
            self.nodes += 1
            nd = list(dom)
            nd[best] = 1 << (v - 1)
            try:
                self.propagate(nd, [best])
            except Contradiction:
                continue
            self._search(nd, sols, max_solutions)
            if len(sols) >= max_solutions:
                return


# --------------------------------------------------------------- E/S y util
def to_grid(dom):
    return [[(bits(dom[r * 9 + c])[0] if popcount(dom[r * 9 + c]) == 1 else 0)
             for c in range(9)] for r in range(9)]


def print_grid(g):
    for r in range(9):
        if r % 3 == 0 and r:
            print("------+-------+------")
        print(" ".join(
            (str(g[r][c]) if g[r][c] else ".") + (" |" if c in (2, 5) else "")
            for c in range(9)))


def load_cages(path):
    """
    Formato de archivo (texto): una jaula por linea:
        <suma>: r1c1 r1c2 ...      (filas/columnas 1..9)
    o JSON {"cages":[{"sum":10,"cells":[[0,0],[0,1]]}, ...]} (indices 0..8)
    """
    txt = open(path, encoding="utf-8").read().strip()
    if txt.startswith("{"):
        data = json.loads(txt)
        return [(c["sum"], [tuple(x) for x in c["cells"]]) for c in data["cages"]]
    cages = []
    for line in txt.splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        s, rest = line.split(":")
        cells = []
        for tok in rest.split():
            r, c = tok.lower().replace("r", "").split("c")
            cells.append((int(r) - 1, int(c) - 1))
        cages.append((int(s), cells))
    return cages


def main():
    if len(sys.argv) < 2:
        print("uso: python killer_sudoku_csp.py tablero.txt|tablero.json")
        sys.exit(1)
    cages = load_cages(sys.argv[1])
    ks = KillerSudoku(cages)
    t0 = time.time()
    sols, nodes = ks.solve(max_solutions=2)
    dt = time.time() - t0
    if not sols:
        print("Sin solucion")
        return
    print_grid(to_grid(sols[0]))
    print(f"\nSoluciones encontradas (max 2): {len(sols)}  | nodos de busqueda: {nodes} | tiempo: {dt:.3f}s")


if __name__ == "__main__":
    main()
