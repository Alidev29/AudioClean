from audioclean.denoise import denoise_command
from audioclean.levels import Level
from audioclean.tools import Tools


def test_denoise_command_strong(tmp_path):
    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "deep-filter")
    cmd = [str(c) for c in denoise_command(tools, tmp_path / "p.wav", tmp_path / "out", Level.STRONG)]
    assert cmd[0] == str(tmp_path / "deep-filter")
    assert cmd[1:] == ["-D", "-a", "100", "--pf", "-o", str(tmp_path / "out"), str(tmp_path / "p.wav")]


def test_denoise_command_light(tmp_path):
    tools = Tools(tmp_path / "ffmpeg", tmp_path / "ffprobe", tmp_path / "deep-filter")
    cmd = [str(c) for c in denoise_command(tools, tmp_path / "p.wav", tmp_path / "out", Level.LIGHT)]
    assert cmd[1:4] == ["-D", "-a", "100"]  # light is mixed in afterwards (bands.py)


def test_fake_deep_filter_matches_real_output_shape(fake_tools, tmp_path):
    """The stand-in writes OUT/<name> and drops the last partial 480-sample hop, like the real tool."""
    import subprocess

    from audioclean.tools import run

    src = tmp_path / "p.wav"
    subprocess.run([fake_tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=440:d=1.005", "-ar", "48000",
                    "-c:a", "pcm_f32le", src], check=True)
    run(denoise_command(fake_tools, src, tmp_path / "out", Level.NORMAL))
    out = subprocess.run([fake_tools.ffprobe, "-v", "error", "-of", "csv=p=0",
                          "-show_entries", "stream=duration_ts,codec_name", tmp_path / "out" / "p.wav"],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert out == "pcm_s16le,46560"  # 48000 samples: last partial hop dropped, then -D cuts 1440
