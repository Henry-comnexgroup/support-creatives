"""Thư mục dữ liệu, tên tệp, đo video khi không có ffprobe."""

import os
import sys

import pytest

from tool_muse import files


def test_data_dir_defaults_to_a_user_folder_apart_from_the_original_tool(monkeypatch, tmp_path):
    monkeypatch.delenv("TOOL_MUSE_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    path = files.data_dir()
    assert path.replace("\\", "/").endswith("support-creatives/tool-muse")
    assert "SeedanceStudio" not in path
    assert os.path.isdir(path)
    if sys.platform.startswith("win"):
        assert path.startswith(str(tmp_path / "local"))


def test_videos_and_profiles_live_in_the_data_dir(_data_dir):
    assert files.app_dir() == os.path.join(str(_data_dir), "videos")
    assert files.profiles_dir() == os.path.join(str(_data_dir), "profiles")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Cảnh A: mặc áo, vuốt quai!", "canh-a-mac-ao-vuot-quai"), ("", "video"), ("---", "video")],
)
def test_slug(raw, expected):
    assert files.slug(raw) == expected


def test_safe_name_keeps_vietnamese_and_drops_forbidden_characters():
    assert files.safe_name('  Cảnh A / "mặc áo"?  ') == "Cảnh A - -mặc áo"
    assert len(files.safe_name("x" * 100, 10)) == 10


def test_sizes_and_durations_without_ffprobe(tmp_path, monkeypatch):
    monkeypatch.setattr(files.shutil, "which", lambda name: None)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0" * 2 * 1048576)
    assert files.file_size_mb(str(video)) == 2.0
    assert files.file_size_mb(str(tmp_path / "missing.mp4")) == 0.0
    assert files.find_ffmpeg("") == ""
    assert files.duration_of("", str(video)) == 0.0
    assert files._probe_video("", str(video)) == (0, 0, 0.0)
