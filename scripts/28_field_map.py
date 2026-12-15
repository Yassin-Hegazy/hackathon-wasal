"""Export the shortlisted dock comparison as WGS84 layers for field review."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def export(report, result):
    if report["meta"]["generated_at"] != result["generated_at"]:
        raise ValueError("Regenerate the dock search for this plan")
    tier = next(b for b in report["budgets"] if b["budget_egp"] == report["meta"]["headline_budget_egp"])
    original = [c for c in report["candidates"] if c["id"] in tier["wasl_selected"]]
    pilot = result["pilot"]
    if not pilot:
        raise ValueError("No qualifying alternative")
    features = []

    def add(kind, coords, **properties):
        features.append(dict(type="Feature", geometry=dict(type=kind, coordinates=coords),
                             properties=dict(**properties, surveyed=False)))

    def by_category(items, cat):
        item, = [c for c in items if c["category"] == cat]
        return item

    shuttle = by_category(original, "shuttle")
    assert shuttle["hub_coords_wgs84"] == by_category(pilot["candidates"], "shuttle")["hub_coords_wgs84"]
    add("LineString", shuttle["service"]["path"], purpose="Existing design", vans=shuttle["service"]["vans"])
    for i, pt in enumerate(shuttle["hub_coords_wgs84"], 1):
        add("Point", pt, purpose="Shared pickup", sequence=i)
    for label, row, items in [("Published", result["base"], original), ("Pilot", pilot, pilot["candidates"])]:
        dock = by_category(items, "micromobility")
        lane = by_category(items, "lane")
        add("Point", [dock["lon"], dock["lat"]], purpose=label, scooters=dock["units"],
            network_egp=row["cost"], extra_riders_day=row["riders"], cars_day=row["cars"])
        add("MultiLineString", lane["segments_wgs84"], purpose=label, protected_m=lane["length_m"])
    return dict(type="FeatureCollection", features=features)


if __name__ == "__main__":
    layer = export(json.loads((ROOT / "web/data/wasl_results.json").read_text(encoding="utf8")),
                   json.loads((ROOT / "docs/infill.json").read_text()))
    (ROOT / "docs/dock_pilot.geojson").write_text(json.dumps(layer, allow_nan=False) + "\n")
