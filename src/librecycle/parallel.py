"""Process-based parallel execution of the model jobs (one Gurobi thread per process)."""
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed


def n_workers():
    """All logical cores (override with the environment variable LIBRECYCLE_WORKERS)."""
    return int(os.environ.get('LIBRECYCLE_WORKERS', os.cpu_count() or 1))


def run_parallel(fn, jobs, label='', workers=None):
    """Run fn(job) for every job in parallel; results are returned in the order of `jobs`."""
    workers = workers or n_workers()
    t0 = time.time()
    res = [None] * len(jobs)
    if not jobs:
        return res
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn, j): n for n, j in enumerate(jobs)}
        step = max(1, len(jobs) // 10)
        for c, f in enumerate(as_completed(futs), 1):
            res[futs[f]] = f.result()
            if c % step == 0 or c == len(jobs):
                print(f'  {label}: {c}/{len(jobs)} jobs ({time.time() - t0:.0f} s)', flush=True)
    return res
