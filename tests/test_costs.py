"""Cost and median math (lesson 05, homework 2 Q3). Inputs are made-up MOCK numbers."""

import math
import statistics

import pytest

from conftest import COURSE
from iams.costs import calculate_cost, hw1_summary, hw2_cost_per_image, median_generation_s


def test_calculate_cost_matches_lesson_formula():
    # MOCK inputs: startup 150 s, load 60 s, ten generations, $3.60/h -> $0.001 per second
    latency = [6.0, 1.0, 1.2, 0.9, 1.1, 1.0, 1.3, 0.8, 1.0, 1.1]
    cost = calculate_cost(150, 60, latency, 3.60, counts=(1, 10, 1000))
    assert cost["fixed_run_usd"] == pytest.approx(0.21)  # 0.001 * (150 + 60)
    assert cost["marginal_compute_usd"] == pytest.approx(0.001 * statistics.median(latency))
    assert cost["projected_compute_usd_per_asset"]["1000"] == pytest.approx(0.21 / 1000 + 0.001 * 1.05)


def test_median_keeps_warmup_out():
    assert median_generation_s([6.0, 1.0, 1.0, 1.0, 1.0]) == 1.0
    assert median_generation_s([1.0, 2.0]) == 1.5
    with pytest.raises(ValueError):
        median_generation_s([])


@pytest.mark.parametrize("bad", [
    dict(startup_s=-1), dict(startup_s=math.nan), dict(latency_s=[]), dict(latency_s=[1.0, math.inf]),
    dict(price_per_hour=-2.0), dict(startup_s=True),
])
def test_calculate_cost_rejects_invalid_measurements(bad):
    args = dict(startup_s=150.0, ready_s=60.0, latency_s=[1.0], price_per_hour=2.0) | bad
    with pytest.raises(ValueError):
        calculate_cost(**args)


def test_breakeven_conventions():
    assert calculate_cost(100, 0, [10], 3.6, api_price=0.001)["breakeven_assets"] == 0  # p <= c: never
    # F = $0.10, c = $0.001, p = $0.031: N = ceil(0.10 / 0.030) = ceil(3.33) = 4
    assert calculate_cost(100, 0, [1], 3.6, api_price=0.031)["breakeven_assets"] == 4


def test_hw1_summary_projects_n1000():
    s = hw1_summary(150, 60, [1.0] * 10, 3.6)
    assert s["assets"] == 10 and s["median_generation_s"] == 1.0
    assert s["projected_usd_per_asset_at_n1000"] == pytest.approx(0.21 / 1000 + 0.001)


def test_hw2_q3_formula():
    r = hw2_cost_per_image(210, 4)  # MOCK: the lesson's own example run, 210 s for four options
    assert r["job_cost_usd"] == pytest.approx(210 / 3600 * 2.07)
    assert r["cost_per_image_usd"] == pytest.approx(210 / 3600 * 2.07 / 4)
    with pytest.raises(ValueError):
        hw2_cost_per_image(210, 0)


@pytest.mark.skipif(not (COURSE / "01-consistent-media-generation-on-serverless-gpus/code/common.py").is_file(),
                    reason="official course repo not next to the project")
def test_calculate_cost_is_the_official_code():
    import ast

    official = (COURSE / "01-consistent-media-generation-on-serverless-gpus/code/common.py").read_text()
    ours = (COURSE.parent / "industrial-ai-media-studio/iams/costs.py").read_text()

    def body(src):
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "calculate_cost")
        return ast.dump(fn)

    assert body(official) == body(ours)
