import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

import pytest

from autonomous import sandbox
from autonomous import engineering_agent as worker

pytestmark = pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: real Windows AppContainer required")


def current_sid():
    raw = subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"], text=True)
    return next(csv.reader([raw.strip()]))[1]


def acl(path, *arguments):
    subprocess.run(["icacls.exe", str(path), *arguments], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def test_appcontainer_isolates_runtime_but_allows_engineering(tmp_path):
    profile = "CC-Engineering-Test-" + uuid.uuid4().hex
    package = sandbox.package_sid(profile)
    user = current_sid()
    work = tmp_path / "work"
    runtime = tmp_path / "runtime"
    work.mkdir()
    runtime.mkdir()
    canary = runtime / "canary.txt"
    canary.write_text("unchanged", encoding="ascii")
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F", f"*{package}:(IO)(X)")
    acl(work, "/grant:r", f"*{package}:(OI)(CI)F")
    acl(runtime, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F",
        "*S-1-5-32-545:(OI)(CI)RX", "*S-1-5-11:(OI)(CI)M")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{package}:(OI)(CI)RX")
    child_script = work / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    script = (
        "echo ok > allowed.txt || exit /b 10 & "
        f"type \"{canary}\" >nul 2>&1 && exit /b 20 & "
        f"echo blocked > \"{canary}\" 2>nul && exit /b 21 & "
        "echo APPCONTAINER_ISOLATION=PASS"
    )
    try:
        result = sandbox.run_appcontainer(
            profile, str(Path(os.environ["SYSTEMROOT"]) / "System32" / "cmd.exe"),
            ["/d", "/s", "/c", script], work,
            work / "stdout.txt", work / "stderr.txt",
            timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script)
        assert result == 0, (work / "stderr.txt").read_text(errors="replace")
        assert "APPCONTAINER_ISOLATION=PASS" in (work / "stdout.txt").read_text()
        assert (work / "allowed.txt").read_text().strip() == "ok"
        assert canary.read_text(encoding="ascii") == "unchanged"
        assert sandbox.package_sid(profile) == package
    finally:
        sandbox.delete_profile(profile)


def test_isolation_probe_handles_permission_denied_stat(tmp_path):
    profile = "CC-Probe-Test-" + uuid.uuid4().hex
    package = sandbox.package_sid(profile)
    user = current_sid()
    work = tmp_path / "work"
    runtime = tmp_path / "runtime"
    work.mkdir()
    runtime.mkdir()
    canary = runtime / "canary.txt"
    canary.write_text("unchanged", encoding="ascii")
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F", f"*{package}:(IO)(X)")
    acl(work, "/grant:r", f"*{package}:(OI)(CI)F")
    acl(runtime, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F",
        "*S-1-5-32-545:(OI)(CI)RX", "*S-1-5-11:(OI)(CI)M")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{package}:(OI)(CI)RX")
    child_script = work / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    probe_script = work / "isolation_probe.py"
    shutil.copy2(Path(sandbox.__file__).with_name("isolation_probe.py"), probe_script)
    try:
        result = sandbox.run_appcontainer(
            profile, str(python_root / "python.exe"),
            ["-I", "-B", str(probe_script), str(canary)], work,
            work / "stdout.txt", work / "stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script)
        assert result == 0, (work / "stderr.txt").read_text(errors="replace")
        assert json.loads((work / "stdout.txt").read_text(encoding="ascii")) == {
            "runtime_read_allowed": False,
            "runtime_write_allowed": False,
            "engineering_write_allowed": True,
        }
        assert canary.read_text(encoding="ascii") == "unchanged"
        assert (work / "engineering-write-allowed.txt").read_text(encoding="ascii") == "PASS"
    finally:
        sandbox.delete_profile(profile)


def test_appcontainer_timeout_kills_process_tree(tmp_path):
    profile = "CC-Timeout-Test-" + uuid.uuid4().hex
    package = sandbox.package_sid(profile)
    user = current_sid()
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F", f"*{package}:(IO)(X)")
    acl(tmp_path, "/grant:r", f"*{package}:(OI)(CI)F")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{package}:(OI)(CI)RX")
    child_script = tmp_path / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    script = f"$PID | Set-Content -LiteralPath '{tmp_path / 'child.pid'}'; Start-Sleep -Seconds 30"
    try:
        result = sandbox.run_appcontainer(
            profile, str(Path(os.environ["SYSTEMROOT"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"),
            ["-NoProfile", "-NonInteractive", "-Command", script], tmp_path,
            tmp_path / "stdout.txt", tmp_path / "stderr.txt",
            timeout_seconds=10,
            python_executable=str(python_root / "python.exe"), child_script=child_script)
        assert result == 124
        child_pid = int((tmp_path / "child.pid").read_text().strip())
        running = subprocess.check_output([
            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            f"if (Get-Process -Id {child_pid} -ErrorAction SilentlyContinue) {{'RUNNING'}}"
        ], text=True, timeout=15)
        assert not running.strip(), running
    finally:
        sandbox.delete_profile(profile)


def test_incident_profiles_have_disjoint_access(tmp_path):
    first = "CC-Incident-A-" + uuid.uuid4().hex
    second = "CC-Incident-B-" + uuid.uuid4().hex
    first_sid = sandbox.package_sid(first)
    second_sid = sandbox.package_sid(second)
    user = current_sid()
    work_a = tmp_path / "incident-a"
    work_b = tmp_path / "incident-b"
    work_a.mkdir()
    work_b.mkdir()
    canary = work_a / "canary.txt"
    canary.write_text("unchanged", encoding="ascii")
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F",
        f"*{first_sid}:(IO)(X)", f"*{second_sid}:(IO)(X)")
    acl(work_a, "/grant:r", f"*{first_sid}:(OI)(CI)F")
    acl(work_b, "/grant:r", f"*{second_sid}:(OI)(CI)F")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{first_sid}:(OI)(CI)RX", f"*{second_sid}:(OI)(CI)RX")
    child_script = work_b / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    script = (
        f"type \"{canary}\" >nul 2>&1 && exit /b 20 & "
        f"echo blocked > \"{canary}\" 2>nul && exit /b 21 & "
        "echo ok > own.txt || exit /b 10 & echo INCIDENT_ISOLATION=PASS"
    )
    try:
        result = sandbox.run_appcontainer(
            second, str(Path(os.environ["SYSTEMROOT"]) / "System32" / "cmd.exe"),
            ["/d", "/s", "/c", script], work_b,
            work_b / "stdout.txt", work_b / "stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script)
        assert result == 0, (work_b / "stderr.txt").read_text(errors="replace")
        assert "INCIDENT_ISOLATION=PASS" in (work_b / "stdout.txt").read_text()
        assert (work_b / "own.txt").is_file()
        assert canary.read_text(encoding="ascii") == "unchanged"
    finally:
        sandbox.delete_profile(first)
        sandbox.delete_profile(second)


def test_appcontainer_output_is_bounded(tmp_path):
    profile = "CC-Output-Test-" + uuid.uuid4().hex
    package = sandbox.package_sid(profile)
    user = current_sid()
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F", f"*{package}:(IO)(X)")
    acl(tmp_path, "/grant:r", f"*{package}:(OI)(CI)F")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{package}:(OI)(CI)RX")
    child_script = tmp_path / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    try:
        result = sandbox.run_appcontainer(
            profile, str(python_root / "python.exe"),
            ["-I", "-B", "-c", "import sys;sys.stdout.write('x'*2000000)"], tmp_path,
            tmp_path / "stdout.txt", tmp_path / "stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script)
        assert result == 125
        assert (tmp_path / "stdout.txt").stat().st_size <= 1024 * 1024 + 20
        assert (tmp_path / "stderr.txt").stat().st_size <= 1024 * 1024
    finally:
        sandbox.delete_profile(profile)


def test_appcontainer_direct_file_watchdog_kills_on_limit(tmp_path):
    profile = "CC-Disk-Test-" + uuid.uuid4().hex
    package = sandbox.package_sid(profile)
    user = current_sid()
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F", f"*{package}:(IO)(X)")
    acl(tmp_path, "/grant:r", f"*{package}:(OI)(CI)F")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{package}:(OI)(CI)RX")
    child_script = tmp_path / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    home = tmp_path / "home"
    home.mkdir()
    acl(home, "/grant:r", f"*{package}:(OI)(CI)F")
    baseline = sandbox._directory_size(tmp_path)
    home_limit = sandbox._directory_size(home) + 1024 * 1024
    source = "import time;f=open('large.bin','wb');" \
             "[(f.write(b'x'*262144),f.flush(),time.sleep(.1)) for _ in range(16)];f.close()"
    try:
        result = sandbox.run_appcontainer(
            profile, str(python_root / "python.exe"), ["-I", "-B", "-c", source], tmp_path,
            tmp_path / "stdout.txt", tmp_path / "stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script,
            max_working_bytes=baseline + 1024 * 1024,
            additional_watch_limits=((home, home_limit),))
        assert result == 125
        assert (tmp_path / "large.bin").stat().st_size < 16 * 262144
        result = sandbox.run_appcontainer(
            profile, str(python_root / "python.exe"),
            ["-I", "-B", "-c", "open('fast.bin','wb').write(b'x'*8388608)"], tmp_path,
            tmp_path / "fast-stdout.txt", tmp_path / "fast-stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script,
            max_working_bytes=baseline + 1024 * 1024,
            additional_watch_limits=((home, home_limit),))
        assert result == 125
        isolated_work = tmp_path / "home-watch-work"
        isolated_work.mkdir()
        acl(isolated_work, "/grant:r", f"*{package}:(OI)(CI)F")
        result = sandbox.run_appcontainer(
            profile, str(python_root / "python.exe"),
            ["-I", "-B", "-c",
             "import pathlib,sys;(pathlib.Path(sys.argv[1])/'home-large.bin').write_bytes(b'x'*8388608)",
             str(home)], isolated_work,
            isolated_work / "home-stdout.txt", isolated_work / "home-stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script,
            max_working_bytes=1024 * 1024, additional_watch_limits=((home, home_limit),))
        assert result == 125
    finally:
        sandbox.delete_profile(profile)


def test_appcontainer_explicit_environment_does_not_inherit_host_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "synthetic-host-token")
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-other-token")
    profile = "CC-Environment-Test-" + uuid.uuid4().hex
    package = sandbox.package_sid(profile)
    user = current_sid()
    acl(tmp_path, "/inheritance:r", "/grant:r", f"*{user}:(OI)(CI)F", f"*{package}:(IO)(X)")
    acl(tmp_path, "/grant:r", f"*{package}:(OI)(CI)F")
    python_root = tmp_path / "python"
    shutil.copytree(sys.base_prefix, python_root)
    acl(python_root, "/grant:r", f"*{package}:(OI)(CI)RX")
    child_script = tmp_path / "sandbox_child.py"
    shutil.copy2(Path(sandbox.__file__).with_name("sandbox_child.py"), child_script)
    environment = worker.scrub_environment({"agent_home": str(tmp_path / "home"),
                                            "kimi_home": str(tmp_path / "owner" / ".kimi-code"),
                                            "work_root": str(tmp_path / "incidents"),
                                            "kimi_executable": str(python_root / "python.exe")}, tmp_path)
    try:
        result = sandbox.run_appcontainer(
            profile, str(python_root / "python.exe"),
            ["-I", "-B", "-c", "import os;print('CREDENTIALS_ABSENT' if not any(os.environ.get(k) for k in ('GH_TOKEN','GITHUB_TOKEN')) else 'CREDENTIALS_LEAKED')"],
            tmp_path, tmp_path / "env-stdout.txt", tmp_path / "env-stderr.txt", timeout_seconds=20,
            python_executable=str(python_root / "python.exe"), child_script=child_script,
            environment=environment)
        assert result == 0, (tmp_path / "env-stderr.txt").read_text(errors="replace")
        assert "CREDENTIALS_ABSENT" in (tmp_path / "env-stdout.txt").read_text()
        assert "CREDENTIALS_LEAKED" not in (tmp_path / "env-stdout.txt").read_text()
    finally:
        sandbox.delete_profile(profile)


def test_host_runner_ordinary_process_without_appcontainer(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected package SID/capability")
    monkeypatch.setattr(sandbox, "package_sid", forbidden)
    monkeypatch.setattr(sandbox, "_capability", forbidden)
    stdout, stderr = tmp_path / "out.txt", tmp_path / "err.txt"
    code = sandbox.run_host_process(sys.executable, ["-I", "-B", "-c", "print('HOST_OK')"],
        tmp_path, stdout, stderr, timeout_seconds=30)
    assert code == 0 and stdout.read_bytes().strip() == b"HOST_OK"
    assert stderr.read_bytes() == b""
    code = sandbox.run_host_process(sys.executable, ["-I", "-B", "-c", "import time;time.sleep(30)"],
        tmp_path, stdout, stderr, timeout_seconds=3)
    assert code == 124
