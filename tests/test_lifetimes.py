"""Test the actual shipped timelines, including every cross-tile handoff."""

import unittest, struct, json, sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evidence import candidate, inventory_year, NYPL, SURVIVOR, REMOVED
from visibility import masks, resolve

DIR = ROOT / "public/evidence"


class Lifetimes(unittest.TestCase):
    def test_recorded_years(self):
        for year in range(1660, 2027):
            self.assertEqual(inventory_year(year), year)
        self.assertEqual(inventory_year(0), 2026)

    def test_counterevidence(self):
        old = [NYPL, 1, 1854, 0]
        # Earlier dates, missing dates, partial overlaps and neighboring sites cannot retire it.
        for y, n in [(1857, 100), (1850, 100), (0, 100), (1947, 79), (2010, 0)]:
            self.assertIsNone(candidate(old, [SURVIVOR, 2, y, 0], n, 100, 110))
        self.assertEqual(candidate(old, [NYPL, 2, 1894, 0], 87, 100, 113), "reobserved")
        self.assertEqual(
            candidate(old, [SURVIVOR, 3, 2010, 0], 90, 100, 150), "replacement"
        )
        self.assertEqual(
            candidate(old, [REMOVED, 4, 1850, 2014], 97, 100, 105), "demolition"
        )

    def test_survey_timing(self):
        from chronology import audit, review_years

        rows = audit()
        self.assertEqual(rows, json.loads((ROOT / "data/chronology.json").read_text()))
        # See docs/validation.md for these handoffs. Require review of new spikes.
        self.assertEqual(
            [r["year"] for r in review_years(rows)],
            [
                1857,
                1885,
                1886,
                1891,
                1907,
                1910,
                1920,
                1925,
                1930,
                1931,
                1935,
                1940,
                1945,
                1947,
                1950,
                1955,
                1960,
                1967,
                2000,
                2010,
                2026,
            ],
        )
        self.assertEqual([r["year"] for r in rows], list(range(1660, 2027)))
        for r in rows:
            self.assertEqual(r["delta"], r["entered"] - r["exited"], r)
        # Rounded construction years produce real clusters in the inventory.
        # Check each large increase against the reported years of the actual
        # delivered records, independently of the display dates.
        reported = Counter()
        for key in json.loads((DIR / "index.json").read_text())["tiles"]:
            buf = (DIR / (key + ".bin")).read_bytes()
            offset = 0
            while offset < len(buf):
                start, _, year, size, _, _, kind, _, reason = struct.unpack_from(
                    "<4H2I2BH", buf, offset
                )
                if kind in (SURVIVOR, REMOVED) and year and not reason:
                    self.assertEqual(start, year * 10)
                    reported[year] += 1
                offset += 20 + 4 * size
        for r in rows:
            if r["delta"] >= 30000:
                self.assertGreater(reported[r["year"]], 0.95 * r["entered"])
        volumes = json.loads((DIR / "index.json").read_text())["observations"]
        self.assertEqual(sum(volumes[str(y)] for y in range(1852, 1855)), 61687)
        self.assertGreater(volumes["1852"], 13000)
        self.assertGreater(volumes["1853"], 18000)

    def test_all_rows(self):
        sheets = json.loads((DIR.parent / "sources.json").read_text())[4][
            "perrisSheets"
        ]
        index = json.loads((DIR / "index.json").read_text())
        links = {
            int(k): v
            for f in DIR.glob("match-*.json")
            for k, v in json.loads(f.read_text()).items()
        }
        wanted = {(row[0], row[1]) for row in links.values()}
        # Compare the delivered color table against the published observation
        # links, independently of the packer's input and traversal order.
        shades = index["surveyTones"]
        self.assertEqual(len(shades), 3)
        tones = {rid: i for i, ids in enumerate(shades) for rid in ids}
        self.assertEqual(len(tones), sum(map(len, shades)))
        repeats = [(old, new) for old, (kind, new, _) in links.items() if kind == NYPL]
        parents = Counter(new for _, new in repeats)
        for old, new in repeats:
            if parents[new] == 1:
                self.assertEqual(tones.get(old, old % 3), tones.get(new, new % 3))
        self.assertTrue(all(parents[rid] == 1 for rid in tones))
        found = {}
        atlas = json.loads((DIR.parent / "atlas-sheets.json").read_text())
        tint = Counter()
        totals = Counter()
        boroughs = Counter()
        handoffs = []
        expected = Counter()
        display = masks()
        for key, count in index["tiles"].items():
            buf = (DIR / (key + ".bin")).read_bytes()
            i = 0
            for ordinal in range(count):
                start, stop, year, n, rid, ref, kind, ink, reason = struct.unpack_from(
                    "<HHHHIIBBH", buf, i
                )
                cutoff, today = display.get(key, {}).get(
                    ordinal, (stop, kind == SURVIVOR)
                )
                self.assertTrue(start <= cutoff <= stop)
                if today:
                    self.assertEqual(kind, SURVIVOR)
                expected[
                    key,
                    start,
                    cutoff,
                    today,
                    tones.get(rid, rid % 3) if kind == NYPL else rid % 7,
                    kind == NYPL,
                    kind == 4 or (kind == NYPL and 1852 <= year <= 1855),
                ] += 1
                self.assertGreaterEqual(n, 3)
                self.assertLess(start, stop)
                self.assertLessEqual(start, 20260)
                i += 20 + 4 * n
                if (kind, rid) in wanted:
                    found[kind, rid] = (start, stop)
                if kind == NYPL:
                    self.assertEqual(start, year * 10)
                    if year in (1852, 1853) or (year == 1854 and ref):
                        self.assertEqual(sheets[str(ref)]["year"], year)
                    if reason in (4, 5):
                        self.assertEqual(stop, 19170 if reason == 4 else 19300)
                        self.assertNotIn(rid, links)
                        totals["streetCut"] += 1
                    elif reason:
                        target, other, percent = links[rid]
                        if reason == 2:
                            self.assertGreaterEqual(percent, 80)
                        handoffs.append((target, other, reason, stop))
                    else:
                        self.assertEqual(stop, 65535)
                        totals["carried"] += 1
                elif kind == 4:
                    self.assertEqual(rid >> 16, ref)
                    self.assertEqual(year, atlas[str(ref)]["year"])
                    self.assertEqual((start, stop, reason), (year * 10, 20260, 0))
                    tint[ref] += 1
                elif kind == SURVIVOR:
                    if reason in (6, 7):
                        self.assertGreaterEqual(start, 19170 if reason == 6 else 19300)
                        totals["reconfigured"] += 1
                    self.assertEqual(stop, 65535)
                    boroughs[ref // 1000000] += 1
                else:
                    self.assertLessEqual(stop, 20260)
                totals[kind] += 1
            self.assertEqual(i, len(buf))
        for kind, other, reason, stop in handoffs:
            self.assertEqual(found[kind, other][int(reason == 3)], stop)
        self.assertEqual(len(handoffs), len(links))
        self.assertEqual(totals["carried"], index["counts"]["carried"])
        for k in ("streetCut", "reconfigured"):
            self.assertGreater(totals[k], 0)
            self.assertEqual(totals[k], index["counts"][k])
        self.assertEqual(set(boroughs), {1, 2, 3, 4, 5})
        self.assertGreater(min(boroughs.values()), 30000)
        self.assertEqual(totals[4], index["counts"]["inkGroups"])
        self.assertEqual(
            tint, Counter({int(k): r["regions"] for k, r in atlas.items()})
        )
        self.assertEqual(totals[NYPL], sum(index["observations"].values()))
        self.assertGreater(totals[NYPL], 150000)
        # The zoomed-out layer must reconcile with all detailed lifetimes.
        wide = DIR / "wide"
        actual = Counter()
        for key, first in json.loads((wide / "index.json").read_text()).items():
            buf = (wide / (key + ".bin")).read_bytes()
            i = 0
            earliest = 65535
            while i < len(buf):
                x, y, *_, n = struct.unpack_from("<6hI", buf, i)
                i += 16
                last = 0
                for _ in range(n):
                    start, end, flags, m = struct.unpack_from("<HHBH", buf, i)
                    self.assertGreaterEqual(start, last)
                    self.assertGreaterEqual(m, 3)
                    earliest = min(earliest, start)
                    last = start
                    actual[
                        f"{x}_{y}",
                        start,
                        end,
                        int(bool(flags & 16)),
                        flags & 7,
                        bool(flags & 64),
                        bool(flags & 32),
                    ] += 1
                    i += 7 + (2 * m + 2 if flags & 8 else 4 * m)
            self.assertEqual(i, len(buf))
            self.assertEqual(earliest, first)
        self.assertEqual(actual, expected)
