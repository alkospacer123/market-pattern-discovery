"""BASE+17 log sharing regression: disposable logs only, no FINAM or Tasks."""
from contextlib import ExitStack, nullcontext
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

ROOT = Path(__file__).resolve().parents[3]
OPERATOR = ROOT / "V20_TradingSystem_M15/V20-08/v20-08-live-operator.ps1"
ROBOTS = ("v20-shallow", "v20-obv", "v20-inside")


@unittest.skipUnless(os.environ.get("V20_DERIVED_INCIDENT_TEST") == "1",
                     "derived workers only")
class LogAppendTests(unittest.TestCase):
    def test_one_cycle_one_record_on_open_retry_all_three(self):
        from V20_TradingSystem_M15.v20_runtime import finam_live as live
        for robot in ROBOTS:
            for fault in (False, True):
                with self.subTest(robot=robot, fault=fault), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp) / "V20Lab"
                    instance = root / "robots" / robot[4:]
                    output = instance / "logs/live-m15.jsonl"
                    output.parent.mkdir(parents=True)
                    account = "synthetic-account"
                    env = {"V20_FINAM_ACCOUNT": account, "V20_FINAM_TOKEN": "synthetic",
                           "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest()}
                    old_open = Path.open
                    attempts = []
                    def contested_open(path, *args, **kwargs):
                        if path == output and args == ("a",):
                            attempts.append(path)
                            if len(attempts) == 1:
                                raise PermissionError(13, "synthetic sharing conflict")
                        return old_open(path, *args, **kwargs)
                    with ExitStack() as stack:
                        stack.enter_context(patch.dict(os.environ, env))
                        stack.enter_context(patch.object(live, "V20LiveJournal",
                                            return_value=nullcontext(SimpleNamespace(instance_root=instance))))
                        stack.enter_context(patch.object(live, "V20FinamAPI"))
                        stack.enter_context(patch.object(live, "V20FinamReadAdapter",
                                            return_value=SimpleNamespace(authenticate=lambda: None)))
                        stack.enter_context(patch.object(live, "V20LiveTransport"))
                        stack.enter_context(patch.object(live, "_V20SwitchLock", return_value=nullcontext()))
                        cycle = stack.enter_context(patch.object(live, "run_cycle"))
                        if fault:
                            cycle.side_effect = live.FinamServerError("HTTP_503:GET")
                        else:
                            cycle.return_value = "WAIT_NEXT_M15_OPEN"
                        halt = stack.enter_context(patch.object(live, "emergency_halt"))
                        sleep = stack.enter_context(patch.object(live.time, "sleep"))
                        stack.enter_context(patch.object(Path, "open", contested_open))
                        self.assertEqual(live.run(root=root, robot=robot, source="0"*40, once=True), int(fault))
                        cycle.assert_called_once()
                        halt.assert_not_called()
                        sleep.assert_called_once_with(0.1)
                    self.assertEqual(len(attempts), 2)
                    rows = [json.loads(row) for row in output.read_text(encoding="utf-8").splitlines()]
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]["robot"], robot)
                    self.assertEqual(rows[0]["state"], "FAULT_FINAM_HTTP_503" if fault else "WAIT_NEXT_M15_OPEN")

    def test_no_retry_after_write_error_and_bounded_open_retry(self):
        from V20_TradingSystem_M15.v20_runtime import finam_live as live
        output = Mock()
        output.open.side_effect = PermissionError(13, "synthetic")
        with patch.object(live.time, "sleep") as sleep:
            with self.assertRaises(PermissionError):
                live._append_live_cycle_event(output, {"state": "TEST"})
            self.assertEqual(output.open.call_count, 21)
            self.assertEqual(sleep.call_count, 20)
        output.reset_mock()
        output.open.side_effect = None
        stream = MagicMock()
        output.open.return_value = stream
        stream.__enter__.return_value = stream
        stream.write.side_effect = PermissionError(13, "possible partial write")
        with self.assertRaises(PermissionError):
            live._append_live_cycle_event(output, {"state": "TEST"})
        output.open.assert_called_once()
        stream.write.assert_called_once()


@unittest.skipUnless(os.name == "nt", "native Windows sharing contracts")
class WindowsLogShareTests(unittest.TestCase):
    def test_real_writer_with_operator_read_handle_and_tail_count(self):
        script = r"""
param([string]$Operator,[string]$Python,[string]$Folder)
$ErrorActionPreference='Stop'
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($Operator,[ref]$tokens,[ref]$errors)
if($errors.Count){throw 'OPERATOR_PARSE_FAILED'}
foreach($fn in @('need','archive-descriptors','open-live-log','read-live-log-tail','log-attempts')){
    $node=$ast.Find({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fn},$true)
    if($null -eq $node){throw 'FUNCTION_MISSING'}
    Invoke-Expression $node.Extent.Text
}
foreach($robot in @('shallow','obv','inside')){
    $path=Join-Path $Folder ($robot+'.jsonl')
    [IO.File]::WriteAllText($path,('x' * 70000)+"`n"+'first'+"`n",[Text.Encoding]::UTF8)
    $bad=[IO.File]::Open($path,'Open','Read','Read')
    try{
        $ErrorActionPreference='Continue'
        & $Python -c "import sys; open(sys.argv[1],'a').close()" $path 2>&1 | Out-Null
        $ErrorActionPreference='Stop'
        if($LASTEXITCODE -eq 0){throw 'BASE16_SHARING_CONFLICT_NOT_REPRODUCED'}
    }finally{$bad.Dispose()}
    $good=open-live-log $path
    try{
        & $Python -c "import sys;open(sys.argv[1],'a').write('second\n')" $path
        if($LASTEXITCODE -ne 0){throw 'BASE17_WRITER_BLOCKED'}
    }finally{$good.Dispose()}
    $tail=@(read-live-log-tail $path 2)
    if(($tail -join '|') -cne 'first|second'){throw 'TAIL_MISMATCH'}
    if((log-attempts $path (Join-Path $Folder 'archive')) -ne 3){throw 'COUNT_MISMATCH'}
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.ps1"
            path.write_text(script, encoding="utf-8")
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(path), str(OPERATOR), sys.executable, tmp],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
