import json
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
OUT = PUBLIC / "continuous"


class JoinedScans(unittest.TestCase):
    def test_control_decisions(self):
        audit = json.loads((ROOT / "data/continuous-audit.json").read_text())
        plates = [row for row in audit.values() if "ties" in row]
        self.assertEqual(len(plates), 256)
        for row in plates:
            self.assertLessEqual(row["maxShift"], 4)
            if row["local"]:
                self.assertGreaterEqual(row["ties"], 6)
                self.assertLess(row["neighborEstimate"], row["meanResidual"])
            else:
                self.assertEqual(row["maxShift"], 0)
            self.assertGreaterEqual(max(row["display"]), max(row["original"]))

        def spread(field):
            return np.std([row[field] for row in plates], axis=0)

        self.assertTrue((spread("balanced") < spread("paper")).all())

    def test_images_and_crops(self):
        index = json.loads((OUT / "index.json").read_text())
        sources = json.loads((PUBLIC / "mosaic/index.json").read_text())["sources"]
        self.assertEqual(set(index), {k for k,r in sources.items() if not r.get("group")})
        sizes = {}

        def size(url):
            if url not in sizes:
                with Image.open(PUBLIC / url.lstrip("/")) as image:
                    sizes[url] = image.size
            return sizes[url]

        for row in index.values():
            w, h = size(row["src"])
            self.assertEqual(row["pixels"], w * h)
            if row.get("preview"):
                url, x, y, a, b = row["preview"]
                width, height = size(url)
                if url.startswith("/continuous/sheets-"):
                    for suffix, divisor in [("half", 2), ("quarter", 4)]:
                        self.assertEqual(size(url.replace(".webp", f"-{suffix}.webp")),
                                         (width // divisor, height // divisor))
                self.assertTrue(0 <= x < x + a <= width and 0 <= y < y + b <= height)
                self.assertLess(abs(a * h - b * w), max(w, h) * 2)
        for group in (1898, 1947, 1967):
            folder = f"{group}-scan"
            self.assertEqual(size(f"/continuous/{folder}.webp"), (2176, 2176))
            for key in json.loads(
                (PUBLIC / "region" / folder / "tiles.json").read_text()
            ):
                self.assertEqual(size(f"/continuous/{folder}/{key}.webp"), (1024, 1024))
