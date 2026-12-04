"""Genera tableros Killer con solucion unica y compara: solo consistencia vs consistencia + busqueda."""
import random, time, json, sys
from killer_sudoku_csp import KillerSudoku, to_grid, bits, popcount

def random_solution(rng):
    g = [[0]*9 for _ in range(9)]
    def ok(r, c, v):
        if v in g[r] or any(g[i][c] == v for i in range(9)):
            return False
        br, bc = r//3*3, c//3*3
        return all(g[br+i][bc+j] != v for i in range(3) for j in range(3))
    def fill(k):
        if k == 81:
            return True
        r, c = divmod(k, 9)
        vals = list(range(1, 10)); rng.shuffle(vals)
        for v in vals:
            if ok(r, c, v):
                g[r][c] = v
                if fill(k+1):
                    return True
                g[r][c] = 0
        return False
    fill(0)
    return g

def random_cages(g, rng, max_size):
    free = {(r, c) for r in range(9) for c in range(9)}
    cages = []
    while free:
        start = rng.choice(sorted(free))
        target = rng.randint(2, max_size)
        cells = [start]; free.discard(start)
        while len(cells) < target:
            cand = []
            for (r, c) in cells:
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    n = (r+dr, c+dc)
                    if n in free and g[n[0]][n[1]] not in {g[x][y] for x, y in cells}:
                        cand.append(n)
            if not cand:
                break
            n = rng.choice(cand); cells.append(n); free.discard(n)
        cages.append((sum(g[r][c] for r, c in cells), cells))
    return cages

def main(n_boards=60, seed=7):
    rng = random.Random(seed)
    rows = []
    made = 0
    attempts = 0
    while made < n_boards and attempts < 4000:
        attempts += 1
        g = random_solution(rng)
        cages = random_cages(g, rng, rng.choice([3, 4, 5]))
        ks = KillerSudoku(cages)
        # solo consistencia
        t0 = time.time()
        sols0, _ = ks.solve(use_search=False)
        partial = getattr(ks, "partial", None)
        t_cons = time.time() - t0
        solved_by_cons = partial is not None and all(popcount(d) == 1 for d in partial) if partial else True
        if partial is None and not sols0:
            continue
        # busqueda completa, 2 soluciones para verificar unicidad
        ks2 = KillerSudoku(cages)
        t0 = time.time()
        sols, nodes = ks2.solve(max_solutions=2)
        t_all = time.time() - t0
        if len(sols) != 1:
            continue
        if to_grid(sols[0]) != g and True:
            pass
        undecided = sum(1 for d in partial if popcount(d) > 1) if partial else 0
        rows.append(dict(id=made, cages=len(cages), solved_by_consistency=bool(solved_by_cons),
                         undecided_cells=undecided, nodes=nodes,
                         t_cons=round(t_cons, 3), t_total=round(t_all, 3),
                         board=[(s, c) for s, c in cages]))
        made += 1
    return rows

if __name__ == "__main__":
    rows = main(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
    need = [r for r in rows if not r["solved_by_consistency"]]
    print(f"tableros unicos: {len(rows)}; resueltos solo con consistencia: {len(rows)-len(need)}; requieren busqueda: {len(need)}")
    if need:
        print("nodos (solo los que requieren busqueda): min/med/max =",
              min(r['nodes'] for r in need), sorted(r['nodes'] for r in need)[len(need)//2], max(r['nodes'] for r in need))
        print("tiempo total medio (s):", round(sum(r['t_total'] for r in need)/len(need), 3))
    json.dump(rows, open("benchmark_results.json", "w"))
