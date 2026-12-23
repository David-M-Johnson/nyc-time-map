"""Package aligned NYPL property sheets with a coverage ring for local lookup."""

import cv2
import json
import numpy as np
from ink import STORE, HERE
from acquire_city import ROOT
from mosaic_images import CORRECTED


def build():
    file = ROOT / "public/atlas-sheets.json"
    out = file.parent / "originals/atlas"
    out.mkdir(parents=True, exist_ok=True)
    sheets = json.loads(file.read_text())
    for key, row in sheets.items():
        scan = cv2.imread(str(HERE / f"{key}.jpg"))
        z = np.load(STORE / f"{key}.npz")
        a = z["A"]
        contours, _ = cv2.findContours(
            z["mask"], cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        row["area"] = [
            np.round(cv2.approxPolyDP(c, 3, True)[:, 0, :] @ a[:, :2].T + a[:, 2], 1)
            .ravel()
            .tolist()
            for c in contours
            if cv2.contourArea(c) > 400
        ]
        h, w = scan.shape[:2]
        lo = np.floor(
            np.min(
                np.array([[0, 0], [w, 0], [w, h], [0, h]]) @ a[:, :2].T + a[:, 2],
                axis=0,
            )
        )
        dim = np.ceil(
            np.max(
                np.array([[0, 0], [w, 0], [w, h], [0, h]]) @ a[:, :2].T + a[:, 2],
                axis=0,
            )
            - lo
        )
        ratio = min(2800 / max(dim), 1 / np.sqrt(np.linalg.det(a[:, :2])))
        row["original"] = [int(v) for v in [*lo, *dim]]
        # Some NYPL derivatives include the scanner bed. Map Warper coordinates
        # refer to the IIIF crop used for the ground control dimensions.
        crop = CORRECTED / f"{key}.jpg"
        if crop.exists():
            scan = cv2.imread(str(crop))
            a[:, :2] *= [w / scan.shape[1], h / scan.shape[0]]
        if (out / f"{key}.webp").exists() and (
            out / f"{key}.webp"
        ).stat().st_mtime > max(
            (STORE / f"{key}.npz").stat().st_mtime,
            (HERE / f"{key}.jpg").stat().st_mtime,
            crop.stat().st_mtime if crop.exists() else 0,
        ):
            continue
        img = cv2.warpAffine(
            scan,
            np.c_[a[:, :2], a[:, 2] - lo] * ratio,
            tuple(np.rint(dim * ratio).astype(int)),
            borderValue=(207, 223, 225),
        )
        assert cv2.imwrite(
            str(out / f"{key}.webp"), img, [cv2.IMWRITE_WEBP_QUALITY, 82]
        )
    file.write_text(json.dumps(sheets, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    build()
