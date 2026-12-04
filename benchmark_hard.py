import random, time, json, statistics as st
from benchmark import random_solution, random_cages
from killer_sudoku_csp import KillerSudoku, to_grid, popcount

rng = random.Random(11)
rows, tries = [], 0
while len(rows) < 10 and tries < 400:
    tries += 1
    g = random_solution(rng)
    cages = random_cages(g, rng, rng.choice([5, 6]))
    t0 = time.time()
    ks = KillerSudoku(cages, use_45=True)
    sols0, _ = ks.solve(use_search=False)
    part = getattr(ks, "partial", None)
    if part is None:
        continue
    undecided = sum(1 for d in part if popcount(d) > 1)
    if undecided == 0:
        continue
    ks2 = KillerSudoku(cages, use_45=True)
    t0 = time.time(); sols, nodes = ks2.solve(max_solutions=2); t_with = time.time() - t0
    if len(sols) != 1:
        continue
    ks3 = KillerSudoku(cages, use_45=False)
    t0 = time.time(); sols3, nodes3 = ks3.solve(max_solutions=2); t_wo = time.time() - t0
    assert to_grid(sols[0]) == to_grid(sols3[0])
    rows.append(dict(cages=len(cages), undecided=undecided, nodes=nodes, t=round(t_with,3),
                     nodes_no45=nodes3, t_no45=round(t_wo,3)))
    print(rows[-1], flush=True); json.dump(rows, open("benchmark_hard.json","w"))
print("n=", len(rows), "tries=", tries)
if rows:
    for k in ("undecided","nodes","t","nodes_no45","t_no45"):
        v=[r[k] for r in rows]; print(k, "min",min(v),"med",st.median(v),"max",max(v))
json.dump(rows, open("benchmark_hard.json","w"))
