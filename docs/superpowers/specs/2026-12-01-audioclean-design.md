# AudioClean — Right-click noise removal for Windows (Design)

## Intent

A local Windows tool that removes background noise from audio and video files
from Explorer's right-click menu, then raises the volume a little so speech is
clear. No window to open, no web service, no subscription. Same owner, laptop and
sharing model as BgRemover (personal use plus one colleague; not sold, but the
cleaned files often go to clients, so every model and tool must allow commercial
use of outputs).

Material: voice recordings, phone videos, podcasts, interviews.
Noise to remove: air conditioner / fan hum, wind, crowd chatter.

## Goals

- Right-click one or more audio/video files → "تنقية الصوت" submenu → pick a
  level → `<name>_clean.<ext>` appears next to each original.
- Three levels (names in Arabic in the menu, in this order):
  1. **عادي** (normal, default) — full noise removal.
  2. **خفيف** (light) — removes most noise but leaves a little room tone, so
     speech stays natural (good for interviews, quiet AC hum).
  3. **قوي — ريح وزحمة** (strong) — full removal plus DeepFilterNet's post-filter,
     which attenuates very noisy stretches more (wind gusts, crowd).
- After cleaning, raise the loudness to a standard level (see Loudness).
- Video: the picture is **copied untouched** (no re-encode, no quality loss);
  only the audio track is replaced. Audio stays in sync.
- Fully offline after install. Works on Ryzen 7 5700U, 8 GB RAM, no NVIDIA.
- Install, update and uninstall exactly like BgRemover: a portable zip from the
  GitHub release; double-click `AudioClean.cmd` installs to
  `%LOCALAPPDATA%\Programs\AudioClean` and registers the menu; installing a newer
  zip replaces the old version automatically (closing it first if running).

## Non-goals (v1)

- Separating voice from music (Demucs) — not in the owner's noise list.
- Removing room echo / reverb.
- Live / real-time use (calls, streaming), GPU, macOS.
- A settings window. Levels are the only choice.

## Anti-goals (a failure even if it "works")

- Robotic / "under water" speech at the default level.
- Any re-encode of the video picture, or audio drifting out of sync.
- Overwriting or modifying the original file.
- Distortion or clipping from the volume boost; pumping noise up in quiet clips.
- Sending anything over the network while processing.

## Approaches considered

1. **Official `deep-filter.exe` (DeepFilterNet 3) + ffmpeg, driven by a small
   Python app** — chosen by the owner. Least code; output identical to the
   model author's own tool. Levels map to the tool's documented options. Its one
   gap (no progress output) is covered by processing long files in chunks.
2. Run the DeepFilterNet ONNX model inside Python ourselves — precise progress
   and full control, but we would re-implement the tool's signal processing
   (STFT, ERB features, deep filtering): much more code and more room for bugs.
3. ffmpeg's built-in filters only (RNNoise `arnndn`, `afftdn`) — lightest, but
   clearly weaker on wind and crowd noise, which are two of the three targets.

## Components and licences

| Part | What | Licence | Shipped how |
|---|---|---|---|
| `deep-filter.exe` | DeepFilterNet 3 CLI, model built in (v0.5.6, `x86_64-pc-windows-msvc`) | MIT / Apache-2.0 (code **and** weights) | bundled in the zip |
| `ffmpeg.exe`, `ffprobe.exe` | decode/encode, loudness, mux | **LGPL** build only (e.g. BtbN `win64-lgpl`, pinned version) | bundled in the zip, with its licence and a link to its source |
| Python 3.11 embeddable | runs our app | PSF | bundled (as BgRemover) |
| Python deps | `filelock`, `windows-toasts` | MIT / Apache-2.0 | bundled wheels |

No numpy, onnxruntime or model download: everything ships inside the zip, so
install works offline. Expected zip size ~100 MB (builder to report the real
number). Each downloaded binary is pinned by version **and SHA-256** in the build
script. Licence files for all parts go into the zip (`licenses/`).

## How one file is processed

```
ffprobe        → duration, audio stream (first one), sample rate, channels, has video?
ffmpeg         → temp WAV: 48 kHz, 32-bit float, original channel count
               (split into ~10-minute chunks with 1 s overlap when longer)
deep-filter    → -D (delay compensation, keeps sync) -a <limit> [--pf] -o <tmp>
               (one chunk at a time; toast/console shows "part i of n")
ffmpeg         → join chunks with a 1 s crossfade, pad/trim to the original duration
ffmpeg         → measure loudness (EBU R128, integrated LUFS)
ffmpeg         → final encode: volume gain + true-peak limiter, back to the
               original sample rate, original format; video stream copied
rename         → <name>_clean.<ext>  (written to a temp name first; never overwrite)
```

Facts checked in DeepFilterNet's source (v0.5.6, `enhance_wav.rs`, `wav_utils.rs`):
it reads 16-bit int or 32-bit float WAV, handles any channel count natively,
resamples internally, writes 16-bit WAV, `-D` removes the STFT + look-ahead delay,
`-a/--atten-lim-db` (default 100 = no limit) mixes back some of the original to
cap the reduction, `--pf` enables the post-filter. It loads the whole file into
memory, which is why long files are chunked (bounded RAM; a 1-hour stereo file
would otherwise need several GB).

### Levels

| Level | deep-filter options |
|---|---|
| عادي (default) | `-a 100` |
| خفيف | `-a 18` (≈ noise reduced by up to 18 dB) |
| قوي — ريح وزحمة | `-a 100 --pf` |

The numbers are starting points; tuned on real clips the owner sends.

### Loudness ("raise it a little")

- Target **−16 LUFS** integrated (podcast / social media norm), true-peak ceiling
  **−1.5 dBTP** via a limiter.
- **Only raise, never lower:** if the cleaned audio is already at or above the
  target, the volume is left as is.
- **Gain cap +12 dB**, so a very quiet clip isn't pushed so hard that leftover
  noise and room tone become obvious.
- Gain is one constant per file (no dynamic compression), so speech keeps its
  natural rise and fall.

### Formats

| Input | Output |
|---|---|
| `.wav` | WAV, same bit depth (16/24-bit int or float) |
| `.flac` | FLAC |
| `.mp3` | MP3, LAME VBR V0 |
| `.m4a` `.aac` | M4A, AAC 192 kb/s |
| `.ogg` | Ogg Vorbis q6 |
| `.opus` | Opus 128 kb/s |
| `.wma`, `.amr` | M4A, AAC 192 kb/s (no good encoder for the original) |
| `.mp4` `.mov` `.m4v` `.mkv` `.3gp` | same container, video copied, audio AAC 192 kb/s |
| `.webm` | WebM, video copied, audio Opus 128 kb/s |

Video with several audio tracks: the first track is cleaned; the output has that
one track (v1). Subtitles and metadata are copied where the container allows.
A video with no audio track → a toast saying so, no output.

## The app (copied from BgRemover and adapted, not a shared library)

- `paths`, `jobqueue` (single worker, file lock, several files in one click are
  queued), `notify` (Arabic toasts), `shellmenu` (HKCU
  `SystemFileAssociations\<ext>\shell` cascade for every extension above),
  `console` (setup window in English with progress), `cli` (`--install`,
  `--uninstall`, `--setup`, `--mode`, self-install with staging + swap +
  closing a running old version).
- New: `tools` (find bundled `ffmpeg`/`ffprobe`/`deep-filter`, run them without a
  console window, turn their failures into short Arabic messages), `probe`,
  `chunks`, `loudness`, `formats`, `pipeline`.
- Drop files on `AudioClean.cmd` → processed at the default level.
- Toasts: "جاري التنظيف… (جزء 2 من 6)" for long files, then "تم: <name>_clean.mp4",
  or a short Arabic reason on failure. Temp files live in
  `%LOCALAPPDATA%\AudioClean\tmp\<job>` and are deleted after each file.

## Testing

- Unit tests (Linux, every push): command lines built for each level and format,
  chunk boundaries, gain rule (raise only, cap, ceiling), output naming, menu
  registry entries.
- Integration tests in CI with the real `deep-filter` (Linux build of the same
  version) and ffmpeg, on generated clips (speech-like signal + recorded-style
  noise): noise energy drops, duration matches, a click placed at a known time
  in a video stays at that time (sync), loudness lands at −16 LUFS ±1, the video
  stream's bytes are unchanged, a chunked 25-minute file has no audible seam
  (energy around the joins).
- Windows CI: the full portable flow, as BgRemover (unzip, double-click install,
  process an audio and a video file from the menu command, update over a running
  copy, uninstall).
- Peak RAM and speed measured for a 1-hour file and reported.
- Note: in this cloud session, running downloaded binaries is blocked by the
  permission system, so anything that runs `deep-filter` is tested in GitHub CI.

## Left to the builder

- Exact pinned ffmpeg LGPL build and checksums; confirm `deep-filter.exe` runs on
  a clean Windows (DLL check like BgRemover's `check_dlls`).
- Chunk length (10 min is a starting point) and the crossfade method.
- Encoder details per format beyond the table (e.g. keep the original bitrate if
  it is higher than ours).

## Open before release

- Push access to `Alidev29/AudioClean` for this session (currently refused).
- Level numbers tuned on the owner's real clips.

## Revision 1 — two-band levels (2026-12-01, approved by the owner after listening tests)

**Why:** on a quiet, rainy recording the owner heard a whistle on every "س" from the 18 dB
level up, and "عادي" (full removal) sounded robotic. Listening to band-split mixes made from
the comparison files, the whistle disappeared when the high band (where "س" lives) was cleaned
gently and the low band (rain, wind, hum, most of the voice) strongly.

**How:** deep-filter runs once per part at full strength (`-a 100`, plus `--pf` for strong).
deep-filter's own attenuation limit is a plain mix — `out = (1-g)·full + g·noisy`
(`libDF/src/tract.rs:611`) — so lighter versions are computed, not re-run. With
`r = noisy − full` (the removed noise) and a 4 kHz crossover:

    out = full + g_low·lowpass(r) + g_high·highpass(r),   g = 10^(−dB/20)

The voice in `full` passes untouched; only the added-back noise is filtered.

| Level | deep-filter | low band (< 4 kHz) | high band (> 4 kHz) | owner's mix |
|---|---|---|---|---|
| عادي (default) | `-a 100` | full removal | 18 dB | mix ج (best: no whistle, no noise) |
| خفيف | `-a 100` | 30 dB | 6 dB | mix ب (most natural) |
| قوي — ريح وزحمة | `-a 100 --pf` | full removal (post-filtered) | 18 dB of what the post-filtered pass removed | not heard yet |

Output names carry the level (`<name>_clean_<level>.<ext>`). The temporary "مقارنة" item is removed.
