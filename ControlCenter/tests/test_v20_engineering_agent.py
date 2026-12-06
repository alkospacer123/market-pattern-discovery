from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from autonomous import engineering_agent as worker
from autonomous.activation import CHECKS, digest
from cc import v20_monitor as mon

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def activation_file(tmp_path):
    root = Path(worker.__file__).parent
    value = {"schema_id": "cc.v20.engineering-activation.v1", "approved": True,
             "upstream_push": False, "fork_push": True, "appcontainer_sid": "S-1-15-2-1-2-3-4",
             "isolation_checks": {key: True for key in CHECKS}}
    for key, name in (("policy_sha256", "agent-policy.json"),
                      ("worker_sha256", "engineering_agent.py"),
                      ("sandbox_sha256", "sandbox.py"),
                      ("child_sha256", "sandbox_child.py"),
                      ("prompt_sha256", "engineering_agent.md")):
        value[key] = digest(root / name)
    path = tmp_path / "activation.json"
    mon.atomic_json(path, value)
    return path


def policy(tmp_path):
    return {"schema_id": worker.POLICY_SCHEMA, "upstream": worker.UPSTREAM,
            "fork": "engineering/fork", "fork_owner": "engineering",
            "appcontainer": "ControlCenter.Test", "python_executable": str(tmp_path / "python.exe"),
            "kimi_executable": str(tmp_path / "kimi.exe"), "gh_executable": str(tmp_path / "gh.exe"),
            "git_executable": str(tmp_path / "git.exe"),
            "work_root": str(tmp_path / "incidents"), "agent_home": str(tmp_path / "home"),
            "timeout_seconds": 5400}


def request(tmp_path):
    event = {"event_id": "agent:" + "a" * 24, "type": "AGENT_REQUEST", "robot": "V20_SHALLOW",
             "incident_id": "a" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {"observed_at": NOW.isoformat()}}
    root = tmp_path / "requests"
    mon.enqueue_agent_requests(root, [event])
    return root / (event["incident_id"] + ".json")


def valid_pr_view(url, **updates):
    value = {"url": url, "state": "OPEN", "isDraft": True,
             "headRefName": "agent/" + "a" * 24 + "-fix", "headRefOid": "1" * 40,
             "headRepositoryOwner": {"login": "engineering"},
             "headRepository": {"name": "fork", "nameWithOwner": "engineering/fork"},
             "baseRefName": "main", "baseRefOid": "2" * 40}
    value.update(updates)
    return value


def valid_pr_api(url, **updates):
    value = {"html_url": url, "state": "open", "draft": True,
             "base": {"ref": "main", "repo": {"full_name": worker.UPSTREAM}},
             "head": {"ref": "agent/" + "a" * 24 + "-fix", "sha": "1" * 40,
                      "repo": {"full_name": "engineering/fork"}}}
    value.update(updates)
    return value


def test_policy_and_prompt_require_fork_and_full_engineering_flow(tmp_path):
    value = policy(tmp_path)
    assert worker.load_policy(mon_write(tmp_path / "policy.json", value), enforce_paths=False) == value
    prompt = worker.build_prompt(value, worker.validate_request(request(tmp_path)))
    assert "offline tests" in prompt
    assert "self-review" in prompt
    assert "Windows CI" in prompt
    assert "Draft PR" in prompt
    assert "Never merge" in prompt
    assert "FAULT_FINAM" in prompt
    assert "--agent-file" not in prompt


def mon_write(path, value):
    mon.atomic_json(path, value)
    return path


def test_github_barrier_requires_upstream_read_only_and_fork_write(tmp_path):
    value = policy(tmp_path)
    endpoints = {}
    def fake(endpoint, incident):
        if endpoint.endswith(worker.UPSTREAM):
            return {"permissions": {"pull": True, "push": False, "maintain": False, "admin": False}}
        return {"permissions": {"pull": True, "push": True, "maintain": False, "admin": False}}
    original = worker.github_json
    original_git = worker.verify_git_identity
    worker.github_json = lambda policy, incident, endpoint, name: fake(endpoint, incident)
    worker.verify_git_identity = lambda *args: True
    try:
        assert worker.verify_github_barrier(value, tmp_path) == {"upstream_push": False, "fork_push": True, "git_credentials_bound": True}
        worker.github_json = lambda *args: {"permissions": {"pull": True, "push": True}}
        with pytest.raises(ValueError, match="GITHUB_BARRIER_INVALID"):
            worker.verify_github_barrier(value, tmp_path)
    finally:
        worker.github_json = original
        worker.verify_git_identity = original_git


def test_stale_kimi_phase_fails_closed_but_readonly_phase_recovers(tmp_path):
    root = tmp_path / "requests"
    root.mkdir()
    running = mon.agent_request({"incident_id": "a" * 24, "at": NOW.isoformat(), "robot": "V20_SHALLOW",
                                 "kind": "FAULT", "code": "FAULT_FINAM", "evidence": {}})
    running.update(status="RUNNING", phase="KIMI_STARTED")
    mon.atomic_json(root / ("a" * 24 + ".json"), running)
    readonly = dict(running, request_id="b" * 24, phase="GITHUB_VERIFY")
    mon.atomic_json(root / ("b" * 24 + ".json"), readonly)
    recovered = worker.recover_stale(root)
    assert set(recovered) == {"a" * 24, "b" * 24}
    assert json.loads((root / ("a" * 24 + ".json")).read_text())["status"] == "FAILED"
    assert json.loads((root / ("b" * 24 + ".json")).read_text())["status"] == "QUEUED"


def test_worker_completes_pr_only_after_view_and_ci(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "scrub_environment", lambda *args: None)
    monkeypatch.setattr(worker, "prepare_incident", lambda policy, incident, request_id: dict(policy, appcontainer=policy["appcontainer"] + "." + request_id))
    outputs = []
    url = "https://github.com/" + worker.UPSTREAM + "/pull/123"
    def fake(policy, incident, executable, arguments, timeout, name):
        outputs.append(name)
        if name == "github-upstream":
            return {"code": 0, "stdout": b'{"permissions":{"pull":true,"push":false,"maintain":false,"admin":false}}', "stderr": b""}
        if name == "github-fork":
            return {"code": 0, "stdout": b'{"permissions":{"pull":true,"push":true,"maintain":false,"admin":false}}', "stderr": b""}
        if name == "git-identity":
            return {"code": 0, "stdout": b"credential.https://github.com.helper !gh auth git-credential\ncredential.helper", "stderr": b""}
        if name == "kimi":
            return {"code": 0, "stdout": ("Done " + url).encode(), "stderr": b""}
        if name == "pr-view":
            assert "baseRepository" not in arguments[-1]
            assert "baseRefOid" in arguments[-1] and "headRefOid" in arguments[-1]
            return {"code": 0, "stdout": json.dumps(valid_pr_view(url)).encode(), "stderr": b""}
        if name == "pr-checks":
            return {"code": 0, "stdout": b"all checks pass", "stderr": b""}
        if name == "pr-ci-checks":
            assert arguments[1].endswith("/commits/" + "1" * 40 + "/check-runs?per_page=100")
            runs = [{"name": "Windows CI", "id": 1, "head_sha": "1" * 40,
                     "status": "completed", "conclusion": "success"}]
            return {"code": 0, "stdout": json.dumps([{"check_runs": runs}]).encode(), "stderr": b""}
        if name == "pr-api":
            return {"code": 0, "stdout": json.dumps(valid_pr_api(url)).encode(), "stderr": b""}
        raise AssertionError(name)
    monkeypatch.setattr(worker, "sandbox_command", fake)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result == {"result": "COMPLETED", "request_id": "a" * 24, "failure": None,
                      "pr_url": url, "pr_verified": True}
    assert outputs == ["github-upstream", "github-fork", "git-identity", "kimi", "pr-view", "pr-checks", "pr-ci-checks", "pr-api"]
    document = json.loads(request(tmp_path).read_text()) if request(tmp_path).exists() else None


def test_worker_no_fix_is_explicit_and_needs_no_pr(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "scrub_environment", lambda *args: None)
    monkeypatch.setattr(worker, "prepare_incident", lambda policy, incident, request_id: dict(policy, appcontainer=policy["appcontainer"] + "." + request_id))
    def fake(policy, incident, executable, arguments, timeout, name):
        if name == "github-upstream":
            return {"code": 0, "stdout": b'{"permissions":{"pull":true,"push":false,"maintain":false,"admin":false}}', "stderr": b""}
        if name == "github-fork":
            return {"code": 0, "stdout": b'{"permissions":{"push":true}}', "stderr": b""}
        if name == "git-identity":
            return {"code": 0, "stdout": b"credential.https://github.com.helper !gh auth git-credential\ncredential.helper", "stderr": b""}
        if name == "kimi":
            return {"code": 0, "stdout": b"NO_FIX_REQUIRED: transient self-recovered", "stderr": b""}
        raise AssertionError("PR verification must not run")
    monkeypatch.setattr(worker, "sandbox_command", fake)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result["result"] == "COMPLETED" and result["pr_url"] is None


def test_worker_kimi_failure_does_not_create_or_verify_pr(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "scrub_environment", lambda *args: None)
    monkeypatch.setattr(worker, "prepare_incident", lambda policy, incident, request_id: dict(policy, appcontainer=policy["appcontainer"] + "." + request_id))
    def fake(policy, incident, executable, arguments, timeout, name):
        if name == "github-upstream":
            return {"code": 0, "stdout": b'{"permissions":{"pull":true,"push":false,"maintain":false,"admin":false}}', "stderr": b""}
        if name == "github-fork":
            return {"code": 0, "stdout": b'{"permissions":{"push":true}}', "stderr": b""}
        if name == "git-identity":
            return {"code": 0, "stdout": b"credential.https://github.com.helper !gh auth git-credential\ncredential.helper", "stderr": b""}
        if name == "kimi":
            return {"code": 1, "stdout": b"failed", "stderr": b""}
        raise AssertionError("PR verification must not run")
    monkeypatch.setattr(worker, "sandbox_command", fake)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result["result"] == "FAILED" and result["failure"] == "KIMI_EXIT_1"


def test_pr_identity_mismatch_is_rejected_before_ci(tmp_path, monkeypatch):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/999"
    def fake(policy, incident, executable, arguments, timeout, name):
        assert name == "pr-view"
        return {"code": 0, "stdout": json.dumps(valid_pr_view(
            url, headRepositoryOwner={"login": "someone-else"})).encode(), "stderr": b""}
    monkeypatch.setattr(worker, "sandbox_command", fake)
    with pytest.raises(ValueError, match="PR_IDENTITY_MISMATCH"):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows NTFS junction required")
def test_prepare_incident_rejects_junction_before_any_grant(tmp_path):
    work = tmp_path / "incidents"
    work.mkdir()
    real = tmp_path / "real"
    real.mkdir()
    junction = work / ("a" * 24)
    subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(real)],
                   check=True, capture_output=True)
    with pytest.raises(ValueError, match="ENGINEERING_INCIDENT_REPARSE"):
        worker.prepare_incident(policy(tmp_path), junction, "a" * 24)


def test_pr_base_branch_mismatch_is_rejected(tmp_path, monkeypatch):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/1000"
    def fake(policy, incident, executable, arguments, timeout, name):
        assert name == "pr-view"
        return {"code": 0, "stdout": json.dumps(valid_pr_view(
            url, baseRefName="feature")).encode(), "stderr": b""}
    monkeypatch.setattr(worker, "sandbox_command", fake)
    with pytest.raises(ValueError, match="PR_IDENTITY_MISMATCH"):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


@pytest.mark.parametrize("scenario, expected", [
    ("BASE_REPO", "PR_IDENTITY_MISMATCH"),
    ("STALE_HEAD", "PR_CI_NOT_PASS"),
    ("PENDING", "PR_CI_NOT_PASS"),
    ("NO_RUNS", "PR_CI_NOT_PASS"),
])
def test_pr_rest_identity_and_exact_head_ci_are_enforced(tmp_path, monkeypatch, scenario, expected):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/1001"
    def fake(policy, incident, executable, arguments, timeout, name):
        if name == "pr-view":
            assert "baseRepository" not in arguments
            return {"code": 0, "stdout": json.dumps(valid_pr_view(url)).encode(), "stderr": b""}
        if name == "pr-checks":
            return {"code": 0, "stdout": b"reported checks pass", "stderr": b""}
        if name == "pr-ci-checks":
            if scenario == "NO_RUNS":
                runs = []
            else:
                runs = [{"name": "Windows CI", "id": 1,
                         "head_sha": "2" * 40 if scenario == "STALE_HEAD" else "1" * 40,
                         "status": "in_progress" if scenario == "PENDING" else "completed",
                         "conclusion": None if scenario == "PENDING" else "success"}]
            return {"code": 0, "stdout": json.dumps([{"check_runs": runs}]).encode(), "stderr": b""}
        if name == "pr-api":
            assert scenario == "BASE_REPO"
            document = valid_pr_api(url)
            document["base"]["repo"]["full_name"] = "someone-else/repository"
            return {"code": 0, "stdout": json.dumps(document).encode(), "stderr": b""}
        raise AssertionError(name)
    monkeypatch.setattr(worker, "sandbox_command", fake)
    with pytest.raises(ValueError, match=expected):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


def test_prepare_incident_valid_path_invokes_icacls_without_name_error(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "package_sid", lambda profile: "S-1-15-2-1-2-3-4")
    calls = []
    class Result:
        returncode = 0
    monkeypatch.setattr(worker.subprocess, "run", lambda *args, **kwargs: calls.append(args) or Result())
    incident = tmp_path / "incidents" / ("a" * 24)
    incident.mkdir(parents=True)
    value = worker.prepare_incident(policy(tmp_path), incident, "a" * 24)
    assert value["appcontainer"].endswith("a" * 24)
    assert calls


def test_git_identity_accepts_real_config_output_and_rejects_manager(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "sandbox_command", lambda *args: {
        "code": 0, "stdout": b"credential.https://github.com.helper !gh auth git-credential\ncredential.helper", "stderr": b""})
    assert worker.verify_git_identity(policy(tmp_path), tmp_path) is True
    monkeypatch.setattr(worker, "sandbox_command", lambda *args: {
        "code": 0, "stdout": b"credential.helper=manager", "stderr": b""})
    with pytest.raises(ValueError, match="GIT_CREDENTIAL_BINDING_INVALID"):
        worker.verify_git_identity(policy(tmp_path), tmp_path)


def test_scrubbed_git_config_passes_real_git_identity_guard(tmp_path):
    panel = Path(__file__).parents[1]
    script = (
        "import shutil,subprocess,sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0,{str(panel)!r})\n"
        "from autonomous import engineering_agent as worker\n"
        "root=Path(sys.argv[1])\n"
        "policy={'agent_home':str(root/'home'),'kimi_executable':str(root/'kimi.exe')}\n"
        "(root/'home').mkdir()\n"
        "worker.scrub_environment(policy,root/'incident')\n"
        "policy['git_executable']=shutil.which('git')\n"
        "def run(policy,incident,executable,arguments,timeout,name):\n"
        "    result=subprocess.run([executable,*arguments],capture_output=True,timeout=timeout)\n"
        "    return {'code':result.returncode,'stdout':result.stdout,'stderr':result.stderr}\n"
        "worker.sandbox_command=run\n"
        "print(worker.verify_git_identity(policy,root/'incident'))\n"
    )
    result = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(tmp_path)],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "True"


def test_cancel_pending_marks_queued_request_cancelled(tmp_path):
    request_path = request(tmp_path)
    pending = request_path.parent / "cancel-pending"
    pending.mkdir()
    mon.atomic_json(pending / request_path.name,
                    {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                     "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    worker.apply_cancel_pending(request_path.parent)
    assert json.loads(request_path.read_text())["status"] == "CANCELLED"
    assert not (pending / request_path.name).exists()


@pytest.mark.parametrize("late", [False, True])
def test_cancel_pending_covers_kimi_and_terminal_write(tmp_path, monkeypatch, late):
    monkeypatch.setattr(worker, "scrub_environment", lambda *args: None)
    monkeypatch.setattr(worker, "prepare_incident", lambda policy, incident, request_id: dict(policy, appcontainer=policy["appcontainer"] + "." + request_id))
    def mark(root):
        pending = root / "cancel-pending"
        pending.mkdir(exist_ok=True)
        mon.atomic_json(pending / ("a" * 24 + ".json"),
                        {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                         "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    def fake(policy, incident, executable, arguments, timeout, name):
        if name == "github-upstream":
            return {"code": 0, "stdout": b'{"permissions":{"pull":true,"push":false,"maintain":false,"admin":false}}', "stderr": b""}
        if name == "github-fork":
            return {"code": 0, "stdout": b'{"permissions":{"push":true}}', "stderr": b""}
        if name == "git-identity":
            return {"code": 0, "stdout": b"credential.https://github.com.helper !gh auth git-credential\ncredential.helper", "stderr": b""}
        if name == "kimi":
            if not late:
                mark(incident.parent.parent / "requests")
            return {"code": 0, "stdout": b"NO_FIX_REQUIRED: recovered", "stderr": b""}
        raise AssertionError("recovered incident must not publish or verify a PR")
    monkeypatch.setattr(worker, "sandbox_command", fake)
    if late:
        original_atomic = worker.atomic_json
        def mark_before_terminal(path, value):
            if value.get("status") == "COMPLETED":
                mark(path.parent)
            original_atomic(path, value)
        monkeypatch.setattr(worker, "atomic_json", mark_before_terminal)
    request_path = request(tmp_path)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "CANCELLED"
    assert result["failure"] == "CANCELLED_BY_RECOVERY"
    assert result["pr_verified"] is False
    assert mon.read_json(request_path)["status"] == "CANCELLED"


def test_cancel_after_selection_prevents_kimi_launch(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "scrub_environment", lambda *args: None)
    monkeypatch.setattr(worker, "prepare_incident", lambda policy, incident, request_id: dict(policy, appcontainer=policy["appcontainer"] + "." + request_id))
    request_path = request(tmp_path)
    calls = []
    def cancel_before_launch(policy, incident):
        calls.append("github-verified")
        assert mon.cancel_agent_request(request_path.parent, "a" * 24) == "BUSY"
        assert mon.read_json(request_path)["status"] == "RUNNING"
        return {"upstream_push": False, "fork_push": True, "git_credentials_bound": True}
    monkeypatch.setattr(worker, "verify_github_barrier", cancel_before_launch)
    def forbidden(*args):
        raise AssertionError("cancelled incident must not launch Kimi")
    monkeypatch.setattr(worker, "sandbox_command", forbidden)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "CANCELLED"
    assert result["failure"] == "CANCELLED_BY_RECOVERY"
    assert calls == ["github-verified"]
    document = mon.read_json(request_path)
    assert document["status"] == "CANCELLED"
    assert document["phase"] == "GITHUB_VERIFY"
    assert not (request_path.parent / "cancel-pending" / request_path.name).exists()
