#Benchmark script for measuring real indexing time, query latency, Trie autocomplete
#latency, dynamic indexing time, and peak process RSS memory against project targets.
#Run from repo root: python backend/benchmarks/benchmark.py --csv data/sample/games_top50k.csv.gz

import argparse
import os
import sys
import tempfile
import threading
import time

import psutil

_here = os.path.dirname(os.path.abspath(__file__))
_repo_root = os.path.abspath(os.path.join(_here, "..", ".."))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

from backend.api.engine import DEFAULT_N_BARRELS, SearchService, _ensure_index
import barrels


def main():
    parser = argparse.ArgumentParser(description="Benchmark Steam DSA search engine.")
    parser.add_argument(
        "--csv",
        default=os.path.join(_repo_root, "data", "sample", "games_top50k.csv.gz"),
        help="Path to CSV or CSV.GZ dataset",
    )
    parser.add_argument("--glove", default=os.getenv("DSA_GLOVE_PATH"), help="Optional GloVe file path")
    parser.add_argument("--out", default=None, help="Optional persistent output directory (defaults to tempdir)")
    args = parser.parse_args()

    proc = psutil.Process(os.getpid())
    peak_rss = [0.0]
    stop_flag = [False]

    def _sample_rss():
        while not stop_flag[0]:
            mb = proc.memory_info().rss / (1024 * 1024)
            if mb > peak_rss[0]:
                peak_rss[0] = mb
            time.sleep(0.05)

    sampler = threading.Thread(target=_sample_rss, daemon=True)
    sampler.start()

    temp_ctx = None
    try:
        if args.out:
            index_dir = args.out
        else:
            temp_ctx = tempfile.TemporaryDirectory()
            index_dir = temp_ctx.name

        #1. Measure index build time (from CSV to 128 barrels + metadata).
        t0 = time.perf_counter()
        _ensure_index(index_dir, args.csv, n_barrels=DEFAULT_N_BARRELS)
        build_s = time.perf_counter() - t0
        build_rss = proc.memory_info().rss / (1024 * 1024)

        #2. Measure server startup load time (lexicon + metadata + Trie).
        t1 = time.perf_counter()
        svc = SearchService(index_dir=index_dir, glove_path=args.glove, csv_path=args.csv, repo_root=_repo_root)
        load_s = time.perf_counter() - t1
        steady_rss = proc.memory_info().rss / (1024 * 1024)

        #3. Measure Trie autocomplete latency (< 100 ms SLA).
        prefixes = ["s", "sp", "sur", "surv", "zomb", "rpg", "act", "ind", "hor", "strat"]
        sug_times = []
        for p in prefixes:
            ts = time.perf_counter()
            svc.suggest(p)
            sug_times.append((time.perf_counter() - ts) * 1000)
        avg_suggest_ms = sum(sug_times) / len(sug_times)
        max_suggest_ms = max(sug_times)

        #4. Cold vs warm single-word search (< 500 ms SLA).
        single_queries = ["survival", "zombie", "space", "puzzle", "multiplayer"]
        barrels._barrel_cache.clear()
        cold_1w = []
        for q in single_queries:
            ts = time.perf_counter()
            svc.search(q)
            cold_1w.append((time.perf_counter() - ts) * 1000)

        warm_1w = []
        for q in single_queries:
            ts = time.perf_counter()
            svc.search(q)
            warm_1w.append((time.perf_counter() - ts) * 1000)

        #5. Cold vs warm 5-word search (< 1500 ms SLA).
        q5 = "open world zombie survival crafting"
        barrels._barrel_cache.clear()
        ts = time.perf_counter()
        res_5w = svc.search(q5)
        cold_5w_ms = (time.perf_counter() - ts) * 1000

        ts = time.perf_counter()
        svc.search(q5)
        warm_5w_ms = (time.perf_counter() - ts) * 1000

        #6. Non-blocking dynamic document addition (< 60,000 ms SLA).
        job_id = svc.create_job()
        ts = time.perf_counter()
        svc.run_manual_job(
            job_id,
            {
                "name": "Benchmark Quantum Frontier",
                "short_description": "Co-op sci-fi survival benchmark test.",
                "description": "Explore procedurally generated asteroid belts and craft modular bases.",
                "genres": ["Action", "Indie"],
            },
        )
        add_ms = (time.perf_counter() - ts) * 1000
        after_all_rss = proc.memory_info().rss / (1024 * 1024)

        stop_flag[0] = True
        sampler.join(timeout=1.0)

        print("=== STEAM DSA SEARCH ENGINE BENCHMARK ===")
        print(f"Dataset CSV           : {args.csv}")
        print(f"Total Games           : {len(svc.state.metadata)}")
        print(f"Lexicon Size          : {len(svc.state.lexicon)}")
        print(f"Barrels / Cache Limit : {barrels.get_n_barrels(svc.engine.barrels_folder)} / {barrels.MAX_CACHED_BARRELS}")
        print(f"Index Build Time      : {build_s:.2f} s (post-build RSS: {build_rss:.1f} MB)")
        print(f"Server Load Time      : {load_s:.2f} s (steady RSS: {steady_rss:.1f} MB)")
        print(f"Autocomplete Latency  : avg {avg_suggest_ms:.2f} ms | max {max_suggest_ms:.2f} ms (SLA < 100 ms)")
        print(f"Single-Word Query     : cold avg {sum(cold_1w)/len(cold_1w):.1f} ms (max {max(cold_1w):.1f} ms) | warm avg {sum(warm_1w)/len(warm_1w):.1f} ms (SLA < 500 ms)")
        print(f"5-Word Query          : cold {cold_5w_ms:.1f} ms | warm {warm_5w_ms:.1f} ms | hits={res_5w['totalResults']} (SLA < 1500 ms)")
        print(f"Dynamic Add Document  : {add_ms:.1f} ms (status={svc.jobs[job_id]['status']}, SLA < 60000 ms)")
        print(f"Final RSS / PEAK RSS  : {after_all_rss:.1f} MB / {max(peak_rss[0], after_all_rss):.1f} MB (Render cap: 512 MB, Viva cap: 2048 MB)")
    finally:
        stop_flag[0] = True
        if temp_ctx is not None:
            temp_ctx.cleanup()


if __name__ == "__main__":
    main()
