"""Shared fail-closed validation of the physical engineering activation receipt."""
from hashlib import sha256
import json
from pathlib import Path
import re

SCHEMA = "cc.v20.engineering-activation.v2"
CHECKS = {"runtime_read_denied", "runtime_write_denied", "engineering_write_allowed",
          "process_tree_timeout", "output_bounded", "disk_watchdog",
          "github_credentials_denied", "github_host_auth", "github_publisher_guard",
          "kimi_smoke", "gh_smoke"}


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
              "publisher_guard", "appcontainer_sid", "isolation_checks"}
    if (type(value) is not dict or set(value) != fields or value["schema_id"] != SCHEMA
            or value["approved"] is not True or value["upstream_push"] is not True
            or value["host_login"] != "alkospacer123" or value["publisher_guard"] is not True
            or not re.fullmatch(r"S-1-15-2-[0-9-]+", value["appcontainer_sid"])
            or type(value["isolation_checks"]) is not dict
            or set(value["isolation_checks"]) != CHECKS
            or any(value["isolation_checks"][key] is not True for key in CHECKS)):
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
