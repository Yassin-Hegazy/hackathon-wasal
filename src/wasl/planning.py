"""Measured corridors and explicitly assumed design scenarios for the Narges showcase."""

from copy import copy
from math import ceil

import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.ops import substring

from wasl.business import bill_cost, site_items


NARGES_BUS_STOPS = {"bus_north": (31.460875, 30.025636), "bus_south": (31.460756, 30.025310)}
BUS_RATIO = 1.0                 # assumed bus demand relative to monorail demand
_TO_METRES = Transformer.from_crs(4326, 32636, always_xy=True)
_TO_WGS = Transformer.from_crs(32636, 4326, always_xy=True)


def modular_candidates(candidates, station):
    """Break audited spines into independently priced sections, up to 145 m each."""
    centre = Point(_TO_METRES.transform(station["lon"], station["lat"]))
    modules = []
    for candidate in candidates:
        category = candidate["category"]
        if not candidate["audit_pass"] or category not in ("shade", "sidewalk"):
            modules.append(candidate)
            continue
        line = LineString([_TO_METRES.transform(*point) for point in candidate["coords_wgs84"]])
        count = max(1, ceil(line.length / 145))
        approach = 0 if centre.distance(Point(line.coords[0])) <= centre.distance(Point(line.coords[-1])) else count - 1
        for index in range(count):
            geometry = substring(line, index / count, (index + 1) / count, normalized=True)
            spec, items = site_items(category, length_m=geometry.length)
            if category == "sidewalk" and index == approach:
                items.update(ada_ramp=2, tactile_m2=4)
                spec += "; station-facing approach includes two curb ramps and tactile paving"
            lon, lat = _TO_WGS.transform(*geometry.interpolate(0.5, normalized=True).coords[0])
            modules.append(dict(
                candidate, id=f"{candidate['id']}-{index + 1}", parent_id=candidate["id"],
                title=f"{category.title()} section {index + 1} of {candidate['id']} ({geometry.length:.0f} m)",
                length_m=round(geometry.length), coords_wgs84=[_TO_WGS.transform(*point) for point in geometry.coords],
                lat=lat, lon=lon, bill=items, civil_spec=spec, cost_egp=round(bill_cost(items)["total"], -3),
                lighting_scenario=bool(items.get("solar_led_pole")),
                audit_evidence=candidate["audit_evidence"] + " Planning segment of this imagery-reviewed corridor."
            ))
    return modules


def bus_networks(net):
    """One network per direction with the station available as a scooter return point."""
    for stop in net.transit_stops:
        destination = copy(net)
        destination.entrances = np.array([stop], dtype=int)
        destination.station = stop
        destination.scooter_hubs = net.sources
        yield destination
