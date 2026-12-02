"""Stdlib-only resampling statistics for the follow-up analyses.


No numpy on this machine, so everything is plain Python with explicit seeds.


  task_boot_ci        percentile bootstrap over tasks (single run)
  two_level_ci        resample seeds, then tasks; CI of the seed-averaged mean
  signflip_p          paired sign-flip permutation test on per-task differences
                      (H0: the per-task difference is symmetric about zero)
"""
from __future__ import annotations


import random


N_BOOT = 5000
N_PERM = 10000
SEED_BOOT = 42
SEED_PERM = 20261024




def mean(xs):
    return sum(xs) / len(xs)




def task_boot_ci(vals, n_boot=N_BOOT, seed=SEED_BOOT, alpha=0.05):
    rng = random.Random(seed)
    n = len(vals)
    ms = sorted(sum(rng.choices(vals, k=n)) / n for _ in range(n_boot))
    return ms[int(alpha / 2 * n_boot)], ms[int((1 - alpha / 2) * n_boot) - 1]




def two_level_ci(per_seed, n_boot=N_BOOT, seed=SEED_BOOT, alpha=0.05):
    """per_seed: list (seeds) of equal-length per-task value lists, aligned by task.


    Each replicate draws S seeds with replacement, then n tasks with replacement,
    and averages the drawn seeds' values on the drawn tasks. Captures both
    between-task and between-training-seed variability."""
    rng = random.Random(seed)
    S, n = len(per_seed), len(per_seed[0])
    cache = {}
    ms = []
    for _ in range(n_boot):
        key = tuple(sorted(rng.randrange(S) for _ in range(S)))
        v = cache.get(key)
        if v is None:
            v = [sum(per_seed[s][t] for s in key) / S for t in range(n)]
            cache[key] = v
        ms.append(sum(rng.choices(v, k=n)) / n)
    ms.sort()
    return ms[int(alpha / 2 * n_boot)], ms[int((1 - alpha / 2) * n_boot) - 1]




def signflip_p(diffs, n_perm=N_PERM, seed=SEED_PERM):
    """Two-sided paired sign-flip test on the mean difference, (k+1)/(B+1)."""
    rng = random.Random(seed)
    nz = [d for d in diffs if d != 0]
    n = len(diffs)
    obs = abs(sum(diffs)) / n
    if not nz:
        return 1.0
    k = 0
    for _ in range(n_perm):
        s = 0.0
        for d in nz:
            s += d if rng.random() < 0.5 else -d
        if abs(s) / n >= obs - 1e-12:
            k += 1
    return (k + 1) / (n_perm + 1)




def holm(pvals: dict) -> dict:
    ordered = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, running = len(ordered), {}, 0.0
    for i, (name, pv) in enumerate(ordered):
        running = max(running, min(1.0, (m - i) * pv))
        out[name] = running
    return out



