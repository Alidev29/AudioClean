# AudioClean Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows right-click tool that removes AC/fan, wind and crowd noise from audio and video files with DeepFilterNet 3, raises loudness a little, and writes `<name>_clean.<ext>` next to the original.

**Architecture:** A small Python app drives three bundled command-line tools: `ffprobe` (inspect), `ffmpeg` (decode, chunk, join, measure, encode, mux) and `deep-filter.exe` (denoise). Each step is a pure "build the command line" function plus one thin runner, so almost everything is unit-testable without the tools. The install/queue/menu/toast/self-update skeleton is copied from BgRemover (`/home/user/bgremover/src/bgremover/`) and renamed, not shared.

**Tech Stack:** Python 3.11, `filelock`, `windows-toasts`; ffmpeg/ffprobe (LGPL build); DeepFilterNet `deep-filter` v0.5.6; pytest; GitHub Actions (ubuntu + windows).

**Spec:** `docs/superpowers/specs/2026-12-01-audioclean-design.md`

## Global Constraints

- Package `audioclean` under `src/audioclean/`; tests in `tests/`; MIT licence, "Copyright (c) 2026 Alidev29".
- Runtime Python deps only `filelock>=3.15` and `windows-toasts>=1.3` (win32). No numpy, no onnxruntime.
- Menu title `تنقية الصوت`; levels in this order: `normal` = `عادي`, `light` = `خفيف`, `strong` = `قوي — ريح وزحمة`. Default level `normal`.
- deep-filter options: normal `-a 100`; light `-a 18`; strong `-a 100 --pf`; always `-D`.
- Loudness: target −16 LUFS integrated, ceiling −1.5 dB, raise only, gain cap +12 dB, one constant gain per file.
- Chunks: 600 s, overlap 1 s, crossfade joins; output duration equals input duration.
- Never write to or replace the original file. Output `<stem>_clean<ext>`, then `<stem>_clean (2)<ext>`, … if taken.
- Video stream copied (`-c:v copy`), never re-encoded.
- Temp files in `app_home()/tmp/<job id>/`, deleted after each file (success or failure).
- Toasts and user-facing errors in Arabic; setup console text in English (the Windows console shows Arabic reversed).
- Env vars mirror BgRemover with the `AUDIOCLEAN_` prefix: `AUDIOCLEAN_HOME`, `AUDIOCLEAN_INSTALL_DIR`, `AUDIOCLEAN_TOOLS`, `AUDIOCLEAN_NO_PAUSE`, `AUDIOCLEAN_REGISTRY_TEST`.
- Bundled binaries pinned by URL **and SHA-256** in `scripts/build_portable.py`; only LGPL ffmpeg builds.
- This cloud session may not run downloaded binaries: tests that need the real `deep-filter` are marked `deepfilter` and run in GitHub CI only. ffmpeg is at `/usr/bin/ffmpeg` here; tests needing it are marked `ffmpeg` and skip when it is missing.
- Commits: English messages, on a feature branch, never on `main` (see `CLAUDE.md`).

## Review Focus

1. **Arabic names and spaces** (`مقابلة 1.mp4` in a folder with spaces) — must process and name the output correctly. Test in Task 7.
2. **Silent or no-audio input** — silent audio: measured −inf → gain 0, still writes output; video with no audio stream → Arabic reason "لا يوجد صوت في الملف", no output. Tests in Tasks 3 and 7.
3. **Very short clips** (0.5 s; deep-filter drops the last partial 10 ms hop) — output duration within 20 ms of input. Test in Task 7.
4. **Unusual sample rates/channels** (8 kHz mono AMR, 44.1 kHz stereo MP3, 6-channel video) — output keeps the original rate and channel count. Tests in Tasks 6 and 7.
5. **Tool failure mid-file** (deep-filter crashes, disk full) — job fails with a short Arabic reason, temp folder removed, no partial `_clean` file left. Test in Task 7.

---

### Task 1: Project skeleton copied from BgRemover

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `LICENSE`, `src/audioclean/__init__.py`, `__main__.py`
- Create (copy + rename from BgRemover): `src/audioclean/paths.py`, `jobqueue.py`, `notify.py`, `console.py`
- Test (copy + adapt): `tests/test_paths.py`, `tests/test_jobqueue.py`, `tests/test_notify.py`, `tests/test_console.py`, `tests/conftest.py`

**Interfaces:**
- Produces:
  - `paths.PORTABLE_SCRIPT: Path | None`; `launcher()`, `console_launcher()`, `package_root()`, `app_home()`, `install_dir()`, `log_path()` — same behaviour as BgRemover, folder name `AudioClean`, env prefix `AUDIOCLEAN_`. **Removed:** `models_dir`, `MODEL_ZIP_NAME`, the frozen-exe branch (no PyInstaller here).
  - New `paths.tools_dir() -> Path`: `$AUDIOCLEAN_TOOLS` if set, else `package_root()/"tools"`.
  - `jobqueue.Job(path: str, level: str)` (field renamed from `mode`), `WorkerReport`, `enqueue`, `run_worker` — unchanged otherwise.
  - `notify.TITLE = "تنقية الصوت"`; `notify.notify(title, message, tag: str | None = None)` — with a tag, a later toast with the same tag replaces the earlier one (`Toast.tag`/`Toast.group = "AudioClean"`); `notify.summary(report)`: one file done → `تم: <name of the output>`; several → `تم تنظيف {n} ملف`; failures → `تعذّرت معالجة {n}: …` (as BgRemover). `WorkerReport.done` holds output paths.
  - `console.ConsoleUI` with only `step(text)` and `say(text)` (download progress parts dropped).

- [ ] **Step 1:** Copy the four modules and their tests; rename `bgremover`→`audioclean`, `BgRemover`→`AudioClean`, `BGREMOVER_`→`AUDIOCLEAN_`, `Job.mode`→`Job.level`. Delete the model and frozen-exe code and their tests.
- [ ] **Step 2: Write the failing tests** — `test_tools_dir_defaults_to_package_tools` (`paths.tools_dir() == paths.package_root() / "tools"` with no env), `test_tools_dir_env_override`, `test_notify_tag_passed_through` (on non-Windows, log line contains the tag), `test_summary_counts_files` (`summary(WorkerReport(ran=True, done=["a","b"]))[1] == "تم تنظيف 2 ملف"`), `test_summary_names_single_output` (`done=[r"C:\x\a_clean.mp4"]` → `"تم: a_clean.mp4"`).
- [ ] **Step 3:** Run `python -m pytest -q` → the new tests FAIL.
- [ ] **Step 4:** Implement `tools_dir`, the `tag` parameter, the new summary text.
- [ ] **Step 5:** `python -m pip install -e ".[test]" && python -m pytest -q` → all PASS.
- [ ] **Step 6:** Commit `feat: project skeleton from BgRemover (paths, queue, toasts, console)`.

`pyproject.toml`: name `audioclean`, `requires-python >=3.11`, deps above, extras `test = ["pytest>=8", "pefile>=2023.2.7"]`, script `audioclean = "audioclean.cli:main"`, pytest markers `ffmpeg: needs ffmpeg/ffprobe on PATH` and `deepfilter: needs the real deep-filter (AUDIOCLEAN_DEEP_FILTER)`, `addopts = "-m 'not deepfilter'"`. `.gitignore`: `/dist/`, `/build/`, `/tools/`, `__pycache__/`, `*.egg-info/`, `.venv/`.

---

### Task 2: Levels, formats and output names

**Files:**
- Create: `src/audioclean/levels.py`, `src/audioclean/formats.py`
- Test: `tests/test_levels.py`, `tests/test_formats.py`

**Interfaces:**
- Produces:
  - `levels.Level(str, Enum)`: `NORMAL="normal"`, `LIGHT="light"`, `STRONG="strong"`; `MENU_TITLE`, `MENU_ORDER`, `LABELS: dict[Level, str]`, `DF_ARGS: dict[Level, list[str]]` (values from Global Constraints, without `-D`); constants `TARGET_LUFS=-16.0`, `CEILING_DB=-1.5`, `MAX_GAIN_DB=12.0`, `CHUNK_SECONDS=600.0`, `OVERLAP_SECONDS=1.0`.
  - `formats.AUDIO_EXTS`, `formats.VIDEO_EXTS`, `formats.SUPPORTED_EXTS` (all lower-case, with dot; lists from the spec table).
  - `@dataclass(frozen=True) formats.OutputFormat(ext: str, audio_args: list[str], is_video: bool)`.
  - `formats.output_format(src_ext: str, src_audio_codec: str) -> OutputFormat`.
  - `formats.output_path_for(src: Path, out_ext: str) -> Path`.

- [ ] **Step 1: Write the failing tests**

```python
def test_df_args():
    assert DF_ARGS[Level.LIGHT] == ["-a", "18"]
    assert DF_ARGS[Level.STRONG] == ["-a", "100", "--pf"]
    assert [LABELS[l] for l in MENU_ORDER] == ["عادي", "خفيف", "قوي — ريح وزحمة"]

@pytest.mark.parametrize("ext,codec,out_ext,args", [
    (".wav", "pcm_s24le", ".wav", ["-c:a", "pcm_s24le"]),
    (".wav", "pcm_f32le", ".wav", ["-c:a", "pcm_f32le"]),
    (".flac", "flac", ".flac", ["-c:a", "flac"]),
    (".mp3", "mp3", ".mp3", ["-c:a", "libmp3lame", "-q:a", "0"]),
    (".m4a", "aac", ".m4a", ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]),
    (".ogg", "vorbis", ".ogg", ["-c:a", "libvorbis", "-q:a", "6"]),
    (".opus", "opus", ".opus", ["-c:a", "libopus", "-b:a", "128k"]),
    (".wma", "wmav2", ".m4a", ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]),
    (".mp4", "aac", ".mp4", ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]),
    (".webm", "opus", ".webm", ["-c:a", "libopus", "-b:a", "128k"]),
])
def test_output_format(ext, codec, out_ext, args): ...

def test_output_name_never_overwrites(tmp_path):
    src = tmp_path / "مقابلة 1.mp4"; src.write_bytes(b"x")
    assert output_path_for(src, ".mp4").name == "مقابلة 1_clean.mp4"
    (tmp_path / "مقابلة 1_clean.mp4").write_bytes(b"x")
    assert output_path_for(src, ".mp4").name == "مقابلة 1_clean (2).mp4"
```

Also `test_wav_unknown_codec_falls_back_to_s16` (`pcm_u8` → `pcm_s16le`), and `test_mov_mkv_3gp_m4v_are_video`.

- [ ] **Step 2:** Run → FAIL (module missing).
- [ ] **Step 3:** Implement. WAV keeps `pcm_s16le|pcm_s24le|pcm_s32le|pcm_f32le`, anything else → `pcm_s16le`. LAME, Vorbis and Opus are LGPL/BSD, so the LGPL ffmpeg build should have them; Task 9 confirms with `ffmpeg -encoders` on Windows CI, and if one is missing only this table changes.
- [ ] **Step 4:** Run → PASS. **Step 5:** Commit `feat: levels, output formats and names`.

---

### Task 3: Running tools and probing files

**Files:**
- Create: `src/audioclean/tools.py`, `src/audioclean/probe.py`
- Test: `tests/test_tools.py`, `tests/test_probe.py`, `tests/data/probe_*.json` (captured ffprobe output)

**Interfaces:**
- Produces:
  - `@dataclass tools.Tools(ffmpeg: Path, ffprobe: Path, deep_filter: Path)`.
  - `tools.find_tools(folder: Path | None = None) -> Tools` — looks in `folder or paths.tools_dir()` for `ffmpeg[.exe]`, `ffprobe[.exe]`, `deep-filter[.exe]`; `AUDIOCLEAN_DEEP_FILTER` overrides the deep-filter path; falls back to `shutil.which` for ffmpeg/ffprobe (dev). Raises `ToolMissing(name)`.
  - `tools.run(cmd: list[str | Path]) -> str` — runs with `creationflags=CREATE_NO_WINDOW` on Windows, `stdin=DEVNULL`, captures output, returns stderr text (ffmpeg writes its reports there). Non-zero exit → `ToolFailed(tool: str, returncode: int, tail: str)` with the last 20 stderr lines.
  - `@dataclass probe.MediaInfo(duration: float, has_video: bool, audio_stream: int | None, sample_rate: int, channels: int, audio_codec: str)`; `audio_stream` is the index among audio streams (`0` = first, used as `0:a:0`).
  - `probe.parse_probe(text: str) -> MediaInfo` (pure), `probe.probe(tools: Tools, path: Path) -> MediaInfo` (runs `ffprobe -v error -show_streams -show_format -of json`; uses `subprocess` stdout, not `run`'s stderr).
  - `probe.NoAudio(Exception)`.

- [ ] **Step 1: Write the failing tests** — `test_parse_video_with_aac` (duration from `format.duration`, `has_video` True, 48000, 2, `"aac"`), `test_parse_audio_only_mp3`, `test_cover_art_is_not_video` (a stream with `disposition.attached_pic == 1` doesn't count), `test_no_audio_raises_noaudio`, `test_run_raises_toolfailed_with_tail` (run `[sys.executable, "-c", "import sys; sys.stderr.write('boom\\n'); sys.exit(3)"]`; expect `returncode == 3`, `"boom" in tail`), `test_find_tools_missing_deep_filter` (empty tmp folder → `ToolMissing("deep-filter")`).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** `@pytest.mark.ffmpeg test_probe_real_file`: generate `ffmpeg -f lavfi -i sine=440:d=2 -ar 44100 -ac 2 t.mp3`, probe → 44100, 2, `"mp3"`, duration ≈ 2.0 ± 0.1. Run → PASS.
- [ ] **Step 6:** Commit `feat: tool runner and media probe`.

---

### Task 4: Chunk plan, deep-filter and join commands

**Files:**
- Create: `src/audioclean/chunks.py`, `src/audioclean/denoise.py`
- Test: `tests/test_chunks.py`, `tests/test_denoise.py`, `tests/fake_deep_filter.py`

**Interfaces:**
- Consumes: `Tools`, `Level`, `DF_ARGS`, `CHUNK_SECONDS`, `OVERLAP_SECONDS`.
- Produces:
  - `@dataclass(frozen=True) chunks.Chunk(start: float, length: float)`.
  - `chunks.plan_chunks(duration: float, size: float = CHUNK_SECONDS, overlap: float = OVERLAP_SECONDS) -> list[Chunk]`.
  - `chunks.extract_command(tools, src: Path, info: MediaInfo, chunk: Chunk, out_wav: Path) -> list[str]` — `-ss start -t length -i src -map 0:a:<n> -ar 48000 -c:a pcm_f32le -vn`.
  - `chunks.join_command(tools, parts: list[Path], overlap: float, out_wav: Path) -> list[str]` — one part → plain copy to `pcm_f32le`; more → `acrossfade=d=<overlap>:c1=tri:c2=tri` chained in `-filter_complex`.
  - `denoise.denoise_command(tools, wav: Path, out_dir: Path, level: Level) -> list[str]` = `[deep_filter, "-D", *DF_ARGS[level], "-o", out_dir, wav]`. deep-filter writes `out_dir/<wav.name>` (16-bit WAV at the input rate).

The chunk rule (not obvious from the signature):

```python
n = max(1, math.ceil(duration / size - 1e-9))
# if the last chunk would be shorter than 60 s, merge it into the previous one
if n > 1 and duration - (n - 1) * size < 60: n -= 1
# chunk i covers [i*size - (overlap if i else 0), (i+1)*size] (last one ends at duration);
# acrossfade of d=overlap then rebuilds exactly `duration` seconds.
```

- [ ] **Step 1: Write the failing tests** — `test_short_file_one_chunk` (`plan_chunks(30) == [Chunk(0, 30)]`), `test_25_minutes` (`plan_chunks(1500)` → starts `[0, 599, 1199]`, lengths `[600, 601, 301]`), `test_tail_under_minute_merged` (`plan_chunks(1230)` → 2 chunks, last ends at 1230), `test_total_after_crossfade_equals_duration` (sum(lengths) − (n−1)·overlap == duration, for 30, 600, 1230, 1500, 7200), `test_denoise_command_strong` (ends with `"-D", "-a", "100", "--pf", "-o", str(out_dir), str(wav)`), `test_join_two_parts_uses_acrossfade`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Write `tests/fake_deep_filter.py` (executable, `#!/usr/bin/env python3`): parses `-o DIR` and the last arg, writes the input converted to 16-bit WAV with stdlib `wave` into `DIR/<name>`, dropping the last partial 480-sample hop (like the real tool). Exit code 7 when env `FAKE_DF_FAIL=1`. `conftest.py` fixture `fake_tools` builds `Tools(ffmpeg=which, ffprobe=which, deep_filter=<fake>)`.
- [ ] **Step 6:** `@pytest.mark.ffmpeg test_extract_and_join_roundtrip`: 25-second sine file with `size=10, overlap=1` → extract 3 parts → join → duration 25.0 ± 0.02 s and RMS of the 0.5 s around each seam within 1 dB of the rest. Run → PASS.
- [ ] **Step 7:** Commit `feat: chunking, deep-filter and join commands`.

---

### Task 5: Loudness

**Files:**
- Create: `src/audioclean/loudness.py`
- Test: `tests/test_loudness.py`

**Interfaces:**
- Produces:
  - `loudness.measure_command(tools, wav: Path) -> list[str]` — `-i wav -af loudnorm=I=-16:TP=-1.5:print_format=json -f null -`.
  - `loudness.parse_measured(stderr: str) -> float` — `input_i` from the last JSON block; `"-inf"` → `float("-inf")`.
  - `loudness.gain_db(measured: float) -> float` — `clamp(TARGET_LUFS - measured, 0, MAX_GAIN_DB)`; `-inf` → `0.0`.
  - `loudness.audio_filter(gain: float, duration: float, sample_rate: int) -> str` — `volume=<gain>dB,alimiter=limit=<10**(CEILING_DB/20):.4f>:level=disabled` only when gain > 0, then always `aresample=<sample_rate>,apad=whole_dur=<duration>,atrim=end=<duration>`.

- [ ] **Step 1: Write the failing tests** — `test_gain_raises_quiet` (`gain_db(-24.0) == 8.0`), `test_gain_never_lowers` (`gain_db(-10.0) == 0.0`), `test_gain_capped` (`gain_db(-40.0) == 12.0`), `test_silence` (`gain_db(float("-inf")) == 0.0`), `test_parse_measured` (sample ffmpeg stderr with `"input_i" : "-27.31"` → −27.31; with `"-inf"` → −inf), `test_filter_has_limiter_only_when_boosting` (`"alimiter" not in audio_filter(0.0, 10, 48000)`; `"limit=0.8414"` in `audio_filter(5.0, 10, 48000)`).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** `@pytest.mark.ffmpeg test_quiet_file_lands_on_target`: 20 s pink noise at about −30 LUFS → measure → gain → apply filter → re-measure: −16 ± 1 LUFS, and max sample peak ≤ −1.3 dBFS (`astats`). Run → PASS.
- [ ] **Step 6:** Commit `feat: loudness measurement and raise-only gain`.

---

### Task 6: Final encode and mux

**Files:**
- Create: `src/audioclean/encode.py`
- Test: `tests/test_encode.py`

**Interfaces:**
- Consumes: `Tools`, `MediaInfo`, `OutputFormat`, `audio_filter`.
- Produces: `encode.encode_command(tools, src: Path, info: MediaInfo, cleaned_wav: Path, gain: float, fmt: OutputFormat, out: Path) -> list[str]`.
  - Inputs: `-i src -i cleaned_wav`; maps: video → `-map 0:v? -map 1:a:0` (+ `-map 0:s? -c:s copy` only for `.mkv`); audio → `-map 1:a:0`. Always `-map_metadata 0 -c:v copy`, `-af <audio_filter(gain, info.duration, info.sample_rate)>`, `-ac <info.channels>`, `fmt.audio_args`, `-y out`.
  - `-map 0:v?` excludes cover-art pictures for audio-only files (they're not mapped at all for audio).

- [ ] **Step 1: Write the failing tests** — `test_video_copies_picture` (`"-c:v", "copy"` adjacent; `"0:v?"` mapped; no `"-c:v", "libx264"`), `test_audio_only_maps_cleaned_only`, `test_keeps_rate_and_channels` (44100/2 → `aresample=44100` in `-af`, `"-ac", "2"`), `test_mkv_copies_subtitles`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** `@pytest.mark.ffmpeg test_video_stream_bytes_unchanged`: make a 3 s `testsrc` + sine MP4 (`-c:v libx264` if present, else `mpeg4`), encode with a sine "cleaned" WAV → `ffmpeg -i X -map 0:v -c copy -f streamhash -` is identical for input and output; output audio is AAC, same channels. Also `test_amr_8k_mono_to_m4a` keeps 8000 Hz mono. Run → PASS.
- [ ] **Step 6:** Commit `feat: final encode with untouched video`.

---

### Task 7: The pipeline for one file

**Files:**
- Create: `src/audioclean/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `pipeline.clean_file(src: Path, level: Level, tools: Tools, work_dir: Path, on_part: Callable[[int, int], None] = lambda i, n: None) -> Path`.
  - Steps: probe → `NoAudio` if no audio → plan chunks → for each: extract, `on_part(i, n)`, denoise → join → measure → encode to `out.parent / f"~{out.stem}.partial{out.suffix}"` → `os.replace` to `output_path_for(src, fmt.ext)` → return it. `work_dir` is removed in `finally`; the `.partial` file is removed on any failure.
  - `pipeline.arabic_reason(exc: BaseException) -> str`: `NoAudio` → `لا يوجد صوت في الملف`; `ToolMissing` → `البرنامج غير مكتمل، أعد التثبيت`; `ToolFailed` with "No space left"/"There is not enough space" in tail, or `OSError` errno ENOSPC → `المساحة على القرص لا تكفي`; other `ToolFailed` → `تعذّرت المعالجة ({tool})`; else `خطأ غير متوقع`.

All tests below use the `fake_tools` fixture and are `@pytest.mark.ffmpeg`:
- [ ] **Step 1: Write the failing tests** — `test_cleans_mp3_next_to_original` (output `x_clean.mp3`, same duration ± 0.05 s, original bytes unchanged), `test_arabic_name_with_spaces` (folder `ملفات صوت`, file `مقابلة 1.mp4` → `مقابلة 1_clean.mp4` exists, video stream hash equal), `test_short_clip_keeps_length` (0.5 s WAV → output 0.5 ± 0.02 s), `test_silent_audio_gets_no_gain` (all-zero WAV → output written, peak still −inf/0), `test_video_without_audio` (raises `NoAudio`; `arabic_reason` gives `لا يوجد صوت في الملف`; no output file), `test_tool_failure_cleans_up` (`FAKE_DF_FAIL=1` → `ToolFailed`; `work_dir` gone; no `_clean`/`.partial` file in the folder), `test_six_channel_video_keeps_channels`, `test_parts_reported` (`size` patched to 10 s, 25 s file → `on_part` called with (1,3),(2,3),(3,3)).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** `@pytest.mark.deepfilter` tests (CI only, real tool via `AUDIOCLEAN_DEEP_FILTER`):
  - `test_real_noise_drops`: 10 s file = pink noise (−35 dBFS) with 1 kHz tone bursts at 2–3 s and 6–7 s; level `normal` → RMS of 4–5 s (noise only) drops ≥ 10 dB.
  - `test_real_light_keeps_some_noise`: same input, `light` → drop between 10 and 22 dB.
  - `test_real_sync_kept`: video, a single click at 5.000 s over noise → output click peak within ±5 ms of 5.000 s (stdlib `wave` + `array`, argmax).
- [ ] **Step 6:** Commit `feat: clean_file pipeline`.

---

### Task 8: Menu, command line, self-install

**Files:**
- Create (copy + adapt from BgRemover): `src/audioclean/shellmenu.py`, `src/audioclean/cli.py`
- Test (copy + adapt): `tests/test_shellmenu.py`, `tests/test_cli.py`, `tests/test_selfinstall.py`, `tests/test_portable.py`

**Interfaces:**
- Consumes: `paths`, `jobqueue`, `notify`, `console`, `levels`, `formats.SUPPORTED_EXTS`, `tools.find_tools`, `pipeline.clean_file`, `pipeline.arabic_reason`.
- Produces:
  - `shellmenu.BASE = r"Software\Classes\SystemFileAssociations\{ext}\shell\AudioClean"`; `menu_entries(launcher)` — command `... --level <level> "%1"`, item keys `1normal`, `2light`, `3strong`; `install`, `uninstall`.
  - `cli.main(argv) -> int` with flags `--level {normal,light,strong}` (default `normal`), `--install`, `--uninstall`, `--setup`, `--pause`; no model flags. Self-install (`_self_install`, `_copy_package`, `_close_running`, `_move_aside`, `_process_query`) copied unchanged except names. The copy keeps nothing from the old install (no models folder to preserve).
  - Job handler: `clean_file(Path(job.path), Level(job.level), find_tools(), app_home()/"tmp"/uuid, on_part=…)`; for `n > 1`, toast `جارٍ التنظيف… (جزء i من n)` with `tag="progress"`. First toast `جارٍ التنظيف…` with the same tag. Failures recorded with `arabic_reason`.

- [ ] **Step 1:** Copy modules and tests, apply the renames, delete model-download code and tests.
- [ ] **Step 2: Write the failing tests** — `test_menu_command_uses_level` (`.mp4` key `...\shell\3strong\command` → `'"C:\\P\\python\\pythonw.exe" "C:\\P\\app\\run.py" --level strong "%1"'`), `test_menu_covers_every_extension` (one `MUIVerb == "تنقية الصوت"` per ext in `SUPPORTED_EXTS`), `test_cli_rejects_unsupported` (`.txt` → exit 1, reason `نوع غير مدعوم`), `test_cli_processes_with_fake_tools` (ffmpeg marker; sets `AUDIOCLEAN_TOOLS` to a folder with symlinked ffmpeg/ffprobe and the fake deep-filter; exit 0; output exists; toasts logged), `test_part_toasts_share_tag`.
- [ ] **Step 3:** Run → FAIL. **Step 4:** Implement. **Step 5:** `python -m pytest -q` → all PASS.
- [ ] **Step 6:** Commit `feat: right-click menu, command line and self-install`.

---

### Task 9: Portable package build

**Files:**
- Create: `scripts/build_portable.py`, `scripts/check_dlls.py` (copied), `packaging/README-ar.txt`, `licenses/` (generated at build time, not committed)
- Test: `tests/test_build.py`

**Interfaces:**
- Produces: `python scripts/build_portable.py --out DIR [--no-zip]` → `DIR/AudioClean/` and `DIR/AudioClean-portable.zip` containing `python/`, `app/` (+ `run.py`), `tools/ffmpeg.exe`, `tools/ffprobe.exe`, `tools/deep-filter.exe`, `licenses/` (DeepFilterNet MIT + Apache, ffmpeg LGPL text + `ffmpeg-source.txt` naming the exact version and its source URL, Python PSF), `AudioClean.cmd`, `README-ar.txt`, `LICENSE.txt`.
  - Constants: `PYTHON_VERSION = "3.11.9"`, `WINDOWS_REQUIREMENTS = ["filelock>=3.15", "windows-toasts>=1.3"]`, `TOOLS = {"deep-filter": (url, sha256), "ffmpeg": (zip url, sha256)}`; `LAUNCHER_CMD`, `PTH_FILE`, `RUN_PY`, `add_vc_runtime`, `check_dlls` as in BgRemover (env `AUDIOCLEAN_NO_PAUSE`).
  - deep-filter: `https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-x86_64-pc-windows-msvc.exe` (verified reachable). ffmpeg: one pinned BtbN `win64-lgpl` release-branch build (n7.1 line); write the chosen URL and SHA-256 after downloading once. If BtbN later removes that build, the build fails on the checksum/404 and the pin is updated — say so in a comment.

- [ ] **Step 1: Write the failing tests** — `test_launcher_cmd_ascii_and_crlf`, `test_verify_sha256_rejects_mismatch` (`fetch_pinned(url, wrong_sha, cache)` raises `SystemExit` and leaves no file), `test_extracts_only_needed_ffmpeg_files` (fake zip with `ffmpeg-x/bin/ffmpeg.exe`, `ffprobe.exe`, `ffplay.exe`, `LICENSE.txt` → only the first two in `tools/`, licence to `licenses/ffmpeg-LICENSE.txt`).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Build for real here: `python scripts/build_portable.py --out dist` (downloads only, nothing is run) → `check_dlls` reports `all DLL imports resolved` (add any missing VC runtime DLL deep-filter needs); report zip size.
- [ ] **Step 6:** `unzip -l dist/AudioClean-portable.zip | grep -E 'tools/|licenses/'` lists all three exes and the licence files.
- [ ] **Step 7:** Commit `feat: portable Windows package with bundled ffmpeg and deep-filter`.

---

### Task 10: CI, release workflow, README

**Files:**
- Create: `.github/workflows/tests.yml`, `.github/workflows/windows.yml`, `.github/workflows/release.yml`, `README.md`

**Interfaces:**
- Consumes: the build script and test markers above.

- [ ] **Step 1:** `tests.yml` (ubuntu, every push): `apt-get install ffmpeg`; download `deep-filter-0.5.6-x86_64-unknown-linux-musl`, check its pinned SHA-256, `chmod +x`, set `AUDIOCLEAN_DEEP_FILTER`; `python -m pytest -q -o addopts=""` (runs everything, including `deepfilter`).
- [ ] **Step 2:** `windows.yml` (windows-latest): unit tests with `AUDIOCLEAN_REGISTRY_TEST=1`; build the portable zip; then the user flow, as in BgRemover's workflow: unzip to a path with Arabic and spaces, run `AudioClean.cmd` with `AUDIOCLEAN_NO_PAUSE=1`, assert `%LOCALAPPDATA%\Programs\AudioClean\tools\deep-filter.exe` exists and the `.mp4` menu command points into the install folder; generate `مقابلة 1.mp4` (10 s, noise + tone, `-c:v mpeg4` because the LGPL build has no x264) with the bundled ffmpeg; run `ffmpeg -hide_banner -encoders` and fail if `libmp3lame`, `libvorbis` or `libopus` is missing; run the installed `pythonw.exe app\run.py --level normal <file>`, wait for exit; assert `مقابلة 1_clean.mp4` exists, video `streamhash` unchanged, duration equal ± 0.05 s; print peak RAM and seconds for a generated 20-minute mono WAV (two chunks); start a long run, then install again over it (update over a running copy); `--uninstall` removes the menu.
- [ ] **Step 3:** `release.yml`: on release published → ubuntu builds the zip → `gh release upload "$TAG" dist/AudioClean-portable.zip --clobber`.
- [ ] **Step 4:** `README.md`: Arabic guide first (download link `https://github.com/Alidev29/AudioClean/releases/latest/download/AudioClean-portable.zip`, install by double-click, the three levels and when to use each, update, uninstall, what "raise volume" does), then an English summary, licences of bundled tools, developer section (tests, markers, build).
- [ ] **Step 5:** Push the branch, check both workflows pass (`gh run list --branch <branch>`). Fix and repeat until green.
- [ ] **Step 6:** Commit `ci: tests, Windows user flow, release upload; README`.

---

### After the tasks (CLAUDE.md workflow)

1. One reviewer subagent over the whole branch; fix findings; full test run.
2. Build the zip, send it to the owner with a step-by-step test list (install, each level on: AC recording, wind video, crowd interview; check the volume; check a long video stays in sync; update by installing again), and say what was not tested (real recordings, the owner's PC, toasts as seen on screen).
3. Open the PR; merge only after "موافق، ادمج".
