"""Estimasi jumlah lampu dengan metode lumen dan tata letak kisi di denah."""
from __future__ import annotations

import math

import numpy as np

from .geometry import bbox, points_in_polygon
from ..model import DesignError


def lumen_method(target_lux: float, area_m2: float, lumen: float, llf: float, cu: float) -> dict:
    """Perkirakan jumlah lampu dari target lux, luas, lumen, LLF, dan CU.

    `n_exact` adalah estimasi pecahan; `n` dibulatkan ke atas agar target tercapai
    menurut metode lumen. Perhitungan heatmap lanjutan dilakukan oleh saran otomatis.
    """
    if target_lux <= 0 or area_m2 <= 0:
        raise DesignError("Target lux dan luas ruangan harus lebih besar dari 0.")
    if lumen is None or lumen <= 0:
        raise DesignError("Lampu ini tidak punya nilai lumen, jadi jumlah lampu tidak dapat dihitung.")
    n_exact = (target_lux * area_m2) / (lumen * llf * cu)
    return {"n_exact": n_exact, "n": int(math.ceil(round(n_exact, 9)))}


def grid_layout(poly, n: int) -> list[tuple[float, float]]:
    """Sebarkan n titik lampu di dalam denah dengan kisi yang mendekati persegi.

    Mencoba berbagai jumlah baris/kolom, memilih kisi dengan bentuk sel dan surplus
    titik terbaik, lalu membuang surplus secara merata.
    """
    if n <= 0:
        return []
    xmin, ymin, xmax, ymax = bbox(poly)
    width, height = xmax - xmin, ymax - ymin
    limit = 3 * n + 10
    best = None
    for cols in range(1, n + 1):
        for rows in range(1, n + 1):
            if cols * rows < n:
                continue
            if cols * rows > limit:
                break
            step_x, step_y = width / cols, height / rows
            xs = xmin + (np.arange(cols) + 0.5) * step_x
            ys = ymin + (np.arange(rows) + 0.5) * step_y
            grid_x, grid_y = np.meshgrid(xs, ys)
            inside = points_in_polygon(grid_x.ravel(), grid_y.ravel(), poly)
            count = int(inside.sum())
            if count < n:
                continue
            score = abs(math.log(step_x / step_y)) + 10.0 * (count - n) / n
            key = (score, cols * rows)
            if best is None or key < best[0]:
                best = (key, grid_x.ravel()[inside], grid_y.ravel()[inside])
    if best is None:
        raise DesignError("Tidak bisa menyusun grid lampu di dalam denah ini; periksa bentuk dan ukuran denah.")
    _, points_x, points_y = best
    surplus = len(points_x) - n
    if surplus > 0:
        drop = set(np.round(np.linspace(0, len(points_x) - 1, surplus + 2)[1:-1]).astype(int).tolist())
        keep = [index for index in range(len(points_x)) if index not in drop]
        points_x, points_y = points_x[keep], points_y[keep]
    return [(round(float(x), 4), round(float(y), 4)) for x, y in zip(points_x, points_y)]
