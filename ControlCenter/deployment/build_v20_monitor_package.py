"""Build a deterministic CC-only autonomous monitoring package and manifest."""
import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "panel/v20_monitor.py": "v20_monitor.py",
    "panel/cc/v20_monitor.py": "cc/v20_monitor.py",
    "panel/cc/v20_manual_export.py": "cc/v20_manual_export.py",
    "panel/deployment/v20_live_export.py": "deployment/v20_live_export.py",
    "panel/cc/v20_file_gate.py": "cc/v20_file_gate.py",
    "panel/cc/v20_dpapi.py": "cc/v20_dpapi.py",
    "autonomous/__init__.py": "autonomous/__init__.py",
    "autonomous/activation.py": "autonomous/activation.py",
    "autonomous/sandbox.py": "autonomous/sandbox.py",
    "autonomous/sandbox_child.py": "autonomous/sandbox_child.py",
    "autonomous/engineering_agent.py": "autonomous/engineering_agent.py",
    "autonomous/engineering_agent.md": "autonomous/engineering_agent.md",
    "autonomous/publisher.py": "autonomous/publisher.py",
    "autonomous/agent-policy.json": "autonomous/agent-policy.json",
    "autonomous/kimi-config.toml": "autonomous/kimi-config.toml",
    "autonomous/isolation_probe.py": "autonomous/isolation_probe.py",
    "autonomous/verify_isolation.py": "autonomous/verify_isolation.py",
    "deployment/v20-monitor-policy.example.json": "deployment/v20-monitor-policy.example.json",
    "deployment/Install-V20Monitor.ps1": "deployment/Install-V20Monitor.ps1",
    "deployment/Register-V20MonitorTasks.ps1": "deployment/Register-V20MonitorTasks.ps1",
    "deployment/Set-V20MonitorEmail.ps1": "deployment/Set-V20MonitorEmail.ps1",
    "deployment/V20_AUTONOMOUS_MONITORING.md": "docs/V20_AUTONOMOUS_MONITORING.md",
}
HISTORY_SHA256 = "b6274466a50ed28fc0e36354399821e9f98d588e9543b4f9e372618fd8c4845c"


def identities(data):
    return (sha256(data).hexdigest(),
            sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest())


def build(source_commit=None):
    manifest = {"schema": "cc.v20.monitor-package.v1", "source_commit": source_commit,
                "ttl_seconds": 300, "history_sha256": HISTORY_SHA256,
                "v20_runtime_changes": False, "existing_tasks_changes": False,
                "default_email_enabled": False, "default_agent_enabled": False, "files": []}
    package = {}
    for package_path, source_path in sorted(FILES.items()):
        data = (ROOT / source_path).read_bytes()
        raw, blob = identities(data)
        manifest["files"].append({"package_path": package_path, "source_path": source_path,
                                  "raw_sha256": raw, "raw_git_blob": blob})
        package[package_path] = data
    manifest_data = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("ascii")
    package["v20-monitor-manifest.json"] = manifest_data
    output = __import__("io").BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted(package.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 6, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data)
    return output.getvalue(), manifest_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--source-commit", default=os.environ.get("GITHUB_SHA"))
    args = parser.parse_args()
    data, manifest = build(args.source_commit)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    manifest_output = output.with_name("v20-monitor-manifest.json")
    manifest_output.write_bytes(manifest)
    print("MONITOR_PACKAGE_FILES=" + str(len(FILES) + 1))
    print("MONITOR_PACKAGE_SHA256=" + sha256(data).hexdigest())


if __name__ == "__main__":
    main()
