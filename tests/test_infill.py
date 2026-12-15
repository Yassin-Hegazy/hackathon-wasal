"""Reconcile the field-review option with the active published design."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("field_map", ROOT / "scripts/28_field_map.py")
field_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(field_map)


def test_dock_option_preserves_access_fleet_and_budget():
    report = json.loads((ROOT / "web/data/wasl_results.json").read_text(encoding="utf8"))
    data = json.loads((ROOT / "docs/infill.json").read_text(encoding="utf8"))
    tier = next(b for b in report["budgets"] if b["budget_egp"] == report["meta"]["headline_budget_egp"])
    a, b = data["base"], data["pilot"]
    assert a["riders"] == pytest.approx(tier["wasl_unlocked_riders"], abs=.1)
    assert sum(c["cost_egp"] for c in b["candidates"]) == b["cost"] <= tier["budget_egp"]
    assert b["riders"] > a["riders"] and b["cars"] >= a["cars"]
    assert all(b["access"][k] >= v for k, v in a["access"].items())
    assert list(a["loads"].values()) == list(b["loads"].values())
    assert len(data["draws"]) == 50
    assert data["willingness"]["0.35"] == pytest.approx([a["riders"], b["riders"]])
    assert field_map.export(report, data) == json.loads((ROOT / "docs/dock_pilot.geojson").read_text())
    with pytest.raises(ValueError):
        field_map.export(report, dict(data, generated_at="outdated"))
