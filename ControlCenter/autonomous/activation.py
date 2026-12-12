"""Shared fail-closed validation of the physical engineering activation receipt."""
from hashlib import sha256
import json
from pathlib import Path

SCHEMA = "cc.v20.engineering-activation.v4"
CHECKS = {"principal_alkos", "owner_profile", "engineering_write_allowed",
          "process_tree_timeout", "output_bounded", "disk_watchdog",
          "credential_environment_clean", "github_host_auth", "github_publisher_guard",
          "kimi_smoke", "source_smoke"}


def read_json(path, maximum=16384):
    raw = Path(path).read_bytes()
    if not 0 < len(raw) <= maximum:
        raise ValueError("AGENT_ACTIVATION_SIZE")
    return json.loads(raw)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def validate_activation(path, autonomous_root):
    value = read_json(path)
    fields = {"schema_id", "approved", "policy_sha256", "worker_sha256", "sandbox_sha256",
              "child_sha256", "prompt_sha256", "publisher_sha256", "upstream_push", "host_login",
              "publisher_guard", "execution_mode", "effective_admin", "readiness_checks"}
    if (type(value) is not dict or set(value) != fields or value["schema_id"] != SCHEMA
            or value["approved"] is not True or value["upstream_push"] is not True
            or value["host_login"] != "alkospacer123" or value["publisher_guard"] is not True
            or value["execution_mode"] != "host_owner"
            or type(value["effective_admin"]) is not bool
            or type(value["readiness_checks"]) is not dict
            or set(value["readiness_checks"]) != CHECKS
            or any(value["readiness_checks"][key] is not True for key in CHECKS)):
        raise ValueError("AGENT_ACTIVATION_INVALID")
    root = Path(autonomous_root)
    files = {"policy_sha256": root / "agent-policy.json",
             "worker_sha256": root / "engineering_agent.py",
             "sandbox_sha256": root / "sandbox.py",
             "child_sha256": root / "sandbox_child.py",
             "prompt_sha256": root / "engineering_agent.md",
             "publisher_sha256": root / "publisher.py"}
    for key, filename in files.items():
        if not filename.is_file() or value[key] != digest(filename):
            raise ValueError("AGENT_ACTIVATION_HASH_MISMATCH")
    return value
