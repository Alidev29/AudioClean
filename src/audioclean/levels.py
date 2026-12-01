"""The three cleaning levels and the fixed numbers behind them (see the design doc)."""

from enum import Enum


class Level(str, Enum):
    NORMAL = "normal"
    LIGHT = "light"
    STRONG = "strong"
    COMPARE = "compare"  # temporary: writes 5 versions so the owner can pick the level numbers


MENU_TITLE = "تنقية الصوت"
MENU_ORDER = [Level.NORMAL, Level.LIGHT, Level.STRONG, Level.COMPARE]
LABELS = {
    Level.NORMAL: "عادي",
    Level.LIGHT: "خفيف",
    Level.STRONG: "قوي — ريح وزحمة",
    Level.COMPARE: "مقارنة (تجربة)",
}
# added to the output name: <name>_clean_<short name>.<ext>
SHORT_NAMES = {Level.NORMAL: "عادي", Level.LIGHT: "خفيف", Level.STRONG: "قوي"}

# deep-filter runs once per part at full strength (-D, which keeps audio in sync, is always added).
# --pf: post-filter, attenuates very noisy stretches more (wind gusts, crowd).
DF_ARGS = {
    Level.NORMAL: ["-a", "100"],
    Level.LIGHT: ["-a", "100"],
    Level.STRONG: ["-a", "100", "--pf"],
}

# How much of the removed noise each band gets back, in dB below the original (None = none).
# Gentle above CROSSOVER_HZ: cleaning "س" hard makes it whistle (owner's listening tests).
CROSSOVER_HZ = 4000
BAND_LIMITS = {  # level: (below 4 kHz, above 4 kHz)
    Level.NORMAL: (None, 18),
    Level.LIGHT: (30, 6),
    Level.STRONG: (None, 18),
}


def share(limit_db: float | None) -> float:
    """deep-filter's own attenuation-limit formula: keep 10^(-dB/20) of the original."""
    return 0.0 if limit_db is None else 10 ** (-limit_db / 20)


# "مقارنة": the same file cleaned 5 ways, <name>_clean_1 ... _clean_5, lightest to strongest.
# 2, 4 and 5 are today's light, normal and strong.
COMPARE_VARIANTS = [
    ("1", ["-a", "6"]),
    ("2", ["-a", "18"]),
    ("3", ["-a", "30"]),
    ("4", ["-a", "100"]),
    ("5", ["-a", "100", "--pf"]),
]

TARGET_LUFS = -16.0  # loudness after cleaning (podcast / social media norm)
CEILING_DB = -1.5  # peaks never go above this
MAX_GAIN_DB = 12.0  # never raise more than this, so leftover noise stays quiet

CHUNK_SECONDS = 600.0  # long files are cleaned in parts of this length (bounded memory)
OVERLAP_SECONDS = 1.0  # parts overlap by this much and are joined with a crossfade
