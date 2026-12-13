"""Scheduled inbound feeders. A candidate's connector prices the station leg,
not a tour of its stops. Build the missing collection tour on local streets.
"""
from dataclasses import dataclass

import networkx as nx
import numpy as np
from pyproj import Transformer

_TO_UTM = Transformer.from_crs(4326, 32636, always_xy=True)


@dataclass(frozen=True)
class Service:
    stops: tuple
    minutes: tuple  # wait plus remaining scheduled run for each boarding stop
    coordinates: tuple
    cycle_m: float
    cycle_min: float
    wait_min: float
    seats_per_hour: float
    peak_only: bool = False


def streets(net):
    roads = nx.Graph()
    mask = ~net.is_stairs & (net.lts <= 3) & ~net.is_crossing
    if net.highway is not None:
        mask &= ~np.isin(net.highway, ['footway', 'path', 'pedestrian', 'cycleway', 'steps'])
    for e in np.flatnonzero(mask):
        u, v = int(net.u[e]), int(net.v[e])
        if net.length[e] < roads.get_edge_data(u, v, {}).get('m', np.inf):
            roads.add_edge(u, v, m=net.length[e], coords=list(net.geoms[e].coords))
    return roads


def schedule(net, roads, fix, p):
    """Station -> bay -> nearest remaining stop repeatedly -> bay -> station.

    The bay boards on the return pass. Local streets are assumed two-way.
    The proposed station connector is a design scenario, not a verified van route.
    """
    if min(p.shuttle_speed_m_per_min, p.shuttle_vans, p.shuttle_seats) <= 0 or p.shuttle_dwell_min < 0:
        raise ValueError('Invalid shuttle fleet, speed or dwell')
    hubs = list(map(int, fix.shuttle_hubs))
    bay = hubs[0]
    if fix.shuttle_link:
        link = fix.shuttle_link
        if link['u'] != bay:
            raise ValueError("shuttle connector must start at its primary bay")
        start = int(link['v'])
        trunk = list(link['geometry'].coords)
        trunk_m = link['length']
    else:
        start, trunk, trunk_m = bay, [tuple(net.xy[bay])], 0.
    try:
        if start not in net.sources:
            # A short connector may end on a local street before the station.
            dist, paths = nx.single_source_dijkstra(roads, start, weight='m')
            end = min(net.sources, key=lambda s: dist.get(s, np.inf))
            if end not in dist:
                raise ValueError("no shuttle link to a station entrance")
            trunk.extend(_points(net, roads, paths[end]))
            trunk_m += dist[end]
        unvisited = set(hubs[1:])
        now, loop_m, coords, visits = bay, 0., list(reversed(trunk)), []
        while unvisited or now != bay:
            dist, paths = nx.single_source_dijkstra(roads, now, weight='m')
            dest = min(unvisited, key=lambda s: (dist.get(s, np.inf), s)) if unvisited else bay
            if dest not in dist:
                raise ValueError("disconnected shuttle stops")
            coords.extend(_points(net, roads, paths[dest]))
            loop_m += dist[dest]
            visits.append((dest, loop_m))
            unvisited.discard(dest)
            now = dest
    except nx.NodeNotFound as exc:
        raise ValueError("shuttle stop outside local road network") from exc
    if not visits:
        visits = [(bay, 0.)]
    coords.extend(trunk[1:])
    speed, dwell = p.shuttle_speed_m_per_min, p.shuttle_dwell_min
    metres = 2 * trunk_m + loop_m
    cycle = metres / speed + (len(visits) + 1) * dwell
    if metres <= 0:
        raise ValueError("empty shuttle route")
    headway = cycle / p.shuttle_vans
    times = tuple(headway / 2 + (loop_m - at + trunk_m) / speed + (len(visits) - i) * dwell
                  for i, (_, at) in enumerate(visits))
    return Service(tuple(s for s, _ in visits), times, tuple(coords), float(metres),
                   float(cycle), float(headway / 2), float(60 * p.shuttle_seats / headway))


def designed(net, fix, p):
    """A service drawn by wasl.design: its driven legs (metres, on one-way streets) are given, its timing is not.

    service = dict(legs_m=[station->first stop, ..., last stop->station], vans, peak_only, station_walk_min, path)
    with the stops in driving order (fix.shuttle_hubs). Speed, dwell and seats come from Params, so the demand
    worlds stress them like every other shuttle.
    """
    s, legs = fix.service, np.array(fix.service["legs_m"], float)
    stops, speed, dwell = list(map(int, fix.shuttle_hubs)), p.shuttle_speed_m_per_min, p.shuttle_dwell_min
    if len(legs) != len(stops) + 1 or (legs < 0).any() or s["vans"] < 1:
        raise ValueError("a designed shuttle needs one leg more than it has stops, and at least one van")
    cycle = legs.sum() / speed + (len(stops) + 1) * dwell
    headway = cycle / s["vans"]
    times = tuple(float(headway / 2 + legs[i + 1:].sum() / speed + (len(stops) - i) * dwell + s["station_walk_min"])
                  for i in range(len(stops)))
    xy = tuple(tuple(_TO_UTM.transform(*pt)) for pt in s["path"])
    return Service(tuple(stops), times, xy, float(legs.sum()), float(cycle), float(headway / 2),
                   float(60 * p.shuttle_seats / headway), bool(s["peak_only"]))


def _points(net, roads, path):
    for u, v in zip(path, path[1:]):
        points = roads[u][v]['coords']
        if np.linalg.norm(net.xy[u] - points[0]) > np.linalg.norm(net.xy[u] - points[-1]):
            points = points[::-1]
        yield from points[1:]
