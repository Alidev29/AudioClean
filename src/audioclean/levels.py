"""The three cleaning levels and the fixed numbers behind them (see the design doc)."""

from enum import Enum


class Level(str, Enum):
    NORMAL = "normal"
    LIGHT = "light"
    STRONG = "strong"


MENU_TITLE = "تنقية الصوت"
MENU_ORDER = [Level.NORMAL, Level.LIGHT, Level.STRONG]
LABELS = {
    Level.NORMAL: "عادي",
    Level.LIGHT: "خفيف",
    Level.STRONG: "قوي — ريح وزحمة",
}

# deep-filter options per level (-D, which keeps audio in sync, is always added).
# -a: attenuation limit in dB (100 = remove all the noise it can; 18 = keep a little room tone).
# --pf: post-filter, attenuates very noisy stretches more (wind gusts, crowd).
DF_ARGS = {
    Level.NORMAL: ["-a", "100"],
    Level.LIGHT: ["-a", "18"],
    Level.STRONG: ["-a", "100", "--pf"],
}

TARGET_LUFS = -16.0  # loudness after cleaning (podcast / social media norm)
CEILING_DB = -1.5  # peaks never go above this
MAX_GAIN_DB = 12.0  # never raise more than this, so leftover noise stays quiet

CHUNK_SECONDS = 600.0  # long files are cleaned in parts of this length (bounded memory)
OVERLAP_SECONDS = 1.0  # parts overlap by this much and are joined with a crossfade
