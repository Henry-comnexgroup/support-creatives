"""Mọi test dùng một thư mục dữ liệu tạm: không đụng TOOL_MUSE_DATA_DIR thật của máy."""

import pytest


@pytest.fixture(autouse=True)
def _data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("TOOL_MUSE_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"
