"""Success rate, p95 asset time, cost per accepted asset, and the predeclared SLO."""

from __future__ import annotations

import math
import statistics


def percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def summarize(
    *,
    record_ids: list[str],
    finished_ids: list[str],
    accepted_ids: list[str],
    asset_seconds: dict[str, float],
    gpu_usd: float,
    judge_usd: float,
    slo: dict,
) -> dict:
    total = len(record_ids)
    success_rate = (len(finished_ids) / total) if total else 0.0
    times = [asset_seconds[record_id] for record_id in finished_ids if record_id in asset_seconds]
    p95 = percentile(times, 95) if times else None
    accepted = len(accepted_ids)
    total_usd = gpu_usd + judge_usd
    cost_per_accepted = (total_usd / accepted) if accepted else None
    slo_success = success_rate >= slo["success_rate_min"]
    slo_p95 = p95 is not None and p95 <= slo["p95_asset_s_max"]
    return {
        "records": total,
        "finished": len(finished_ids),
        "accepted": accepted,
        "success_rate": round(success_rate, 4),
        "p95_asset_s": None if p95 is None else round(p95, 3),
        "median_asset_s": None if not times else round(statistics.median(times), 3),
        "gpu_usd": round(gpu_usd, 4),
        "judge_usd": round(judge_usd, 4),
        "total_usd": round(total_usd, 4),
        "cost_per_accepted_usd": None if cost_per_accepted is None else round(cost_per_accepted, 4),
        "slo": {
            "success_rate_min": slo["success_rate_min"],
            "p95_asset_s_max": slo["p95_asset_s_max"],
            "success_met": slo_success,
            "p95_met": slo_p95,
            "met": slo_success and slo_p95,
        },
    }
