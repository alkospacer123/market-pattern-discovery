import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

import pytest

from deployment import build_v20_monitor_package as builder

pytestmark = pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows native PowerShell/NTFS required")


def extract(tmp_path):
    first, manifest = builder.build("test-source-commit")
    second, _ = builder.build("test-source-commit")
    assert first == second
    with zipfile.ZipFile(io.BytesIO(first)) as bundle:
        assert bundle.testzip() is None
        bundle.extractall(tmp_path / "package")
    return tmp_path / "package", json.loads(manifest)


def powershell(script, *arguments, cwd=None):
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-File", str(script), *map(str, arguments)], cwd=cwd,
                          capture_output=True, text=True, timeout=120)


def test_package_is_deterministic_and_contains_only_new_cc_files(tmp_path):
    package, manifest = extract(tmp_path)
    assert manifest["schema"] == "cc.v20.monitor-package.v1"
    assert manifest["source_commit"] == "test-source-commit"
    assert manifest["ttl_seconds"] == 300
    assert manifest["v20_runtime_changes"] is False
    assert manifest["existing_tasks_changes"] is False
    assert len(manifest["files"]) == len(builder.FILES)
    for row in manifest["files"]:
        assert not row["package_path"].startswith("V20_")
        assert (package / row["package_path"]).is_file()
        assert builder.identities((package / row["package_path"]).read_bytes()) == (row["raw_sha256"], row["raw_git_blob"])


def test_powershell_scripts_parse_and_preview_has_no_side_effects(tmp_path):
    package, _ = extract(tmp_path)
    for script in (package / "deployment").glob("*.ps1"):
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            "$tokens=$null;$errors=$null;[void][System.Management.Automation.Language.Parser]::ParseFile('" +
            str(script) + "',[ref]$tokens,[ref]$errors);if(@($errors).Count){$errors|ForEach-Object{$_.Message};exit 1}"],
            capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr
    result = powershell(package / "deployment" / "Install-V20Monitor.ps1",
                        "-mode", "preview", "-PackageRoot", package, "-InstallRoot", tmp_path / "target")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "CC_MONITOR_PREVIEW=PASS_NO_WRITE_NO_TASKS_NO_AGENT_ACTIVATION" in result.stdout
    assert not (tmp_path / "target").exists()
    result = powershell(package / "deployment" / "Register-V20MonitorTasks.ps1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "00:07_EVERY_30M_AND_18:00_MSK" in result.stdout


def test_full_install_and_hash_checked_rollback_in_disposable_root(tmp_path):
    package, _ = extract(tmp_path)
    target = tmp_path / "target"
    backup = tmp_path / "backup"
    script = package / "deployment" / "Install-V20Monitor.ps1"
    result = powershell(script, "-mode", "install", "-PackageRoot", package,
                        "-BackupRoot", backup, "-InstallRoot", target, "-SkipTasks")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (target / "v20-preview-d80f2446" / "v20_monitor.py").is_file()
    assert (target / "autonomous" / "engineering_agent.py").is_file()
    assert (target / "data" / "private" / "v20-monitor-policy.json").is_file()
    changed = target / "autonomous" / "engineering_agent.py"
    original = changed.read_bytes()
    changed.write_bytes(b"changed")
    result = powershell(script, "-mode", "rollback", "-BackupRoot", backup,
                        "-InstallRoot", target, "-SkipTasks")
    assert result.returncode != 0
    assert changed.read_bytes() == b"changed"
    changed.write_bytes(original)
    result = powershell(script, "-mode", "rollback", "-BackupRoot", backup,
                        "-InstallRoot", target, "-SkipTasks")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not changed.exists()
    assert (target / "data" / "private" / "v20-monitor-policy.json").is_file()
