"""Cari jumlah dan posisi lampu yang memenuhi target berdasarkan simulasi heatmap."""
from __future__ import annotations

from .geometry import polygon_area
from ..model import DesignError, LampSpec, Params
from .photometry import compute_heatmap
from .metode_lumen import grid_layout, lumen_method


def suggest(poly, ceiling_m: float, work_plane_m: float, lamp: LampSpec, target_lux: float,
            params: Params, area_m2: float | None = None) -> dict:
    """Saran satu tipe lampu dan cari jumlah minimum yang memenuhi target lux.

    Metode lumen dipakai sebagai titik awal. Jumlah kemudian ditambah atau dikurangi
    berdasarkan rata-rata heatmap; `trace` menyimpan hasil evaluasi jumlah yang dicoba.
    """
    params.validate()
    if ceiling_m <= work_plane_m:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    if lamp.lumen is None:
        raise DesignError(f"Lampu {lamp.id} tidak punya nilai lumen, jadi saran otomatis tidak dapat dihitung.")
    area = area_m2 if area_m2 is not None else polygon_area(poly)
    lumen_result = lumen_method(target_lux, area, lamp.lumen, params.llf, params.cu)
    beam = lamp.beam_deg if lamp.beam_deg is not None else params.default_beam_deg
    height = ceiling_m - work_plane_m
    trace: dict[int, float] = {}

    def average_for(count: int) -> float:
        """Hitung dan cache rata-rata lux untuk susunan dengan jumlah tertentu."""
        if count not in trace:
            positions = grid_layout(poly, count)
            heatmap = compute_heatmap(
                poly, [(x, y, lamp.lumen, beam) for x, y in positions], height,
                params.llf, params.reflection_k, params.grid_m,
            )
            trace[count] = heatmap["stats"]["avg"]
        return trace[count]

    initial_count = lumen_result["n"]
    count = initial_count
    if average_for(count) >= target_lux:
        while count > 1 and average_for(count - 1) >= target_lux:
            count -= 1
    else:
        cap = 4 * initial_count + 10
        while average_for(count) < target_lux:
            count += 1
            if count > cap:
                raise DesignError(
                    "Target lux tidak tercapai walau jumlah lampu diperbanyak; pilih lampu dengan lumen lebih besar."
                )
    return {
        "target_lux": target_lux,
        "n_lumen_exact": lumen_result["n_exact"],
        "n_lumen": initial_count,
        "n_final": count,
        "avg_lux_final": trace[count],
        "positions": grid_layout(poly, count),
        "trace": [{"n": key, "avg_lux": value} for key, value in sorted(trace.items())],
        "assumed_beam": lamp.beam_deg is None,
    }


def suggest_multiple(poly, ceiling_m: float, work_plane_m: float, lamps: list[LampSpec],
                     target_lux: float, params: Params, *, area_m2: float | None = None,
                     max_lpd_w_m2: float | None = None, cri_min: float | None = None,
                     max_lux: float | None = None) -> dict:
    """Susun beberapa tipe lampu dengan daya hemat dan batas standar opsional.

    Setiap tipe pilihan dipakai minimal sekali. Algoritme menambah lampu sampai target
    bawah tercapai dalam batas LPD, lalu mengurangi lampu selama target dan batas atas
    lux tetap aman. Hasil mencakup posisi tiap lampu, jumlah per tipe, dan jejak simulasi.
    """
    params.validate()
    if ceiling_m <= work_plane_m:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    if not lamps:
        raise DesignError("Pilih minimal satu tipe lampu untuk saran otomatis.")
    if target_lux <= 0:
        raise DesignError("Target lux harus lebih besar dari 0.")
    if max_lux is not None and max_lux < target_lux:
        raise DesignError("Batas atas lux standar lebih kecil dari target lux minimum.")
    if max_lpd_w_m2 is not None and max_lpd_w_m2 <= 0:
        raise DesignError("Batas daya per luas standar harus lebih besar dari 0.")

    area = area_m2 if area_m2 is not None else polygon_area(poly)
    for lamp in lamps:
        if lamp.lumen is None or lamp.lumen <= 0:
            raise DesignError(f"Lampu {lamp.id} tidak punya data lumen yang bisa dipakai untuk saran.")
        if lamp.watt is None or lamp.watt <= 0:
            raise DesignError(f"Lampu {lamp.id} tidak punya data daya yang bisa dipakai untuk saran.")
        if cri_min is not None and (lamp.cri is None or lamp.cri < cri_min):
            raise DesignError(
                f"Lampu {lamp.id} tidak memenuhi CRI minimum {cri_min:g} "
                "atau nilai CRI-nya belum tersedia. Hapus lampu itu dari pilihan."
            )

    height = ceiling_m - work_plane_m
    max_watt = max_lpd_w_m2 * area if max_lpd_w_m2 is not None else None
    best = max(lamps, key=lambda lamp: (lamp.lumen / lamp.watt, lamp.lumen))
    n_lumen = lumen_method(target_lux, area, best.lumen, params.llf, params.cu)["n"]
    counts = [1] * len(lamps)
    min_watt = sum(lamp.watt for lamp in lamps)
    if max_watt is not None and min_watt > max_watt + 1e-9:
        raise DesignError(
            f"Satu lampu dari tiap tipe pilihan saja memakai {min_watt / area:.2f} W/m², "
            f"melewati batas {max_lpd_w_m2:g} W/m². Kurangi tipe yang dipilih."
        )

    max_lamps = (
        int(max_watt // min(lamp.watt for lamp in lamps))
        if max_watt is not None else min(500, max(4 * n_lumen + 10, len(lamps)))
    )
    max_lamps = max(max_lamps, len(lamps))
    cache: dict[tuple[int, ...], tuple[float, list[tuple[float, float]], list[int]]] = {}

    def evaluate(current_counts: list[int]) -> tuple[float, list[tuple[float, float]], list[int]]:
        """Tempatkan lampu secara merata, hitung heatmap, dan cache hasil per komposisi."""
        key = tuple(current_counts)
        if key in cache:
            return cache[key]
        count = sum(current_counts)
        positions = grid_layout(poly, count)
        used = [0] * len(lamps)
        assigned = []
        for index in range(count):
            kind = max(
                (item for item in range(len(lamps)) if used[item] < current_counts[item]),
                key=lambda item: ((index + 1) * current_counts[item] / count) - used[item],
            )
            assigned.append(kind)
            used[kind] += 1
        sources = []
        for (x, y), kind in zip(positions, assigned):
            lamp = lamps[kind]
            beam = lamp.beam_deg if lamp.beam_deg is not None else params.default_beam_deg
            sources.append((x, y, lamp.lumen, beam))
        heatmap = compute_heatmap(
            poly, sources, height, params.llf, params.reflection_k, params.grid_m
        )
        result = (heatmap["stats"]["avg"], positions, assigned)
        cache[key] = result
        return result

    while sum(counts) < max(n_lumen, len(lamps)):
        possible = [
            index for index, lamp in enumerate(lamps)
            if sum(counts) < max_lamps and (
                max_watt is None
                or sum(counts[j] * lamps[j].watt for j in range(len(lamps)) if j != index)
                + (counts[index] + 1) * lamp.watt <= max_watt + 1e-9
            )
        ]
        if not possible:
            break
        kind = max(possible, key=lambda index: (lamps[index].lumen / lamps[index].watt, lamps[index].lumen))
        counts[kind] += 1

    average, _, _ = evaluate(counts)
    while average < target_lux:
        if sum(counts) >= max_lamps:
            raise DesignError("Target lux tidak tercapai tanpa melewati batas daya per luas. Pilih lampu yang lebih efisien.")
        possible = [
            index for index, lamp in enumerate(lamps)
            if max_watt is None
            or sum(counts[j] * lamps[j].watt for j in range(len(lamps)) if j != index)
            + (counts[index] + 1) * lamp.watt <= max_watt + 1e-9
        ]
        if not possible:
            raise DesignError("Target lux tidak tercapai tanpa melewati batas daya per luas. Pilih lampu yang lebih efisien.")
        kind = max(possible, key=lambda index: (lamps[index].lumen / lamps[index].watt, lamps[index].lumen))
        counts[kind] += 1
        average, _, _ = evaluate(counts)

    while True:
        options = []
        above_range = []
        for index in range(len(lamps)):
            if counts[index] <= 1:
                continue
            candidate = counts[:]
            candidate[index] -= 1
            candidate_avg, _, _ = evaluate(candidate)
            if candidate_avg < target_lux:
                continue
            power = sum(candidate[j] * lamps[j].watt for j in range(len(lamps)))
            entry = (power, sum(candidate), candidate_avg, candidate)
            if max_lux is None or candidate_avg <= max_lux:
                options.append(entry)
            else:
                above_range.append(entry)
        if options:
            _, _, average, counts = min(options, key=lambda item: (item[0], item[1], item[2]))
        elif max_lux is not None and average > max_lux and above_range:
            _, _, average, counts = min(above_range, key=lambda item: (item[2], item[0]))
        else:
            break

    if max_lux is not None and average > max_lux:
        raise DesignError(
            f"Lux terendah yang bisa dicapai dengan tipe lampu pilihan masih {average:.1f} lux, "
            f"melewati batas atas standar {max_lux:g} lux. Coba pilih lampu dengan lumen lebih kecil."
        )

    average, positions, assigned = evaluate(counts)
    suggestions = [
        {"catalog_id": lamps[kind].id, "x_m": x, "y_m": y, "dim_level": 1.0}
        for (x, y), kind in zip(positions, assigned)
    ]
    total_watt = sum(counts[index] * lamps[index].watt for index in range(len(lamps)))
    known_cri = [lamp.cri for lamp in lamps if lamp.cri is not None]
    trace = [{"n": sum(key), "avg_lux": value} for key, (value, _, _) in cache.items()]
    return {
        "target_lux": target_lux,
        "n_lumen": n_lumen,
        "n_final": sum(counts),
        "avg_lux_final": average,
        "total_watt": total_watt,
        "lpd_w_m2": total_watt / area,
        "cri_min_used": min(known_cri) if known_cri else None,
        "lamp_counts": [{"catalog_id": lamp.id, "count": counts[index]} for index, lamp in enumerate(lamps)],
        "lamps": suggestions,
        "trace": trace,
        "assumed_beam": any(lamp.beam_deg is None for lamp in lamps),
    }
