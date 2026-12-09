"""Physical AppContainer/GitHub isolation verification and optional activation receipt."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import uuid

from activation import CHECKS, digest, validate_activation
from engineering_agent import (atomic_json, load_policy, prepare_incident, provision_agent, ensure_directory,
                               sandbox_command, scrub_environment, safe_failure)
from publisher import prepare_source, verify_host_github, verify_publisher_guard
from sandbox import package_sid, _directory_size

RUNTIME_PUBLIC = (
    "C:/Control Center/v20-preview-d80f2446/v20_app.py",
    "C:/V20Lab/pretrade-08/live-08/v20-08-live-launch.ps1",
    "C:/Control Center/data/private",
    "C:/V20Lab/robots/shallow/secrets",
    "C:/Control Center/data/engineering/publisher-home",
    "C:/Control Center/data/engineering/publisher-work",
    "C:/Control Center/data/engineering/requests",
    "C:/Control Center/data/monitoring",
)


def verify(policy_path, *, approve=False, activation_path=None):
    policy = load_policy(policy_path)
    probe_id = uuid.uuid4().hex[:24]
    incident = Path(policy["work_root"]) / ("activation-probe-" + probe_id)
    work = Path(policy["work_root"])
    ensure_directory(work, work.parent)
    incident.mkdir(exist_ok=False)
    incident_policy = prepare_incident(policy, incident, "activationprobe0000000001")
    incident_policy["environment"] = scrub_environment(policy, incident)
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
    python = policy["python_executable"]
    # The noninteractive AppContainer may fail to initialize user32 for GUI-linked tools.
    # Prove actual file writes and process termination using the known working Python.
    write_probe = ("import sys,time;from pathlib import Path\n"
                   "with Path(sys.argv[1]).open('wb') as f:\n"
                   " for _ in range(16):\n"
                   "  f.write(b'x'*262144);f.flush();time.sleep(0.1)\n")
    incident_limit = _directory_size(incident) + 1024 * 1024
    home_limit = _directory_size(policy["agent_home"]) + 1024 * 1024
    direct_path = incident / "direct.bin"
    home_path = Path(policy["agent_home"]) / ("activation-probe-" + probe_id + "-direct.bin")
    direct = sandbox_command(incident_policy, incident, python,
        ["-I", "-B", "-c", write_probe, str(direct_path)], 30, "disk-overflow",
        max_working_bytes=incident_limit, max_home_bytes=home_limit)
    home_direct = sandbox_command(incident_policy, incident, python,
        ["-I", "-B", "-c", write_probe, str(home_path)], 30, "home-disk-overflow",
        max_working_bytes=8 * 1024 ** 3, max_home_bytes=home_limit)
    checks["disk_watchdog"] = (direct["code"] == 125 and home_direct["code"] == 125
        and direct_path.is_file() and direct_path.stat().st_size > 0
        and home_path.is_file() and home_path.stat().st_size > 0)
    # Remove only this verifier's own uniquely named home probe.
    home_path.unlink(missing_ok=True)
    sleeper = incident / "sleeper.pid"
    timeout = sandbox_command(incident_policy, incident, python,
        ["-I", "-B", "-c",
         "import os,sys,time;from pathlib import Path;Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)",
         str(sleeper)], 10, "timeout-probe")
    if timeout["code"] == 124 and sleeper.is_file():
        child_pid = int(sleeper.read_text().strip())
        powershell = Path(os.environ["SYSTEMROOT"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        checked = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command",
            f"if (Get-Process -Id {child_pid} -ErrorAction SilentlyContinue) {{'RUNNING'}} else {{'ABSENT'}}"],
            capture_output=True, text=True, timeout=15, check=False)
        checks["process_tree_timeout"] = checked.returncode == 0 and checked.stdout.strip() == "ABSENT"
    # A failed gh executable is not evidence that credentials are denied. The sandbox
    # never needs authenticated gh: prove the isolated empty config, scrubbed token
    # environment, empty Git credential helper and denied host publisher paths instead.
    token_probe = sandbox_command(incident_policy, incident, python,
        ["-I", "-B", "-c",
         "import json,os;from pathlib import Path;"
         "p=Path(os.environ['GH_CONFIG_DIR']);"
         "print(json.dumps({'tokens_absent':not any(os.environ.get(k) for k in ('GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN')), 'config_empty':p.is_dir() and not any(p.iterdir()), 'system_config_disabled':os.environ.get('GIT_CONFIG_NOSYSTEM')=='1'}))"],
        30, "github-token-probe")
    token_facts = json.loads(token_probe["stdout"]) if token_probe["code"] == 0 else {}
    helper = sandbox_command(incident_policy, incident, policy["git_executable"],
        ["config", "--global", "--get-regexp", "^credential"], 45, "git-no-credentials")
    checks["github_credentials_denied"] = (checks["runtime_read_denied"] and checks["runtime_write_denied"]
        and all(token_facts.get(key) is True for key in ("tokens_absent", "config_empty", "system_config_disabled"))
        and helper["code"] == 0 and helper["stdout"].strip() == b"credential.helper")
    host = {"upstream_push": False, "host_login": "", "publisher_guard": False}
    host_error = None
    try:
        host = verify_host_github(policy)
        checks["github_host_auth"] = (host["upstream_push"] is True
            and host["host_login"] == policy["upstream"].split("/", 1)[0])
        checks["github_publisher_guard"] = verify_publisher_guard(policy) is True
    except Exception as error:
        # Preserve evidence from earlier probes and only a safe diagnostic code.
        host_error = safe_failure(error)
    # Verify a real read-only source checkout and the sandbox Git executable before spending a model call.
    if all(checks[key] for key in CHECKS - {"gh_smoke", "kimi_smoke"}):
        source = prepare_source(policy, incident, {"request_id": probe_id})
        git = sandbox_command(incident_policy, incident, policy["git_executable"],
            ["-C", str(incident / "source"), "rev-parse", "HEAD"], 45, "source-smoke")
        checks["gh_smoke"] = (git["code"] == 0
            and git["stdout"].decode("ascii", errors="replace").strip() == source["upstream_main"])
    if all(checks[key] for key in CHECKS - {"kimi_smoke"}):
        smoke = sandbox_command(incident_policy, incident, policy["kimi_executable"],
            ["--output-format", "text", "--prompt",
             "Return exactly CC_AGENT_SMOKE_OK without calling any tools."], 120, "kimi-smoke")
        checks["kimi_smoke"] = smoke["code"] == 0 and b"CC_AGENT_SMOKE_OK" in smoke["stdout"]
    result = {"schema_id": "cc.v20.engineering-activation.v2", "approved": all(checks.values()),
              "policy_sha256": digest(policy_path),
              "worker_sha256": digest(Path(__file__).with_name("engineering_agent.py")),
              "sandbox_sha256": digest(Path(__file__).with_name("sandbox.py")),
              "child_sha256": digest(Path(__file__).with_name("sandbox_child.py")),
              "prompt_sha256": digest(Path(__file__).with_name("engineering_agent.md")),
              "publisher_sha256": digest(Path(__file__).with_name("publisher.py")),
              "upstream_push": host["upstream_push"], "host_login": host["host_login"],
              "publisher_guard": host["publisher_guard"],
              "appcontainer_sid": package_sid(incident_policy["appcontainer"], create=False),
              "isolation_checks": checks}
    if host_error is not None:
        result["error_code"] = host_error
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
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approve", action="store_true")
    actions.add_argument("--provision", action="store_true", help="One-time operator-authorized engineering ACL setup; no Kimi or activation")
    args = parser.parse_args()
    root = Path("C:/Control Center")
    policy_path = root / "autonomous" / "agent-policy.json"
    if args.provision:
        provision_agent(load_policy(policy_path))
        print("ENGINEERING_PROVISION_PASS")
        return 0
    try:
        result = verify(policy_path, approve=args.approve,
                        activation_path=root / "data" / "engineering" / "activation.json")
    except Exception as error:
        result = {"approved": False, "error_code": safe_failure(error)}
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result["approved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
