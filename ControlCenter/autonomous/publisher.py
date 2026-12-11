"""Host-only publisher with isolated credentials and one incident refspec."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

UPSTREAM = "alkospacer123/market-pattern-discovery"


def publisher_environment(policy):
    home = Path(policy["publisher_home"])
    (home / "empty-hooks").mkdir(parents=True, exist_ok=True)
    git_config = home / "gitconfig"
    git_config.write_text('[credential "https://github.com"]\n    helper = !gh auth git-credential\n', encoding="ascii")
    environment = dict(os.environ)
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN",
                 "GIT_ASKPASS", "SSH_ASKPASS", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                 "GIT_CONFIG", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_COUNT", "GIT_SSH_COMMAND", "GIT_PROXY_COMMAND"):
        environment.pop(name, None)
    for name in list(environment):
        if name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            environment.pop(name, None)
    environment.update({"GH_CONFIG_DIR": str(Path(policy["kimi_home"]).parent / "AppData" / "Roaming" / "GitHub CLI"), "GIT_CONFIG_GLOBAL": str(git_config),
                        "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
                        "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "GH_PROMPT_DISABLED": "1",
                        "PATH": str(Path(policy["gh_executable"]).parent) + os.pathsep + environment.get("PATH", "")})
    return environment


def host_command(policy, executable, arguments, cwd, timeout):
    result = subprocess.run([str(executable), *arguments], cwd=str(cwd),
                            env=publisher_environment(policy), capture_output=True,
                            timeout=timeout, check=False)
    return {"code": result.returncode, "stdout": result.stdout[:1048576],
            "stderr": result.stderr[:1048576]}


def host_json(policy, endpoint, name, *, paginate=False):
    arguments = ["api", endpoint]
    if paginate:
        arguments.extend(("--paginate", "--slurp"))
    result = host_command(policy, policy["gh_executable"], arguments, Path(policy["publisher_home"]), 60)
    if result["code"] != 0 or not 0 < len(result["stdout"]) <= 8 * 1024 ** 2:
        raise ValueError("GITHUB_HOST_UNAVAILABLE_" + name)
    return json.loads(result["stdout"])


def validate_branch(request_id):
    if not re.fullmatch(r"[a-f0-9]{24}", request_id):
        raise ValueError("PUBLISH_BRANCH_INVALID")
    return "agent/" + request_id + "-fix"


def push_arguments(branch):
    if not re.fullmatch(r"agent/[a-f0-9]{24}-fix", branch):
        raise ValueError("PUBLISH_BRANCH_INVALID")
    return ["push", "--no-tags", "--porcelain", "--", "origin", branch + ":refs/heads/" + branch]


def verify_publisher_guard(policy):
    branch = validate_branch("a" * 24)
    arguments = push_arguments(branch)
    if arguments[-1] != branch + ":refs/heads/" + branch or any(arg in ("--force", "-f", "--mirror") for arg in arguments):
        raise ValueError("PUBLISH_GUARD_INVALID")
    for forbidden in ("main", "master", "agent/other-fix", "agent/" + "a" * 24 + "-other"):
        try:
            push_arguments(forbidden)
        except ValueError:
            continue
        raise ValueError("PUBLISH_GUARD_INVALID")
    return True


def verify_host_github(policy):
    user = host_json(policy, "user", "USER")
    repository = host_json(policy, "repos/" + policy["upstream"], "REPOSITORY")
    permissions = repository.get("permissions", {})
    if (user.get("login") != policy["upstream"].split("/", 1)[0]
            or permissions.get("pull") is not True or permissions.get("push") is not True):
        raise ValueError("GITHUB_HOST_IDENTITY_INVALID")
    if not verify_publisher_guard(policy):
        raise ValueError("PUBLISH_GUARD_INVALID")
    return {"upstream_push": True, "host_login": user["login"], "publisher_guard": True}


def git_host(policy, arguments, cwd, *, accepted=(0,)):
    hooks = Path(policy["publisher_home"]) / "empty-hooks"
    operation = next((arg for i, arg in enumerate(arguments)
                      if not arg.startswith("-") and (i == 0 or arguments[i - 1] != "-c")), "UNKNOWN")
    label = operation.replace("-", "_").upper()
    try:
        result = host_command(policy, policy["git_executable"],
                              ["-c", "core.hooksPath=" + str(hooks), *arguments], cwd, 300)
    except subprocess.TimeoutExpired as error:
        raise TimeoutError("PUBLISH_GIT_TIMEOUT_" + label) from error
    if result["code"] not in accepted:
        raise ValueError("PUBLISH_GIT_FAILED_" + label)
    return result


def source_info(incident, request_id):
    path = Path(incident) / "source-info.json"
    if not path.is_file():
        raise ValueError("ENGINEERING_SOURCE_INFO_MISSING")
    if path.stat().st_size > 4096:
        raise ValueError("ENGINEERING_SOURCE_INFO_INVALID")
    value = json.loads(path.read_text(encoding="utf-8"))
    if (set(value) != {"schema_id", "request_id", "branch", "upstream_main"}
            or value["schema_id"] != "cc.v20.engineering-source.v1"
            or value["request_id"] != request_id or value["branch"] != validate_branch(request_id)
            or not re.fullmatch(r"[a-f0-9]{40}", value["upstream_main"])):
        raise ValueError("ENGINEERING_SOURCE_INFO_INVALID")
    return value


def assert_git_directory(source):
    info = os.lstat(Path(source) / ".git")
    if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & 0x400:
        raise ValueError("PUBLISH_GIT_METADATA_INVALID")


def checkout_pinned_source(policy, target, branch, base):
    """Fetch only the exact admitted commit; never download unrelated history."""
    if not re.fullmatch(r"[a-f0-9]{40}", base):
        raise ValueError("ENGINEERING_MAIN_INVALID")
    target = Path(target)
    target.mkdir()
    git_host(policy, ["init"], target)
    assert_git_directory(target)
    git_host(policy, ["remote", "add", "origin", "https://github.com/" + policy["upstream"] + ".git"], target)
    git_host(policy, ["fetch", "--depth=1", "--no-tags", "origin", base], target)
    actual = git_host(policy, ["rev-parse", "FETCH_HEAD"], target)["stdout"].decode().strip()
    if actual != base:
        raise ValueError("ENGINEERING_MAIN_MISMATCH")
    git_host(policy, ["switch", "-c", branch, base], target)
    actual = git_host(policy, ["rev-parse", "HEAD"], target)["stdout"].decode().strip()
    if actual != base:
        raise ValueError("ENGINEERING_MAIN_MISMATCH")


def prepare_source(policy, incident, request):
    branch = validate_branch(request["request_id"])
    source = Path(incident) / "source"
    if source.exists():
        info = source_info(incident, request["request_id"])
        assert_git_directory(source)
        actual = git_host(policy, ["rev-parse", "HEAD"], source)["stdout"].decode().strip()
        if actual != info["upstream_main"]:
            raise ValueError("ENGINEERING_SOURCE_RECOVERY_REQUIRED")
        return info
    verify_host_github(policy)
    base = host_json(policy, "repos/" + policy["upstream"] + "/commits/main", "MAIN")["sha"]
    checkout_pinned_source(policy, source, branch, base)
    info = {"schema_id": "cc.v20.engineering-source.v1", "request_id": request["request_id"],
            "branch": branch, "upstream_main": base}
    (Path(incident) / "source-info.json").write_text(json.dumps(info, sort_keys=True, indent=2) + "\n", encoding="ascii")
    return info


def digest(path):
    result = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def manifest(root):
    root = Path(root)
    assert_git_directory(root)
    result = {}
    for current, directories, files in os.walk(root, followlinks=False):
        current = Path(current)
        for name in directories:
            if name.casefold() == ".git":
                continue
            path = current / name
            info = os.lstat(path)
            if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & 0x400:
                raise ValueError("PUBLISH_TREE_REPARSE")
        directories[:] = [name for name in directories if name.casefold() != ".git"]
        for name in files:
            path = current / name
            relative = path.relative_to(root)
            if any(part.casefold() == ".git" for part in relative.parts) or ".." in relative.parts:
                raise ValueError("PUBLISH_PATH_INVALID")
            info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode) or info.st_file_attributes & 0x400:
                raise ValueError("PUBLISH_TREE_REPARSE")
            key = relative.as_posix()
            if key.casefold() in result:
                raise ValueError("PUBLISH_PATH_CASE_COLLISION")
            result[key.casefold()] = (relative, digest(path))
    return result


def reconstruct_changes(source, clean):
    source_files = manifest(source)
    clean_files = manifest(clean)
    for key in set(source_files) | set(clean_files):
        source_entry = source_files.get(key)
        clean_entry = clean_files.get(key)
        relative = source_entry[0] if source_entry else clean_entry[0]
        if not any(part.casefold() == ".github" for part in relative.parts):
            continue
        if (source_entry is None or clean_entry is None
                or source_entry[1] != clean_entry[1]
                or source_entry[0].as_posix() != clean_entry[0].as_posix()):
            raise ValueError("PUBLISH_GITHUB_METADATA_FORBIDDEN")
    for key in sorted(set(source_files) | set(clean_files)):
        source_entry = source_files.get(key)
        clean_entry = clean_files.get(key)
        if source_entry and clean_entry and source_entry[1] == clean_entry[1]:
            continue
        source_relative = source_entry[0] if source_entry else None
        destination_relative = clean_entry[0] if clean_entry else source_relative
        if source_entry:
            destination = clean / destination_relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.is_dir():
                raise ValueError("PUBLISH_PATH_CONFLICT")
            shutil.copyfile(source / source_relative, destination)
        else:
            destination = clean / destination_relative
            if destination.is_dir():
                raise ValueError("PUBLISH_PATH_CONFLICT")
            if destination.exists():
                destination.unlink()


def publish_incident(policy, incident, request, *, cancel_check=None):
    def checkpoint(name):
        if cancel_check is not None and cancel_check(name):
            raise ValueError("CANCELLED_BY_RECOVERY")

    checkpoint("before_clone")
    verify_host_github(policy)
    info = source_info(incident, request["request_id"])
    if info["upstream_main"] != request.get("upstream_main") or info["branch"] != request.get("branch"):
        raise ValueError("PUBLISH_BASE_MISMATCH")
    branch = validate_branch(request["request_id"])
    clean = Path(policy["publisher_work"]) / request["request_id"]
    if clean.exists():
        raise ValueError("PUBLISH_RECOVERY_REQUIRED")
    clean.parent.mkdir(parents=True, exist_ok=True)
    checkout_pinned_source(policy, clean, branch, request["upstream_main"])
    reconstruct_changes(Path(incident) / "source", clean)
    git_host(policy, ["add", "--all", "--", "."], clean)
    git_host(policy, ["diff", "--cached", "--check"], clean)
    if git_host(policy, ["diff", "--cached", "--quiet"], clean, accepted=(0, 1))["code"] == 0:
        raise ValueError("ENGINEERING_NO_CHANGES")
    user = host_json(policy, "user", "USER")
    email = str(user["id"]) + "+" + user["login"] + "@users.noreply.github.com"
    git_host(policy, ["-c", "user.name=" + user["login"], "-c", "user.email=" + email,
                      "commit", "-m", "Engineering incident " + request["request_id"]], clean)
    head_sha = git_host(policy, ["rev-parse", "HEAD"], clean)["stdout"].decode().strip()
    checkpoint("before_push")
    git_host(policy, ["-c", "remote.origin.mirror=false", "-c", "push.default=simple",
                      *push_arguments(branch)], clean)
    checkpoint("before_pr_create")
    body = clean / "publisher-pr.md"
    body.write_text("# Engineering incident " + request["request_id"] + "\n\n"
                    "Base: `" + request["upstream_main"] + "`\n"
                    "Head: `" + head_sha + "`\n\n"
                    "Prepared in an isolated incident worktree with focused offline tests. Required PR CI must pass.\n"
                    "Merge, installation, Scheduled Tasks, ARM/HALT and trading actions are prohibited.\n",
                    encoding="utf-8")
    result = host_command(policy, policy["gh_executable"],
        ["pr", "create", "--repo", policy["upstream"], "--base", "main", "--head", branch,
         "--draft", "--title", "Engineering incident " + request["request_id"], "--body-file", str(body)],
        clean, 60)
    if result["code"] != 0:
        raise ValueError("PUBLISH_PR_CREATE_FAILED")
    lines = result["stdout"].decode("utf-8", errors="strict").strip().splitlines()
    url = lines[-1] if lines else ""
    if not re.fullmatch(re.escape("https://github.com/" + policy["upstream"] + "/pull/") + r"[1-9][0-9]*", url):
        raise ValueError("PUBLISH_PR_IDENTITY_INVALID")
    return {"url": url, "head_sha": head_sha}


def latest_check_runs(policy, head_sha):
    pages = host_json(policy, "repos/" + policy["upstream"] + "/commits/" + head_sha + "/check-runs?per_page=100",
                      "CI", paginate=True)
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
    return latest


def wait_for_ci(policy, head_sha, timeout_seconds=3600):
    deadline = time.monotonic() + timeout_seconds
    while True:
        runs = latest_check_runs(policy, head_sha)
        if runs:
            if any(run.get("status") == "completed" and run.get("conclusion") not in ("success", "skipped")
                   for run in runs.values()):
                raise ValueError("PR_CI_NOT_PASS")
            if all(run.get("status") == "completed" and run.get("conclusion") in ("success", "skipped")
                   for run in runs.values()):
                return True
        if time.monotonic() >= deadline:
            raise ValueError("PR_CI_NOT_PASS")
        time.sleep(min(30, max(0, deadline - time.monotonic())))
