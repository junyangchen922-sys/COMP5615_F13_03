"""Regression risks for conservative fallback, not a copy of the contour algorithm."""

import numpy as np

from scripts.demo_d01.vectorization import StructureGate


def test_gap_bridge_and_short_line_loss_are_rejected():
    mask = np.zeros((32, 32), dtype=bool)
    mask[4:25, 8:11] = True
    mask[4:25, 13:16] = True
    mask[27:29, 25:28] = True
    gate = StructureGate(mask)
    assert gate.check(mask)
    joined = mask.copy()
    joined[10, 11:13] = True
    assert not gate.check(joined)
    lost = mask.copy()
    lost[27:29, 25:28] = False
    assert not gate.check(lost)


def test_one_pixel_hole_changes_are_not_waived():
    mask = np.zeros((30, 30), dtype=bool)
    mask[4:26, 4:26] = True
    mask[8:22, 8:22] = False
    gate = StructureGate(mask)
    added = mask.copy()
    added[6, 6] = False
    assert not gate.check(added)
    filled = mask.copy()
    filled[8:22, 8:22] = True
    assert not gate.check(filled)


def test_equal_counts_cannot_hide_changed_component_identity():
    mask = np.zeros((32, 32), dtype=bool)
    mask[4:24, 5:8] = True
    mask[4:24, 12:15] = True
    altered = mask.copy()
    altered[10, 8:12] = True
    altered[19:21, 5:8] = False
    assert not StructureGate(mask).check(altered)


def test_blank_render_is_rejected_even_for_blank_source():
    mask = np.zeros((16, 16), dtype=bool)
    assert not StructureGate(mask).check(mask)
