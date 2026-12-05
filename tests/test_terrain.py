"""Street grades (wasl.terrain): off by default, wheelchair only, steep streets closed."""
import copy
import dataclasses

import numpy as np

from wasl.graph import CostModel
from wasl.params import Params
from wasl.terrain import edge_grades


def test_edge_grades_use_min_run(net):
    z = np.zeros(len(net.xy)); z[net.v[0]] = 4.0
    g = edge_grades(net, z, min_run=40.0)
    assert np.isclose(g[0], 4.0 / max(net.length[0], 40.0))


def _graded(net, grade):
    n = copy.copy(net)
    n.grade = np.full(len(net.length), grade)
    return n


def test_terrain_off_changes_nothing(net, candidates):
    p = Params()
    a, _ = CostModel(net, p, candidates)._cost_and_keep("wheelchair", "13:30", CostModel(net, p, candidates).table)
    m = CostModel(_graded(net, 0.2), p, candidates)
    b, _ = m._cost_and_keep("wheelchair", "13:30", m.table)
    assert np.allclose(a, b)


def test_slope_slows_and_closes_wheelchair_only(net, candidates):
    p = dataclasses.replace(Params(), terrain=True)
    flat, steep = CostModel(_graded(net, 0.0), p, candidates), CostModel(_graded(net, 0.07), p, candidates)
    w0, k0 = flat._cost_and_keep("wheelchair", "13:30", flat.table)
    w1, k1 = steep._cost_and_keep("wheelchair", "13:30", steep.table)
    assert (w1[k0] > w0[k0]).all() and (k1 == k0).all()
    c0, _ = flat._cost_and_keep("captive", "08:00", flat.table)
    c1, _ = steep._cost_and_keep("captive", "08:00", steep.table)
    assert np.allclose(c0, c1)
    closed = CostModel(_graded(net, 0.12), p, candidates)
    _, k2 = closed._cost_and_keep("wheelchair", "13:30", closed.table)
    assert not k2.any()
