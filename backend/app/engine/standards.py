"""Facade kompatibilitas untuk fungsi penilaian standar pencahayaan."""
from .perhitungan.standards import GAGAL, LABEL, LULUS, TDN, check_cri, check_lpd, check_lux, overall

__all__ = ["LULUS", "GAGAL", "TDN", "LABEL", "check_lux", "check_lpd", "check_cri", "overall"]
