"""Hitung arus dan penurunan tegangan kabel dengan pandapower.

Modul ini membangun model sumber, kabel, dan beban untuk satu sirkuit. Karena pandapower
memodelkan tiga fase seimbang, impedansi kabel dikalikan enam untuk pendekatan satu fase.
Hasil arus dan tegangan berasal dari aliran daya pandapower; kegagalannya tidak diganti
dengan perkiraan rumus lain.
"""
from __future__ import annotations

import math

import numpy as np

from ...config import load_config
from ..model import DesignError

SINGLE_PHASE_FACTOR = 6.0  # Faktor konversi impedansi model tiga fase untuk pendekatan satu fase.
V_PHASE = 230.0            # Tegangan nominal satu fase yang dipakai untuk hasil drop dalam volt.
V_LINE_KV = 0.4            # Tegangan bus tiga fase yang disimulasikan oleh pandapower.


def cable_table() -> tuple[dict[float, float], float]:
    """Tabel R per penampang (ohm/km) dan X bawaan, dibaca dari backend/data/config.json (bagian "cable").

    R merujuk asumsi kabel tembaga 20 °C (belum diverifikasi); X juga asumsi. Nilai khusus dapat diberikan
    pada `analyze_circuit` untuk menggantinya pada satu sirkuit.
    """
    cable = load_config()["cable"]
    return cable["r_ohm_per_km"], cable["x_ohm_per_km"]


def _import_pandapower():
    """Muat dependensi wajib secara tertunda agar modul lain tetap bisa diimpor."""
    try:
        import pandapower as pp
    except Exception as exc:
        raise RuntimeError(f"pandapower wajib tetapi tidak bisa dimuat: {exc!r}") from exc
    return pp


def analyze_circuit(power_w: float, reactive_var: float, length_m: float, cross_section_mm2: float,
                    *, r_ohm_per_km: float | None = None, x_ohm_per_km: float | None = None,
                    max_drop_percent: float = 5.0) -> dict:
    """Simulasikan satu sirkuit dan kembalikan arus serta drop tegangan.

    Args:
        power_w: Daya aktif beban dalam watt.
        reactive_var: Daya reaktif beban dalam var.
        length_m: Panjang kabel dari sumber ke beban dalam meter.
        cross_section_mm2: Penampang kabel; menentukan resistansi bawaan bila R tidak diberikan.
        r_ohm_per_km: Resistansi khusus kabel dalam ohm/km, opsional.
        x_ohm_per_km: Reaktansi khusus kabel dalam ohm/km, opsional.
        max_drop_percent: Ambang drop tegangan untuk menandai hasil yang melampaui batas.

    Returns:
        Data hasil simulasi berisi arus satu fase, drop dalam volt/persen, masukan model,
        status batas, serta versi pandapower.

    Raises:
        DesignError: Daya, panjang, penampang, atau impedansi tidak valid.
        RuntimeError: pandapower gagal dimuat atau tidak menemukan solusi konvergen.

    Model aliran daya menggunakan bus 0,4 kV, satu kabel, dan satu beban. Drop diperoleh
    dari perubahan tegangan bus beban; arus satu fase dikonversi dari hasil arus tiga fase.
    """
    if power_w < 0:
        raise DesignError("Daya sirkuit tidak boleh negatif.")
    if length_m <= 0:
        raise DesignError("Panjang kabel harus lebih besar dari 0 m.")
    r_table, x_default = cable_table()
    if r_ohm_per_km is None:
        if cross_section_mm2 not in r_table:
            sizes = "; ".join(f"{size:g}".replace(".", ",") for size in r_table)
            raise DesignError(f"Penampang kabel yang tersedia: {sizes} mm² (atau isi nilai R kabel sendiri). "
                              "Daftar ukuran ada di backend/data/config.json.")
        r_ohm_per_km = r_table[cross_section_mm2]
    if x_ohm_per_km is None:
        x_ohm_per_km = x_default
    if r_ohm_per_km <= 0 or x_ohm_per_km < 0:
        raise DesignError("Nilai R kabel harus lebih besar dari 0 dan X kabel tidak boleh negatif.")

    pp = _import_pandapower()
    net = pp.create_empty_network(f_hz=50.0)
    b_src = pp.create_bus(net, vn_kv=V_LINE_KV, name="sumber")
    b_load = pp.create_bus(net, vn_kv=V_LINE_KV, name="beban")
    pp.create_ext_grid(net, bus=b_src, vm_pu=1.0)
    pp.create_line_from_parameters(
        net, b_src, b_load, length_km=length_m / 1000.0,
        r_ohm_per_km=r_ohm_per_km * SINGLE_PHASE_FACTOR,
        x_ohm_per_km=x_ohm_per_km * SINGLE_PHASE_FACTOR,
        # max_i_ka hanya batas teknis model pandapower; kapasitas kabel tidak dinilai di sini.
        c_nf_per_km=0.0, max_i_ka=1.0,
        name="kabel")
    pp.create_load(net, b_load, p_mw=power_w / 1e6, q_mvar=reactive_var / 1e6)
    pp.runpp(net, numba=False)
    if not bool(net.converged):
        raise RuntimeError("pandapower tidak konvergen untuk sirkuit ini.")

    vm_load = float(net.res_bus.at[b_load, "vm_pu"])
    drop_percent = (1.0 - vm_load) * 100.0
    i3_a = float(net.res_line.at[0, "i_ka"]) * 1000.0
    i1_a = i3_a * math.sqrt(3.0) * (V_LINE_KV * 1000.0) / V_PHASE
    return {
        "current_a": i1_a,
        "drop_percent": drop_percent,
        "drop_v": drop_percent / 100.0 * V_PHASE,
        "max_drop_percent": max_drop_percent,
        "exceeds_limit": drop_percent > max_drop_percent,
        "power_w": power_w,
        "reactive_var": reactive_var,
        "length_m": length_m,
        "cross_section_mm2": cross_section_mm2,
        "r_ohm_per_km": r_ohm_per_km,
        "x_ohm_per_km": x_ohm_per_km,
        "pandapower_version": pp.__version__,
    }


def reactive_from_pf(power_w: float, power_factor: float) -> float:
    """Ubah daya aktif dan faktor daya menjadi daya reaktif dalam var."""
    return power_w * float(np.tan(np.arccos(power_factor)))
