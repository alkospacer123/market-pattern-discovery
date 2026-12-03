"""PG10.2 F4: reproducible all-three/CC package and paired rollback contract."""
from hashlib import sha1, sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[3]
RELEASE = ROOT / "V20_TradingSystem_M15" / "V20-08"
MANIFEST_PATH = RELEASE / "pg10-2-release-manifest.json"


def canonical(path):
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def identities(data):
    return (sha256(data).hexdigest(),
            sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest())


def build_derived(manifest, work, patch_count=None):
    work = Path(work)
    for name in ("finam_live.py", "finam_execution.py"):
        source = ROOT / "V20_TradingSystem_M15" / "v20_runtime" / name
        target = work / "V20_TradingSystem_M15" / "v20_runtime" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(canonical(source).replace(b"\n", b"\r\n"))
    for patch in manifest["ordered_patches"][:patch_count]:
        source = ROOT / patch["source_path"]
        local = work / patch["source_path"]
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(canonical(source).replace(b"\n", b"\r\n"))
        subprocess.run(["git", "apply", "--check", "--", str(local)],
                       cwd=work, check=True, capture_output=True)
        subprocess.run(["git", "apply", "--", str(local)],
                       cwd=work, check=True, capture_output=True)
    derived = {}
    for name in ("finam_live.py", "finam_execution.py"):
        path = work / "V20_TradingSystem_M15" / "v20_runtime" / name
        derived["V20_TradingSystem_M15/v20_runtime/" + name] = path.read_bytes().replace(b"\r\n", b"\n")
    return derived


def raw_git_blob(path, cwd):
    return subprocess.check_output(
        ["git", "hash-object", "--no-filters", "--", str(path)],
        cwd=cwd, text=True).strip()


def old_launcher_bytes():
    data = canonical(RELEASE / "pg10-2-v20-08-live-launch.ps1")
    replacements = (
        (b"# PG10.2 shared isolated DPAPI launcher",
         b"# V20-08.4 shared isolated DPAPI launcher"),
        (b"# Existing owner authorization remains bound to its original approved source.\n", b""),
        (b"40ebb639cb012700e5d347ceb74fb6e2404c9607",
         b"0fc4c454d55f37e4e87fd74e3370cbc1ad83b53f"),
        (b"8dc980aa483846302dd5268672de33eb4d79a96c",
         b"5d30270d3936fb52f58a61aa3abbf070d7df6b57"),
        (b"    $relative='V20_TradingSystem_M15/v20_runtime/'+$spec[0]\n"
         b"    $actual=(& git.exe -c core.autocrlf=false hash-object --path=$relative -- $item).Trim().ToLowerInvariant()\n"
         b"    need ($LASTEXITCODE -eq 0 -and $actual -ceq $spec[1]) 'V20_LIVE_MODULE_HASH_INVALID'\n",
         b"    need ((blob $item) -eq $spec[1]) 'V20_LIVE_MODULE_HASH_INVALID'\n"),
    )
    for before, after in replacements:
        assert data.count(before) == 1
        data = data.replace(before, after, 1)
    needle = b"function need([bool]$v,[string]$msg){if(-not $v){throw $msg}}\n"
    blob_function = (
        b"function blob([string]$p) {\n"
        b"    $s=(& git.exe hash-object -- $p).Trim().ToLowerInvariant()\n"
        b"    need ($LASTEXITCODE -eq 0) 'V20_LIVE_HASH_EXEC_FAILED'\n"
        b"    return $s\n}\n")
    assert data.count(needle) == 1
    data = data.replace(needle, needle + blob_function, 1)
    assert identities(data)[1] == "e1de4aad7a98cdc84768c1811131c3ad079d7d90"
    return data


def historical_installed_bytes(manifest, work):
    derived = build_derived(manifest, Path(work) / "base-plus-nine", patch_count=9)
    result = {}
    for row in manifest["files"]:
        if row["install"] == "none" or row["allow_absent"]:
            continue
        if row["role"] == "DERIVED_BASE_PLUS_12":
            data = derived[row["package_path"]]
        elif row["role"] == "LAUNCHER":
            data = old_launcher_bytes()
        else:
            data = canonical(ROOT / row["package_path"])
        result[row["source_path"]] = data
    return result


def base12_installed_bytes(manifest, work):
    derived12 = build_derived(manifest, Path(work) / "base-plus-twelve", patch_count=12)
    derived13 = build_derived(manifest, Path(work) / "base-plus-thirteen")
    result = {}
    for row in manifest["files"]:
        if row["install"] == "none":
            continue
        source = row["source_path"]
        if source == "V20_TradingSystem_M15/v20_runtime/finam_live.py":
            data = derived12[row["package_path"]]
        elif source == "V20_TradingSystem_M15/v20_runtime/finam_execution.py":
            data = derived13[row["package_path"]]
        elif row["role"] == "LAUNCHER":
            data = canonical(RELEASE / "pg10-2-v20-08-live-launch.ps1").replace(
                b"8dc980aa483846302dd5268672de33eb4d79a96c",
                b"bbfe328ad4022efba9ce1a95a8b8b5dfcbcbded5")
            assert identities(data)[1] == "1f5394203aab6c7c23f7dac95dc1ede99c871f25"
        elif row["role"] == "CC_ADMIN":
            data = canonical(ROOT / row["package_path"]).replace(
                b"06757afeaccd7dc223b6bb5189d229cf452798f3",
                b"62635924eafce66313f1020ecf1258c23c3e44f4")
            assert identities(data)[1] == "7d324a3fdec616e6050aed3a7d3b5c24ee9f9c8f"
        elif row["role"] == "CC_CONTROLLER":
            data = canonical(ROOT / row["package_path"]).replace(
                b",\n 'b4b9e2cb249075ef0e7a9b3923d6d510958f5295'", b"")
            assert identities(data)[1] == "62635924eafce66313f1020ecf1258c23c3e44f4"
        elif row["role"] == "R070_LINKED_SLTP":
            data = canonical(ROOT / row["package_path"])
            data = data.replace(
                b"from .tp6_protect3 import (\n"
                b"    TP6Levels, TP6Protect3Unsafe, ProtectionReview, sltp_tp6_fields,\n"
                b"    levels_from_finam_fills,\n)\n",
                b"from .tp6_protect3 import TP6Levels, TP6Protect3Unsafe, sltp_tp6_fields, levels_from_finam_fills\n")
            for marker, following in (
                (b"def _documented_session_gap", b"def review_r070_protect3_m15_boundary"),
                (b"def _replacement_window_open", b"def plan_r070_protect3_cancel_first"),
            ):
                start = data.index(marker)
                end = data.index(following, start)
                data = data[:start] + data[end:]
            data = data.replace(
                b"    if (not isinstance(bar_open, datetime)\n"
                b"            or bar_open.tzinfo is not None):\n"
                b"        raise TP6Protect3Unsafe(\"R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT\")\n"
                b"    if bar_open + timedelta(minutes=15) != boundary.at_msk:\n"
                b"        if _documented_session_gap(bar_open, boundary.at_msk):\n"
                b"            return ProtectionReview(\"SESSION_BOUNDARY_NO_CHANGE\", None, None)\n"
                b"        raise TP6Protect3Unsafe(\"R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT\")\n",
                b"    if (not isinstance(bar_open, datetime)\n"
                b"            or bar_open.tzinfo is not None\n"
                b"            or bar_open + timedelta(minutes=15) != boundary.at_msk):\n"
                b"        raise TP6Protect3Unsafe(\"R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT\")\n")
            data = data.replace(
                b"    if not _replacement_window_open(boundary.at_msk):\n"
                b"        return ProtectionReview(\"PROTECT3_REPLACE_WINDOW_PENDING_NO_CHANGE\", None, None), None\n",
                b"")
            data = data.replace(
                b"or not _replacement_window_open(m15_boundary_msk)",
                b"or not 10 <= m15_boundary_msk.hour < 18")
            data = data.replace(
                b"    alone authorize cancellation of a real SLTP. A documented session break\n"
                b"    returns no change without evaluating stale OHLC. Returns a pure review only.\n",
                b"    alone authorize cancellation of a real SLTP. Returns a pure review only.\n")
            assert identities(data)[1] == "4cffa8bb8dae684bb89e3f296fad24dc03042fdb", identities(data)[1]
        else:
            data = canonical(ROOT / row["package_path"])
        result[source] = data
    return result


def materialize_package(manifest, package, work):
    derived = build_derived(manifest, work)
    package = Path(package)
    for row in manifest["files"]:
        data = (derived[row["package_path"]] if row["role"] == "DERIVED_BASE_PLUS_12"
                else canonical(ROOT / row["package_path"]))
        path = package / row["package_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for row in manifest["ordered_patches"]:
        path = package / row["package_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(ROOT / row["source_path"]))
    (package / MANIFEST_PATH.name).write_bytes(canonical(MANIFEST_PATH))
    return derived


def installed_target(root, row):
    root = Path(root)
    source = row["source_path"]
    if row["install"] == "v20_runtime":
        return (root / "V20Lab/pretrade-08/live-runtime-08/V20_TradingSystem_M15/v20_runtime"
                / Path(source).name)
    if row["install"] == "v20_stage":
        return root / "V20Lab/pretrade-08/live-08" / Path(source).name
    if row["install"] == "cc_panel":
        return root / "Control Center/v20-preview-d80f2446" / Path(source).relative_to("ControlCenter")
    if row["install"] == "cc_controller":
        return root / "Control Center/cc07-operator/cc07-v20-operator.ps1"
    raise AssertionError(row)


class ReleaseTests(unittest.TestCase):
    def test_manifest_base_plus_twelve_and_deterministic_package(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        self.assertEqual(manifest["baseline_commit"],
                         "568b339a1bb3ebc3f025d74762ae66c344278be9")
        self.assertEqual([row["order"] for row in manifest["ordered_patches"]],
                         list(range(1, 14)))
        for row in manifest["ordered_patches"]:
            data = canonical(ROOT / row["source_path"])
            raw, blob = identities(data)
            self.assertEqual((raw, blob),
                             (row["raw_sha256"], row["raw_git_blob"]))
        with tempfile.TemporaryDirectory(prefix="pg10-2-release-") as temporary:
            work = Path(temporary)
            derived = build_derived(manifest, work)
            package = {}
            for row in manifest["files"]:
                if row["role"] == "DERIVED_BASE_PLUS_12":
                    data = derived[row["package_path"]]
                else:
                    data = canonical(ROOT / row["package_path"])
                raw, blob = identities(data)
                self.assertEqual((raw, blob),
                                 (row["raw_sha256"], row["raw_git_blob"]), row)
                self.assertEqual(blob, row["filtered_git_blob"])
                package[row["package_path"]] = data
            for row in manifest["ordered_patches"]:
                package[row["package_path"]] = canonical(ROOT / row["source_path"])
            package[MANIFEST_PATH.name] = canonical(MANIFEST_PATH)
            self.assertIn("ControlCenter/cc/v20_contract.py", package)
            self.assertEqual(manifest["files"][0]["raw_git_blob"],
                             "8dc980aa483846302dd5268672de33eb4d79a96c")
            self.assertEqual(manifest["files"][1]["raw_git_blob"],
                             "40ebb639cb012700e5d347ceb74fb6e2404c9607")

            def archive():
                output = io.BytesIO()
                with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED,
                                     compresslevel=9) as bundle:
                    for name, data in sorted(package.items()):
                        info = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
                        info.compress_type = zipfile.ZIP_DEFLATED
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        bundle.writestr(info, data)
                return output.getvalue()

            first, second = archive(), archive()
            self.assertEqual(first, second)
            with zipfile.ZipFile(io.BytesIO(first)) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertEqual(set(bundle.namelist()), set(package))
            print("PG10_2_PACKAGE_FILES=" + str(len(package)))
            print("PG10_2_PACKAGE_SHA256=" + sha256(first).hexdigest())
            if os.environ.get("PG10_2_PACKAGE_OUT"):
                Path(os.environ["PG10_2_PACKAGE_OUT"]).write_bytes(first)

    def test_launcher_pins_cc_compatibility_and_rollback_guards(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        by_role = {row["role"]: row for row in manifest["files"]}
        launcher = canonical(RELEASE / "pg10-2-v20-08-live-launch.ps1").decode()
        controller = canonical(ROOT / "ControlCenter/controller/cc07-v20-operator.ps1").decode()
        admin = canonical(ROOT / "ControlCenter/v20_admin_control.py").decode()
        manual = canonical(ROOT / "ControlCenter/cc/v20_manual_export.py").decode()
        installer = canonical(RELEASE / "pg10-2-all3-cc-install.ps1").decode()
        self.assertIn(by_role["DERIVED_BASE_PLUS_12"]["filtered_git_blob"], launcher)
        self.assertIn("8dc980aa483846302dd5268672de33eb4d79a96c", launcher)
        self.assertIn("40ebb639cb012700e5d347ceb74fb6e2404c9607", launcher)
        self.assertIn("dd55f201b3e9a92ce5fa3f927289f5a5ef89366d", launcher)
        self.assertIn(by_role["LAUNCHER"]["filtered_git_blob"], controller)
        self.assertIn(by_role["CC_CONTROLLER"]["filtered_git_blob"], admin)
        self.assertIn(by_role["CC_EXPORTER"]["filtered_git_blob"], manual)
        self.assertIn(by_role["CC_HISTORY"]["filtered_git_blob"], manual)
        self.assertIn("EXT2 OFF", manifest["safety"]["strategy"])
        self.assertIn("state_restore='FORBIDDEN_AUTOMATICALLY'", installer)
        self.assertIn("PG10_2_DURABLE_STATE_AND_UNKNOWN_INTENTS=UNTOUCHED", installer)
        self.assertIn("PG10_2_REFUSE_DELETE_UNKNOWN_FILE", installer)
        self.assertIn("$pythonCC=Join-Path $cc 'venv\\Scripts\\python.exe'", installer)
        self.assertIn("function started-listener", installer)
        self.assertIn("cc-process ([int]$listener.OwningProcess)", installer)
        self.assertNotIn("Invoke-RestMethod", installer)
        self.assertNotIn("pip install", installer)
        self.assertNotIn("-mode arm", installer)
        self.assertNotIn("Remove-Item", installer)
        check = installer.split("if($mode -eq 'check')", 1)[1].split(
            "need ($env:OS", 1)[0]
        self.assertIn("verify-installed $false", check)
        self.assertIn("KNOWN_OLD_OR_NEW", check)
        control = manifest["conversion_control"]
        self.assertNotEqual(control["crlf_raw_git_blob"], control["filtered_git_blob"])
        self.assertNotEqual(control["crlf_raw_sha256"],
                            identities(canonical(ROOT / control["path"]))[0])

    def test_incident_regressions_run_against_derived_worker(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-3-derived-") as temporary:
            runtime = Path(temporary) / "V20_TradingSystem_M15/v20_runtime"
            runtime.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(ROOT / "V20_TradingSystem_M15/v20_runtime", runtime,
                            dirs_exist_ok=True)
            frozen = ROOT / "V20_TradingSystem_M15/V20-03/offline/stress_v20_03.py"
            frozen_target = Path(temporary) / "V20_TradingSystem_M15/V20-03/offline/stress_v20_03.py"
            frozen_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(frozen, frozen_target)
            shutil.copytree(
                ROOT / "V20_TradingSystem_M15/research_original_v20",
                Path(temporary) / "V20_TradingSystem_M15/research_original_v20",
                dirs_exist_ok=True)
            build_derived(manifest, temporary)
            recovery_script = "V20_TradingSystem_M15/V20-08/v20-08-protect3-flat-recovery.py"
            target = Path(temporary) / recovery_script
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / recovery_script).read_bytes())
            env = dict(os.environ)
            env["PYTHONPATH"] = str(temporary) + os.pathsep + str(ROOT)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["V20_DERIVED_INCIDENT_TEST"] = "1"
            result = subprocess.run(
                [sys.executable, "-B", "-m", "unittest",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_finam_live.Incident20261201DerivedWorkerTests",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_finam_live.LiveAdmissionTests.test_20261106_second_position_gets_stop_before_prior_protected_entry_halt",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_pg10_3_flat_recovery",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_r070_overnight_session",
                 "V20_TradingSystem_M15.v20_runtime.tests.test_pg10_4_derived_halt_recovery"],
                cwd=temporary, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Ran 38 tests", result.stderr)

    def test_windows_functional_install_recovery_and_cc_restart(self):
        if os.name != "nt":
            self.skipTest("native Windows synthetic installer functions")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-2-functional-") as temporary:
            root = Path(temporary)
            build = root / "build"
            package = root / "package"
            derived = build_derived(manifest, build)
            for row in manifest["files"]:
                data = derived[row["package_path"]] if row["role"] == "DERIVED_BASE_PLUS_12" else canonical(ROOT / row["package_path"])
                path = package / row["package_path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            path = package / MANIFEST_PATH.name
            path.write_bytes(canonical(MANIFEST_PATH))
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$source=Get-Content -LiteralPath $env:PG_INSTALLER -Raw -Encoding UTF8
$cut=[regex]::Match($source,'(?m)^verify-package\r?$')
if(-not $cut.Success){throw 'FUNCTION_TOP_LEVEL_BOUNDARY_MISSING'}
$source=$source.Substring(0,$cut.Index)
$v20=Join-Path $env:PG_ROOT 'V20Lab'
$cc=Join-Path $env:PG_ROOT 'Control Center'
$panel=Join-Path $cc 'v20-preview-d80f2446'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$pythonCC=Join-Path $cc 'venv\Scripts\python.exe'
$pythonBaseCC=Join-Path $cc 'runtime\python312\python.exe'
$robots=@('v20-shallow','v20-obv','v20-inside')
$PackageRoot=$env:PG_PACKAGE
$BackupRoot=$env:PG_BACKUP
$manifestPath=Join-Path $PackageRoot 'pg10-2-release-manifest.json'
$release=Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8|ConvertFrom-Json
$releaseSha=$null
$RecoveryPhrase=''
$ccMutex=$null
$ccMutexHeld=$false
$definitions=[regex]::Matches($source,'(?ms)^function\s+.*?(?=^function\s+|\z)')
foreach($definition in $definitions){Invoke-Expression $definition.Value}
$releaseSha=sha256 ([IO.File]::ReadAllBytes($manifestPath))
$RecoveryPhrase=''
$ccMutex=$null
$ccMutexHeld=$false
$items=@($release.files|Where-Object {$_.install -ne 'none'})
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 [IO.File]::WriteAllBytes($path,[Text.Encoding]::UTF8.GetBytes('old-known-byte-content '+$item.source_path))
}
[IO.Directory]::CreateDirectory((Split-Path $pythonCC -Parent))|Out-Null
[IO.File]::WriteAllBytes($pythonCC,[Text.Encoding]::ASCII.GetBytes('synthetic-python'))
backup-targets $BackupRoot $true
$backup=backup-verify $BackupRoot
$tx=[ordered]@{schema='pg10.2.install-transaction.v1';id='0123456789abcdef0123456789abcdef';release_sha256=$releaseSha;backup_sha256=sha256 ([IO.File]::ReadAllBytes((Join-Path $BackupRoot 'backup.json')));status='PREPARED';coherent_before=$true;cc_was_running=$true;last_write_id='';created_utc=[datetimeoffset]::UtcNow.ToString('o');updated_utc=[datetimeoffset]::UtcNow.ToString('o')}
write-json (transaction-path) $tx $false
$tx=transaction-read
$script:flatCalls=0
function broker-flat([string]$path){$script:flatCalls++}
broker-flat-for-state 'NEW' $tx.id
need ($script:flatCalls -eq 1) 'COHERENT_FLAT_PATH_NOT_USED'
$refused=$false
try{broker-flat-for-state 'MIXED' $tx.id}catch{$refused=$_.Exception.Message -ceq 'PG10_2_MIXED_RUNTIME_REQUIRES_EXTERNAL_FINAM_READONLY_FLAT'}
need ($refused -and $script:flatCalls -eq 1) 'MIXED_FLAT_GATE_BYPASSED'
$RecoveryPhrase='PG10_2_EXTERNAL_FINAM_READONLY_FLAT_CONFIRMED '+$tx.id
broker-flat-for-state 'MIXED' $tx.id
need ($script:flatCalls -eq 1) 'MIXED_EXTERNAL_FLAT_NOT_SEPARATE'
for($i=0;$i -lt 3;$i++){install-file $items[$i] $tx}
transaction-write $tx 'INTERRUPTED'
assert-targets-known $backup
$unknownItem=$items[4]
$unknownPath=target ([string]$unknownItem.install) ([string]$unknownItem.source_path)
$knownNew=[IO.File]::ReadAllBytes((Join-Path $PackageRoot ([string]$unknownItem.package_path).Replace('/','\')))
[IO.File]::WriteAllBytes($unknownPath,[Text.Encoding]::UTF8.GetBytes('unknown-not-old-or-new'))
$rejected=$false
try{assert-targets-known $backup}catch{$rejected=$_.Exception.Message -match 'PG10_2_UNKNOWN_TARGET_BYTES_'}
need ($rejected) 'UNKNOWN_BYTES_ACCEPTED'
need (([Text.Encoding]::UTF8.GetString([IO.File]::ReadAllBytes($unknownPath))) -ceq 'unknown-not-old-or-new') 'UNKNOWN_BYTES_OVERWRITTEN'
[IO.File]::WriteAllBytes($unknownPath,$knownNew)
restore-targets $BackupRoot $backup
verify-backup-installed $backup
transaction-write $tx 'RECOVERED'
need ((transaction-read).status -ceq 'RECOVERED') 'RECOVERY_STATE_NOT_DURABLE'
Write-Output 'PG10_2_FUNCTIONAL_INTERRUPTED_RECOVERY=PASS_ATOMIC_KNOWN_BYTES_ONLY'
$script:listenerUp=$true
$script:listenerPid=1001
$script:healthOk=$false
function cc-listener{
 if($script:listenerUp){return [pscustomobject]@{OwningProcess=$script:listenerPid}}
 return $null
}
function Get-CimInstance{
 param($ClassName,$Filter)
 return [pscustomobject]@{ProcessId=$script:listenerPid;ExecutablePath=$pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}
}
function Stop-Process{param($Id,$ErrorAction);need ($Id -eq $script:listenerPid) 'WRONG_CC_PID_STOPPED';$script:listenerUp=$false}
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:listenerPid=2001;$script:listenerUp=$true
 return [pscustomobject]@{Id=2001;HasExited=$false}
}
function Invoke-WebRequest{
 param($Uri,[switch]$UseBasicParsing,$TimeoutSec)
 $content=if($script:healthOk){'ok'}else{'not-ready'}
 return [pscustomobject]@{StatusCode=200;Content=$content}
}
need ((cc-running) -eq 1001) 'CC_EXISTING_PROCESS_NOT_RECOGNIZED'
need (stop-cc) 'CC_WAS_RUNNING_NOT_RECORDED'
need ($null -eq (cc-listener)) 'CC_LISTENER_NOT_STOPPED'
$healthRefused=$false
try{start-cc $false $backup $tx}catch{$healthRefused=$true}
need ($healthRefused) 'CC_FALSE_RUNNING_PASS_ACCEPTED'
$script:listenerUp=$false
$script:healthOk=$true
$ccOutput=@(start-cc $false $backup $tx) -join '|'
need ($ccOutput -match 'PG10_2_CC_RUNNING=PASS_NEW_PROCESS_LOOPBACK_HEALTH_AND_BACKUP_SOURCE_IDS') 'CC_VERIFIED_RESTART_MISSING'
need ((cc-running) -eq 2001) 'CC_NEW_PROCESS_NOT_OBSERVED'
Write-Output 'PG10_2_FUNCTIONAL_CC_RESTART=PASS_PROCESS_LISTENER_HEALTH_IDS_NO_COMMANDS'
$script:listenerUp=$true
$script:listenerPid=3002
$script:launcherPid=3001
function Get-CimInstance{
 param($ClassName,$Filter)
 $id=[int]([regex]::Match($Filter,'ProcessId=(\d+)').Groups[1].Value)
 if($id -eq $script:listenerPid){return [pscustomobject]@{ProcessId=$id;ParentProcessId=$script:launcherPid;ExecutablePath=$pythonBaseCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}}
 if($id -eq $script:launcherPid){return [pscustomobject]@{ProcessId=$id;ParentProcessId=0;ExecutablePath=$pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}}
 return $null
}
need ((cc-running) -eq 3002) 'CC_OLD_BASE_OR_NEW_VENV_CHILD_NOT_RECOGNIZED'
$childListener=[pscustomobject]@{OwningProcess=3002}
need (started-listener $childListener ([pscustomobject]@{Id=3001})) 'CC_VENV_DIRECT_CHILD_REJECTED'
need (-not (started-listener $childListener ([pscustomobject]@{Id=9999}))) 'CC_UNRELATED_LISTENER_ACCEPTED'
$script:listenerUp=$false
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:launcherPid=4001;$script:listenerPid=4002;$script:listenerUp=$true
 return [pscustomobject]@{Id=4001;HasExited=$false}
}
$ccOutput=@(start-cc $false $backup $tx) -join '|'
need ($ccOutput -match 'PG10_2_CC_RUNNING=PASS_NEW_PROCESS_LOOPBACK_HEALTH_AND_BACKUP_SOURCE_IDS') 'CC_VENV_CHILD_RESTART_FAILED'
need ((cc-running) -eq 4002) 'CC_VENV_CHILD_RUNTIME_NOT_OBSERVED'
Write-Output 'PG10_2_FUNCTIONAL_VENV_PROCESS_TREE=PASS_OLD_BASE_AND_NEW_DIRECT_CHILD'
'''
            script = root / "functional-install.ps1"
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root / "runtime"),
                               PG_INSTALLER=str(RELEASE / "pg10-2-all3-cc-install.ps1"),
                               PG_PACKAGE=str(package), PG_BACKUP=str(root / "recovery"))
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=45, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for marker in ("PG10_2_FUNCTIONAL_INTERRUPTED_RECOVERY=PASS",
                           "PG10_2_FUNCTIONAL_CC_RESTART=PASS",
                           "PG10_2_FUNCTIONAL_VENV_PROCESS_TREE=PASS"):
                self.assertIn(marker, result.stdout)

    def test_windows_full_forward_recovery_stable_transaction(self):
        if os.name != "nt":
            self.skipTest("native Windows full installer scenario")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-2-full-install-") as temporary:
            root = Path(temporary)
            package = root / "package"
            materialize_package(manifest, package, root / "build")
            old = historical_installed_bytes(manifest, root / "old-build")
            old_targets = root / "old-targets"
            for row in manifest["files"]:
                if row["source_path"] not in old:
                    continue
                data = old[row["source_path"]]
                if row["source_path"].endswith("/finam_live.py"):
                    data = data.replace(b"\n", b"\r\n")
                path = old_targets / row["source_path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            self.assertEqual(
                raw_git_blob(old_targets / "V20_TradingSystem_M15/v20_runtime/finam_live.py", root),
                "1eeb71cfaf81a56e65062a375ed9362fd805512a")
            installer_text = MANIFEST_PATH.with_name("pg10-2-all3-cc-install.ps1").read_text(encoding="utf-8")
            installer_text = installer_text.replace("C:\\V20Lab", "@V20@").replace("C:\\Control Center", "@CC@")
            installer_text = installer_text.replace("@V20@", str(root / "V20Lab")).replace("@CC@", str(root / "Control Center"))
            python_gate = "$pythonCC=Join-Path $cc 'venv\\Scripts\\python.exe'"
            self.assertIn(python_gate, installer_text)
            installer_text = installer_text.replace(python_gate, "$pythonCC=$env:PG_PYTHON", 1)
            self.assertNotIn("C:\\V20Lab", installer_text)
            self.assertNotIn("C:\\Control Center", installer_text)
            admin_gate = "need ($identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'PG10_2_ADMIN_REQUIRED'"
            self.assertIn(admin_gate, installer_text)
            installer_text = installer_text.replace(
                admin_gate, "need ($env:PG_SYNTHETIC_ADMIN -ceq '1') 'PG10_2_ADMIN_REQUIRED'", 1)
            installer = root / "full-installer.ps1"
            installer.write_text(installer_text, encoding="utf-8-sig")
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$env:COMPUTERNAME='URIU-PC'
$env:OS='Windows_NT'
$script:tasks=@{}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){$script:tasks[$name]='Running'}
$script:listenerUp=$true
$script:listenerPid=1001
$script:pythonCC=$env:PG_PYTHON
$script:brokerCalls=0
$script:backupCalls=0
$script:forbiddenCalls=0
function Get-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);return [pscustomobject]@{State=$script:tasks[$TaskName]}}
function Stop-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);$script:tasks[$TaskName]='Ready'}
function Start-ScheduledTask{
 param($TaskName,$TaskPath,$ErrorAction)
 $script:tasks[$TaskName]='Running'
 $slug=$TaskName.Substring(4)
 $log=Join-Path $env:PG_ROOT ('V20Lab\robots\'+$slug+'\logs\live-m15.jsonl')
 [IO.Directory]::CreateDirectory((Split-Path $log -Parent))|Out-Null
 $row=@{utc=[datetimeoffset]::UtcNow.ToString('o');robot=$TaskName;state='HALTED_NO_NEW_ENTRIES'}|ConvertTo-Json -Compress
 [IO.File]::AppendAllText($log,$row+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
}
function Start-Sleep{param($Seconds)}
function powershell.exe{
 $joined=$args -join ' '
 $global:LASTEXITCODE=0
 if($joined -match ' -mode (arm|halt)( |$)'){$script:forbiddenCalls++;throw 'ARM_HALT_FORBIDDEN'}
 if($joined -match ' -mode backup( |$)'){
  $script:backupCalls++
  Write-Output 'v20_08_5_backup=PASS'
  return
 }
 if($joined -match ' -mode readonly( |$)'){
  $script:brokerCalls++
  Write-Output 'v20_08_4_positions=0'
  Write-Output 'v20_08_4_active_orders=0'
  Write-Output 'v20_08_4_order_posts=zero'
  return
 }
 if($joined -match ' -mode verify( |$)'){return}
 throw ('UNEXPECTED_POWERSHELL_CALL '+$joined)
}
function Get-CimInstance{
 param($ClassName,$Filter)
 return [pscustomobject]@{ProcessId=$script:listenerPid;ParentProcessId=0;ExecutablePath=$script:pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}
}
function Get-NetTCPConnection{
 param($LocalAddress,$LocalPort,$State,$ErrorAction)
 if($script:listenerUp){return [pscustomobject]@{OwningProcess=$script:listenerPid}}
 return $null
}
function Stop-Process{param($Id,$ErrorAction);need ($Id -eq $script:listenerPid) 'WRONG_CC_PID';$script:listenerUp=$false}
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:listenerPid=2001;$script:listenerUp=$true
 return [pscustomobject]@{Id=2001;HasExited=$false}
}
function Invoke-WebRequest{param($Uri,[switch]$UseBasicParsing,$TimeoutSec);return [pscustomobject]@{StatusCode=200;Content='ok'}}
$root=$env:PG_ROOT
$v20=Join-Path $root 'V20Lab'
$cc=Join-Path $root 'Control Center'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$panel=Join-Path $cc 'v20-preview-d80f2446'
function target([string]$kind,[string]$sourcePath){
 $name=Split-Path $sourcePath -Leaf
 if($kind -eq 'v20_runtime'){return Join-Path $runtime $name}
 if($kind -eq 'v20_stage'){return Join-Path $stage $name}
 if($kind -eq 'cc_panel'){return Join-Path $panel ($sourcePath.Substring('ControlCenter/'.Length).Replace('/','\'))}
 if($kind -eq 'cc_controller'){return Join-Path $cc 'cc07-operator\cc07-v20-operator.ps1'}
 if($kind -eq 'none'){return ''}
 throw 'PG10_2_INSTALL_TARGET_INVALID'
}
$manifest=Get-Content -LiteralPath (Join-Path $env:PG_PACKAGE 'pg10-2-release-manifest.json') -Raw|ConvertFrom-Json
$items=@($manifest.files|Where-Object {$_.install -ne 'none'})
foreach($item in $items){
 if($item.allow_absent -eq $true){continue}
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 $old=Join-Path $env:PG_OLD_TARGETS ([string]$item.source_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($old))
}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){
 $switch=Join-Path $v20 ('robots\'+$name.Substring(4)+'\safety\stage8-trading-kill-switch.json')
 [IO.Directory]::CreateDirectory((Split-Path $switch -Parent))|Out-Null
 [IO.File]::WriteAllText($switch,'{"state":"HALTED"}',[Text.UTF8Encoding]::new($false))
}
[IO.Directory]::CreateDirectory((Join-Path $cc 'venv\Scripts'))|Out-Null
[IO.File]::WriteAllText((Join-Path $cc 'venv\Scripts\python.exe'),'synthetic-runtime',[Text.UTF8Encoding]::new($false))
$durable=@{}
foreach($path in @(
 (Join-Path $v20 'robots\shallow\state\v20-real-intents.sqlite3'),
 (Join-Path $cc 'data\private\cc07-requests\original-request.jsonl'),
 (Join-Path $cc 'data\private\cc07-release-history\original-release.json'),
 (Join-Path $cc 'data\control-audit\v20-control.jsonl'))){
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 [IO.File]::WriteAllText($path,'durable-original',[Text.UTF8Encoding]::new($false))
 $durable[$path]=[IO.File]::ReadAllBytes($path)
}
$backup=Join-Path $root 'transaction'
$third=Join-Path $stage 'v20-08-live-launch.ps1'
$lock=$null
$firstError=''
try{
 [IO.File]::SetAttributes($third,[IO.FileAttributes]::ReadOnly)
 $failed=$false
 try{& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$failed=$true;$firstError=$_.Exception.Message}
 need $failed 'INITIAL_INTERRUPTION_NOT_REACHED'
}finally{[IO.File]::SetAttributes($third,[IO.FileAttributes]::Normal)}
Write-Output ('PG10_2_2_FIRST_ATTEMPT_ERROR='+$firstError)
$tx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
$stable=$tx.id
need ($tx.status -ceq 'INTERRUPTED') 'FIRST_INTERRUPTION_NOT_DURABLE'
need ($script:listenerUp -eq $false) 'CC_NOT_QUIESCENT_AFTER_INTERRUPTION'
need (@($script:tasks.Values|Where-Object {$_ -eq 'Ready'}).Count -eq 3) 'WORKERS_NOT_QUIESCENT_AFTER_INTERRUPTION'
$failed=$false
try{& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$failed=$true}
need $failed 'MIXED_WITHOUT_PHRASE_ACCEPTED'
$tx2=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx2.id -ceq $stable) 'TRANSACTION_ID_CHANGED'
need ($tx2.status -ceq 'INTERRUPTED') 'REFUSAL_NOT_PRESERVED'
$phrase='PG10_2_EXTERNAL_FINAM_READONLY_FLAT_CONFIRMED '+$stable
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup -RecoveryPhrase $phrase
$tx3=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx3.id -ceq $stable -and $tx3.status -ceq 'COMPLETED') 'FORWARD_RECOVERY_NOT_COMPLETED'
need ($tx3.cc_was_running -eq $true) 'ORIGINAL_CC_STATE_LOST'
need ($script:listenerUp -and $script:listenerPid -eq 2001) 'CC_NOT_RESTORED'
need (@($script:tasks.Values|Where-Object {$_ -eq 'Running'}).Count -eq 3) 'WORKERS_NOT_RUNNING_HALTED'
Write-Output 'PG10_2_2_FULL_MIXED_RESUME=PASS_STABLE_TRANSACTION_AND_CC_RESTORED'
$lock=$null
try{
 [IO.File]::SetAttributes($third,[IO.FileAttributes]::ReadOnly)
 $failed=$false
 try{& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup -RecoveryPhrase $phrase}catch{$failed=$true}
 need $failed 'REPEATED_INTERRUPTION_NOT_REACHED'
}finally{[IO.File]::SetAttributes($third,[IO.FileAttributes]::Normal)}
$tx4=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx4.id -ceq $stable -and $tx4.status -ceq 'INTERRUPTED') 'REPEATED_INTERRUPTION_NOT_DURABLE'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup -RecoveryPhrase $phrase
$tx5=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx5.id -ceq $stable -and $tx5.status -ceq 'COMPLETED') 'SECOND_RECOVERY_FAILED'
foreach($path in $durable.Keys){need (([Convert]::ToBase64String([IO.File]::ReadAllBytes($path))) -ceq [Convert]::ToBase64String($durable[$path])) ('DURABLE_DATA_CHANGED_'+$path)}
need ($script:forbiddenCalls -eq 0) 'ARM_OR_HALT_OBSERVED'
need ($script:backupCalls -eq 1) 'BACKUP_REWRITTEN_ON_RESUME'
Write-Output 'PG10_2_2_REPEATED_RECOVERY=PASS_DURABLE_DATA_PRESERVED_NO_AUTO_ARM'
'''
            script = root / "full-forward.ps1"
            harness = harness.replace("$script:", "$global:")
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root), PG_PACKAGE=str(package),
                               PG_FULL_INSTALLER=str(installer),
                               PG_OLD_TARGETS=str(old_targets), PG_SYNTHETIC_ADMIN="1",
                               PG_PYTHON=sys.executable)
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=60, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PG10_2_2_FULL_MIXED_RESUME=PASS", result.stdout)
            self.assertIn("PG10_2_2_REPEATED_RECOVERY=PASS", result.stdout)

    def test_windows_base12_shared_install_rollback_recover(self):
        if os.name != "nt":
            self.skipTest("native Windows full installer BASE+12 shared identity scenario")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pg10-2-base12-shared-") as temporary:
            root = Path(temporary)
            package = root / "package"
            materialize_package(manifest, package, root / "build")
            old = base12_installed_bytes(manifest, root / "old-build")
            old_targets = root / "old-targets"
            for source, data in old.items():
                path = old_targets / source
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            from ControlCenter.deployment.v20_jsonl_history import archives, rotate
            private = root / "Control Center/data/private"
            requests = private / "cc07-requests"
            releases = private / "cc07-release-history"
            requests.mkdir(parents=True)
            releases.mkdir(parents=True)
            request_id = "a" * 32
            events = (
                {"schema": "cc.v20.command-journal.v1", "request_id": request_id,
                 "utc": "2026-12-01T00:00:00+00:00", "phase": "prepared",
                 "robot": "v20-shallow", "action": "pause"},
                {"schema": "cc.v20.command-journal.v1", "request_id": request_id,
                 "utc": "2026-12-01T00:00:01+00:00", "phase": "finished",
                 "decision": "EXECUTED"},
            )
            (requests / (request_id + ".jsonl")).write_text(
                "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in events),
                encoding="ascii")
            release_id = "d" * 32
            release = {"schema": "cc.v20.release.v1", "approved": True,
                       "robot": "v20-shallow", "action": "pause", "request_id": release_id,
                       "actor_sid": "S-1-5-18", "issued_utc": "2026-12-01T00:00:00+00:00",
                       "expires_utc": "2026-12-01T00:01:30+00:00"}
            (releases / (release_id + ".json")).write_text(
                json.dumps(release, separators=(",", ":")) + "\n", encoding="ascii")
            audit = root / "Control Center/data/control-audit/v20-control.jsonl"
            audit.parent.mkdir(parents=True)
            audit_row = {"schema": "cc.v20.audit.v1", "utc": "2026-12-01T00:00:00+00:00",
                         "request_id": request_id, "robot": "v20-shallow", "action": "pause",
                         "actor_sid": "S-1-5-18", "phase": "finished", "result": "verified_pause"}
            audit.write_text(json.dumps(audit_row, separators=(",", ":")) + "\n", encoding="ascii")
            rotate(audit)
            self.assertEqual(len(archives(audit, "v20-control", verify=True)), 1)
            for robot in ("shallow", "obv", "inside"):
                state = root / "V20Lab/robots" / robot / "state/v20-real-intents.sqlite3"
                state.parent.mkdir(parents=True, exist_ok=True)
                state.write_bytes(b"synthetic durable SQLite\x00" + robot.encode("ascii"))
                active = state.parent.parent / "logs/live-m15.jsonl"
                active.parent.mkdir(parents=True, exist_ok=True)
                row = {"robot": "v20-" + robot, "state": "HALTED_NO_NEW_ENTRIES",
                       "utc": "2026-12-01T00:00:00+00:00"}
                active.write_text(json.dumps(row, separators=(",", ":")) + "\n", encoding="ascii")
                rotate(active, robot="v20-" + robot)
                self.assertEqual(len(archives(active, "live-m15", verify=True)), 1)
            installer_text = MANIFEST_PATH.with_name("pg10-2-all3-cc-install.ps1").read_text(encoding="utf-8")
            installer_text = installer_text.replace("C:\\V20Lab", "@V20@").replace("C:\\Control Center", "@CC@")
            installer_text = installer_text.replace("@V20@", str(root / "V20Lab")).replace("@CC@", str(root / "Control Center"))
            python_gate = "$pythonCC=Join-Path $cc 'venv\\Scripts\\python.exe'"
            self.assertIn(python_gate, installer_text)
            installer_text = installer_text.replace(python_gate, "$pythonCC=$env:PG_PYTHON", 1)
            admin_gate = "need ($identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'PG10_2_ADMIN_REQUIRED'"
            installer_text = installer_text.replace(
                admin_gate, "need ($env:PG_SYNTHETIC_ADMIN -ceq '1') 'PG10_2_ADMIN_REQUIRED'", 1)
            installer = root / "full-installer.ps1"
            installer.write_text(installer_text, encoding="utf-8-sig")
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$env:COMPUTERNAME='URIU-PC'
$env:OS='Windows_NT'
$script:tasks=@{}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){$script:tasks[$name]='Running'}
$script:listenerUp=$true
$script:listenerPid=1001
$script:pythonCC=$env:PG_PYTHON
$script:brokerCalls=0
$script:backupCalls=0
$script:forbiddenCalls=0
function Get-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);return [pscustomobject]@{State=$script:tasks[$TaskName]}}
function Stop-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);$script:tasks[$TaskName]='Ready'}
function Start-ScheduledTask{
 param($TaskName,$TaskPath,$ErrorAction)
 $script:tasks[$TaskName]='Running'
 $slug=$TaskName.Substring(4)
 $log=Join-Path $env:PG_ROOT ('V20Lab\robots\'+$slug+'\logs\live-m15.jsonl')
 [IO.Directory]::CreateDirectory((Split-Path $log -Parent))|Out-Null
 $row=@{utc=[datetimeoffset]::UtcNow.ToString('o');robot=$TaskName;state='HALTED_NO_NEW_ENTRIES'}|ConvertTo-Json -Compress
 [IO.File]::AppendAllText($log,$row+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
}
function Start-Sleep{param($Seconds)}
function powershell.exe{
 $joined=$args -join ' '
 $global:LASTEXITCODE=0
 if($joined -match ' -mode (arm|halt)( |$)'){$script:forbiddenCalls++;throw 'ARM_HALT_FORBIDDEN'}
 if($joined -match ' -mode backup( |$)'){$script:backupCalls++;Write-Output 'v20_08_5_backup=PASS';return}
 if($joined -match ' -mode readonly( |$)'){
  $script:brokerCalls++
  Write-Output 'v20_08_4_positions=0'
  Write-Output 'v20_08_4_active_orders=0'
  Write-Output 'v20_08_4_order_posts=zero'
  return
 }
 if($joined -match ' -mode verify( |$)'){return}
 throw ('UNEXPECTED_POWERSHELL_CALL '+$joined)
}
function Get-CimInstance{
 param($ClassName,$Filter)
 return [pscustomobject]@{ProcessId=$script:listenerPid;ParentProcessId=0;ExecutablePath=$script:pythonCC;CommandLine='python -I -B -m streamlit run v20_app.py --server.port=8502'}
}
function Get-NetTCPConnection{
 param($LocalAddress,$LocalPort,$State,$ErrorAction)
 if($script:listenerUp){return [pscustomobject]@{OwningProcess=$script:listenerPid}}
 return $null
}
function Stop-Process{param($Id,$ErrorAction);need ($Id -eq $script:listenerPid) 'WRONG_CC_PID';$script:listenerUp=$false}
function Start-Process{
 param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,$RedirectStandardOutput,$RedirectStandardError,[switch]$PassThru)
 $script:listenerPid=2001;$script:listenerUp=$true
 return [pscustomobject]@{Id=2001;HasExited=$false}
}
function Invoke-WebRequest{param($Uri,[switch]$UseBasicParsing,$TimeoutSec);return [pscustomobject]@{StatusCode=200;Content='ok'}}
$root=$env:PG_ROOT
$v20=Join-Path $root 'V20Lab'
$cc=Join-Path $root 'Control Center'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$panel=Join-Path $cc 'v20-preview-d80f2446'
function target([string]$kind,[string]$sourcePath){
 $name=Split-Path $sourcePath -Leaf
 if($kind -eq 'v20_runtime'){return Join-Path $runtime $name}
 if($kind -eq 'v20_stage'){return Join-Path $stage $name}
 if($kind -eq 'cc_panel'){return Join-Path $panel ($sourcePath.Substring('ControlCenter/'.Length).Replace('/','\'))}
 if($kind -eq 'cc_controller'){return Join-Path $cc 'cc07-operator\cc07-v20-operator.ps1'}
 if($kind -eq 'none'){return ''}
 throw 'PG10_2_INSTALL_TARGET_INVALID'
}
$manifest=Get-Content -LiteralPath (Join-Path $env:PG_PACKAGE 'pg10-2-release-manifest.json') -Raw|ConvertFrom-Json
$items=@($manifest.files|Where-Object {$_.install -ne 'none'})
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 $old=Join-Path $env:PG_OLD_TARGETS ([string]$item.source_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($old))
}
foreach($name in @('v20-shallow','v20-obv','v20-inside')){
 $switch=Join-Path $v20 ('robots\'+$name.Substring(4)+'\safety\stage8-trading-kill-switch.json')
 [IO.Directory]::CreateDirectory((Split-Path $switch -Parent))|Out-Null
 [IO.File]::WriteAllText($switch,'{"state":"HALTED"}',[Text.UTF8Encoding]::new($false))
}
[IO.Directory]::CreateDirectory((Join-Path $cc 'venv\Scripts'))|Out-Null
[IO.File]::WriteAllText((Join-Path $cc 'venv\Scripts\python.exe'),'synthetic-runtime',[Text.UTF8Encoding]::new($false))
$robots=@('v20-shallow','v20-obv','v20-inside')
function snapshot-history{
 $result=@{}
 $folders=@((Join-Path $cc 'data\private'),(Join-Path $cc 'data\control-audit'))
 foreach($name in $robots){
  $slug=$name.Substring(4)
  $folders+=(Join-Path $v20 ('robots\'+$slug+'\logs\archive'))
  foreach($path in @((Join-Path $v20 ('robots\'+$slug+'\state\v20-real-intents.sqlite3')),(Join-Path $v20 ('robots\'+$slug+'\safety\stage8-trading-kill-switch.json')))){
   $result[$path]=[IO.File]::ReadAllBytes($path)
  }
 }
 foreach($folder in $folders){
  if(Test-Path -LiteralPath $folder){foreach($file in @(Get-ChildItem -LiteralPath $folder -File -Recurse)){$result[$file.FullName]=[IO.File]::ReadAllBytes($file.FullName)}}
 }
 return $result
}
function assert-history-unchanged($snapshot){
 $current=snapshot-history
 need ($current.Count -eq $snapshot.Count) 'HISTORY_FILE_COUNT_CHANGED'
 foreach($path in $snapshot.Keys){
  need ($current.ContainsKey($path)) ('HISTORY_FILE_REMOVED_'+$path)
  need (([Convert]::ToBase64String($current[$path])) -ceq ([Convert]::ToBase64String($snapshot[$path]))) ('HISTORY_BYTES_CHANGED_'+$path)
 }
}
function write-known-request([string]$id,[string]$decision){
 $path=Join-Path $cc ('data\private\cc07-requests\'+$id+'.jsonl')
 $rows=@(
  [ordered]@{schema='cc.v20.command-journal.v1';request_id=$id;utc='2026-12-01T00:00:00+00:00';phase='prepared';robot='v20-shallow';action='pause'},
  [ordered]@{schema='cc.v20.command-journal.v1';request_id=$id;utc='2026-12-01T00:00:01+00:00';phase='finished';decision=$decision}
 )
 $text=(@($rows|ForEach-Object {$_|ConvertTo-Json -Compress}) -join "`n")+"`n"
 [IO.File]::WriteAllText($path,$text,[Text.UTF8Encoding]::new($false))
}
function write-release-history([string]$id){
 $row=[ordered]@{schema='cc.v20.release.v1';approved=$true;robot='v20-shallow';action='pause';request_id=$id;actor_sid='S-1-5-18';issued_utc='2026-12-01T00:00:00+00:00';expires_utc='2026-12-01T00:01:30+00:00'}
 $path=Join-Path $cc ('data\private\cc07-release-history\'+$id+'.json')
 [IO.File]::WriteAllText($path,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
}
function rotate-jsonl([string]$active,[string]$robot){
 $code="import runpy,sys;namespace=runpy.run_path(sys.argv[1]);namespace['rotate'](sys.argv[2],robot=(sys.argv[3] if len(sys.argv)>3 and sys.argv[3] else None))"
 try{
  $ErrorActionPreference='Continue'
  $output=@(& $script:pythonCC -I -B -c $code (Join-Path $panel 'deployment\v20_jsonl_history.py') $active $robot 2>&1)
  $exitCode=$LASTEXITCODE
 }finally{$ErrorActionPreference='Stop'}
 need ($exitCode -eq 0) ('FIXTURE_ROTATION_FAILED_'+($output -join '|'))
}
function append-compatible-history([string]$requestId,[string]$releaseId,[string]$decision){
 write-known-request $requestId $decision
 write-release-history $releaseId
 $audit=Join-Path $cc 'data\control-audit\v20-control.jsonl'
 $row=[ordered]@{schema='cc.v20.audit.v1';utc=[datetimeoffset]::UtcNow.ToString('o');request_id=$requestId;robot='v20-shallow';action='pause';actor_sid='S-1-5-18';phase='finished';result='verified_pause'}
 [IO.File]::AppendAllText($audit,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
 rotate-jsonl $audit ''
 foreach($name in $robots){
  $active=Join-Path $v20 ('robots\'+$name.Substring(4)+'\logs\live-m15.jsonl')
  $row=[ordered]@{utc=[datetimeoffset]::UtcNow.ToString('o');robot=$name;state='HALTED_NO_NEW_ENTRIES'}
  [IO.File]::AppendAllText($active,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
  rotate-jsonl $active $name
 }
}
function write-resolved-request([string]$id){
 $path=Join-Path $cc ('data\private\cc07-requests\'+$id+'.jsonl')
 $row=[ordered]@{schema='cc.v20.command-journal.v1';request_id=$id;utc=[datetimeoffset]::UtcNow.ToString('o');phase='resolved';robot='v20-shallow';action='pause';resolution='OPERATOR_TASK_SWITCH_AUDIT_AND_BROKER_RECONCILED_NO_RETRY'}
 [IO.File]::AppendAllText($path,(($row|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
}
function assert-command-history-refused([string]$path){
 $snapshot=snapshot-history
 $transactionBefore=[IO.File]::ReadAllBytes((Join-Path $backup 'transaction.json'))
 $refused=$false
 try{& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $backup}catch{$refused=$_.Exception.Message -match 'PG10_2_ROLLBACK_NEW_RECOVERY_JOURNALS_FORWARD_RECOVERY_REQUIRED'}
 need $refused 'PENDING_UNKNOWN_OR_INVALID_COMMAND_HISTORY_ACCEPTED'
 assert-history-unchanged $snapshot
 need (([Convert]::ToBase64String([IO.File]::ReadAllBytes((Join-Path $backup 'transaction.json')))) -ceq ([Convert]::ToBase64String($transactionBefore))) 'REFUSAL_CHANGED_TRANSACTION'
 need ($script:listenerUp -and @($script:tasks.Values|Where-Object {$_ -ne 'Running'}).Count -eq 0) 'REFUSAL_STOPPED_RUNTIME'
 need ((identity-state) -ceq 'OLD') 'REFUSAL_CHANGED_CODE_STATE'
}
$durable=snapshot-history
$release=$manifest
$PackageRoot=$env:PG_PACKAGE
$manifestPath=Join-Path $PackageRoot 'pg10-2-release-manifest.json'
$pythonCC=$env:PG_PYTHON
$pythonBaseCC=Join-Path $cc 'runtime\python312\python.exe'
$ccMutex=$null
$ccMutexHeld=$false
$installerSource=Get-Content -LiteralPath $env:PG_FULL_INSTALLER -Raw -Encoding UTF8
$cut=[regex]::Match($installerSource,'(?m)^verify-package\r?$')
if(-not $cut.Success){throw 'FUNCTION_TOP_LEVEL_BOUNDARY_MISSING'}
$installerSource=$installerSource.Substring(0,$cut.Index)
$definitions=[regex]::Matches($installerSource,'(?ms)^function\s+.*?(?=^function\s+|\z)')
foreach($definition in $definitions){Invoke-Expression $definition.Value}
$releaseSha=sha256 ([IO.File]::ReadAllBytes((Join-Path $env:PG_PACKAGE 'pg10-2-release-manifest.json')))
$oldBytes=@{}
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 $oldBytes[$path]=[IO.File]::ReadAllBytes($path)
}
$backup=Join-Path $root 'transaction'
$BackupRoot=$backup
& $env:PG_FULL_INSTALLER -mode check -PackageRoot $env:PG_PACKAGE
need ((identity-state) -ceq 'OLD') 'BASE12_NOT_OLD_BEFORE_INSTALL'
$refused=$false
try{verify-installed $true}catch{$refused=$_.Exception.Message -match 'PG10_2_NEW_IDENTITY_MISMATCH_'}
need $refused 'OLD_OR_SHARED_ACCEPTED_AS_CANONICAL_NEW'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
need ((identity-state) -ceq 'NEW') 'BASE13_NOT_NEW_AFTER_INSTALL'
verify-installed $true
$tx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($tx.status -ceq 'COMPLETED' -and $tx.coherent_before -eq $true) 'COHERENT_INSTALL_NOT_COMPLETED'
$backupDoc=Get-Content -LiteralPath (Join-Path $backup 'backup.json') -Raw|ConvertFrom-Json
need ($backupDoc.coherent_before -eq $true) 'BASE12_BACKUP_NOT_COHERENT'
assert-history-unchanged $durable
append-compatible-history 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' 'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee' 'REFUSED_PREFLIGHT'
$durable=snapshot-history
& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
need ((identity-state) -ceq 'OLD') 'BASE12_NOT_OLD_AFTER_ROLLBACK'
$rollbackTx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($rollbackTx.status -ceq 'ROLLED_BACK') 'ROLLBACK_NOT_COMPLETED'
assert-history-unchanged $durable
append-compatible-history 'cccccccccccccccccccccccccccccccc' 'ffffffffffffffffffffffffffffffff' 'EXECUTED'
$durable=snapshot-history
& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $backup
need ((identity-state) -ceq 'OLD') 'BASE12_NOT_OLD_AFTER_RECOVER'
$recoverTx=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
need ($recoverTx.status -ceq 'RECOVERED') 'RECOVER_NOT_COMPLETED'
assert-history-unchanged $durable
Write-Output 'PG10_2_BASE12_HISTORY_APPEND_PRESERVATION=PASS'
foreach($path in $oldBytes.Keys){
 need (([Convert]::ToBase64String([IO.File]::ReadAllBytes($path))) -ceq
       [Convert]::ToBase64String($oldBytes[$path])) ('BASE12_BYTES_NOT_RESTORED_'+$path)
}
need ($script:forbiddenCalls -eq 0) 'ARM_OR_HALT_OBSERVED'
Write-Output 'PG10_2_BASE12_OLD_NEW_ROLLBACK_RECOVER=PASS_COHERENT_SHARED_EXECUTION'
$unknownId='00000000000000000000000000000001'
$unknownPath=Join-Path $cc ('data\private\cc07-requests\'+$unknownId+'.jsonl')
write-known-request $unknownId 'FAILED_UNKNOWN'
assert-command-history-refused $unknownPath
write-resolved-request $unknownId
assert-restore-compatible
$interruptedId='00000000000000000000000000000002'
$interruptedPath=Join-Path $cc ('data\private\cc07-requests\'+$interruptedId+'.jsonl')
$interrupted=[ordered]@{schema='cc.v20.command-journal.v1';request_id=$interruptedId;utc=[datetimeoffset]::UtcNow.ToString('o');phase='prepared';robot='v20-shallow';action='pause'}
[IO.File]::WriteAllText($interruptedPath,(($interrupted|ConvertTo-Json -Compress)+"`n"),[Text.UTF8Encoding]::new($false))
assert-command-history-refused $interruptedPath
write-resolved-request $interruptedId
assert-restore-compatible
$corruptId='00000000000000000000000000000003'
$corruptPath=Join-Path $cc ('data\private\cc07-requests\'+$corruptId+'.jsonl')
[IO.File]::WriteAllText($corruptPath,'{"schema":"incompatible"}'+"`n",[Text.UTF8Encoding]::new($false))
assert-command-history-refused $corruptPath
[IO.File]::Move($corruptPath,$corruptPath+'.rejected')
$invalidArchive=Join-Path $v20 'robots\shallow\logs\archive\live-m15-incompatible.jsonl'
[IO.File]::WriteAllText($invalidArchive,'incompatible-archive',[Text.UTF8Encoding]::new($false))
assert-command-history-refused $invalidArchive
Write-Output 'PG10_2_BASE12_PENDING_UNKNOWN_HISTORY_GUARDS=PASS'
$liveItem=@($manifest.files|Where-Object {$_.source_path -ceq 'V20_TradingSystem_M15/v20_runtime/finam_live.py'})[0]
$livePath=target 'v20_runtime' $liveItem.source_path
$launcherItem=@($manifest.files|Where-Object {$_.role -ceq 'LAUNCHER'})[0]
$launcherPath=target 'v20_stage' $launcherItem.source_path
$executionItem=@($manifest.files|Where-Object {$_.source_path -ceq 'V20_TradingSystem_M15/v20_runtime/finam_execution.py'})[0]
$executionPath=target 'v20_runtime' $executionItem.source_path
$newLive=Join-Path $env:PG_PACKAGE ([string]$liveItem.package_path).Replace('/','\')
$newLauncher=Join-Path $env:PG_PACKAGE ([string]$launcherItem.package_path).Replace('/','\')
[IO.File]::WriteAllBytes($livePath,[IO.File]::ReadAllBytes($newLive))
need ((identity-state) -ceq 'MIXED') 'OLD_LAUNCHER_NEW_LIVE_NOT_MIXED'
$mixedBackup=Join-Path $root 'mixed-backup'
backup-targets $mixedBackup $false
$mixedDoc=Get-Content -LiteralPath (Join-Path $mixedBackup 'backup.json') -Raw|ConvertFrom-Json
$mixedTx=[ordered]@{schema='pg10.2.install-transaction.v1';id='0123456789abcdef0123456789abcdef';release_sha256=$mixedDoc.release_sha256;backup_sha256=sha256 ([IO.File]::ReadAllBytes((Join-Path $mixedBackup 'backup.json')));status='COMPLETED';coherent_before=$false;cc_was_running=$true;last_write_id='';created_utc=[datetimeoffset]::UtcNow.ToString('o');updated_utc=[datetimeoffset]::UtcNow.ToString('o')}
write-json (Join-Path $mixedBackup 'transaction.json') $mixedTx $false
$refused=$false
try{& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $mixedBackup}catch{$refused=$_.Exception.Message -match 'PG10_2_RECOVERY_POINT_NOT_COHERENT_FORWARD_INSTALL_REQUIRED'}
need $refused 'MIXED_BACKUP_ACCEPTED_AS_COHERENT_RECOVERY_POINT'
[IO.File]::WriteAllBytes($livePath,$oldBytes[$livePath])
[IO.File]::WriteAllBytes($launcherPath,[IO.File]::ReadAllBytes($newLauncher))
need ((identity-state) -ceq 'MIXED') 'NEW_LAUNCHER_OLD_LIVE_NOT_MIXED'
[IO.File]::WriteAllBytes($launcherPath,$oldBytes[$launcherPath])
[IO.File]::AppendAllText($executionPath,'substantive-change',[Text.UTF8Encoding]::new($false))
need ((installed-identity $executionItem $executionPath) -ceq 'UNKNOWN') 'UNKNOWN_EXECUTION_BECAME_SHARED'
$refused=$false
try{verify-installed $false}catch{$refused=$_.Exception.Message -match 'PG10_2_UNKNOWN_INSTALLED_IDENTITY_'}
need $refused 'UNKNOWN_EXECUTION_ACCEPTED'
[IO.File]::WriteAllBytes($executionPath,$oldBytes[$executionPath])
need ((identity-state) -ceq 'OLD') 'BASE12_FINAL_OLD_NOT_RESTORED'
Write-Output 'PG10_2_BASE12_MIXED_UNKNOWN_GUARDS=PASS'
[IO.File]::Move($invalidArchive,$invalidArchive+'.rejected')
$historyItem=@($manifest.files|Where-Object {$_.role -ceq 'CC_HISTORY'})[0]
$historyPath=target ([string]$historyItem.install) ([string]$historyItem.source_path)
need (Test-Path -LiteralPath $historyPath) 'OPTIONAL_HISTORY_BASELINE_MISSING'
[IO.File]::Delete($historyPath)
$optionalBackup=Join-Path $root 'optional-history-backup'
& $env:PG_FULL_INSTALLER -mode install -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup
need ((identity-state) -ceq 'NEW') 'OPTIONAL_HISTORY_NEW_INSTALL_FAILED'
& $env:PG_FULL_INSTALLER -mode rollback -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup
need (-not (Test-Path -LiteralPath $historyPath)) 'OPTIONAL_HISTORY_NEW_FILE_NOT_REMOVED'
need ((identity-state) -ceq 'OLD') 'OPTIONAL_HISTORY_ROLLBACK_NOT_OLD'
& $env:PG_FULL_INSTALLER -mode recover -PackageRoot $env:PG_PACKAGE -BackupRoot $optionalBackup
need (-not (Test-Path -LiteralPath $historyPath)) 'OPTIONAL_HISTORY_RECOVER_RECREATED_OLD_ABSENT_FILE'
need ((identity-state) -ceq 'OLD') 'OPTIONAL_HISTORY_RECOVER_NOT_OLD'
verify-installed $false
Write-Output 'PG10_2_OPTIONAL_HISTORY_ABSENT_ROLLBACK_RECOVER=PASS'
'''
            script = root / "base12-shared.ps1"
            harness = harness.replace("$script:", "$global:")
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root), PG_PACKAGE=str(package),
                               PG_FULL_INSTALLER=str(installer),
                               PG_OLD_TARGETS=str(old_targets), PG_SYNTHETIC_ADMIN="1",
                               PG_PYTHON=sys.executable)
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=90, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PG10_2_BASE12_OLD_NEW_ROLLBACK_RECOVER=PASS_COHERENT_SHARED_EXECUTION", result.stdout)
            self.assertIn("PG10_2_BASE12_HISTORY_APPEND_PRESERVATION=PASS", result.stdout)
            self.assertIn("PG10_2_BASE12_PENDING_UNKNOWN_HISTORY_GUARDS=PASS", result.stdout)
            self.assertIn("PG10_2_BASE12_MIXED_UNKNOWN_GUARDS=PASS", result.stdout)
            self.assertIn("PG10_2_OPTIONAL_HISTORY_ABSENT_ROLLBACK_RECOVER=PASS", result.stdout)

    def test_windows_real_git_lf_crlf_installed_identity_and_exact_restore(self):
        if os.name != "nt":
            self.skipTest("native Windows real Git installer identity scenario")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        live = "V20_TradingSystem_M15/v20_runtime/finam_live.py"
        execution = "V20_TradingSystem_M15/v20_runtime/finam_execution.py"
        with tempfile.TemporaryDirectory(prefix="pg10-2-real-git-identity-") as temporary:
            root = Path(temporary)
            package = root / "staging/package"
            derived = materialize_package(manifest, package, root / "build")
            old = historical_installed_bytes(manifest, root / "old-build")
            old[live] = old[live].replace(b"\n", b"\r\n")
            for row in manifest["files"]:
                if row["source_path"] not in old:
                    continue
                path = installed_target(root, row)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(old[row["source_path"]])
            expected = {
                "old-live-lf": (old[live].replace(b"\r\n", b"\n"),
                                "5d30270d3936fb52f58a61aa3abbf070d7df6b57"),
                "old-live-crlf": (old[live],
                                  "1eeb71cfaf81a56e65062a375ed9362fd805512a"),
                "old-execution-lf": (old[execution],
                                     "0fc4c454d55f37e4e87fd74e3370cbc1ad83b53f"),
                "old-execution-crlf": (old[execution].replace(b"\n", b"\r\n"),
                                       "36fc779e3a41e3cbe992d88de9802b2b237e17e6"),
                "new-live": (derived[live],
                             "8dc980aa483846302dd5268672de33eb4d79a96c"),
                "new-execution": (derived[execution],
                                  "40ebb639cb012700e5d347ceb74fb6e2404c9607"),
            }
            hashes = root / "real-git-hashes"
            hashes.mkdir()
            for name, (data, identity) in expected.items():
                path = hashes / name
                path.write_bytes(data)
                self.assertEqual(raw_git_blob(path, root), identity, name)
            outside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                                     cwd=root, capture_output=True, text=True, check=False)
            self.assertNotEqual(outside.returncode, 0, outside.stdout + outside.stderr)
            installer_text = (RELEASE / "pg10-2-all3-cc-install.ps1").read_text(encoding="utf-8")
            installer_text = installer_text.replace("C:\\V20Lab", "@V20@").replace("C:\\Control Center", "@CC@")
            installer_text = installer_text.replace("@V20@", str(root / "V20Lab")).replace("@CC@", str(root / "Control Center"))
            installer = root / "staging/pg10-2-all3-cc-install.ps1"
            installer.write_text(installer_text, encoding="utf-8-sig")
            harness = r'''
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$source=Get-Content -LiteralPath $env:PG_INSTALLER -Raw -Encoding UTF8
$cut=[regex]::Match($source,'(?m)^verify-package\r?$')
if(-not $cut.Success){throw 'FUNCTION_TOP_LEVEL_BOUNDARY_MISSING'}
$source=$source.Substring(0,$cut.Index)
$v20=Join-Path $env:PG_ROOT 'V20Lab'
$cc=Join-Path $env:PG_ROOT 'Control Center'
$panel=Join-Path $cc 'v20-preview-d80f2446'
$stage=Join-Path $v20 'pretrade-08\live-08'
$runtime=Join-Path $v20 'pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime'
$pythonCC=Join-Path $cc 'venv\Scripts\python.exe'
$pythonBaseCC=Join-Path $cc 'runtime\python312\python.exe'
$robots=@('v20-shallow','v20-obv','v20-inside')
$PackageRoot=$env:PG_PACKAGE
$BackupRoot=Join-Path $env:PG_ROOT 'backup'
$manifestPath=Join-Path $PackageRoot 'pg10-2-release-manifest.json'
$release=Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8|ConvertFrom-Json
$releaseSha=$null
$ccMutex=$null
$ccMutexHeld=$false
$definitions=[regex]::Matches($source,'(?ms)^function\s+.*?(?=^function\s+|\z)')
foreach($definition in $definitions){Invoke-Expression $definition.Value}
$releaseSha=sha256 ([IO.File]::ReadAllBytes($manifestPath))
$items=@($release.files|Where-Object {$_.install -ne 'none'})
$liveItem=@($release.files|Where-Object {$_.source_path -ceq 'V20_TradingSystem_M15/v20_runtime/finam_live.py'})[0]
$livePath=target 'v20_runtime' $liveItem.source_path
verify-installed $false
need ((identity-state) -ceq 'OLD') 'OLD_CRLF_LF_NOT_RECOGNIZED'
$refused=$false
try{verify-installed $true}catch{$refused=$_.Exception.Message -match 'PG10_2_NEW_IDENTITY_MISMATCH_'}
need $refused 'OLD_ACCEPTED_AS_CANONICAL_NEW'
$oldBytes=@{}
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 if(Test-Path -LiteralPath $path){$oldBytes[$path]=[IO.File]::ReadAllBytes($path)}
}
backup-targets $BackupRoot $true
$backup=backup-verify $BackupRoot
foreach($item in $items){
 $path=target ([string]$item.install) ([string]$item.source_path)
 [IO.Directory]::CreateDirectory((Split-Path $path -Parent))|Out-Null
 $new=Join-Path $PackageRoot ([string]$item.package_path).Replace('/','\')
 [IO.File]::WriteAllBytes($path,[IO.File]::ReadAllBytes($new))
}
verify-installed $true
need ((identity-state) -ceq 'NEW') 'CANONICAL_NEW_NOT_RECOGNIZED'
assert-targets-known $backup
restore-targets $BackupRoot $backup
verify-backup-installed $backup
foreach($path in $oldBytes.Keys){
 need (([Convert]::ToBase64String([IO.File]::ReadAllBytes($path))) -ceq
       [Convert]::ToBase64String($oldBytes[$path])) ('ORIGINAL_BYTES_CHANGED_'+$path)
}
foreach($item in @($items|Where-Object {$_.allow_absent -eq $true})){
 $path=target ([string]$item.install) ([string]$item.source_path)
 need (-not (Test-Path -LiteralPath $path)) 'ABSENT_OLD_FILE_NOT_REMOVED_BY_SHARED_RESTORE'
}
need ((identity-state) -ceq 'OLD') 'SHARED_ROLLBACK_RECOVERY_RESTORE_NOT_OLD'
Write-Output 'PG10_2_REAL_GIT_BACKUP_RECOVERY_ROLLBACK=PASS_EXACT_CRLF_LF_BYTES'
$newLive=Join-Path $PackageRoot ([string]$liveItem.package_path).Replace('/','\')
[IO.File]::WriteAllBytes($livePath,[IO.File]::ReadAllBytes($newLive))
need ((identity-state) -ceq 'MIXED') 'MIXED_STATE_NOT_RECOGNIZED'
verify-installed $false
[IO.File]::AppendAllText($livePath,'substantive-content-change',[Text.UTF8Encoding]::new($false))
need ((installed-identity $liveItem $livePath) -ceq 'UNKNOWN') 'SUBSTANTIVE_CHANGE_NOT_UNKNOWN'
$refused=$false
try{verify-installed $false}catch{$refused=$_.Exception.Message -match 'PG10_2_UNKNOWN_INSTALLED_IDENTITY_'}
need $refused 'SUBSTANTIVE_CHANGE_ACCEPTED_BY_VERIFY_INSTALLED'
$refused=$false
try{assert-targets-known $backup}catch{$refused=$_.Exception.Message -match 'PG10_2_UNKNOWN_TARGET_BYTES_'}
need $refused 'SUBSTANTIVE_CHANGE_ACCEPTED_BY_RECOVERY_ROLLBACK'
Write-Output 'PG10_2_REAL_GIT_OLD_NEW_MIXED_UNKNOWN=PASS'
[IO.File]::WriteAllBytes($livePath,$oldBytes[$livePath])
need ((identity-state) -ceq 'OLD') 'OLD_RESTORE_AFTER_NEGATIVE_WITNESS_FAILED'
foreach($name in $robots){
 $switch=Join-Path $v20 ('robots\'+$name.Substring(4)+'\safety\stage8-trading-kill-switch.json')
 [IO.Directory]::CreateDirectory((Split-Path $switch -Parent))|Out-Null
 [IO.File]::WriteAllText($switch,'{"state":"HALTED"}',[Text.UTF8Encoding]::new($false))
}
function Get-ScheduledTask{param($TaskName,$TaskPath,$ErrorAction);return [pscustomobject]@{State='Running'}}
$check=@(& $env:PG_INSTALLER -mode check -PackageRoot $PackageRoot) -join '|'
need ($check -match 'PG10_2_CHECK=PASS_PACKAGE_AND_KNOWN_OLD_OR_NEW_INSTALLED_BYTES_ONLY') ('REAL_CHECK_FAILED_'+$check)
need ($check -match 'PG10_2_LIVE_BROKER_PROTECTION=NOT_CHECKED') 'REAL_CHECK_BROKER_BOUNDARY_MISSING'
Write-Output 'PG10_2_REAL_GIT_CHECK_OUTSIDE_GIT_CHECKOUT=PASS_NO_FINAM'
'''
            script = root / "real-git-identity.ps1"
            script.write_text(harness, encoding="utf-8-sig")
            environment = os.environ.copy()
            environment.update(PG_ROOT=str(root), PG_PACKAGE=str(package),
                               PG_INSTALLER=str(installer))
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=root, env=environment, capture_output=True, text=True,
                timeout=60, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for marker in ("PG10_2_REAL_GIT_BACKUP_RECOVERY_ROLLBACK=PASS",
                           "PG10_2_REAL_GIT_OLD_NEW_MIXED_UNKNOWN=PASS",
                           "PG10_2_REAL_GIT_CHECK_OUTSIDE_GIT_CHECKOUT=PASS"):
                self.assertIn(marker, result.stdout)

    def test_new_powershell_files_parse_without_execution(self):
        if os.name != "nt":
            self.skipTest("native Windows PowerShell parser")
        for path in (RELEASE / "pg10-2-v20-08-live-launch.ps1",
                     RELEASE / "pg10-2-all3-cc-install.ps1"):
            literal = str(path).replace("'", "''")
            command = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::"
                       "ParseFile('" + literal + "',[ref]$t,[ref]$e);"
                       "if($e.Count){$e|Out-String|Write-Output;exit 1}")
            result = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive", "-command", command],
                capture_output=True, text=True, timeout=20, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
