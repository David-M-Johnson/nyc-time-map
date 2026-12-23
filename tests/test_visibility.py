"""Audit shipped masks against the geometry of the entire five-borough ledger."""

import unittest, sys, json
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from visibility import DIR, collect, conflicts, masks, resolve, TODAY


class Display(unittest.TestCase):
    def test_splits_and_same_date_ties(self):
        # A single warehouse on two old lots and two pieces of a later subdivision.
        # Reordering same-date input cannot change the selected record.
        rows = np.array(
            [
                [18540, 65535, 1, 1],
                [18540, 65535, 1, 2],
                [18940, 65535, 1, 3],
                [18940, 65535, 1, 4],
                [19100, 65535, 2, 5],
                [19100, 65535, 2, 6],
            ]
        )
        areas = np.array([80, 80, 160, 159, 80, 80])
        i, j = np.array(
            [(0, 2), (0, 3), (1, 2), (1, 3), (2, 3), (2, 4), (2, 5), (3, 4), (3, 5)]
        ).T
        for order in (np.arange(6), np.arange(5, -1, -1)):
            lookup = np.argsort(order)
            stop = resolve(
                rows[order], areas[order], lookup[i], lookup[j], rows[order, 1].copy()
            )
            np.testing.assert_array_equal(
                stop[lookup], [18940, 18940, 19100, 18940, 65535, 65535]
            )

    def test_published_intervals_citywide(self):
        index = json.loads((DIR / "index.json").read_text())
        keys = sorted(index["tiles"])
        rows, boxes, counts, parts = collect(keys)
        display = masks()
        stop = np.minimum(rows[:, 1], TODAY)
        current = rows[:, 2] == 2
        pos = 0
        for key, n in zip(keys, counts):
            for ix, (until, present) in display.get(key, {}).items():
                self.assertLess(ix, n)
                stop[pos + ix] = min(TODAY, until)
                current[pos + ix] = present
            extent = index["bounds"][key]
            box = boxes[pos : pos + n]
            self.assertEqual(extent[0], rows[pos : pos + n, 0].min())
            self.assertEqual(
                extent[1:],
                (np.r_[box[:, :2].min(axis=0), box[:, 2:].max(axis=0)] / 10).tolist(),
            )
            pos += n
        self.assertGreater(current.sum(), 1000000)
        self.assertFalse(np.any(current & (rows[:, 2] != 2)))
        # Validate intervals analytically, including every fractional handoff
        # and pairs whose first vertices belong to different delivery tiles.
        pairs = 0
        audited = np.zeros(len(rows), bool)
        for i, j, _, ids in conflicts(rows, boxes, counts, parts):
            audited[ids] = True
            pairs += len(i)
            collisions = np.maximum(rows[i, 0], rows[j, 0]) < np.minimum(
                stop[i], stop[j]
            )
            collisions |= current[i] & current[j]
            if np.any(collisions):
                k = np.flatnonzero(collisions)[0]
                self.fail(f"Overlapping display records {rows[i[k]]} and {rows[j[k]]}")
        self.assertTrue(audited.all())
        self.assertGreater(pairs, 100000)
