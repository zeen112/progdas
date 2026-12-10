"""Baca dan validasi backend/data/config.json: satu-satunya tempat angka asumsi yang boleh diubah pengguna.

Berkas dibaca ulang tiap dipakai (kecil, jadi murah) supaya perubahan langsung berlaku tanpa menjalankan ulang
aplikasi atau membangun antarmuka. Semua galat berbahasa Indonesia dan menyebut kunci yang salah, karena yang
mengedit berkas ini kemungkinan bukan programmer.
"""
from __future__ import annotations

import json
from pathlib import Path

from .engine.model import DesignError, Params

CONFIG_PATH = Path(__file__).resolve().parents[1] / "data" / "config.json"
_PARAM_KEYS = ("llf", "cu", "reflection_k", "grid_m", "dim_min_power_f",
               "default_beam_deg", "default_power_factor", "max_drop_percent")


class ConfigError(DesignError):
    """config.json tidak bisa dipakai; subkelas DesignError supaya tampil sebagai pesan 422 apa adanya."""


def _num(value, where: str) -> float:
    # bool lolos isinstance(int) di Python, padahal "true" bukan angka yang dimaksud pengguna.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"config.json: '{where}' harus berupa angka tanpa tanda kutip, bukan {value!r}.")
    return float(value)


def _section(raw: dict, name: str) -> dict:
    section = raw.get(name)
    if not isinstance(section, dict):
        raise ConfigError(f"config.json: bagian '{name}' hilang atau bukan blok {{ ... }}.")
    return {k: v for k, v in section.items() if not k.startswith("_")}  # kunci berawalan _ = catatan, diabaikan


def _exact_keys(section: dict, expected: tuple[str, ...], name: str) -> None:
    unknown = sorted(set(section) - set(expected))
    missing = [k for k in expected if k not in section]
    if unknown:
        raise ConfigError(f"config.json, bagian '{name}': kunci tidak dikenal {', '.join(unknown)}. "
                          f"Kunci yang benar: {', '.join(expected)}.")
    if missing:
        raise ConfigError(f"config.json, bagian '{name}': kunci {', '.join(missing)} belum diisi.")


def load_config(path: Path = CONFIG_PATH) -> dict:
    """Kembalikan {"params": {...}, "cable": {"r_ohm_per_km": {mm2: R}, "x_ohm_per_km": X}, "cost": {...}} tervalidasi."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ConfigError(f"Berkas {path.name} tidak ditemukan di folder backend/data. Salin ulang dari paket aplikasi.") from None
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config.json salah format di baris {exc.lineno}, kolom {exc.colno}: {exc.msg}. "
                          "Periksa tanda koma, kutip, dan kurung di sekitar baris itu.") from None
    if not isinstance(raw, dict):
        raise ConfigError("config.json harus berupa blok { ... } di level paling luar.")

    params = _section(raw, "params")
    _exact_keys(params, _PARAM_KEYS, "params")
    params = {k: _num(params[k], f"params.{k}") for k in _PARAM_KEYS}
    try:
        Params(**params).validate()  # aturan rentang yang sama dengan yang dipakai saat analisis
    except DesignError as exc:
        raise ConfigError(f"config.json, bagian 'params': {exc}") from None

    cable = _section(raw, "cable")
    _exact_keys(cable, ("r_ohm_per_km", "x_ohm_per_km"), "cable")
    r_raw = cable["r_ohm_per_km"]
    if not isinstance(r_raw, dict) or not r_raw:
        raise ConfigError("config.json: 'cable.r_ohm_per_km' harus berisi minimal satu pasangan \"penampang\": resistansi.")
    r_table: dict[float, float] = {}
    for key, value in r_raw.items():
        try:
            size = float(str(key).replace(",", "."))
        except ValueError:
            raise ConfigError(f"config.json: ukuran kabel '{key}' di 'cable.r_ohm_per_km' harus berupa angka (mm²).") from None
        r = _num(value, f"cable.r_ohm_per_km.{key}")
        if size <= 0 or r <= 0:
            raise ConfigError(f"config.json: ukuran kabel dan resistansinya di 'cable.r_ohm_per_km' harus lebih besar dari 0 (baris '{key}').")
        r_table[size] = r
    x = _num(cable["x_ohm_per_km"], "cable.x_ohm_per_km")
    if x < 0:
        raise ConfigError("config.json: 'cable.x_ohm_per_km' tidak boleh negatif.")

    cost = _section(raw, "cost")
    _exact_keys(cost, ("hours_per_day", "days_per_month"), "cost")
    hours = _num(cost["hours_per_day"], "cost.hours_per_day")
    days = _num(cost["days_per_month"], "cost.days_per_month")
    if not (0 < hours <= 24):
        raise ConfigError("config.json: 'cost.hours_per_day' harus lebih dari 0 dan paling besar 24.")
    if not (0 < days <= 31):
        raise ConfigError("config.json: 'cost.days_per_month' harus lebih dari 0 dan paling besar 31.")

    return {"params": params,
            "cable": {"r_ohm_per_km": dict(sorted(r_table.items())), "x_ohm_per_km": x},
            "cost": {"hours_per_day": hours, "days_per_month": days}}
