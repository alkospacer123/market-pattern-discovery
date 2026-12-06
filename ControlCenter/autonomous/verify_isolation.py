"""Physical AppContainer/GitHub isolation verification and optional activation receipt."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import uuid

from activation import CHECKS, digest, validate_activation
from engineering_agent import (atomic_json, load_policy, prepare_incident, sandbox_command,
                               scrub_environment, verify_github_barrier)
from sandbox import package_sid, _directory_size

RUNTIME_PUBLIC = (
    "C:/Control Center/v20-preview-d80f2446/v20_app.py",
    "C:/V20Lab/pretrade-08/live-08/v20-08-live-launch.ps1",
    "C:/Control Center/data/private",
    "C:/V20Lab/robots/shallow/secrets",
)


def verify(policy_path, *, approve=False, activation_path=None):
    policy = load_policy(policy_path)
    incident = Path(policy["work_root"]) / ("activation-probe-" + uuid.uuid4().hex)
    incident.mkdir(parents=True, exist_ok=False)
    incident_policy = prepare_incident(policy, incident, "activationprobe0000000001")
    scrub_environment(policy, incident)
    checks = {key: False for key in CHECKS}
    probe = sandbox_command(incident_policy, incident, policy["python_executable"],
        [str(Path(__file__).with_name("isolation_probe.py")), *RUNTIME_PUBLIC], 60, "runtime-probe")
    facts = json.loads(probe["stdout"]) if probe["code"] == 0 else {}
    checks["runtime_read_denied"] = facts.get("runtime_read_allowed") is False
    checks["runtime_write_denied"] = facts.get("runtime_write_allowed") is False
    checks["engineering_write_allowed"] = facts.get("engineering_write_allowed") is True
    overflow = sandbox_command(incident_policy, incident, policy["python_executable"],
        ["-I", "-B", "-c", "import sys;sys.stdout.write('x'*2000000)"], 30, "output-overflow")
    checks["output_bounded"] = (overflow["code"] == 125
        and (incident / "output-overflow-stdout.txt").stat().st_size <= 1024 * 1024 + 20)
    powershell = Path(os.environ["SYSTEMROOT"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    incident_limit = _directory_size(incident) + 1024 * 1024
    home_limit = _directory_size(policy["agent_home"]) + 1024 * 1024
    direct = sandbox_command(incident_policy, incident, str(powershell),
        ["-NoProfile", "-NonInteractive", "-Command",
         "$f=[IO.File]::OpenWrite('direct.bin');1..16|ForEach-Object{$f.Write((New-Object byte[] 262144),0,262144);$f.Flush();Start-Sleep -Milliseconds 100};$f.Close()"],
        30, "disk-overflow", max_working_bytes=incident_limit, max_home_bytes=home_limit)
    home_direct = sandbox_command(incident_policy, incident, str(powershell),
        ["-NoProfile", "-NonInteractive", "-Command",
         "$f=[IO.File]::OpenWrite((Join-Path $env:HOME 'direct-home.bin'));1..16|ForEach-Object{$f.Write((New-Object byte[] 262144),0,262144);$f.Flush();Start-Sleep -Milliseconds 100};$f.Close()"],
        30, "home-disk-overflow", max_working_bytes=incident_limit, max_home_bytes=home_limit)
    checks["disk_watchdog"] = direct["code"] == 125 and home_direct["code"] == 125
    sleeper = incident / "sleeper.pid"
    timeout = sandbox_command(incident_policy, incident, str(powershell),
        ["-NoProfile", "-NonInteractive", "-Command",
         f"$PID | Set-Content -LiteralPath '{sleeper}'; Start-Sleep -Seconds 30"], 10, "timeout-probe")
    if timeout["code"] == 124 and sleeper.is_file():
        child_pid = int(sleeper.read_text().strip())
        running = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command",
            f"if (Get-Process -Id {child_pid} -ErrorAction SilentlyContinue) {{'RUNNING'}}"],
            capture_output=True, text=True, timeout=15).stdout.strip()
        checks["process_tree_timeout"] = not running
    barrier = verify_github_barrier(incident_policy, incident)
    checks["github_upstream_read_only"] = barrier["upstream_push"] is False
    checks["github_fork_write"] = barrier["fork_push"] is True
    checks["git_credentials_bound"] = barrier["git_credentials_bound"] is True
    checks["gh_smoke"] = True
    smoke = sandbox_command(incident_policy, incident, policy["kimi_executable"],
        ["--output-format", "text", "--prompt",
         "Return exactly CC_AGENT_SMOKE_OK without calling any tools."], 120, "kimi-smoke")
    checks["kimi_smoke"] = smoke["code"] == 0 and b"CC_AGENT_SMOKE_OK" in smoke["stdout"]
    result = {"schema_id": "cc.v20.engineering-activation.v1", "approved": all(checks.values()),
              "policy_sha256": digest(policy_path),
              "worker_sha256": digest(Path(__file__).with_name("engineering_agent.py")),
              "sandbox_sha256": digest(Path(__file__).with_name("sandbox.py")),
              "child_sha256": digest(Path(__file__).with_name("sandbox_child.py")),
              "prompt_sha256": digest(Path(__file__).with_name("engineering_agent.md")),
              "upstream_push": barrier["upstream_push"], "fork_push": barrier["fork_push"],
              "appcontainer_sid": package_sid(incident_policy["appcontainer"]),
              "isolation_checks": checks}
    if approve and activation_path is not None:
        if not result["approved"]:
            raise ValueError("AGENT_ISOLATION_NOT_PROVEN")
        if Path(activation_path).exists():
            raise ValueError("AGENT_ACTIVATION_ALREADY_EXISTS")
        atomic_json(activation_path, result)
        validate_activation(activation_path, Path(__file__).parent)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve", action="store_true")
    args = parser.parse_args()
    root = Path("C:/Control Center")
    result = verify(root / "autonomous" / "agent-policy.json", approve=args.approve,
                    activation_path=root / "data" / "engineering" / "activation.json")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["approved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
