"""Result labelling, serialization, live-run guards and credential checks."""

import csv
import json

import pytest

from iams.evidence import Status, read_result, write_result, write_rows_csv
from iams.job_times import startup_from_record
from iams.safety import (
    CONFIRM_PHRASE,
    LiveRunRefused,
    MissingCredentials,
    check_env,
    mask,
    require_live,
)


def test_result_roundtrip_keeps_status_and_source(tmp_path):
    path = write_result(tmp_path / "results" / "hw1.json", Status.ACTUAL, {"median": 1.0}, source="test")
    record = read_result(path)
    assert record["status"] == "ACTUAL" and record["source"] == "test" and record["data"] == {"median": 1.0}


def test_mock_results_are_labelled_and_kept_out_of_results(tmp_path):
    with pytest.raises(ValueError, match="results/"):
        write_result(tmp_path / "results" / "MOCK-x.json", Status.MOCK, {}, source="test")
    with pytest.raises(ValueError, match="MOCK in its name"):
        write_result(tmp_path / "x.json", Status.MOCK, {}, source="test")
    record = read_result(write_result(tmp_path / "MOCK-x.json", Status.MOCK, {"n": 1}, source="test"))
    assert record["status"] == "MOCK" and "SIMULATED" in record["warning"]


def test_nan_is_never_serialized(tmp_path):
    with pytest.raises(ValueError):
        write_result(tmp_path / "MOCK-nan.json", Status.MOCK, {"x": float("nan")}, source="test")


def test_csv_rows_carry_status(tmp_path):
    path = write_rows_csv(tmp_path / "MOCK-assets.csv", Status.MOCK, [{"asset": "a.png", "generation_s": 1.0}])
    rows = list(csv.DictReader(path.open()))
    assert rows == [{"status": "MOCK", "asset": "a.png", "generation_s": "1.0"}]


def test_unknown_status_is_rejected(tmp_path):
    (tmp_path / "bad.json").write_text(json.dumps({"status": "GUESS", "data": {}}))
    with pytest.raises(ValueError):
        read_result(tmp_path / "bad.json")


def test_missing_credentials_are_named_never_printed():
    secret = "sk-MOCK-1234567890"
    with pytest.raises(MissingCredentials) as err:
        check_env(["NEBIUS_API_KEY", "BUCKET"], env={"NEBIUS_API_KEY": secret})
    assert "BUCKET" in str(err.value) and secret not in str(err.value)
    report = check_env(["NEBIUS_API_KEY"], env={"NEBIUS_API_KEY": secret})
    assert secret not in json.dumps(report) and report["NEBIUS_API_KEY"] == f"<set, {len(secret)} chars>"


def test_placeholders_count_as_missing():
    assert mask("your-token-factory-api-key") == "<placeholder>"
    assert mask("https://...") == "<placeholder>"
    with pytest.raises(MissingCredentials):
        check_env(["BUCKET"], env={"BUCKET": "your-bucket-name"})


def test_live_needs_every_opt_in():
    with pytest.raises(LiveRunRefused, match="offline"):
        require_live(False, "x", env={"IAMS_ALLOW_LIVE": "1"}, interactive=False)
    with pytest.raises(LiveRunRefused, match="IAMS_ALLOW_LIVE"):
        require_live(True, "x", env={"IAMS_ALLOW_LIVE": "0"}, interactive=False)
    with pytest.raises(LiveRunRefused, match="not confirmed"):
        require_live(True, "x", env={"IAMS_ALLOW_LIVE": "1"}, interactive=True, ask=lambda _: "yes")
    require_live(True, "x", env={"IAMS_ALLOW_LIVE": "1"}, interactive=True, ask=lambda _: CONFIRM_PHRASE)


def test_startup_comes_from_the_job_record_or_nowhere():
    record = {"metadata": {"created_at": "2026-12-10T10:00:00.123456789Z"},
              "status": {"started_at": "2026-12-10T10:02:37.823456Z"}}
    s = startup_from_record(record)
    assert s["startup_s"] == pytest.approx(157.7) and "created_at" in s["source"]
    fallback = startup_from_record({"metadata": {"created_at": "2026-12-10T10:00:00Z"}}, "2026-12-10T10:03:00+00:00")
    assert fallback["startup_s"] == 180 and "metrics.json" in fallback["source"]
    assert startup_from_record({}, None)["startup_s"] is None  # never invented
