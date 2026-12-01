from audioclean import paths


def test_tools_dir_defaults_to_package_tools(monkeypatch):
    monkeypatch.delenv("AUDIOCLEAN_TOOLS", raising=False)
    assert paths.tools_dir() == paths.package_root() / "tools"


def test_tools_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("AUDIOCLEAN_TOOLS", str(tmp_path))
    assert paths.tools_dir() == tmp_path


def test_app_home_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("AUDIOCLEAN_HOME", str(tmp_path / "h"))
    assert paths.app_home() == tmp_path / "h" and (tmp_path / "h").is_dir()


def test_install_dir_is_programs_audioclean(monkeypatch, tmp_path):
    monkeypatch.delenv("AUDIOCLEAN_INSTALL_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.install_dir() == tmp_path / "Programs" / "AudioClean"
