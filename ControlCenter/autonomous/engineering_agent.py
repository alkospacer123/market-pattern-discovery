"""One-shot durable queue worker for the AppContainer engineering agent."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

AUTONOMOUS_ROOT = Path(__file__).resolve().parent
if str(AUTONOMOUS_ROOT) not in sys.path:
    sys.path.insert(0, str(AUTONOMOUS_ROOT))

from activation import validate_activation
from sandbox import run_appcontainer, package_sid
from contextlib import contextmanager
from publisher import host_command, prepare_source, publish_incident, wait_for_ci

POLICY_SCHEMA = "cc.v20.engineering-policy.v2"
REQUEST_SCHEMA = "cc.v20.engineering-request.v1"
UPSTREAM = "alkospacer123/market-pattern-discovery"
PRODUCTION_TOOLS = Path("C:/Control Center/agent-tools")
PRODUCTION_WORK = Path("C:/Control Center/data/engineering/incidents")
PRODUCTION_HOME = Path("C:/Control Center/data/engineering/home")
PRODUCTION_PUBLISHER_HOME = Path("C:/Control Center/data/engineering/publisher-home")
PRODUCTION_PUBLISHER_WORK = Path("C:/Control Center/data/engineering/publisher-work")


@contextmanager
def file_gate(path):
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.name == "nt":
            import msvcrt
            if os.fstat(descriptor).st_size == 0:
                os.write(descriptor, b"\0")
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
        else:
            import fcntl
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
        yield True
    finally:
        if os.name == "nt":
            import msvcrt
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        else:
            import fcntl
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


@contextmanager
def cancel_gate(requests_root):
    deadline = time.monotonic() + 5
    while True:
        with file_gate(Path(requests_root) / "cancel.lock") as acquired:
            if acquired:
                yield True
                return
            if time.monotonic() >= deadline:
                yield False
                return
            time.sleep(0.02)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path, maximum=131072):
    raw = Path(path).read_bytes()
    if not 0 < len(raw) <= maximum:
        raise ValueError("ENGINEERING_JSON_SIZE")
    return json.loads(raw)


def atomic_json(path, value):
    path = Path(path)
    data = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")
    temporary = path.with_name(path.name + ".tmp-" + str(os.getpid()))
    try:
        with temporary.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_policy(path, *, enforce_paths=True):
    value = read_json(path, 16384)
    fields = {"schema_id", "upstream", "appcontainer",
              "python_executable", "kimi_executable", "gh_executable", "git_executable", "work_root",
              "agent_home", "publisher_home", "publisher_work", "timeout_seconds"}
    if type(value) is not dict or set(value) != fields or value["schema_id"] != POLICY_SCHEMA:
        raise ValueError("ENGINEERING_POLICY_INVALID")
    if (value["upstream"] != UPSTREAM
            or not re.fullmatch(r"[-_. A-Za-z0-9]{1,64}", value["appcontainer"])
            or type(value["timeout_seconds"]) is not int
            or not 300 <= value["timeout_seconds"] <= 7200):
        raise ValueError("ENGINEERING_POLICY_INVALID")
    if enforce_paths:
        for key in ("python_executable", "kimi_executable", "gh_executable", "git_executable"):
            path = Path(value[key])
            if not path.is_absolute() or PRODUCTION_TOOLS not in path.parents or path.is_symlink():
                raise ValueError("ENGINEERING_TOOL_PATH_INVALID")
        if (Path(value["work_root"]) != PRODUCTION_WORK
                or Path(value["agent_home"]) != PRODUCTION_HOME
                or Path(value["publisher_home"]) != PRODUCTION_PUBLISHER_HOME
                or Path(value["publisher_work"]) != PRODUCTION_PUBLISHER_WORK):
            raise ValueError("ENGINEERING_WORK_PATH_INVALID")
    return value


def validate_request(path):
    value = read_json(path)
    fields = {"schema_id", "status", "request_id", "created_at", "robot", "kind", "code",
              "evidence", "cancelled_at"}
    if (type(value) is not dict or not fields <= set(value)
            or value["schema_id"] != REQUEST_SCHEMA or value["status"] != "QUEUED"
            or not re.fullmatch(r"[a-f0-9]{24}", value["request_id"])
            or Path(path).stem != value["request_id"]
            or type(value["evidence"]) is not dict
            or type(value["robot"]) is not str or not re.fullmatch(r"[A-Z0-9_]{2,32}", value["robot"])
            or type(value["kind"]) is not str or not re.fullmatch(r"[A-Z0-9_]{2,32}", value["kind"])
            or type(value["code"]) is not str or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,99}", value["code"])):
        raise ValueError("ENGINEERING_REQUEST_INVALID")
    return value


def scrub_environment(policy, incident):
    home = Path(policy["agent_home"])
    home.mkdir(parents=True, exist_ok=True)
    temporary = incident / "temp"
    temporary.mkdir(parents=True, exist_ok=True)
    git_config = home / "gitconfig"
    git_config.write_text('[credential]\n    helper =\n', encoding="ascii")
    github_home = incident / "github-empty"
    github_home.mkdir(parents=True, exist_ok=True)
    if any(github_home.iterdir()):
        raise ValueError("ENGINEERING_GITHUB_CREDENTIALS_PRESENT")
    systemroot = os.environ.get("SYSTEMROOT", os.environ.get("SystemRoot", r"C:\Windows"))
    production = PRODUCTION_TOOLS in Path(policy["kimi_executable"]).parents
    git_root = PRODUCTION_TOOLS / "git" if production else Path(r"C:\Program Files\Git")
    gh_root = PRODUCTION_TOOLS / "gh" if production else Path(r"C:\Program Files\GitHub CLI")
    tools = PRODUCTION_TOOLS if production else Path(policy["kimi_executable"]).parent
    path = [str(Path(systemroot) / "System32"), str(Path(systemroot) / "System32" / "WindowsPowerShell" / "v1.0"),
            str(git_root / "cmd"), str(git_root / "bin"), str(gh_root), str(tools)]
    environment = {"SYSTEMROOT": systemroot,
        "WINDIR": systemroot, "SYSTEMDRIVE": systemroot[0:2], "OS": "Windows_NT",
        "PATH": ";".join(path), "HOME": str(home), "USERPROFILE": str(home),
        "APPDATA": str(home / "roaming"), "LOCALAPPDATA": str(home / "local"),
        "KIMI_CODE_HOME": str(home / "kimi"), "GH_CONFIG_DIR": str(github_home),
        "TEMP": str(temporary), "TMP": str(temporary), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": str(git_config), "GIT_TERMINAL_PROMPT": "0",
        "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1",
        "TERM": "dumb", "KIMI_DISABLE_CRON": "1"}
    for key in ("roaming", "local", "kimi"):
        (home / key).mkdir(parents=True, exist_ok=True)
    return environment


def assert_no_reparse(path, boundary):
    path, boundary = Path(path), Path(boundary)
    if boundary != path and boundary not in path.parents:
        raise ValueError("ENGINEERING_INCIDENT_OUTSIDE_WORK_ROOT")
    current = path
    while True:
        info = os.lstat(current)
        if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & 0x400:
            raise ValueError("ENGINEERING_INCIDENT_REPARSE")
        if current == boundary:
            return
        current = current.parent


class ProvisionError(ValueError):
    def __init__(self, target, return_code):
        super().__init__("ENGINEERING_ACL_GRANT_FAILED")
        self.target = target
        self.return_code = return_code


def incident_profile(policy, request_id):
    profile = policy["appcontainer"] + "." + request_id
    if len(profile) > 64:
        raise ValueError("ENGINEERING_PROFILE_NAME_INVALID")
    return profile


def incident_acl_targets(policy, incident):
    return (("INCIDENT", Path(incident), "F"),
            ("AGENT_HOME", Path(policy["agent_home"]), "F"),
            ("TOOLS", Path(policy["kimi_executable"]).parents[1], "RX"),
            ("AUTONOMOUS", Path(__file__).parent, "RX"))


def provision_incident(policy, incident, request_id):
    incident = ensure_directory(incident, policy["work_root"])
    ensure_directory(policy["agent_home"], Path(policy["agent_home"]).parent)
    sid = package_sid(incident_profile(policy, request_id))
    for target, path, rights in incident_acl_targets(policy, incident):
        assert_no_reparse(path, Path(path.anchor))
        result = subprocess.run(["icacls.exe", str(path), "/grant:r", f"*{sid}:(OI)(CI){rights}"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=30, check=False)
        if result.returncode != 0:
            raise ProvisionError(target, result.returncode)


def validate_incident_acl(path, sid, rights):
    def literal(value):
        return "'" + str(value).replace("'", "''") + "'"
    command = (
        "$ErrorActionPreference='Stop';"
        "$acl=Get-Acl -LiteralPath " + literal(path) + ";"
        "$required=[Security.AccessControl.FileSystemRights]" + literal(rights) + ";"
        "$inherit=[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit';"
        "$allowed=$false;"
        "foreach($entry in @($acl.Access)){"
        "if([string]$entry.IdentityReference -ne " + literal(sid) + "){continue};"
        "$actual=[Security.AccessControl.FileSystemRights]$entry.FileSystemRights;"
        "if($entry.AccessControlType -eq [Security.AccessControl.AccessControlType]::Deny "
        "-and ($actual -band $required)){ 'DENIED';exit 0 };"
        "if($entry.AccessControlType -eq [Security.AccessControl.AccessControlType]::Allow "
        "-and ($actual -band $required) -eq $required "
        "-and ($entry.InheritanceFlags -band $inherit) -eq $inherit){$allowed=$true}"
        "};"
        "if($allowed){'OK'}else{'MISSING'}")
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError("ENGINEERING_ACL_VALIDATION_FAILED") from error
    if result.returncode != 0:
        raise ValueError("ENGINEERING_ACL_VALIDATION_FAILED")
    if result.stdout.strip() == "DENIED":
        raise ValueError("ENGINEERING_ACL_DENIED")
    if result.stdout.strip() != "OK":
        raise ValueError("ENGINEERING_PROVISION_REQUIRED")


def ensure_directory(path, boundary):
    path, boundary = Path(path), Path(boundary)
    if boundary != path and boundary not in path.parents:
        raise ValueError("ENGINEERING_INCIDENT_OUTSIDE_WORK_ROOT")
    existing = path
    while not existing.exists():
        if existing == existing.parent:
            raise ValueError("ENGINEERING_DIRECTORY_ROOT_INVALID")
        existing = existing.parent
    assert_no_reparse(existing, Path(path.anchor))
    path.mkdir(parents=True, exist_ok=True)
    assert_no_reparse(path, boundary)
    return path


def prepare_incident(policy, incident, request_id):
    assert_no_reparse(incident, policy["work_root"])
    sid = package_sid(incident_profile(policy, request_id), create=False)
    for _, path, rights in incident_acl_targets(policy, incident):
        validate_incident_acl(path, sid, "FullControl" if rights == "F" else "ReadAndExecute")
    return dict(policy, appcontainer=incident_profile(policy, request_id))


def sandbox_command(policy, incident, executable, arguments, timeout, name, *, max_working_bytes=None,
                    max_home_bytes=None):
    stdout = incident / (name + "-stdout.txt")
    stderr = incident / (name + "-stderr.txt")
    code = run_appcontainer(policy["appcontainer"], executable, arguments, incident,
                            stdout, stderr, capabilities=("internetClient",),
                            timeout_seconds=timeout, python_executable=policy["python_executable"],
                            child_script=Path(__file__).with_name("sandbox_child.py"),
                            max_working_bytes=max_working_bytes or 8 * 1024 ** 3,
                            additional_watch_limits=((policy["agent_home"], max_home_bytes or 8 * 1024 ** 3),),
                            environment=policy.get("environment"))
    return {"code": code, "stdout": stdout.read_bytes()[:1048576],
            "stderr": stderr.read_bytes()[:1048576]}


def build_prompt(policy, request):
    incident = json.dumps(request, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    runbook = Path(__file__).with_name("engineering_agent.md").read_text(encoding="utf-8")
    if not 0 < len(runbook) <= 32768:
        raise ValueError("ENGINEERING_RUNBOOK_INVALID")
    return (runbook + "\n\nAutonomous engineering incident. Work only inside the source directory of this incident. "
            "The host AppContainer is the runtime boundary; do not attempt to read or change production paths. "
            "The host already cloned " + policy["upstream"] + " and created branch " + request["branch"]
            + " at exact upstream MAIN commit " + request["upstream_main"] + ". "
            "Read AGENTS.md, applicable COC and project profile. Investigate the sanitized evidence, implement only the necessary fix with tests and self-review. "
            "For a V20 defect follow V20_TradingSystem_M15/AGENTS.md and preserve frozen strategy/risk and operational gates. "
            "You have no GitHub credentials and must not fetch, push, call authenticated GitHub APIs or create a PR yourself. "
            "Never merge, force-push, install, change Scheduled Tasks, ARM/HALT or perform broker operations. "
            "If no source defect is proven, end with NO_FIX_REQUIRED and the evidence. Otherwise finish with PR_REQUEST_READY after the offline tests and self-review. "
            "The host publisher reconstructs the file diff in a clean clone, pushes only this incident branch without force and creates the Draft PR, then verifies exact-HEAD CI. "
            "Sanitized incident JSON=" + incident)


def verify_pr(policy, incident, url, request_id, *, command=None, expected_head_sha=None):
    command = sandbox_command if command is None else command
    match = re.fullmatch(re.escape("https://github.com/" + policy["upstream"] + "/pull/") + r"([1-9][0-9]*)", url)
    if not match:
        raise ValueError("PR_IDENTITY_MISMATCH")
    view = command(policy, incident, policy["gh_executable"],
        ["pr", "view", url, "--json", "url,state,isDraft,headRefName,headRefOid,headRepositoryOwner,headRepository,baseRefName,baseRefOid"], 60, "pr-view")
    if view["code"] != 0:
        raise ValueError("PR_VIEW_FAILED")
    document = json.loads(view["stdout"])
    head_sha = document.get("headRefOid")
    owner, repository = policy["upstream"].split("/", 1)
    if (document.get("url") != url or document.get("state") != "OPEN" or document.get("isDraft") is not True
            or document.get("baseRefName") != "main"
            or document.get("headRepositoryOwner", {}).get("login") != owner
            or document.get("headRepository", {}).get("name") != repository
            or document.get("headRefName") != "agent/" + request_id + "-fix"
            or type(head_sha) is not str or not re.fullmatch(r"[a-f0-9]{40}", head_sha)
            or expected_head_sha is not None and head_sha != expected_head_sha):
        raise ValueError("PR_IDENTITY_MISMATCH")
    checks = command(policy, incident, policy["gh_executable"],
                     ["pr", "checks", url], 60, "pr-checks")
    if checks["code"] != 0:
        raise ValueError("PR_CI_NOT_PASS")
    ci = command(policy, incident, policy["gh_executable"],
        ["api", "repos/" + policy["upstream"] + "/commits/" + head_sha + "/check-runs?per_page=100",
         "--paginate", "--slurp"], 60, "pr-ci-checks")
    if ci["code"] != 0:
        raise ValueError("PR_CI_NOT_PASS")
    pages = json.loads(ci["stdout"])
    if type(pages) is not list:
        raise ValueError("PR_CI_NOT_PASS")
    latest = {}
    for page in pages:
        if type(page) is not dict or type(page.get("check_runs")) is not list:
            raise ValueError("PR_CI_NOT_PASS")
        for run in page["check_runs"]:
            if (type(run) is not dict or run.get("head_sha") != head_sha
                    or type(run.get("name")) is not str or not run["name"]
                    or type(run.get("id")) is not int):
                raise ValueError("PR_CI_NOT_PASS")
            if run["name"] not in latest or run["id"] > latest[run["name"]]["id"]:
                latest[run["name"]] = run
    if (not latest or any(run.get("status") != "completed" or run.get("conclusion") not in ("success", "skipped")
                          for run in latest.values())):
        raise ValueError("PR_CI_NOT_PASS")
    metadata = command(policy, incident, policy["gh_executable"],
        ["api", "repos/" + policy["upstream"] + "/pulls/" + match.group(1)], 60, "pr-api")
    if metadata["code"] != 0:
        raise ValueError("PR_IDENTITY_UNAVAILABLE")
    pull = json.loads(metadata["stdout"])
    base = pull.get("base") or {}
    head = pull.get("head") or {}
    base_repo = base.get("repo") or {}
    head_repo = head.get("repo") or {}
    if (pull.get("html_url") != url or pull.get("state") != "open" or pull.get("draft") is not True
            or base.get("ref") != "main" or base_repo.get("full_name") != policy["upstream"]
            or head.get("ref") != document["headRefName"] or head.get("sha") != head_sha
            or head_repo.get("full_name") != policy["upstream"]):
        raise ValueError("PR_IDENTITY_MISMATCH")
    return True


def result_of(request):
    return {"result": request["status"], "request_id": request["request_id"],
            "failure": request.get("failure"), "pr_url": request.get("pr_url"),
            "pr_verified": request.get("pr_verified", False)}


MAX_ATTEMPTS = 3
RETRY_SECONDS = 300


def safe_failure(error):
    text = str(error)
    if re.fullmatch(r"[A-Z][A-Z0-9_]{0,99}", text):
        return text
    name = type(error).__name__
    return name if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,99}", name) else "ENGINEERING_FAILURE"


def attempt_count(request):
    value = request.get("attempt_count", 0)
    return value if type(value) is int and value >= 0 else 0


def record_failure(request, error, *, retry=False):
    now = datetime.now(timezone.utc)
    request["failure"] = safe_failure(error)
    request["failure_phase"] = request.get("phase") or "UNKNOWN"
    request["failure_at"] = now.isoformat()
    request["next_retry_at"] = None
    request.pop("finished_at", None)
    if isinstance(error, ProvisionError):
        request["failure_return_code"] = error.return_code
        request["failure_target"] = error.target
    if retry and attempt_count(request) < MAX_ATTEMPTS:
        request["status"] = "QUEUED"
        request["phase"] = "RETRY_WAIT"
        request["next_retry_at"] = (now + timedelta(seconds=RETRY_SECONDS)).isoformat()
    else:
        request["status"] = "FAILED"
        request["finished_at"] = now.isoformat()
    return request


def recover_stale(requests_root):
    recovered = []
    with cancel_gate(requests_root) as acquired:
        if not acquired:
            raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY")
        for path in Path(requests_root).glob("*.json"):
            value = read_json(path)
            if value.get("status") != "RUNNING":
                continue
            if value.get("phase") in ("PREPARING", "GITHUB_VERIFY"):
                error = ValueError("RESTART_RETRY_REQUIRED")
                if attempt_count(value) >= MAX_ATTEMPTS:
                    error = ValueError("RESTART_ATTEMPTS_EXHAUSTED")
                record_failure(value, error, retry=True)
            else:
                record_failure(value, ValueError("RESTART_OUTCOME_UNKNOWN"))
            atomic_json(path, value)
            recovered.append(value["request_id"])
    return recovered


def apply_cancel_marker(requests_root, marker, *, finish_running=False):
    request_path = Path(requests_root) / marker.name
    if not request_path.exists():
        marker.unlink()
        return None
    request = read_json(request_path)
    cancellation = read_json(marker)
    if (cancellation.get("schema_id") != "cc.v20.cancel-request.v1"
            or cancellation.get("request_id") != request_path.stem):
        raise ValueError("ENGINEERING_CANCEL_INVALID")
    cancelled_at = cancellation["cancel_requested_at"]
    if (request.get("status") in ("QUEUED", "COMPLETED")
            or finish_running and request.get("status") == "RUNNING"):
        request["status"] = "CANCELLED"
        request["cancelled_at"] = cancelled_at
        request["failure"] = "CANCELLED_BY_RECOVERY"
        request.setdefault("finished_at", cancelled_at)
        if "pr_verified" in request:
            request["pr_verified"] = False
        atomic_json(request_path, request)
        marker.unlink()
    elif request.get("status") == "RUNNING":
        request["cancel_requested_at"] = cancelled_at
        atomic_json(request_path, request)
    else:
        marker.unlink()
    return request


def apply_cancel_pending(requests_root, *, finish_running=False):
    root = Path(requests_root) / "cancel-pending"
    if not root.is_dir():
        return
    with cancel_gate(requests_root) as acquired:
        if not acquired:
            raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY")
        for marker in root.glob("*.json"):
            apply_cancel_marker(requests_root, marker, finish_running=finish_running)


def advance_phase(requests_root, path, expected, following, updates=None):
    with cancel_gate(requests_root) as acquired:
        if not acquired:
            raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY")
        request = read_json(path)
        marker = Path(requests_root) / "cancel-pending" / path.name
        if marker.exists():
            return apply_cancel_marker(requests_root, marker, finish_running=True)
        if request.get("status") != "RUNNING" or request.get("phase") != expected:
            raise ValueError("ENGINEERING_REQUEST_STATE_CHANGED")
        request.update(updates or {})
        request["phase"] = following
        atomic_json(path, request)
        return request


def publish_cancelled(requests_root, path):
    with cancel_gate(requests_root) as acquired:
        if not acquired:
            raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY")
        marker = Path(requests_root) / "cancel-pending" / path.name
        if not marker.exists():
            return False
        apply_cancel_marker(requests_root, marker, finish_running=True)
        return True


def run_worker(policy_path, activation_path, requests_root, *, enforce_paths=True):
    requests_root = Path(requests_root)
    with file_gate(requests_root.parent / "agent.lock") as acquired:
        if not acquired:
            return {"result": "AGENT_BUSY"}
        policy = load_policy(policy_path, enforce_paths=enforce_paths)
        validate_activation(activation_path, Path(__file__).parent)
        apply_cancel_pending(requests_root, finish_running=True)
        recovered = recover_stale(requests_root)
        apply_cancel_pending(requests_root)
        candidates = []
        for path in sorted(requests_root.glob("*.json")):
            try:
                value = validate_request(path)
            except ValueError:
                continue
            candidates.append((value["created_at"], path))
        selected = None
        with cancel_gate(requests_root) as cancel_acquired:
            if not cancel_acquired:
                raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY")
            for _, path in sorted(candidates):
                marker = requests_root / "cancel-pending" / path.name
                if marker.exists():
                    apply_cancel_marker(requests_root, marker)
                    continue
                try:
                    request = validate_request(path)
                except ValueError:
                    continue
                request["status"] = "RUNNING"
                request["phase"] = "PREPARING"
                request["attempt_count"] = attempt_count(request) + 1
                for key in ("failure", "failure_phase", "failure_at", "failure_return_code",
                            "failure_target", "next_retry_at", "finished_at"):
                    request.pop(key, None)
                request["started_at"] = utc_now()
                atomic_json(path, request)
                selected = path, request
                break
        if selected is None:
            return {"result": "AGENT_QUEUE_EMPTY", "recovered": recovered}
        path, request = selected
        incident = Path(policy["work_root"]) / request["request_id"]
        try:
            ensure_directory(incident, policy["work_root"])
            incident_policy = prepare_incident(policy, incident, request["request_id"])
            incident_policy["environment"] = scrub_environment(policy, incident)
            request = advance_phase(requests_root, path, "PREPARING", "GITHUB_VERIFY")
            if request["status"] != "RUNNING":
                return result_of(request)
            source = prepare_source(policy, incident, request)
            request.update(branch=source["branch"], upstream_main=source["upstream_main"])
            atomic_json(path, request)
            request = advance_phase(requests_root, path, "GITHUB_VERIFY", "KIMI_STARTED")
            if request["status"] != "RUNNING":
                return result_of(request)
            result = sandbox_command(incident_policy, incident, policy["kimi_executable"],
                ["--output-format", "text", "--prompt", build_prompt(policy, request)],
                policy["timeout_seconds"], "kimi")
            text = result["stdout"].decode("utf-8", errors="replace")
            pr_url = None
            pr_verified = False
            no_fix = result["code"] == 0 and "NO_FIX_REQUIRED" in text
            if result["code"] == 0 and not no_fix:
                if "PR_REQUEST_READY" not in text:
                    raise ValueError("AGENT_RESULT_INCOMPLETE")
                request = advance_phase(requests_root, path, "KIMI_STARTED", "PR_VERIFY", {"pr_url": None})
                if request["status"] != "RUNNING":
                    return result_of(request)
                if publish_cancelled(requests_root, path):
                    return result_of(read_json(path))
                published = publish_incident(policy, incident, request,
                    cancel_check=lambda _: publish_cancelled(requests_root, path))
                wait_for_ci(policy, published["head_sha"])
                pr_url = published["url"]
                def host_pr_command(policy, incident, executable, arguments, timeout, name):
                    return host_command(policy, executable, arguments, incident, timeout)
                pr_verified = verify_pr(incident_policy, incident, pr_url, request["request_id"],
                                        command=host_pr_command, expected_head_sha=published["head_sha"])
            with cancel_gate(requests_root) as cancel_acquired:
                if not cancel_acquired:
                    raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY")
                marker = requests_root / "cancel-pending" / path.name
                if marker.exists():
                    request = apply_cancel_marker(requests_root, marker, finish_running=True)
                else:
                    request = read_json(path)
                    request["pr_url"] = pr_url
                    request["pr_verified"] = pr_verified
                    if result["code"] == 0 and (no_fix or pr_verified):
                        request["status"] = "COMPLETED"
                        request["failure"] = None
                    else:
                        request["status"] = "FAILED"
                        request["failure"] = "AGENT_RESULT_INCOMPLETE" if result["code"] == 0 else "KIMI_EXIT_" + str(result["code"])
                    request["finished_at"] = utc_now()
                    atomic_json(path, request)
            apply_cancel_pending(requests_root, finish_running=True)
            return result_of(read_json(path))
        except Exception as error:
            with cancel_gate(requests_root) as cancel_acquired:
                if not cancel_acquired:
                    raise ValueError("ENGINEERING_REQUEST_LOCK_BUSY") from error
                request = read_json(path)
                marker = requests_root / "cancel-pending" / path.name
                if marker.exists():
                    request = apply_cancel_marker(requests_root, marker, finish_running=True)
                elif request.get("status") != "CANCELLED":
                    transient = (request.get("phase") in ("PREPARING", "GITHUB_VERIFY")
                                 and isinstance(error, (subprocess.TimeoutExpired, TimeoutError, ConnectionError)))
                    record_failure(request, error, retry=transient)
                    atomic_json(path, request)
                return result_of(request)


def main():
    root = Path("C:/Control Center")
    result = run_worker(root / "autonomous" / "agent-policy.json",
                        root / "data" / "engineering" / "activation.json",
                        root / "data" / "engineering" / "requests")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["result"] in ("COMPLETED", "AGENT_QUEUE_EMPTY", "AGENT_BUSY") else 1


if __name__ == "__main__":
    raise SystemExit(main())
