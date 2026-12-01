# Two-band levels — Implementation Plan

**Goal:** levels mix back removed noise per band (gentle above 4 kHz) instead of one strength, from one deep-filter pass.
**Spec:** `docs/superpowers/specs/2026-12-01-audioclean-design.md`, "Revision 1".

## Task 1: band mix step
- `levels.py`: `CROSSOVER_HZ = 4000`; `BAND_LIMITS: dict[Level, tuple[float | None, float]]` = normal (None, 18), light (30, 6), strong (None, 18) (None = nothing added back); `DF_ARGS` = normal/light `["-a", "100"]`, strong `["-a", "100", "--pf"]`; `share(db) -> float` = 0 for None else 10^(−db/20).
- `bands.py`: `mix_command(tools, noisy: Path, cleaned: Path, length: float, level: Level, out: Path) -> list` — pads `cleaned` to `length`, `r = noisy − cleaned`, `acrossover=split=4000` on `r`, `amix` of `cleaned, r_low, r_high` with weights `1 g_low g_high`, normalize=0, `pcm_f32le`.
- Tests (ffmpeg): cleaned = silence, noisy = white noise → output high band ≈ noisy high band − 18 dB, low band ≈ silent (normal); light → low −30 dB, high −6 dB; cleaned == noisy → output == input (SI-SNR > 40 dB).

## Task 2: pipeline + levels cleanup
- `pipeline.clean_file`: after deep-filter, `run(mix_command(...))` per part with the extracted part as `noisy`; join the mixed parts. Remove `variant`, `Level.COMPARE`, `COMPARE_VARIANTS`, the menu item, `cli._compare`, README lines.
- Tests: menu has 3 items; fake tool (identity) output equals input level; existing suite green.

## Task 3: CI proof of the shortcut + docs
- `@deepfilter test_real_attenuation_limit_is_a_mix`: deep-filter `-a 18` vs `0.874·(-a 100) + 0.126·noisy` → SI-SNR > 30 dB.
- README / README-ar: levels table updated.
