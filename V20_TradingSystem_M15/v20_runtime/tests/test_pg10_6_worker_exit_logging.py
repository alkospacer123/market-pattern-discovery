import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
LAUNCHER = ROOT / "V20_TradingSystem_M15/V20-08/pg10-2-v20-08-live-launch.ps1"
MAX_LOG_BYTES = 1048576
ACCOUNT = "TEST_ACCOUNT"
TOKEN = "TEST_TOKEN"
ACCOUNT_HASH = hashlib.sha256(ACCOUNT.encode()).hexdigest()
WRAPPER = r'''param([string]$Root,[string]$Robot,[string]$AccountHash)
$ErrorActionPreference='Stop'
Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function write-json([string]$Path,[object]$Value){
    [IO.File]::WriteAllText($Path,($Value|ConvertTo-Json -Depth 6 -Compress),[Text.UTF8Encoding]::new($false))
}
$stage=Join-Path $Root 'pretrade-08\live-08'
$instance=Join-Path $Root ('robots\'+$Robot.Substring(4))
$manifest=Join-Path $stage 'LIVE_PREPARED.json'
$receipt=Join-Path $Root 'pretrade-08\DPAPI_TRADING_BINDINGS_REPORT.json'
$approval=Join-Path $instance 'safety\v20-live-authorization.json'
$secret=Join-Path $instance 'secrets\finam.dpapi.json'
write-json $manifest @{schema='v20.08.4.live_prepared.v1';source_commit='dd55f201b3e9a92ce5fa3f927289f5a5ef89366d';status='PASS_3_OF_3_OFFLINE_PREPARED';robots=@(@{robot=$Robot;account_sha256=$AccountHash})}
write-json $receipt @{schema='v20.08.1.dpapi_trading_bindings.v1';status='PASS_3_OF_3_DPAPI_LIVE_OFF';principal_sid=$sid;robots=@(@{robot=$Robot;account_sha256=$AccountHash;status='DPAPI_SID_BOUND_LIVE_OFF'})}
if($env:SYNTHETIC_SKIP_APPROVAL -ne '1'){
    write-json $approval @{schema='v20.08.4.live_authorization.v1';source_commit='dd55f201b3e9a92ce5fa3f927289f5a5ef89366d';robot_id=$Robot;account_sha256=$AccountHash;owner_approved=$true;risk_fraction='0.015'}
}
$account=ConvertTo-SecureString -String 'TEST_ACCOUNT' -AsPlainText -Force
$token=ConvertTo-SecureString -String 'TEST_TOKEN' -AsPlainText -Force
write-json $secret @{schema='v20.08.1.dpapi_finam_pair.v1';robot_id=$Robot;account_sha256=$AccountHash;principal_sid=$sid;account_dpapi=(ConvertFrom-SecureString $account);token_dpapi=(ConvertFrom-SecureString $token)}
function Get-ScheduledTask {
    param([string]$TaskName,[string]$TaskPath,[string]$ErrorAction)
    $self=Join-Path $Root 'pretrade-08\live-08\v20-08-live-launch.ps1'
    $expected='-noprofile -noninteractive -executionpolicy bypass -file "'+$self+'" -mode run -robot '+$Robot
    return [pscustomobject]@{
        State='Running'
        Principal=[pscustomobject]@{UserId=$sid}
        Actions=@([pscustomobject]@{Execute='powershell.exe';Arguments=$expected;WorkingDirectory=$instance})
    }
}
& (Join-Path $stage 'v20-08-live-launch.ps1') -mode run -robot $Robot
exit $LASTEXITCODE
'''
WORKER = r'''import os
behavior = os.environ["SYNTHETIC_WORKER_BEHAVIOR"]
if behavior == "normal":
    print("SYNTHETIC_NORMAL_COMPLETION", flush=True)
    raise SystemExit(0)
if behavior == "hold":
    print("v20_08_4_live=HOLD_SYNTHETIC_EXIT", flush=True)
    raise SystemExit(23)
if behavior == "exception":
    raise RuntimeError("RAW_FINAM_RESPONSE TEST_ACCOUNT TEST_TOKEN")
raise SystemExit(0)
'''


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


class WorkerExitLoggingTests(unittest.TestCase):
    def run_launcher(self, robot, behavior, prepare=None):
        with tempfile.TemporaryDirectory(prefix="base16-worker-exit-") as temporary:
            root = Path(temporary)
            stage = root / "pretrade-08/live-08"
            instance = root / "robots" / robot.removeprefix("v20-")
            logs = instance / "logs"
            live = root / "pretrade-08/live-runtime-08"
            runtime = live / "V20_TradingSystem_M15/v20_runtime"
            for directory in (stage, logs, instance / "safety", instance / "secrets", instance / "state", runtime, root / "source-raw"):
                directory.mkdir(parents=True, exist_ok=True)
            (instance / "state/v20-real-intents.sqlite3").write_bytes(b"synthetic identity")
            marker = b'{"state":"SYNTHETIC_DO_NOT_TOUCH"}\n'
            (logs / "live-m15.jsonl").write_bytes(marker)
            worker_path = runtime / "finam_live.py"
            execution_path = runtime / "finam_execution.py"
            worker_path.write_bytes(WORKER.encode().replace(b"\n", b"\r\n"))
            execution_path.write_bytes(b"# synthetic execution\r\n")
            launcher = LAUNCHER.read_bytes().replace(b"\r\n", b"\n")
            replacements = {
                b"$root='C:\\V20Lab'": ("$root='" + str(root) + "'").encode(),
                b"$python=Join-Path $root '.venv-raw\\scripts\\python.exe'": ("$python='" + sys.executable + "'").encode(),
                b"need ($env:OS -eq 'Windows_NT' -and $env:COMPUTERNAME -eq 'URIU-PC') 'V20_LIVE_WRONG_INTEL'": b"need ($env:OS -eq 'Windows_NT') 'V20_LIVE_WRONG_INTEL'",
                b"acd4a2748d6a698ca2c88762375c87325eaddc96": blob(worker_path.read_bytes()).encode(),
                b"6e6443369f90686d98ebedb8d36d49022e0f100c": blob(execution_path.read_bytes()).encode(),
            }
            for before, after in replacements.items():
                self.assertEqual(launcher.count(before), 1, before)
                launcher = launcher.replace(before, after, 1)
            launcher_path = stage / "v20-08-live-launch.ps1"
            launcher_path.write_bytes(launcher)
            wrapper_path = root / "invoke-fixture.ps1"
            wrapper_path.write_bytes(WRAPPER.encode())
            env = dict(os.environ, SYNTHETIC_WORKER_BEHAVIOR=behavior)
            env["PSModulePath"] = r"C:\Windows\System32\WindowsPowerShell\v1.0\Modules"
            env.pop("SYNTHETIC_SKIP_APPROVAL", None)
            diagnostic = logs / "worker-exit.jsonl"
            if prepare is not None:
                prepare(diagnostic, env)
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(wrapper_path), "-Root", str(root), "-Robot", robot, "-AccountHash", ACCOUNT_HASH],
                cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
            output = result.stdout + result.stderr
            self.assertNotIn("RAW_FINAM_RESPONSE", diagnostic.read_text(encoding="utf-8") if diagnostic.is_file() else "")
            self.assertEqual((logs / "live-m15.jsonl").read_bytes(), marker)
            return result.returncode, output, diagnostic.read_bytes() if diagnostic.is_file() else None

    def assert_safe_record(self, data, robot, exit_code, hold):
        self.assertIsNotNone(data)
        self.assertLessEqual(len(data), MAX_LOG_BYTES)
        self.assertNotIn(ACCOUNT.encode(), data)
        self.assertNotIn(TOKEN.encode(), data)
        self.assertNotIn(b"RAW_FINAM_RESPONSE", data)
        rows = [json.loads(line) for line in data.decode("utf-8").splitlines() if line]
        row = rows[-1]
        self.assertEqual(row["schema"], "v20.worker_exit.v1")
        self.assertEqual(row["robot"], robot)
        self.assertEqual(row["exit_code"], exit_code)
        self.assertEqual(row["hold_code"], hold)
        self.assertRegex(row["reason"], r"^[A-Z0-9_.]{1,160}$")
        self.assertRegex(row["utc"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        return row

    def test_normal_completion_writes_no_worker_diagnostic(self):
        code, output, data = self.run_launcher("v20-inside", "normal")
        self.assertEqual(code, 0, output)
        self.assertIn("SYNTHETIC_NORMAL_COMPLETION", output)
        self.assertIsNone(data)

    def test_nonzero_exit_code_and_hold_are_logged_for_all_robots(self):
        for robot in ("v20-shallow", "v20-obv", "v20-inside"):
            with self.subTest(robot=robot):
                prepare = None
                if robot == "v20-inside":
                    def prepare(diagnostic, env):
                        line = b'{"synthetic":"' + b"x" * 1000 + b'"}\n'
                        diagnostic.write_bytes(line * 1100)
                code, output, data = self.run_launcher(robot, "hold", prepare)
                self.assertEqual(code, 23, output)
                row = self.assert_safe_record(data, robot, 23, "HOLD_SYNTHETIC_EXIT")
                self.assertEqual(row["reason"], "V20_LIVE_MODULE_RETURNED_FAIL")

    def test_python_exception_is_logged_without_raw_error(self):
        code, output, data = self.run_launcher("v20-inside", "exception")
        self.assertEqual(code, 1, output)
        row = self.assert_safe_record(data, "v20-inside", 1, "UNKNOWN")
        self.assertEqual(row["reason"], "PYTHON_RUNTIMEERROR")

    def test_launch_failure_before_python_is_logged(self):
        def prepare(diagnostic, env):
            env["SYNTHETIC_SKIP_APPROVAL"] = "1"
        code, output, data = self.run_launcher("v20-shallow", "normal", prepare)
        self.assertEqual(code, 1, output)
        row = self.assert_safe_record(data, "v20-shallow", 1, "UNKNOWN")
        self.assertEqual(row["reason"], "V20_LIVE_IDENTITY_FILE_MISSING")

    def test_logging_failure_preserves_original_nonzero_exit(self):
        def prepare(diagnostic, env):
            diagnostic.mkdir()
        code, output, data = self.run_launcher("v20-obv", "hold", prepare)
        self.assertEqual(code, 23, output)
        self.assertIn("V20_LIVE_WORKER_DIAGNOSTIC_WRITE_FAILED", output)
        self.assertIsNone(data)


if __name__ == "__main__":
    unittest.main()
