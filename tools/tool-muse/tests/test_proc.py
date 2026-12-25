"""Dò /proc thay cho PowerShell của bản Windows: watchdog đóng Chrome kẹt, kiểm hồ sơ còn mở, RAM trống."""

import os

from tool_muse.engine import browser


def _proc(root, pid, *args):
    d = root / str(pid)
    d.mkdir(parents=True)
    (d / "cmdline").write_bytes("\0".join(args).encode() + b"\0")


def test_profile_pids_finds_every_process_of_that_profile(tmp_path):
    proc = tmp_path / "proc"
    profile = os.path.normpath(str(tmp_path / "profiles" / "gmail-1"))
    _proc(proc, 101, "/opt/google/chrome/chrome", f"--user-data-dir={profile}", "--no-first-run")
    _proc(proc, 102, "/opt/google/chrome/chrome", "--type=renderer", f"--user-data-dir={profile}/")
    _proc(proc, 103, "/opt/google/chrome/chrome", f"--user-data-dir={profile}-other")
    _proc(proc, 104, "python", "-m", "tool_muse", "serve")
    (proc / "self").mkdir()  # không phải số: bỏ qua
    assert sorted(browser.profile_pids(profile, str(proc))) == [101, 102]


def test_profile_pids_without_proc_is_empty(tmp_path):
    assert browser.profile_pids(str(tmp_path / "p"), str(tmp_path / "no-proc")) == []


def test_avail_mb_reads_memavailable(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       16384000 kB\nMemFree:         1000000 kB\nMemAvailable:    8192000 kB\n")
    assert browser.avail_mb(4096, str(meminfo)) == 8000


def test_avail_mb_falls_back_when_unreadable(tmp_path):
    assert browser.avail_mb(4096, str(tmp_path / "missing")) == 4096
