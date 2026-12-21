"""Generic simulated annealing over a bounded real vector. No task data.

anneal(f, bounds, steps, seed) minimises f(x) for x inside bounds.
Deterministic for a given seed.
"""
import math
import random


def anneal(f, bounds, steps=2000, seed=0, t0=1.0, t1=1e-3):
    rng = random.Random(seed)
    x = [rng.uniform(lo, hi) for lo, hi in bounds]
    fx = f(x)
    best, fbest = list(x), fx
    for i in range(steps):
        t = t0 * (t1 / t0) ** (i / max(1, steps - 1))
        y = [min(hi, max(lo, v + rng.gauss(0, (hi - lo) * 0.1 * t ** 0.5))) for v, (lo, hi) in zip(x, bounds)]
        fy = f(y)
        if fy <= fx or rng.random() < math.exp(-(fy - fx) / max(t, 1e-12)):
            x, fx = y, fy
            if fx < fbest:
                best, fbest = list(x), fx
    return best, fbest
