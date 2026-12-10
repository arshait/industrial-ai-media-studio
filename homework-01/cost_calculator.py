"""Homework 1 cost per asset, with the lesson 05 method, from a run's metrics.json.

    python homework-01/cost_calculator.py --metrics homework-01/outputs/<run>/metrics.json \
        --startup-s <Create -> container running> --price-per-hour <what the run paid>

F = price x (startup + model load), c = price x median generation time, cost per asset = F/N + c.
It reads only local files: no network, no credentials.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from iams.costs import hw1_summary  # noqa: E402


def summary_from_metrics(metrics: dict, startup_s: float, price_per_hour: float, n: int = 1000) -> dict:
    latency = metrics["latency_s"]
    times = list(latency.values()) if isinstance(latency, dict) else list(latency)
    return hw1_summary(startup_s, metrics["load_s"], times, price_per_hour, n=n)


def print_summary(s: dict) -> None:
    print(f"assets: {s['assets']}")
    print(f"startup: {s['startup_s']:.1f} s, model load: {s['load_s']:.1f} s (fixed, once per run)")
    print(f"median generation: {s['median_generation_s']:.3f} s per asset")
    print(f"price: ${s['price_per_hour_usd']:.4f} per hour")
    print(f"F = ${s['fixed_run_usd']:.4f} per run, c = ${s['marginal_usd_per_asset']:.6f} per asset")
    for n, usd in s["projected_usd_per_asset"].items():
        print(f"  N={n:<5} ${usd:.6f} per asset, ${usd * int(n):,.4f} for the run")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--startup-s", type=float, required=True)
    parser.add_argument("--price-per-hour", type=float, required=True)
    parser.add_argument("--n", type=int, default=1000)
    args = parser.parse_args()
    metrics = json.loads(args.metrics.read_text(encoding="utf-8"))
    print_summary(summary_from_metrics(metrics, args.startup_s, args.price_per_hour, args.n))


if __name__ == "__main__":
    main()
