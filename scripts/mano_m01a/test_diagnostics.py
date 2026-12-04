"""Small geometry diagnostic tests; no licensed assets needed."""

import unittest

import numpy as np
from diagnostics import proper_crossings, self_hits


class DiagnosticTests(unittest.TestCase):
    def test_crossing(self):
        v = np.array(
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0.2, 0.2, -1], [0.2, 0.2, 1], [0.8, 0.2, 0.3]], float
        )
        f = np.array([[0, 1, 2], [3, 4, 5]])
        self.assertEqual(self_hits(v, f), [(0, 1)])
        self.assertTrue(proper_crossings(v[f[0]], v[f[1]]))

    def test_adjacent_is_not_collision(self):
        v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        f = np.array([[0, 1, 2], [0, 1, 3]])
        self.assertEqual(self_hits(v, f), [])

    def test_separated(self):
        a = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        b = a + [0, 0, 1]
        self.assertEqual(proper_crossings(a, b), [])


if __name__ == "__main__":
    unittest.main()
