"""cost_egp validation: rejected sites may have any cost; approved ones need a real one."""

import copy
import json
import math

import pytest

from test_run_optimization import _run
from wasl.graph import candidate_cost, validate_candidates
from wasl.metrics import draw_fix_costs
from wasl.params import Params
from wasl.synthetic import build_city, write_contract_files


def cand(cid="X-09", audit_pass=True, category="crossing", **cost):
    """A bare candidate; pass cost_egp=... to set it, or nothing to leave the key out."""
    return dict(id=cid, category=category, audit_pass=audit_pass, **cost)


BAD = [None, 0, -5, math.nan, "abc"]


# --- validate_candidates ----------------------------------------------------------------

@pytest.mark.parametrize("bad", BAD)
def test_approved_candidate_with_a_bad_cost_is_an_error(bad):
    valid, errors = validate_candidates([cand(cost_egp=bad)])
    assert valid == []
    shown = {None: "null", 0: "0", -5: "-5", "abc": '"abc"'}.get(bad, "NaN")
    assert errors == [dict(id="X-09", category="crossing",
                           reason=f"missing/invalid cost_egp: {shown}")]


def test_approved_candidate_without_a_cost_key_is_an_error():
    _, errors = validate_candidates([cand()])
    assert errors[0]["reason"] == "missing/invalid cost_egp: missing"


def test_numeric_strings_are_accepted():
    valid, errors = validate_candidates([cand(cost_egp="280000"), cand("X-10", cost_egp=" 1.5e5 ")])
    assert errors == [] and len(valid) == 2
    assert candidate_cost(valid[0]) == 280_000 and candidate_cost(valid[1]) == 150_000


@pytest.mark.parametrize("value", [None, "abc", math.nan, 0, "missing"])
@pytest.mark.parametrize("audit_pass", [False, "missing"])
def test_rejected_candidates_may_have_any_cost(value, audit_pass):
    c = cand(**({} if value == "missing" else {"cost_egp": value}))
    if audit_pass == "missing":
        del c["audit_pass"]
    else:
        c["audit_pass"] = False
    valid, errors = validate_candidates([c])
    assert valid == [c] and errors == []


def test_metric_cost_draws_skip_rejected_and_invalid_costs():
    fixes = [cand("A", cost_egp=100_000), cand("R", audit_pass=False, cost_egp=None),
             cand("B", cost_egp="200000"), cand("C", cost_egp="abc")]
    draws = draw_fix_costs(fixes, Params(), n_draws=200, seed=4)
    assert set(draws) == {"A", "B"}
    # Every candidate still takes its turn in the stream, so a rejected site's cost
    # (null or not) never shifts another fix's draw.
    priced = copy.deepcopy(fixes)
    priced[1]["cost_egp"] = 280_000
    again = draw_fix_costs(priced, Params(), n_draws=200, seed=4)
    assert all((draws[k] == again[k]).all() for k in draws)


# --- end to end through 03_run_optimization.py ------------------------------------------

def city_with(costs: dict):
    """The synthetic city with some candidates' cost_egp replaced; "missing" drops it."""
    city = build_city()
    city.candidates = copy.deepcopy(city.candidates)
    for c in city.candidates["candidates"]:
        if c["id"] in costs:
            if costs[c["id"]] == "missing":
                del c["cost_egp"]
            else:
                c["cost_egp"] = costs[c["id"]]
    return city


def write_data(tmp_path, costs: dict):
    write_contract_files(city_with(costs), tmp_path)
    return tmp_path


@pytest.mark.parametrize("bad", BAD + ["missing"])
def test_bad_approved_cost_stops_a_real_run(tmp_path, bad):
    data_dir = write_data(tmp_path / "data", {"SH-01": bad})
    proc = _run("--data-dir", str(data_dir), "--out", str(tmp_path / "x.json"))
    assert proc.returncode != 0
    assert "shade SH-01: missing/invalid cost_egp:" in proc.stderr
    assert "--allow-data-gaps" in proc.stderr
    assert not (tmp_path / "x.json").exists()


def test_allow_data_gaps_excludes_bad_costs_and_accepts_numeric_strings(tmp_path):
    # X-02 (approved crossing) has no usable cost; SH-01's cost is the string "180000".
    data_dir = write_data(tmp_path / "data", {"X-02": None, "SH-01": "180000"})
    out = tmp_path / "x.json"
    proc = _run("--data-dir", str(data_dir), "--allow-data-gaps", "--draws", "1",
                "--cost-draws", "20", "--metric-draws", "20", "--out", str(out),
                "--streets-out", str(tmp_path / "streets.geojson"))
    assert proc.returncode == 0, proc.stderr
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["snap_failures"] == [dict(id="X-02", category="crossing",
                                       reason="missing/invalid cost_egp: null")]
    assert d["data_gaps"] == ["crossing X-02: missing/invalid cost_egp: null"]
    for t in d["budgets"]:                                  # out of both WASL and naive
        assert "X-02" not in t["wasl_selected"] + t["naive_selected"]
    rows = {r["id"]: r for r in d["corridor_ranking"]}
    assert rows["X-02"]["note"] == "excluded: missing/invalid cost_egp: null"
    # The string cost works like the number: SH-01 is still in the 750k pick, and the
    # JSON writes it back as a number.
    head = next(t for t in d["budgets"] if t["budget_egp"] == 750_000)
    assert head["wasl_selected"] == ["X-01", "SH-01", "M-01"]
    assert head["wasl_cost_egp"] == 610_000
    costs = {c["id"]: c["cost_egp"] for c in d["candidates"]}
    assert costs["SH-01"] == 180_000 and costs["X-02"] is None
