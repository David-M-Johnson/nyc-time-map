"""Print registration, coverage and provenance contracts for the viewer."""
import json
from pathlib import Path
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'


def read(path):
    return json.loads(path.read_text())


class CityPrints(unittest.TestCase):
    def test_registrations(self):
        prints = read(ROOT / 'data/colton.json')
        audit = read(ROOT / 'data/colton-registration.json')
        self.assertEqual(set(prints), set(audit))
        self.assertEqual(len({r['item'] for r in prints.values()}), len(prints))
        for year, stats in audit.items():
            with self.subTest(year=year):
                self.assertLess(stats['medianMetres'], 800)
                self.assertLess(stats['p90Metres'], 1700)
                self.assertGreaterEqual(len(stats['omittedPointMetres']), 40)
                if year != '1855':
                    self.assertGreater(stats['matches'], 200)
                with Image.open(PUBLIC / f'continuous/city/colton-{year}.webp') as im:
                    self.assertEqual(im.size, (1617, 1673))
                    im.verify()

    def test_city_limits_and_district_dates(self):
        self.assertEqual(read(PUBLIC / 'continuous/city/boundary.json'),
                         read(PUBLIC / 'reference/index.json')['clip'])
        catalog = read(PUBLIC / 'mosaic/index.json')
        for year in catalog['years']:
            if 1852 <= year < 1898:
                cuts = read(PUBLIC / f'continuous/district/{year}.json')
                self.assertEqual(sum(key == 'eddy-1828' for key, *_ in cuts), 1)
                for key, *_ in cuts:
                    row = catalog['sources'][key]
                    self.assertLessEqual(row['year'], year)
                    self.assertNotEqual(row['kind'], 'property')
