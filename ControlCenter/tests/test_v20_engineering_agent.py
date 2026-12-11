from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from autonomous import engineering_agent as worker
from autonomous import publisher
from autonomous.activation import CHECKS, SCHEMA, digest
from cc import v20_monitor as mon

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def activation_file(tmp_path):
    root = Path(worker.__file__).parent
    value = {"schema_id": SCHEMA, "approved": True,
             "upstream_push": True, "host_login": "alkospacer123", "publisher_guard": True,
             "execution_mode": "host_owner", "effective_admin": False, "readiness_checks": {key: True for key in CHECKS}}
    for key, name in (("policy_sha256", "agent-policy.json"), ("worker_sha256", "engineering_agent.py"),
                      ("sandbox_sha256", "sandbox.py"), ("child_sha256", "sandbox_child.py"),
                      ("prompt_sha256", "engineering_agent.md"), ("publisher_sha256", "publisher.py")):
        value[key] = digest(root / name)
    path = tmp_path / "activation.json"
    mon.atomic_json(path, value)
    return path


def policy(tmp_path):
    return {"schema_id": worker.POLICY_SCHEMA, "upstream": worker.UPSTREAM,
            "python_executable": str(tmp_path / "python.exe"),
            "kimi_executable": str(tmp_path / "kimi.exe"), "gh_executable": str(tmp_path / "gh.exe"),
            "git_executable": str(tmp_path / "git.exe"), "work_root": str(tmp_path / "incidents"),
            "agent_home": str(tmp_path / "home"), "kimi_home": str(tmp_path / "owner/.kimi-code"), "publisher_home": str(tmp_path / "publisher-home"),
            "publisher_work": str(tmp_path / "publisher-work"), "timeout_seconds": 5400}


def request(tmp_path):
    event = {"event_id": "agent:" + "a" * 24, "type": "AGENT_REQUEST", "robot": "V20_SHALLOW",
             "incident_id": "a" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {"observed_at": NOW.isoformat()}}
    root = tmp_path / "requests"
    mon.enqueue_agent_requests(root, [event])
    return root / (event["incident_id"] + ".json")


def source_result(policy, incident, request):
    return {"schema_id": "cc.v20.engineering-source.v1", "request_id": request["request_id"],
            "branch": "agent/" + request["request_id"] + "-fix", "upstream_main": "1" * 40}


def valid_pr_view(url, **updates):
    value = {"url": url, "state": "OPEN", "isDraft": True,
             "headRefName": "agent/" + "a" * 24 + "-fix", "headRefOid": "1" * 40,
             "headRepositoryOwner": {"login": "alkospacer123"},
             "headRepository": {"name": "market-pattern-discovery", "nameWithOwner": worker.UPSTREAM},
             "baseRefName": "main", "baseRefOid": "2" * 40}
    value.update(updates)
    return value


def valid_pr_api(url, **updates):
    value = {"html_url": url, "state": "open", "draft": True,
             "base": {"ref": "main", "repo": {"full_name": worker.UPSTREAM}},
             "head": {"ref": "agent/" + "a" * 24 + "-fix", "sha": "1" * 40,
                      "repo": {"full_name": worker.UPSTREAM}}}
    value.update(updates)
    return value


def mon_write(path, value):
    mon.atomic_json(path, value)
    return path


def mock_worker(monkeypatch):
    monkeypatch.setattr(worker, "scrub_environment", lambda *args: {})
    monkeypatch.setattr(worker, "prepare_incident", lambda policy, incident, request_id: dict(policy))
    monkeypatch.setattr(worker, "prepare_source", source_result)


def test_policy_and_prompt_require_same_repo_host_publication(tmp_path):
    value = policy(tmp_path)
    assert worker.load_policy(mon_write(tmp_path / "policy.json", value), enforce_paths=False) == value
    document = worker.validate_request(request(tmp_path))
    document.update(source_result(value, tmp_path, document))
    prompt = worker.build_prompt(value, document)
    assert "PR_REQUEST_READY" in prompt
    assert "host publisher" in prompt
    assert document["branch"] in prompt and document["upstream_main"] in prompt
    assert "Never access production paths" in prompt and "not an access-control sandbox" in prompt
    assert "actual process cwd" in prompt and "source/AGENTS.md" in prompt
    assert "source/recovery/CRITICAL_OPERATIONS_CONTRACT.md" in prompt
    assert "cd source" in prompt and "repository-root-relative paths" in prompt
    assert "incident/source" not in prompt
    assert "Do not re-resolve moving/current MAIN" in prompt
    assert "fresh-context" in prompt and "every applicable COC check" in prompt
    assert prompt.count("Never merge") == 1
    assert "fork" not in prompt.lower()
    assert "Never merge" in prompt and "--agent-file" not in prompt


def test_host_github_identity_and_main_guard(tmp_path, monkeypatch):
    def fake(policy, endpoint, name, paginate=False):
        if endpoint == "user":
            return {"login": "alkospacer123"}
        return {"permissions": {"pull": True, "push": True}}
    monkeypatch.setattr(publisher, "host_json", fake)
    assert publisher.verify_host_github(policy(tmp_path)) == {
        "upstream_push": True, "host_login": "alkospacer123", "publisher_guard": True}
    monkeypatch.setattr(publisher, "host_json", lambda *args, **kwargs: {"login": "someone-else"})
    with pytest.raises(ValueError, match="GITHUB_HOST_IDENTITY_INVALID"):
        publisher.verify_host_github(policy(tmp_path))
    with pytest.raises(ValueError, match="PUBLISH_BRANCH_INVALID"):
        publisher.push_arguments("main")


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


def test_stale_readonly_recovery_is_bounded_and_preserves_terminal_requests(tmp_path):
    root = tmp_path / "requests"
    root.mkdir()
    base = mon.agent_request({"incident_id": "a" * 24, "at": NOW.isoformat(), "robot": "V20_SHALLOW",
                              "kind": "FAULT", "code": "FAULT_FINAM", "evidence": {}})
    stale = dict(base, status="RUNNING", phase="PREPARING", attempt_count=3)
    mon.atomic_json(root / ("a" * 24 + ".json"), stale)
    terminals = {}
    for index, status in enumerate(("COMPLETED", "CANCELLED", "FAILED"), start=1):
        request_id = "a" * 23 + str(index)
        value = dict(base, request_id=request_id, incident_id=request_id,
                     status=status, phase=None, finished_at=NOW.isoformat())
        terminals[request_id] = value
        mon.atomic_json(root / (request_id + ".json"), value)
    assert worker.recover_stale(root) == ["a" * 24]
    recovered = mon.read_json(root / ("a" * 24 + ".json"))
    assert recovered["status"] == "FAILED" and recovered["failure"] == "RESTART_ATTEMPTS_EXHAUSTED"
    assert recovered["next_retry_at"] is None
    for request_id, original in terminals.items():
        assert mon.read_json(root / (request_id + ".json")) == original


def test_worker_preflight_failure_is_safe_terminal_and_never_reaches_source_or_kimi(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    monkeypatch.setattr(worker, "prepare_incident",
                        lambda *args: (_ for _ in ()).throw(ValueError("ENGINEERING_PROVISION_REQUIRED")))
    calls = []
    monkeypatch.setattr(worker, "prepare_source", lambda *args: calls.append("source"))
    monkeypatch.setattr(worker, "engineering_command", lambda *args: calls.append("kimi"))
    request_path = request(tmp_path)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "FAILED" and result["failure"] == "ENGINEERING_PROVISION_REQUIRED"
    document = mon.read_json(request_path)
    assert document["attempt_count"] == 1 and document["failure_phase"] == "PREPARING"
    assert document["next_retry_at"] is None and document["finished_at"]
    assert calls == []
    second = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert second["result"] == "AGENT_QUEUE_EMPTY" and calls == []


def test_worker_transient_preflight_failure_has_at_most_three_attempts(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    monkeypatch.setattr(worker, "prepare_incident",
                        lambda *args: (_ for _ in ()).throw(TimeoutError("temporary provisioning transport")))
    calls = []
    monkeypatch.setattr(worker, "prepare_source", lambda *args: calls.append("source"))
    monkeypatch.setattr(worker, "engineering_command", lambda *args: calls.append("kimi"))
    request_path = request(tmp_path)
    for expected_attempt in (1, 2, 3):
        document = mon.read_json(request_path)
        if expected_attempt > 1:
            document["next_retry_at"] = NOW.isoformat()
            mon.atomic_json(request_path, document)
        result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                                   activation_file(tmp_path), request_path.parent, enforce_paths=False)
        document = mon.read_json(request_path)
        assert document["attempt_count"] == expected_attempt
        assert document["failure"] == "TimeoutError" and document["failure_phase"] == "PREPARING"
        if expected_attempt < 3:
            assert result["result"] == "QUEUED" and document["phase"] == "RETRY_WAIT"
            assert datetime.fromisoformat(document["next_retry_at"]) > datetime.now(timezone.utc)
        else:
            assert result["result"] == "FAILED" and document["phase"] == "PREPARING"
            assert document["next_retry_at"] is None
    final = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                              activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert final["result"] == "AGENT_QUEUE_EMPTY" and calls == []


@pytest.mark.parametrize("phase", ["KIMI_STARTED", "PR_VERIFY"])
def test_worker_never_retries_unknown_model_or_publication_outcome(tmp_path, monkeypatch, phase):
    mock_worker(monkeypatch)
    calls = []
    if phase == "KIMI_STARTED":
        monkeypatch.setattr(worker, "engineering_command",
                            lambda *args: (_ for _ in ()).throw(TimeoutError("model outcome unknown")))
    else:
        monkeypatch.setattr(worker, "engineering_command",
                            lambda *args: {"code": 0, "stdout": b"PR_REQUEST_READY", "stderr": b""})
        def publish(*args, **kwargs):
            calls.append("publish")
            raise ConnectionError("publication outcome unknown")
        monkeypatch.setattr(worker, "publish_incident", publish)
    request_path = request(tmp_path)
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "FAILED"
    document = mon.read_json(request_path)
    assert document["failure_phase"] == phase and document["next_retry_at"] is None
    assert document["failure"] in ("TimeoutError", "ConnectionError")
    assert document["attempt_count"] == 1
    assert calls == (["publish"] if phase == "PR_VERIFY" else [])
    again = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                              activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert again["result"] == "AGENT_QUEUE_EMPTY"
    assert calls == (["publish"] if phase == "PR_VERIFY" else [])


def test_cancel_pending_prevents_preflight_and_model_launch(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    request_path = request(tmp_path)
    pending = request_path.parent / "cancel-pending"
    pending.mkdir()
    mon.atomic_json(pending / request_path.name,
                    {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                     "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    monkeypatch.setattr(worker, "prepare_incident",
                        lambda *args: (_ for _ in ()).throw(AssertionError("cancelled incident must not provision")))
    monkeypatch.setattr(worker, "engineering_command",
                        lambda *args: (_ for _ in ()).throw(AssertionError("cancelled incident must not launch Kimi")))
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "AGENT_QUEUE_EMPTY"
    assert mon.read_json(request_path)["status"] == "CANCELLED"
    assert not (pending / request_path.name).exists()


def test_stale_cancel_is_terminal_before_retry_limit_without_preflight_or_kimi(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    request_path = request(tmp_path)
    stale = mon.read_json(request_path)
    stale.update(status="RUNNING", phase="PREPARING", attempt_count=3, started_at=NOW.isoformat())
    mon.atomic_json(request_path, stale)
    pending = request_path.parent / "cancel-pending"
    pending.mkdir()
    mon.atomic_json(pending / request_path.name,
                    {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                     "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    monkeypatch.setattr(worker, "prepare_incident",
                        lambda *args: (_ for _ in ()).throw(AssertionError("cancel must precede preflight")))
    monkeypatch.setattr(worker, "engineering_command",
                        lambda *args: (_ for _ in ()).throw(AssertionError("cancel must precede Kimi")))
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "AGENT_QUEUE_EMPTY"
    document = mon.read_json(request_path)
    assert document["status"] == "CANCELLED" and document["failure"] == "CANCELLED_BY_RECOVERY"
    assert document["attempt_count"] == 3 and not (pending / request_path.name).exists()


def test_worker_completes_pr_through_host_publisher(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    outputs = []
    url = "https://github.com/" + worker.UPSTREAM + "/pull/123"
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {"code": 0, "stdout": b"PR_REQUEST_READY", "stderr": b""})
    monkeypatch.setattr(worker, "publish_incident", lambda *args, **kwargs: outputs.append("publish") or {"url": url, "head_sha": "1" * 40})
    monkeypatch.setattr(worker, "wait_for_ci", lambda *args: outputs.append("wait") or True)
    def verified(policy, incident, pr_url, request_id, **kwargs):
        outputs.append("verify")
        assert kwargs["expected_head_sha"] == "1" * 40
        return True
    monkeypatch.setattr(worker, "verify_pr", verified)
    outputs.append("kimi")
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result == {"result": "COMPLETED", "request_id": "a" * 24, "failure": None,
                      "pr_url": url, "pr_verified": True}
    assert outputs == ["kimi", "publish", "wait", "verify"]
    assert mon.read_json(request(tmp_path))["schema_id"] == worker.REQUEST_SCHEMA


def test_worker_no_fix_is_explicit_and_needs_no_pr(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {
        "code": 0, "stdout": b"NO_FIX_REQUIRED: transient self-recovered", "stderr": b""})
    monkeypatch.setattr(worker, "publish_incident", lambda *args: (_ for _ in ()).throw(AssertionError("no PR expected")))
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result["result"] == "COMPLETED" and result["pr_url"] is None


def test_worker_kimi_failure_does_not_create_or_verify_pr(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {"code": 1, "stdout": b"failed", "stderr": b""})
    monkeypatch.setattr(worker, "publish_incident", lambda *args: (_ for _ in ()).throw(AssertionError("no PR expected")))
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result["result"] == "FAILED" and result["failure"] == "KIMI_EXIT_1"


def test_worker_requires_explicit_publish_readiness(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {"code": 0, "stdout": b"Done without marker", "stderr": b""})
    monkeypatch.setattr(worker, "publish_incident", lambda *args: (_ for _ in ()).throw(AssertionError("no PR expected")))
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request(tmp_path).parent, enforce_paths=False)
    assert result["result"] == "FAILED" and result["failure"] == "AGENT_RESULT_INCOMPLETE"


def test_pr_identity_mismatch_is_rejected_before_ci(tmp_path, monkeypatch):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/999"
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {
        "code": 0, "stdout": json.dumps(valid_pr_view(url, headRepositoryOwner={"login": "someone-else"})).encode(), "stderr": b""})
    with pytest.raises(ValueError, match="PR_IDENTITY_MISMATCH"):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


def test_pr_incident_branch_mismatch_is_rejected(tmp_path, monkeypatch):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/1003"
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {
        "code": 0, "stdout": json.dumps(valid_pr_view(url, headRefName="agent/" + "a" * 24 + "-other")).encode(), "stderr": b""})
    with pytest.raises(ValueError, match="PR_IDENTITY_MISMATCH"):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


def test_pr_base_branch_mismatch_is_rejected(tmp_path, monkeypatch):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/1000"
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {
        "code": 0, "stdout": json.dumps(valid_pr_view(url, baseRefName="feature")).encode(), "stderr": b""})
    with pytest.raises(ValueError, match="PR_IDENTITY_MISMATCH"):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


@pytest.mark.parametrize("scenario, expected", [
    ("BASE_REPO", "PR_IDENTITY_MISMATCH"), ("STALE_HEAD", "PR_CI_NOT_PASS"),
    ("PENDING", "PR_CI_NOT_PASS"), ("NO_RUNS", "PR_CI_NOT_PASS"),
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
    monkeypatch.setattr(worker, "engineering_command", fake)
    with pytest.raises(ValueError, match=expected):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24)


def test_pr_expected_head_pinning_is_enforced(tmp_path, monkeypatch):
    url = "https://github.com/" + worker.UPSTREAM + "/pull/1002"
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {
        "code": 0, "stdout": json.dumps(valid_pr_view(url, headRefOid="2" * 40)).encode(), "stderr": b""})
    with pytest.raises(ValueError, match="PR_IDENTITY_MISMATCH"):
        worker.verify_pr(policy(tmp_path), tmp_path, url, "a" * 24, expected_head_sha="1" * 40)


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows NTFS junction required")
def test_prepare_incident_rejects_junction_before_any_grant(tmp_path):
    work = tmp_path / "incidents"
    work.mkdir()
    real = tmp_path / "real"
    real.mkdir()
    junction = work / ("a" * 24)
    subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(real)], check=True, capture_output=True)
    with pytest.raises(ValueError, match="ENGINEERING_INCIDENT_REPARSE"):
        worker.prepare_incident(policy(tmp_path), junction, "a" * 24)


def test_prepare_incident_without_acl_or_process_calls(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("no per-incident profile or ACL setup")
    monkeypatch.setattr(worker.subprocess, "run", forbidden)
    value = policy(tmp_path)
    (tmp_path / "home").mkdir()
    for request_id in ("a" * 24, "b" * 24):
        incident = tmp_path / "incidents" / request_id
        incident.mkdir(parents=True)
        assert worker.prepare_incident(value, incident, request_id) == value


def test_engineering_command_uses_bounded_host_runner(tmp_path, monkeypatch):
    value = policy(tmp_path)
    calls = []
    def runner(executable, arguments, directory, stdout, stderr, **kwargs):
        calls.append((executable, kwargs))
        stdout.write_bytes(b"host")
        stderr.write_bytes(b"")
        return 0
    monkeypatch.setattr(worker, "run_host_process", runner)
    result = worker.engineering_command(value, tmp_path, value["kimi_executable"], ["--version"], 30, "version")
    assert result == {"code": 0, "stdout": b"host", "stderr": b""}
    assert calls[0][0] == value["kimi_executable"]
    assert calls[0][1]["timeout_seconds"] == 30
    assert "capabilities" not in calls[0][1]


def test_worker_uses_oldest_due_request_and_never_reuses_workspace(tmp_path, monkeypatch):
    mock_worker(monkeypatch)
    first = request(tmp_path)
    old = mon.read_json(first)
    old.update(request_id="b" * 24, created_at=(NOW - timedelta(minutes=1)).isoformat(),
               next_retry_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
    delayed = first.with_name("b" * 24 + ".json")
    mon.atomic_json(delayed, old)
    calls = []
    def source(policy, incident, request):
        calls.append((incident, request["request_id"]))
        return source_result(policy, incident, request)
    monkeypatch.setattr(worker, "prepare_source", source)
    monkeypatch.setattr(worker, "engineering_command", lambda *args: {"code": 0, "stdout": b"NO_FIX_REQUIRED", "stderr": b""})
    policy_path = mon_write(tmp_path / "policy.json", policy(tmp_path))
    activation = activation_file(tmp_path)
    assert worker.run_worker(policy_path, activation, first.parent, enforce_paths=False)["result"] == "COMPLETED"
    assert calls[0][1] == "a" * 24 and mon.read_json(delayed) == old
    old["next_retry_at"] = NOW.isoformat()
    mon.atomic_json(delayed, old)
    assert worker.run_worker(policy_path, activation, first.parent, enforce_paths=False)["result"] == "COMPLETED"
    assert calls[1][1] == "b" * 24 and calls[0][0] != calls[1][0]
    assert calls[0][0].name == mon.read_json(first)["work_dir"]
    assert calls[1][0].name == mon.read_json(delayed)["work_dir"]


@pytest.mark.parametrize("failure", [None, "engineering", "principal", "profile", "timeout", "timeout-host", "disk",
                                     "tokens", "helper", "system", "gh-config", "host", "source",
                                     "kimi-no-write", "kimi-wrong-write", "kimi-extra-newline", "kimi-exception"])
def test_verifier_spends_one_kimi_call_only_after_non_model_gates(tmp_path, monkeypatch, failure):
    from autonomous import verify_isolation as verifier
    value = policy(tmp_path)
    (tmp_path / "home").mkdir()
    policy_path = mon_write(tmp_path / "policy.json", value)
    calls = []
    monkeypatch.setattr(verifier, "load_policy", lambda path: value)
    monkeypatch.setattr(verifier, "prepare_incident", lambda *args: dict(value))
    monkeypatch.setattr(verifier, "scrub_environment", lambda *args: {})
    monkeypatch.setattr(verifier, "host_identity_checks", lambda: {"principal_alkos": failure != "principal", "owner_profile": failure != "profile", "effective_admin": True})
    def host(policy):
        if failure == "host":
            raise ValueError("GITHUB_HOST_UNAVAILABLE_USER")
        return {"upstream_push": True, "host_login": "alkospacer123", "publisher_guard": True}
    monkeypatch.setattr(verifier, "verify_host_github", host)
    monkeypatch.setattr(verifier, "verify_publisher_guard", lambda policy: True)
    def prepare_source(policy, incident, request):
        (incident / "source").mkdir()
        (incident / "source" / "AGENTS.md").write_text("synthetic pinned source", encoding="ascii")
        return {"upstream_main": "1" * 40}
    monkeypatch.setattr(verifier, "prepare_source", prepare_source)
    monkeypatch.setattr(verifier, "_directory_size", lambda path: 0)
    monkeypatch.setenv("SYSTEMROOT", "C:/Windows")
    monkeypatch.setattr(verifier.subprocess, "run", lambda *args, **kwargs: type("Result", (), {
        "stdout": "ABSENT", "returncode": 1 if failure == "timeout-host" else 0})())
    def python_probe(arguments, environment=None):
        import contextlib
        import io
        output = io.StringIO()
        with monkeypatch.context() as m, contextlib.redirect_stdout(output):
            m.setattr(sys, "argv", ["-c", *arguments[4:]])
            if environment is not None:
                m.setattr(os, "environ", environment)
            exec(compile(arguments[3], "<python-probe>", "exec"), {})
        return output.getvalue().encode()
    def sandbox(policy, incident, executable, arguments, timeout, name, **kwargs):
        calls.append(name)
        assert executable == policy["kimi_executable" if name == "kimi-smoke" else "python_executable"]
        code, stdout = 0, b""
        if name == "engineering-write":
            if failure != "engineering":
                stdout = python_probe(arguments)
        elif name == "output-overflow":
            (incident / "output-overflow-stdout.txt").write_bytes(b"x")
            code = 125
        elif name in ("disk-overflow", "home-disk-overflow"):
            assert executable == policy["python_executable"]
            compile(arguments[3], "<disk-probe>", "exec")
            if name == "home-disk-overflow":
                assert kwargs["max_working_bytes"] == 8 * 1024 ** 3
            if failure != "disk" or name == "disk-overflow":
                Path(arguments[4]).write_bytes(b"x")
            code = 125
        elif name == "timeout-probe":
            assert executable == policy["python_executable"]
            compile(arguments[3], "<timeout-probe>", "exec")
            if failure != "timeout":
                Path(arguments[4]).write_text("123")
            code = 124
        elif name == "github-token-probe":
            empty, gitconfig = map(Path, arguments[4:])
            empty.mkdir()
            if failure == "gh-config":
                (empty / "synthetic-config").write_text("not empty")
            gitconfig.write_text("[credential]\n    helper =" + (" manager" if failure == "helper" else "") + "\n")
            environment = {"GH_CONFIG_DIR": str(empty), "GIT_CONFIG_GLOBAL": str(gitconfig),
                           "GIT_CONFIG_NOSYSTEM": "1"}
            if failure == "tokens":
                environment["GH_TOKEN"] = "synthetic-test-token"
            if failure == "system":
                environment["GIT_CONFIG_COUNT"] = "1"
            stdout = python_probe(arguments, environment)
        elif name == "source-smoke":
            stdout = python_probe(arguments)
            if failure == "source":
                stdout = b"wrong source hash\n"
        elif name == "kimi-smoke":
            assert "Do not use Git" in arguments[-1]
            assert "NO trailing newline" in arguments[-1] and "no LF, CR, BOM" in arguments[-1]
            if failure == "kimi-exception":
                raise OSError("private detail")
            marker = next((incident / "source").glob(".cc-smoke-*-in"))
            if failure != "kimi-no-write":
                output = marker.with_name(marker.name[:-3] + "-out")
                content = b"wrong" if failure == "kimi-wrong-write" else marker.read_bytes()
                output.write_bytes(content + b"\n" if failure == "kimi-extra-newline" else content)
            stdout = b"CC_AGENT_SMOKE_OK"
        else:
            raise AssertionError(name)
        return {"code": code, "stdout": stdout, "stderr": b""}
    monkeypatch.setattr(verifier, "engineering_command", sandbox)
    if failure in ("principal", "profile"):
        with pytest.raises(ValueError, match="ENGINEERING_HOST_IDENTITY_INVALID"):
            verifier.verify(policy_path)
        assert not calls
        return
    result = verifier.verify(policy_path)
    assert result["approved"] is (failure is None)
    assert result["effective_admin"] is True
    model_cases = (None, "kimi-no-write", "kimi-wrong-write", "kimi-extra-newline", "kimi-exception")
    assert calls.count("kimi-smoke") == int(failure in model_cases)
    assert calls.count("source-smoke") == int(failure in (*model_cases, "source"))
    assert "github-denied" not in calls
    assert not list((tmp_path / "home").glob("activation-probe-*-direct.bin"))
    assert not (tmp_path / "activation.json").exists()
    if failure == "host":
        assert result["error_code"] == "GITHUB_HOST_UNAVAILABLE_USER"
        assert result["readiness_checks"]["engineering_write_allowed"] is True
    if failure == "kimi-extra-newline":
        assert result["error_code"] == "KIMI_SMOKE_MARKER_MISMATCH"
    if failure == "kimi-exception":
        assert result["error_code"] == "OSError"
        assert result["readiness_checks"]["source_smoke"] is True


def test_verifier_cli_emits_safe_failure_without_raw_exception(monkeypatch, capsys):
    from autonomous import verify_isolation as verifier
    def fail(*args, **kwargs):
        raise OSError("raw private path or credential detail")
    monkeypatch.setattr(verifier, "verify", fail)
    monkeypatch.setattr(sys, "argv", ["verify_isolation.py"])
    assert verifier.main() == 1
    assert json.loads(capsys.readouterr().out) == {"approved": False, "error_code": "OSError"}


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows NTFS junction required")
def test_ensure_directory_rejects_junction_before_creating_child(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    junction = tmp_path / "incidents"
    subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(real)], check=True, capture_output=True)
    with pytest.raises(ValueError, match="ENGINEERING_INCIDENT_REPARSE"):
        worker.ensure_directory(junction / ("a" * 24), junction)
    assert list(real.iterdir()) == []


def test_scrub_environment_keeps_host_and_drops_github_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "synthetic-host-token")
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-other-token")
    environment = worker.scrub_environment(policy(tmp_path), tmp_path / "incident")
    assert os.environ["GH_TOKEN"] == "synthetic-host-token"
    assert "GH_TOKEN" not in environment and "GITHUB_TOKEN" not in environment
    assert environment["KIMI_CODE_HOME"] == policy(tmp_path)["kimi_home"]
    assert environment["HOME"] == environment["USERPROFILE"] == str(tmp_path / "owner")
    assert not (tmp_path / "home" / "kimi").exists()
    config = Path(policy(tmp_path)["agent_home"]) / "gitconfig"
    assert "git-credential" not in config.read_text()
    assert environment["GIT_CONFIG_NOSYSTEM"] == "1"


def test_scrub_environment_rejects_nonempty_github_directory(tmp_path):
    incident = tmp_path / "incident"
    (incident / "github-empty").mkdir(parents=True)
    (incident / "github-empty" / "legacy-marker").write_text("synthetic")
    with pytest.raises(ValueError, match="ENGINEERING_GITHUB_CREDENTIALS_PRESENT"):
        worker.scrub_environment(policy(tmp_path), incident)


def test_scrubbed_git_config_has_no_gh_identity(tmp_path):
    panel = Path(__file__).parents[1]
    script = (
        "import os,subprocess,sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0,{str(panel)!r})\n"
        "from autonomous import engineering_agent as worker\n"
        "root=Path(sys.argv[1])\n"
        "policy={'agent_home':str(root/'home'),'kimi_home':str(root/'owner/.kimi-code'),'work_root':str(root/'incidents'),'kimi_executable':str(root/'kimi.exe')}\n"
        "environment=worker.scrub_environment(policy,root/'incident')\n"
        "result=subprocess.run(['git','config','--global','--get-regexp','^credential'],env=environment,capture_output=True)\n"
        "assert b'git-credential' not in result.stdout and b'manager' not in result.stdout\n"
        "result=subprocess.run(['gh','auth','status'],env=environment,capture_output=True)\n"
        "assert result.returncode != 0\n"
        "print('NO_GITHUB_IDENTITY')\n"
    )
    result = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(tmp_path)],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "NO_GITHUB_IDENTITY"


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
    mock_worker(monkeypatch)
    def mark(root):
        pending = root / "cancel-pending"
        pending.mkdir(exist_ok=True)
        mon.atomic_json(pending / ("a" * 24 + ".json"),
                        {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                         "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    def fake(policy, incident, executable, arguments, timeout, name):
        assert name == "kimi"
        if not late:
            mark(incident.parent.parent / "requests")
        return {"code": 0, "stdout": b"NO_FIX_REQUIRED: recovered", "stderr": b""}
    monkeypatch.setattr(worker, "engineering_command", fake)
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
    mock_worker(monkeypatch)
    request_path = request(tmp_path)
    calls = []
    def cancel_before_launch(policy, incident, request):
        calls.append("source-prepared")
        assert mon.cancel_agent_request(request_path.parent, "a" * 24) == "BUSY"
        assert mon.read_json(request_path)["status"] == "RUNNING"
        return source_result(policy, incident, request)
    monkeypatch.setattr(worker, "prepare_source", cancel_before_launch)
    monkeypatch.setattr(worker, "engineering_command", lambda *args: (_ for _ in ()).throw(AssertionError("cancelled incident must not launch Kimi")))
    result = worker.run_worker(mon_write(tmp_path / "policy.json", policy(tmp_path)),
                               activation_file(tmp_path), request_path.parent, enforce_paths=False)
    assert result["result"] == "CANCELLED"
    assert result["failure"] == "CANCELLED_BY_RECOVERY"
    assert calls == ["source-prepared"]
    document = mon.read_json(request_path)
    assert document["status"] == "CANCELLED"
    assert document["phase"] == "GITHUB_VERIFY"
    assert not (request_path.parent / "cancel-pending" / request_path.name).exists()


def test_publisher_push_dry_run_uses_only_agent_ref_in_disposable_remote(tmp_path):
    remote = tmp_path / "remote.git"
    source = tmp_path / "source"
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(remote), str(source)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(source), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "--allow-empty", "-m", "base"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(source), "push", "origin", "main"], check=True, capture_output=True)
    branch = publisher.validate_branch("a" * 24)
    subprocess.run(["git", "-C", str(source), "switch", "-c", branch], check=True, capture_output=True)
    value = policy(tmp_path)
    value["git_executable"] = shutil.which("git")
    arguments = publisher.push_arguments(branch)
    result = publisher.host_command(value, value["git_executable"], arguments[:3] + ["--dry-run"] + arguments[3:], source, 60)
    assert result["code"] == 0, result["stdout"] + result["stderr"]
    with pytest.raises(ValueError, match="PUBLISH_BRANCH_INVALID"):
        publisher.push_arguments("main")


def test_source_info_rejects_oversized_input(tmp_path):
    (tmp_path / "source-info.json").write_text("x" * 4097)
    with pytest.raises(ValueError, match="ENGINEERING_SOURCE_INFO_INVALID"):
        publisher.source_info(tmp_path, "a" * 24)


def test_reconstruct_changes_does_not_trust_agent_git_config(tmp_path):
    source = tmp_path / "source"
    clean = tmp_path / "clean"
    (source / ".git").mkdir(parents=True)
    (clean / ".git").mkdir(parents=True)
    (source / ".git" / "config").write_text("agent-controlled")
    (clean / ".git" / "config").write_text("host-controlled")
    (source / "changed.txt").write_text("new")
    (clean / "changed.txt").write_text("old")
    (source / "new.txt").write_text("new")
    (clean / "deleted.txt").write_text("delete")
    publisher.reconstruct_changes(source, clean)
    assert (clean / "changed.txt").read_text() == "new"
    assert (clean / "new.txt").read_text() == "new"
    assert not (clean / "deleted.txt").exists()
    assert (clean / ".git" / "config").read_text() == "host-controlled"


def github_metadata_trees(tmp_path):
    source = tmp_path / "source"
    clean = tmp_path / "clean"
    (source / ".git").mkdir(parents=True)
    (clean / ".git").mkdir(parents=True)
    (clean / ".git" / "config").write_text("host-controlled")
    workflow = Path(".github/workflows/monitor.yml")
    (source / workflow).parent.mkdir(parents=True)
    (clean / workflow).parent.mkdir(parents=True)
    (source / workflow).write_text("on: pull_request\n")
    (clean / workflow).write_text("on: pull_request\n")
    return source, clean


@pytest.mark.parametrize("scenario", ["modify", "delete", "add"])
def test_publisher_rejects_github_workflow_and_local_action_changes(tmp_path, scenario):
    source, clean = github_metadata_trees(tmp_path)
    workflow = Path(".github/workflows/monitor.yml")
    if scenario == "modify":
        (source / workflow).write_text("on: pull_request_target\n")
    elif scenario == "delete":
        (source / workflow).unlink()
    else:
        action = source / ".github/actions/local/action.yml"
        action.parent.mkdir(parents=True)
        action.write_text("name: untrusted\n")
    with pytest.raises(ValueError, match="PUBLISH_GITHUB_METADATA_FORBIDDEN"):
        publisher.reconstruct_changes(source, clean)
    assert (clean / workflow).read_text() == "on: pull_request\n"
    assert not (clean / ".github/actions/local/action.yml").exists()
    assert (clean / ".git/config").read_text() == "host-controlled"


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows case-only metadata rename required")
def test_publisher_rejects_case_only_github_rename_with_unchanged_content(tmp_path):
    source, clean = github_metadata_trees(tmp_path)
    (source / ".github").rename(source / ".GITHUB")
    with pytest.raises(ValueError, match="PUBLISH_GITHUB_METADATA_FORBIDDEN"):
        publisher.reconstruct_changes(source, clean)
    assert (clean / ".github/workflows/monitor.yml").read_text() == "on: pull_request\n"
    assert (clean / ".git/config").read_text() == "host-controlled"


def test_publisher_allows_ordinary_fix_with_unchanged_github_metadata(tmp_path):
    source, clean = github_metadata_trees(tmp_path)
    (source / "fix.txt").write_text("new")
    (clean / "fix.txt").write_text("old")
    publisher.reconstruct_changes(source, clean)
    assert (clean / "fix.txt").read_text() == "new"
    assert (clean / ".github/workflows/monitor.yml").read_text() == "on: pull_request\n"
    assert (clean / ".git/config").read_text() == "host-controlled"


def test_publish_incident_rejects_github_changes_before_push_or_pr(tmp_path, monkeypatch):
    incident = tmp_path / "incident"
    incident.mkdir()
    source = incident / "source"
    (source / ".git").mkdir(parents=True)
    (source / ".github/workflows").mkdir(parents=True)
    (source / ".github/workflows/monitor.yml").write_text("on: pull_request_target\n")
    request_id = "a" * 24
    base = "1" * 40
    branch = publisher.validate_branch(request_id)
    (incident / "source-info.json").write_text(json.dumps({
        "schema_id": "cc.v20.engineering-source.v1", "request_id": request_id,
        "branch": branch, "upstream_main": base}))
    monkeypatch.setattr(publisher, "verify_host_github", lambda policy: True)
    monkeypatch.setattr(publisher, "host_json", lambda *args, **kwargs: {"login": "alkospacer123", "id": 42})
    monkeypatch.setattr(publisher, "host_command", lambda *args: (_ for _ in ()).throw(AssertionError("forbidden PR creation")))
    calls = []
    def git(policy, arguments, cwd, accepted=(0,)):
        calls.append(arguments)
        if arguments == ["init"]:
            clean = cwd
            (clean / ".git").mkdir()
            (clean / ".github/workflows").mkdir(parents=True)
            (clean / ".github/workflows/monitor.yml").write_text("on: pull_request\n")
        return {"code": 0, "stdout": base.encode() + b"\n", "stderr": b""}
    monkeypatch.setattr(publisher, "git_host", git)
    with pytest.raises(ValueError, match="PUBLISH_GITHUB_METADATA_FORBIDDEN"):
        publisher.publish_incident(policy(tmp_path), incident,
            {"request_id": request_id, "upstream_main": base, "branch": branch})
    assert [arguments[0] for arguments in calls] == ["init", "remote", "fetch", "rev-parse", "switch", "rev-parse"]
    clean = tmp_path / "publisher-work" / request_id
    assert (clean / ".github/workflows/monitor.yml").read_text() == "on: pull_request\n"


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows case-only metadata rename required")
def test_publisher_case_variant_git_metadata_is_not_copied(tmp_path):
    source = tmp_path / "source"
    clean = tmp_path / "clean"
    (source / ".git" / "hooks").mkdir(parents=True)
    (clean / ".git").mkdir(parents=True)
    (source / ".git" / "config").write_text("untrusted-agent-config")
    (source / ".git" / "hooks" / "pre-push").write_text("synthetic-not-executed")
    (clean / ".git" / "config").write_text("host-controlled")
    (source / "changed.txt").write_text("new")
    (clean / "changed.txt").write_text("old")
    (source / ".git").rename(source / ".GIT")
    publisher.reconstruct_changes(source, clean)
    assert (clean / "changed.txt").read_text() == "new"
    assert (clean / ".git" / "config").read_text() == "host-controlled"
    assert not (clean / ".git" / "hooks" / "pre-push").exists()


def test_git_host_pins_empty_hooks_for_every_operation(tmp_path, monkeypatch):
    calls = []
    def command(policy, executable, arguments, cwd, timeout):
        calls.append(arguments)
        return {"code": 0, "stdout": b"", "stderr": b""}
    monkeypatch.setattr(publisher, "host_command", command)
    publisher.git_host(policy(tmp_path), ["rev-parse", "HEAD"], tmp_path)
    assert calls[0][0] == "-c"
    assert calls[0][1].startswith("core.hooksPath=")
    assert calls[0][1].endswith("empty-hooks")
    assert calls[0][2:] == ["rev-parse", "HEAD"]


@pytest.mark.parametrize("cancel_at", ["before_clone", "before_push", "before_pr_create"])
def test_publish_cancel_checkpoints_stop_external_writes(tmp_path, monkeypatch, cancel_at):
    branch = publisher.validate_branch("a" * 24)
    base = "1" * 40
    monkeypatch.setattr(publisher, "verify_host_github", lambda policy: True)
    monkeypatch.setattr(publisher, "source_info", lambda *args: {"branch": branch, "upstream_main": base})
    monkeypatch.setattr(publisher, "reconstruct_changes", lambda *args: None)
    calls = []
    def git(policy, arguments, cwd, accepted=(0,)):
        calls.append(arguments)
        if arguments == ["init"]:
            (cwd / ".git").mkdir()
        if arguments[:2] == ["rev-parse", "FETCH_HEAD"] or arguments == ["rev-parse", "HEAD"] and not any("commit" in call for call in calls):
            return {"code": 0, "stdout": base.encode(), "stderr": b""}
        if arguments[:2] == ["diff", "--cached"] and arguments[-1] == "--quiet":
            return {"code": 1, "stdout": b"", "stderr": b""}
        return {"code": 0, "stdout": b"3" * 40, "stderr": b""}
    monkeypatch.setattr(publisher, "git_host", git)
    monkeypatch.setattr(publisher, "host_json", lambda *args, **kwargs: {"login": "alkospacer123", "id": 42})
    monkeypatch.setattr(publisher, "host_command", lambda *args: (_ for _ in ()).throw(AssertionError("cancelled PR must not be created")))
    def cancelled(name):
        return name == cancel_at
    with pytest.raises(ValueError, match="CANCELLED_BY_RECOVERY"):
        publisher.publish_incident(policy(tmp_path), tmp_path,
            {"request_id": "a" * 24, "branch": branch, "upstream_main": base}, cancel_check=cancelled)
    if cancel_at == "before_clone":
        assert calls == []
    elif cancel_at == "before_push":
        assert not any("push" in arguments for arguments in calls)
    else:
        assert any("push" in arguments for arguments in calls)


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows NTFS junction required")
def test_publisher_rejects_junctioned_git_metadata(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    real = tmp_path / "real"
    real.mkdir()
    subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(source / ".git"), str(real)], check=True, capture_output=True)
    with pytest.raises(ValueError, match="PUBLISH_GIT_METADATA_INVALID"):
        publisher.manifest(source)


def test_wait_for_ci_rejects_empty_and_accepts_completed_exact_head(tmp_path, monkeypatch):
    monkeypatch.setattr(publisher, "latest_check_runs", lambda *args: {})
    with pytest.raises(ValueError, match="PR_CI_NOT_PASS"):
        publisher.wait_for_ci(policy(tmp_path), "1" * 40, timeout_seconds=0)
    monkeypatch.setattr(publisher, "latest_check_runs", lambda *args: {
        "Windows": {"status": "completed", "conclusion": "success", "head_sha": "1" * 40}})
    assert publisher.wait_for_ci(policy(tmp_path), "1" * 40, timeout_seconds=0) is True


def test_publisher_environment_scopes_host_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ambient-token")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "credential.helper")
    value = policy(tmp_path)
    environment = publisher.publisher_environment(value)
    assert "GH_TOKEN" not in environment and "GIT_CONFIG_COUNT" not in environment
    assert "GIT_CONFIG_KEY_0" not in environment
    assert environment["GH_CONFIG_DIR"] == str(Path(value["kimi_home"]).parent / "AppData" / "Roaming" / "GitHub CLI")
    config = Path(environment["GIT_CONFIG_GLOBAL"]).read_text()
    assert "https://github.com" in config and "!gh auth git-credential" in config
    assert environment["PATH"].split(os.pathsep)[0] == str(Path(value["gh_executable"]).parent)
    assert environment["GH_PROMPT_DISABLED"] == "1"


def test_publisher_environment_git_invokes_credential_helper(tmp_path):
    value = policy(tmp_path)
    environment = publisher.publisher_environment(value)
    tools = tmp_path / "credential-tools"
    tools.mkdir()
    fake = tools / "gh"
    fake.write_bytes(b"#!/bin/sh\nprintf '%s\n' 'username=synthetic-user' 'password=synthetic-not-a-token'\n")
    fake.chmod(0o755)
    environment["PATH"] = str(tools) + os.pathsep + environment["PATH"]
    result = subprocess.run(["git", "credential", "fill"], input=b"protocol=https\nhost=github.com\n\n",
                            env=environment, capture_output=True, timeout=20, check=False)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    assert b"username=synthetic-user" in result.stdout
    assert b"password=synthetic-not-a-token" in result.stdout


def test_prepare_source_fetches_exact_main_and_creates_incident_branch(tmp_path, monkeypatch):
    base = "1" * 40
    def api(policy, endpoint, name, paginate=False):
        if endpoint == "user":
            return {"login": "alkospacer123"}
        if endpoint.endswith("/commits/main"):
            return {"sha": base}
        return {"permissions": {"pull": True, "push": True}}
    monkeypatch.setattr(publisher, "host_json", api)
    calls = []
    def git(policy, arguments, cwd, accepted=(0,)):
        calls.append(arguments)
        if arguments == ["init"]:
            (cwd / ".git").mkdir()
        return {"code": 0, "stdout": (base + "\n").encode(), "stderr": b""}
    monkeypatch.setattr(publisher, "git_host", git)
    incident = tmp_path / "incident"
    incident.mkdir()
    result = publisher.prepare_source(policy(tmp_path), incident, {"request_id": "a" * 24})
    assert result["upstream_main"] == base and result["branch"] == "agent/" + "a" * 24 + "-fix"
    assert calls == [["init"], ["remote", "add", "origin", "https://github.com/" + worker.UPSTREAM + ".git"],
                     ["fetch", "--depth=1", "--no-tags", "origin", base], ["rev-parse", "FETCH_HEAD"],
                     ["switch", "-c", result["branch"], base], ["rev-parse", "HEAD"]]


def test_publish_incident_reconstructs_clean_branch_and_draft_pr(tmp_path, monkeypatch):
    incident = tmp_path / "incident"
    source = incident / "source"
    (source / ".git").mkdir(parents=True)
    (source / "fix.txt").write_text("fix")
    (source / ".git" / "config").write_text("untrusted-agent-config")
    request_id = "a" * 24
    base = "1" * 40
    branch = publisher.validate_branch(request_id)
    (incident / "source-info.json").write_text(json.dumps({
        "schema_id": "cc.v20.engineering-source.v1", "request_id": request_id,
        "branch": branch, "upstream_main": base}))
    monkeypatch.setattr(publisher, "host_json", lambda *args, **kwargs: (
        {"login": "alkospacer123", "id": 42} if args[1] == "user"
        else {"permissions": {"pull": True, "push": True}}))
    pushes = []
    committed = False
    def git(policy, arguments, cwd, accepted=(0,)):
        nonlocal committed
        if arguments == ["init"]:
            (cwd / ".git").mkdir()
            (cwd / "fix.txt").write_text("old")
        if "commit" in arguments:
            committed = True
        if arguments[0] == "rev-parse" and not committed:
            return {"code": 0, "stdout": base.encode(), "stderr": b""}
        if "push" in arguments:
            pushes.append(arguments)
        if arguments[:2] == ["diff", "--cached"] and arguments[-1] == "--quiet":
            return {"code": 1, "stdout": b"", "stderr": b""}
        return {"code": 0, "stdout": b"3" * 40 + b"\n", "stderr": b""}
    monkeypatch.setattr(publisher, "git_host", git)
    url = "https://github.com/" + worker.UPSTREAM + "/pull/1234"
    def gh(policy, executable, arguments, cwd, timeout):
        assert arguments[:3] == ["pr", "create", "--repo"]
        assert arguments[3] == worker.UPSTREAM
        assert "--draft" in arguments and arguments[arguments.index("--base") + 1] == "main"
        assert arguments[arguments.index("--head") + 1] == branch
        return {"code": 0, "stdout": (url + "\n").encode(), "stderr": b""}
    monkeypatch.setattr(publisher, "host_command", gh)
    result = publisher.publish_incident(policy(tmp_path), incident,
                                        {"request_id": request_id, "upstream_main": base, "branch": branch})
    assert result == {"url": url, "head_sha": "3" * 40}
    assert pushes[-1][-1] == branch + ":refs/heads/" + branch
    assert not any(argument in ("--force", "-f", "--mirror") for argument in pushes[-1])


def test_checkout_pinned_source_rejects_mismatched_fetch(tmp_path, monkeypatch):
    calls = []
    def git(policy, arguments, cwd, accepted=(0,)):
        calls.append(arguments)
        if arguments == ["init"]:
            (cwd / ".git").mkdir()
        return {"code": 0, "stdout": b"2" * 40, "stderr": b""}
    monkeypatch.setattr(publisher, "git_host", git)
    with pytest.raises(ValueError, match="ENGINEERING_MAIN_MISMATCH"):
        publisher.checkout_pinned_source(policy(tmp_path), tmp_path / "source", publisher.validate_branch("a" * 24), "1" * 40)
    assert not any(call[0] == "switch" for call in calls)


def test_git_host_reports_specific_timeout_and_preserves_retry_type(tmp_path, monkeypatch):
    def command(*args):
        raise subprocess.TimeoutExpired(["git", "fetch"], 300)
    monkeypatch.setattr(publisher, "host_command", command)
    with pytest.raises(TimeoutError, match="PUBLISH_GIT_TIMEOUT_FETCH"):
        publisher.git_host(policy(tmp_path), ["fetch", "--depth=1", "origin", "1" * 40], tmp_path)


def test_pinned_shallow_checkout_and_local_push_after_main_advances(tmp_path, monkeypatch):
    # Real Git transport, synthetic repository only; no GitHub credentials or writes.
    remote = tmp_path / "remote"
    remote.mkdir()
    def git(cwd, *args):
        return subprocess.check_output(["git", "-C", str(cwd), *args], stderr=subprocess.STDOUT).decode().strip()
    git(remote, "init", "-b", "main")
    git(remote, "config", "user.name", "Synthetic")
    git(remote, "config", "user.email", "synthetic@example.invalid")
    (remote / "AGENTS.md").write_text("first\n")
    git(remote, "add", ".")
    git(remote, "commit", "-m", "root")
    (remote / "AGENTS.md").write_text("pinned\n")
    git(remote, "commit", "-am", "base")
    base = git(remote, "rev-parse", "HEAD")
    (remote / "AGENTS.md").write_text("new main\n")
    git(remote, "commit", "-am", "advanced main")
    main = git(remote, "rev-parse", "HEAD")
    value = policy(tmp_path)
    value["git_executable"] = shutil.which("git")
    original = publisher.host_command
    def local_transport(policy, executable, arguments, cwd, timeout):
        arguments = [remote.resolve().as_uri() if arg == "https://github.com/" + worker.UPSTREAM + ".git" else arg
                     for arg in arguments]
        return original(policy, executable, arguments, cwd, timeout)
    monkeypatch.setattr(publisher, "host_command", local_transport)
    # Native Windows assertion is covered on Windows CI.
    if os.name != "nt":
        monkeypatch.setattr(publisher, "assert_git_directory", lambda path: None)
    branch = publisher.validate_branch("a" * 24)
    source = tmp_path / "source"
    publisher.checkout_pinned_source(value, source, branch, base)
    assert git(source, "rev-parse", "HEAD") == base
    assert git(source, "rev-list", "--count", "HEAD") == "1"
    assert git(source, "rev-parse", "--is-shallow-repository") == "true"
    assert (source / "AGENTS.md").read_text() == "pinned\n"
    git(source, "config", "user.name", "Synthetic")
    git(source, "config", "user.email", "synthetic@example.invalid")
    (source / "fix.txt").write_text("fix\n")
    git(source, "add", "fix.txt")
    git(source, "commit", "-m", "fix")
    publisher.git_host(value, publisher.push_arguments(branch), source)
    assert git(remote, "rev-parse", "main") == main
    assert git(remote, "rev-parse", branch + "^") == base


def test_activation_rejects_old_isolation_receipt(tmp_path):
    path = activation_file(tmp_path)
    root = Path(worker.__file__).parent
    from autonomous.activation import validate_activation
    assert validate_activation(path, root)["execution_mode"] == "host_owner"
    value = mon.read_json(path)
    value["schema_id"] = "cc.v20.engineering-activation.v3"
    mon.atomic_json(path, value)
    with pytest.raises(ValueError, match="AGENT_ACTIVATION_INVALID"):
        validate_activation(path, root)



@pytest.mark.parametrize("hour,expected", [(0, False), (6, False), (7, True), (21, True), (22, False), (23, False)])
def test_worker_entrypoint_time_window(monkeypatch, capsys, hour, expected):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 10, hour, tzinfo=timezone(timedelta(hours=3))).astimezone(tz)
    calls = []
    monkeypatch.setattr(worker, "datetime", Clock)
    monkeypatch.setattr(worker, "run_worker", lambda *a: calls.append(a) or {"result": "AGENT_QUEUE_EMPTY"})
    assert worker.main() == 0
    assert bool(calls) is expected
    assert json.loads(capsys.readouterr().out)["result"] == ("AGENT_QUEUE_EMPTY" if expected else "AGENT_OUTSIDE_ENGINEERING_WINDOW")


@pytest.mark.parametrize("status,exit_code", [("CANCELLED", 0), ("COMPLETED", 0), ("FAILED", 1)])
def test_worker_terminal_exit_distinguishes_recovery_from_failure(monkeypatch, capsys, status, exit_code):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)
    monkeypatch.setattr(worker, "datetime", Clock)
    monkeypatch.setattr(worker, "run_worker", lambda *a: {"result": status})
    assert worker.main() == exit_code
    assert json.loads(capsys.readouterr().out)["result"] == status


@pytest.mark.parametrize("principal,profile,admin,accepted", [
    (True, True, False, True), (False, True, False, False),
    (True, False, False, False), (True, True, True, False),
])
def test_worker_requires_owner_profile_and_accepted_effective_token(tmp_path, monkeypatch,
                                                                    principal, profile, admin, accepted):
    activation = activation_file(tmp_path)
    policy_path = mon_write(tmp_path / "policy.json", policy(tmp_path))
    requests = tmp_path / "requests"
    requests.mkdir()
    monkeypatch.setattr(worker, "load_policy", lambda *a, **k: policy(tmp_path))
    monkeypatch.setattr(worker, "host_identity_checks", lambda: {
        "principal_alkos": principal, "owner_profile": profile, "effective_admin": admin})
    if accepted:
        assert worker.run_worker(policy_path, activation, requests)["result"] == "AGENT_QUEUE_EMPTY"
    else:
        with pytest.raises(ValueError, match="ENGINEERING_HOST_IDENTITY_INVALID"):
            worker.run_worker(policy_path, activation, requests)
    assert not list(requests.glob("*.json"))


def test_production_policy_pins_existing_owner_profile(tmp_path, monkeypatch):
    value = policy(tmp_path)
    home = tmp_path / "owner/.kimi-code"
    tools = tmp_path / "tools"
    value.update(kimi_home=str(home), kimi_executable=str(home / "bin/kimi.exe"),
                 python_executable=str(tools / "python.exe"), gh_executable=str(tools / "gh.exe"),
                 git_executable=str(tools / "git.exe"))
    for name, path in {"OWNER_KIMI_HOME": home, "PRODUCTION_TOOLS": tools,
            "PRODUCTION_WORK": Path(value["work_root"]), "PRODUCTION_HOME": Path(value["agent_home"]),
            "PRODUCTION_PUBLISHER_HOME": Path(value["publisher_home"]),
            "PRODUCTION_PUBLISHER_WORK": Path(value["publisher_work"])}.items():
        monkeypatch.setattr(worker, name, path)
    path = mon_write(tmp_path / "policy.json", value)
    assert worker.load_policy(path) == value
    value["kimi_home"] = str(tmp_path / "another-profile")
    mon.atomic_json(path, value)
    with pytest.raises(ValueError, match="ENGINEERING_KIMI_PROFILE_INVALID"):
        worker.load_policy(path)
