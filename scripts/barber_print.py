"""Keep the Barber engraving intact in Historical Maps.

The Atlas uses a separate local registration for geographical observations.
For reading the print, fit one rotation, translation and scale to all ties.
Run after colonial.py and mosaic.py when replacing the scan or controls.
"""
import hashlib
import json
import shutil

import cv2
import numpy as np

from atlas_scans import HERE, fetch
from colonial import TIES, ROOT
from continuous import CAT, OUT
from regional import coords


def registration():
    x, y, lon, lat = np.array(TIES).T
    scan = np.c_[x + 700, y + 570]
    world = np.column_stack(coords(lon, lat))
    p = scan - scan.mean(0)
    q = world - world.mean(0)
    # Complex multiplication restricts least squares to direct similarities.
    z = p @ [1, 1j]
    r = np.vdot(z, q @ [1, 1j]) / np.vdot(z, z)
    matrix = np.array([[r.real, -r.imag], [r.imag, r.real]])
    offset = world.mean(0) - matrix @ scan.mean(0)
    assert np.linalg.det(matrix) > 0 and np.linalg.cond(matrix) < 1.000001
    error = np.linalg.norm(scan @ matrix.T + offset - world, axis=1) / 0.68
    print("Barber control residuals in metres (median, p90)", np.percentile(error, [50, 90]))
    assert np.median(error) < 2000
    return np.column_stack((matrix, offset))


def build():
    # The catalog JPEG used for TIES has a different border and resolution.
    # Match it to the native IIIF region without reprojecting either image.
    path = HERE / "barber-nyc.jpg"
    fetch((path, "https://iiif.nypl.org/iiif/2/434397/850,700,1800,1850/1800,/0/default.jpg"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == "3af29ec06cd5c521014e8fe45fcd8aa7eb3394346ac02382a54acb1964d2dfef"
    reference = cv2.imread(str(HERE / "13077.jpg"), 0)
    native = cv2.imread(str(path), 0)
    assert native.shape == (1850, 1800)
    sift = cv2.SIFT_create(nfeatures=4000)
    a, d = sift.detectAndCompute(reference[500:1450, 665:1580], None)
    b, e = sift.detectAndCompute(native, None)
    matches = [m for m, n in cv2.BFMatcher().knnMatch(d, e, k=2) if m.distance < 0.7 * n.distance]
    src = np.float32([a[m.queryIdx].pt for m in matches]) + [665, 500]
    dst = np.float32([b[m.trainIdx].pt for m in matches])
    fit, keep = cv2.estimateAffinePartial2D(src, dst)
    residual = np.linalg.norm(src @ fit[:, :2].T + fit[:, 2] - dst, axis=1)
    assert keep.sum() >= 400 and np.percentile(residual, 90) < 1
    # Canvas has pixel centers at half integers. OpenCV uses integers.
    matrix = registration() @ np.vstack([cv2.invertAffineTransform(fit), [0, 0, 1]])
    matrix[:, 2] -= matrix[:, :2] @ [0.5, 0.5]
    assert np.linalg.det(matrix[:, :2]) > 0 and np.linalg.cond(matrix[:, :2]) < 1.000001
    x, y, w, h = CAT["context-13077"]["rect"]
    corners = np.array([[x, y, 1], [x+w, y, 1], [x, y+h, 1], [x+w, y+h, 1]])
    uv = corners @ cv2.invertAffineTransform(matrix).T
    assert (uv > 0).all() and (uv < native.shape[::-1]).all()
    folder = OUT / "city"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, folder / "barber-1776-nypl.jpg")
    data = dict(matrix=matrix.T.ravel().tolist(), pixels=native.size)
    (ROOT / "data/barber-scan.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    build()
