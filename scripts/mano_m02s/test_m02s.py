"""Risk tests, not anatomy claims."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from refit import decode, fit_closed, local_limits
from run import topology_gate
from smooth_trace import make_svg


def test_narrow_gap_merge_is_rejected():
    a = np.zeros((50, 50), bool)
    a[5:45, 10:20] = True
    a[5:45, 21:31] = True
    b = a.copy()
    b[25, 20] = True
    assert not topology_gate(a, b)["passed"]


def test_hole_replacement_cannot_hide_behind_equal_count():
    a = np.zeros((50, 50), bool)
    a[5:45, 5:45] = True
    a[10:15, 10:15] = False
    b = np.zeros((50, 50), bool)
    b[5:45, 5:45] = True
    b[30:35, 30:35] = False
    assert not topology_gate(a, b)["passed"]


def test_short_mark_removal_is_rejected():
    a = np.zeros((40, 40), bool)
    a[8:30, 8:10] = True
    a[20, 20:23] = True
    b = a.copy()
    b[20, 20:23] = False
    assert not topology_gate(a, b)["passed"]
    assert topology_gate(a, a)["passed"]


def test_refit_retains_small_closed_region_without_polygon():
    t = np.linspace(0, 2 * np.pi, 80, endpoint=False)
    p = np.c_[20 + 1.3 * np.cos(t), 20 + 0.8 * np.sin(t)]
    lim = local_limits([(p, "unused")], 0.30, 0.12)[0]
    command, info = fit_closed(p, lim)
    assert command is not None and " C " in command and command.endswith(" Z")
    assert info["sampled_self_crossings"] == 0


def test_read_actual_cubic_not_embedded_pixels():
    svg = make_svg("M 10,10 C 20,10 20,20 10,20 C 5,20 5,10 10,10 Z", {"publication_ready": False})
    paths = decode(svg)
    assert len(paths) == 1 and len(paths[0][0]) > 50
    assert np.allclose(paths[0][0][0], [20, 20])


def test_clearance_limits_shared_strategy():
    t = np.linspace(0, 2 * np.pi, 100, endpoint=False)
    p = np.c_[10 + 5 * np.cos(t), 10 + 5 * np.sin(t)]
    q = np.c_[10 + 4.4 * np.cos(t), 10 + 4.4 * np.sin(t)]
    limits = local_limits([(p, "a"), (q, "b")], 0.55, 0.12)
    assert max(x.max() for x in limits) < 0.09
