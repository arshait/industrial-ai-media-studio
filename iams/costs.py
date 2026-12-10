"""Cost math from the course, Module 1 lesson 05, and the Homework 2 Q3 formula.

calculate_cost() is copied unchanged from the official course repository,
01-consistent-media-generation-on-serverless-gpus/code/common.py
(https://github.com/DataTalksClub/production-ai-agents-for-media-generation).
Copyright (c) 2026 Nebius and DataTalks.Club, MIT License: see THIRD_PARTY_NOTICES.md.

    F = rate x (startup + model load)        fixed cost, paid once per run
    c = rate x median(generation times)      variable cost, paid once per asset
    projected cost per asset at N = F / N + c
"""

from __future__ import annotations

import math
import statistics


def calculate_cost(
    startup_s: float,
    ready_s: float,
    latency_s: list[float],
    price_per_hour: float,
    counts: tuple[int, ...] | list[int] = (1, 10, 100),
    idle_s: float = 0.0,
    api_price: float | None = None,
) -> dict:
    """Compute marginal cost c, fixed cost F, projected cost per asset at N, and API breakeven."""
    values = [startup_s, ready_s, *latency_s, price_per_hour, idle_s]
    if not latency_s or any(
        v is None or isinstance(v, bool) or not math.isfinite(v) or v < 0 for v in values
    ):
        raise ValueError("Need finite nonnegative startup, readiness/load and latency measurements")
    if not counts or any(n < 1 for n in counts):
        raise ValueError("Asset counts must be positive")
    if api_price is not None and (not math.isfinite(api_price) or api_price < 0):
        raise ValueError("Invalid API price")

    rate = price_per_hour / 3600.0
    t_gen = statistics.median(latency_s)
    marginal = rate * t_gen
    fixed = rate * (startup_s + ready_s + idle_s)
    breakeven = None
    if api_price is not None:
        breakeven = max(1, math.ceil(fixed / (api_price - marginal))) if api_price > marginal else 0

    return {
        "marginal_compute_usd": marginal,
        "fixed_run_usd": fixed,
        "projected_compute_usd_per_asset": {str(n): fixed / n + marginal for n in counts},
        "breakeven_assets": breakeven,
    }


def median_generation_s(latency_s: list[float]) -> float:
    """Median time per asset, the lesson 05 'typical generation time' (keeps the warm-up out)."""
    if not latency_s:
        raise ValueError("No generation times")
    return statistics.median(latency_s)


def hw1_summary(
    startup_s: float, load_s: float, latency_s: list[float], price_per_hour: float, n: int = 1000
) -> dict:
    """Everything Homework 1 Q6 and Q7 need, from one run, with the lesson 05 method."""
    cost = calculate_cost(startup_s, load_s, latency_s, price_per_hour, counts=(1, len(latency_s), n))
    return {
        "assets": len(latency_s),
        "startup_s": startup_s,
        "load_s": load_s,
        "latency_s": list(latency_s),
        "median_generation_s": median_generation_s(latency_s),
        "price_per_hour_usd": price_per_hour,
        "fixed_run_usd": cost["fixed_run_usd"],
        "marginal_usd_per_asset": cost["marginal_compute_usd"],
        "projected_usd_per_asset": cost["projected_compute_usd_per_asset"],
        f"projected_usd_per_asset_at_n{n}": cost["projected_compute_usd_per_asset"][str(n)],
    }


HW2_REFERENCE_RATE = 2.07  # USD per hour, the H100 spot price from lesson 1.5, as homework 2 Q3 says


def hw2_cost_per_image(seconds: float, n_images: int, rate: float = HW2_REFERENCE_RATE) -> dict:
    """Homework 2 Q3: job_cost = seconds / 3600 * 2.07, cost_per_image = job_cost / len(paths)."""
    if n_images < 1:
        raise ValueError("The Job made no images: there is no cost per image")
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Job seconds must be finite and nonnegative")
    job_cost = seconds / 3600 * rate
    return {"seconds": seconds, "n_images": n_images, "rate_usd_per_hour": rate,
            "job_cost_usd": job_cost, "cost_per_image_usd": job_cost / n_images}
