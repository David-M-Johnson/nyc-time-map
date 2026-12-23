"""Apply the same paper balance to the USGS overviews and full resolution tiles."""

import json
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from continuous import OUT, PUBLIC
from regional import W, grid, pix


def balance(year):
    folder = OUT / f"{year}-scan"
    folder.mkdir(parents=True, exist_ok=True)
    orig = grid(year)
    sheets = json.loads((PUBLIC / "sheets.json").read_text())[str(year)]
    preview = np.full((2176, 2176, 3), (207, 223, 222), "B")
    gains = []
    for sheet in sheets:
        w, s, e, n = sheet["bounds"]
        l, t = pix(w, n)
        r, b = pix(e, s)
        l, t, r, b = max(0, l), max(0, t), min(W, r), min(W, b)
        if l >= r or t >= b:
            continue
        # Use bright, unprinted areas. Exclude edge decorations.
        sample = (
            orig[t + 12 : b - 12 : 8, l + 12 : r - 12 : 8].reshape(-1, 3).astype("f")
        )
        light = sample[(np.ptp(sample, axis=1) < 110) & (sample.min(1) > 105)]
        if len(light) < 100:
            continue
        white = np.percentile(light, 93, axis=0)
        target = [243, 231, 211] if year == 1898 else [248, 242, 231]
        gain = np.clip(target / white, 0.84, 1.62)
        gains.append((l, t, r, b, gain))

    def tile(key):
        i, j = map(int, key.split("_"))
        x, y = (i + 7) * 1024, (j + 8) * 1024
        rgb = orig[y : y + 1024, x : x + 1024].copy()
        for l, t, r, b, gain in gains:
            if l >= x + 1024 or t >= y + 1024 or r <= x or b <= y:
                continue
            part = rgb[max(0, t - y) : b - y, max(0, l - x) : r - x]
            part[:] = cv2.multiply(part, tuple(gain))
        # Preserve the original pigment differences at reduced saturation.
        # The common paper ramp suppresses scan dye changes at neatlines.
        grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        ramp = np.arange(256)[:, None] * np.array([[1.04, 0.99, 0.91]])
        neutral = np.clip(ramp, 0, 255).astype("B")[grey]
        rgb = cv2.addWeighted(rgb, 0.50, neutral, 0.50, 0)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        preview[y // 8 : y // 8 + 128, x // 8 : x // 8 + 128] = cv2.resize(
            bgr, (128, 128), interpolation=cv2.INTER_AREA
        )
        assert cv2.imwrite(
            str(folder / (key + ".webp")), bgr, [cv2.IMWRITE_WEBP_QUALITY, 82]
        )

    keys = json.loads((PUBLIC / "region" / folder.name / "tiles.json").read_text())
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(tile, keys))
    assert cv2.imwrite(
        str(OUT / (folder.name + ".webp")), preview, [cv2.IMWRITE_WEBP_QUALITY, 87]
    )
    print(year, len(gains), len(keys), flush=True)


if __name__ == "__main__":
    for group in [1898, 1947, 1967]:
        balance(group)
