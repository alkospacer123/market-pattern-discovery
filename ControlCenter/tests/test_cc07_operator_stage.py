"""CC-07: independent Windows operator stage, not yet deployed or UI-callable."""
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PATH=ROOT/'controller/cc07-v20-operator.ps1'
SCRIPT=PATH.read_text(encoding='utf-8')

def test_action_semantics_and_immutable_v20_operator():
    assert "'start','pause','stop','restart','recover'" in SCRIPT
    assert "'preview','execute'" in SCRIPT
    assert "1c2e282dc7a010638dcbc7fb88e65f000470cfe5" in SCRIPT
    assert "67381ecf35f7dfb1d922c8528cf759e5b68676c4" not in SCRIPT
    assert "90e2171bd425015b6b7fd7f5d8e97e331e8b64cb" in SCRIPT
    assert "e68eba0b522a08493549a5cd9ed60d27188c700c" in SCRIPT
    assert "0ea762e73b76e64255489e2bb5428c62397a6e55" in SCRIPT
    assert "4e7498d2eacf0930d0ee1bbf6343883735f3aefb" in SCRIPT
    assert "e1de4aad7a98cdc84768c1811131c3ad079d7d90" in SCRIPT
    assert "3f017a7e697a9a9b1907bee0757cee77d33d466d" in SCRIPT
    assert "1f5394203aab6c7c23f7dac95dc1ede99c871f25" in SCRIPT
    assert "function pin-one-of(" in SCRIPT
    assert "($shas -ccontains $hash)" in SCRIPT
    assert "pin-one-of $launcher @(" in SCRIPT
    assert "$modeStock=if($action -in @('pause','stop')){'stop'}elseif($action -eq 'recover'){'start'}else{$action}" in SCRIPT
    assert "stop-scheduledtask" in SCRIPT
    assert "flat" in SCRIPT and "v20_08_4_active_orders=0" in SCRIPT
    assert "v20_08_4_positions=0" in SCRIPT

def test_admin_release_and_durable_audit_required_before_change():
    for required in (
        "cc07_admin_required", "cc07_operator_sid_mismatch",
        "cc07_no_matching_release", "cc07_release_expired",
        "cc07_duplicate_request_id", "cc07_confirmation_refused",
        "cc07_audit_full", "cc07_untrusted_writer",
        "$stream.flush($true)", "Global\\ControlCenter_CC07_V20",
        "audit 'began' 'preflight_pass'", "unknown_outcome_reconcile_manually",
    ):
        assert required in SCRIPT
    assert SCRIPT.index("if($action -ne 'pause'){release}") < SCRIPT.index("stop-scheduledtask")
    assert SCRIPT.index("audit 'began' 'preflight_pass'") < SCRIPT.index("$modeStock=if")

def test_not_called_by_streamlit_or_legacy_h1():
    ui=(ROOT/'v20_app.py').read_text(encoding='utf-8')
    assert "cc07-v20-operator" not in ui
    assert "stop-scheduledtask" not in ui.lower()
    assert "'c:\\tradingsystemlab" not in SCRIPT.lower()
    assert "'c:\\intradaylab" not in SCRIPT.lower()
    assert "mode='preview'" in SCRIPT
    assert not re.search(r'(^|\n)\s*(register-scheduledtask|start-scheduledtask|remove-item)\b',SCRIPT,re.I)

def test_windows_powershell_native_parser():
    import os
    import subprocess
    import pytest
    if os.name != 'nt':
        pytest.skip('native Windows PowerShell parser only')
    # Syntax only: ParseFile NEVER executes the operator or accesses FINAM.
    literal=str(PATH).replace("'", "''")
    command=("$errors=$null;$tokens=$null;"
             "[void][system.management.automation.language.parser]::parsefile('"
             +literal+"',[ref]$tokens,[ref]$errors);"
             "if($errors.count -ne 0){$errors|out-string|write-output;exit 1}")
    child=subprocess.run(['powershell.exe','-noprofile','-noninteractive',
                          '-command',command],
                         capture_output=True,text=True,timeout=15,check=False)
    assert child.returncode == 0, child.stdout+child.stderr


def test_halted_check_requires_exact_native_exit_and_brokerless_proof():
    """Regression: PowerShell's stderr must not abort before checking HALTED proof."""
    assert "$ErrorActionPreference='Continue'" in SCRIPT
    assert '$checkexit=$lastexitcode' in SCRIPT
    assert "V20_08_5_HEALTH_PARTIAL" in SCRIPT
    assert "HALTED_NO_NEW_ENTRIES" in SCRIPT
    assert "$checkexit -eq 1" in SCRIPT
    assert "$checkexit -eq 0" in SCRIPT
    assert "cc07_check_not_expected_halted_partial" in SCRIPT
    assert "cc07_armed_check_failed" in SCRIPT
    assert "cc07_stock_readonly_banner_missing" in SCRIPT
    assert "cc07_cycle_stale" in SCRIPT



def test_postflight_waits_for_one_verified_cycle_without_rearming():
    # CC-only settlement after a single stock ARM. No retry of stock execution.
    assert "function settle([string]$target)" in SCRIPT
    settle = SCRIPT.split("function settle([string]$target)", 1)[1].split("function flat {", 1)[0]
    assert "for($attempt=0;$attempt -lt 12;$attempt++)" in settle
    assert "start-sleep -seconds 5" in settle
    assert "cc07_postflight_unsettled" in settle
    assert "$got=proof" in settle
    assert "cc07_postflight_wrong_switch" in settle
    assert "powershell.exe" not in settle
    assert "stop-scheduledtask" not in settle
    assert "cc07_armed_check_failed" in settle
    assert "cc07_check_not_expected_halted_partial" in settle
    assert "$after=settle $expected" in SCRIPT
    assert "$state=proof ($action -eq 'pause')" in SCRIPT
    assert "$state=proof ($mode -eq 'execute' -and $action -eq 'pause')" in SCRIPT
    assert "if(-not ($allowArmedHalted -and $pending))" in SCRIPT


def test_native_halted_partial_and_negative_cases_without_real_v20(tmp_path):
    """Run extracted PowerShell function against mocked child (no V20 access)."""
    import os
    import subprocess
    import pytest
    if os.name != "nt":
        pytest.skip("native Windows PowerShell only")
    payload = r'''
$ErrorActionPreference='Stop'
$source=get-content -literalpath $env:cc07_source_file -raw -encoding utf8
$start=$source.indexof('function proof(')
$end=$source.indexof('function flat {')
if($start -lt 0 -or $end -le $start){throw 'proof_not_found'}
invoke-expression $source.substring($start,$end-$start)
function need([bool]$condition,[string]$code){if(-not $condition){throw $code}}
$robot='v20-shallow'
$operator='do-not-touch-v20.ps1'
function powershell.exe {
    'NO_ORDER_NO_CANCEL_NO_FINAM_API_NO_SQLITE_OPEN_NO_TASK_MUTATION_NO_REARM=YES'
    'v20_08_5_v20-shallow_task='+$script:mocktask
    'v20_08_5_v20-shallow_switch='+$script:mockswitch
    'v20_08_5_v20-shallow_age_seconds='+$script:mockage
    'v20_08_5_v20-shallow_cycle='+$script:mockcycle
    if($script:mockcode -ne ''){
        'v20_08_5_v20-shallow_cycle_code='+$script:mockcode
    }
    if($script:mockerror){
        write-error $script:mockerror
    }
    $global:lastexitcode=$script:mockexit
}
function testcase([string]$name,[int]$exit,[string]$err,[string]$task,[string]$age,[bool]$shouldpass){
    $script:mockswitch='HALTED'
    $script:mockcycle='HALTED'
    $script:mockcode='HALTED_NO_NEW_ENTRIES'
    $script:mockexit=$exit
    $script:mockerror=$err
    $script:mocktask=$task
    $script:mockage=$age
    $passed=$false
    try{$status=proof;$passed=($status -ceq 'HALTED')}catch{$passed=$false}
    if($passed -ne $shouldpass){throw ('cc07_native_wrong_result_'+$name)}
    write-output ('cc07_native_'+$name+'=pass')
}
testcase 'expected_halted' 1 'V20_08_5_HEALTH_PARTIAL' 'Running' '12' $true
testcase 'unexpected_nonzero' 1 'NOT_A_HEALTH_PARTIAL' 'Running' '12' $false
testcase 'healthy_exit_but_halted' 0 '' 'Running' '12' $false
testcase 'stale_halted' 1 'V20_08_5_HEALTH_PARTIAL' 'Running' '120' $false
testcase 'not_running' 1 'V20_08_5_HEALTH_PARTIAL' 'Ready' '12' $false

# Native mock: stopped Ready/HALTED may be old/stale but only START
# can revive it; other actions remain Running-only.
$script:mockswitch='HALTED'
$script:mockcycle='HALTED'
$script:mockcode='HALTED_NO_NEW_ENTRIES'
$script:mocktask='Ready'
$script:mockage='800'
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockexit=1
$accepted=$false
try{[void](proof)}catch{$accepted=$true}
if(-not $accepted){throw 'cc07_ready_default_accepted'}
if((proof $false $true) -cne 'READY_HALTED'){throw 'cc07_ready_start_refused'}
$script:mockswitch='ARMED'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_ready_armed_accepted'}
$script:mockswitch='HALTED'
$script:mockerror='WRONG_NATIVE_ERROR'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_ready_wrong_check_accepted'}
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockcycle='FAIL'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_ready_failed_cycle_accepted'}
$script:mockcycle='PASS'
$script:mockcode=''
if((proof $false $true) -cne 'READY_HALTED'){throw 'cc07_ready_last_pass_refused'}
write-output 'cc07_native_ready_start_only=pass'

# Recovery from the exact post-fill risk HALT is allowed for START only,
# but an unknown FAIL remains denied. Broker FLAT is checked by caller.
$script:mockswitch='HALTED'
$script:mocktask='Ready'
$script:mockcycle='FAIL'
$script:mockcode='HALT_V20_LIVE_POST_FILL_RISK_HALTED'
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockexit=1
$script:mockage='220'
try{$got=proof $false $true}catch{throw 'cc07_known_risk_halt_rejected'}
if($got -cne 'READY_HALTED'){throw 'cc07_known_risk_halt_wrong_status'}
$script:mockcode='HALT_UNKNOWN'
$rejected=$false
try{[void](proof $false $true)}catch{$rejected=$true}
if(-not $rejected){throw 'cc07_unknown_risk_halt_accepted'}
$script:mockcode='HALT_V20_LIVE_POST_FILL_RISK_HALTED'
$rejected=$false
try{[void](proof)}catch{$rejected=$true}
if(-not $rejected){throw 'cc07_risk_halt_nonstart_accepted'}
write-output 'cc07_native_risk_recovery=pass'

# RECOVER accepts a fresh known HALTED cycle or recognized FAIL; never ARMED/unknown/forged.
$action='recover'
$script:mockswitch='HALTED'
$script:mocktask='Ready'
$script:mockcycle='FAIL'
$script:mockcode='HALT_V20_LIVE_POST_FILL_RISK_HALTED'
$script:mockage='220'
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockexit=1
if((proof $false $true) -cne 'RECOVERY_HALTED'){throw 'cc07_recover_ready_refused'}
$script:mocktask='Running'
if((proof $false $true) -cne 'RECOVERY_HALTED'){throw 'cc07_recover_running_refused'}
$script:mockcode='FAULT_OPERATOR'
if((proof $false $true) -cne 'RECOVERY_HALTED'){throw 'cc07_recover_fault_refused'}
$script:mockcode='UNKNOWN_ERROR'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_recover_unknown_accepted'}
$script:mockcode='HALT_V20_LIVE_POST_FILL_RISK_HALTED'
$script:mockswitch='ARMED'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_recover_armed_accepted'}
$script:mockswitch='HALTED'
$script:mockcycle='PASS'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_recover_pass_accepted'}
$script:mockcycle='FAIL'
$script:mockerror='WRONG_NATIVE_ERROR'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_recover_partial_accepted'}
$action='start'
write-output 'cc07_native_recover=pass'

# Actual Intel regression: a worker remains Running/HALTED and its latest
# cycle is HALTED_NO_NEW_ENTRIES after the earlier failure.
$action='recover'
$script:mockswitch='HALTED'
$script:mocktask='Running'
$script:mockcycle='HALTED'
$script:mockcode='HALTED_NO_NEW_ENTRIES'
$script:mockage='12'
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockexit=1
if((proof $false $true) -cne 'RECOVERY_HALTED'){throw 'cc07_recover_running_halted_refused'}
$script:mockage='120'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_recover_stale_running_accepted'}
$script:mockage='12'
$script:mockcode='HALTED_UNKNOWN'
$refused=$false
try{[void](proof $false $true)}catch{$refused=$true}
if(-not $refused){throw 'cc07_recover_unknown_halted_accepted'}
$script:mockcode='HALTED_NO_NEW_ENTRIES'
$script:mocktask='Ready'
$script:mockage='800'
if((proof $false $true) -cne 'RECOVERY_HALTED'){throw 'cc07_recover_ready_halted_refused'}
$script:mocktask='Running'
$script:mockcycle='FAIL'
$script:mockcode='HALT_RemoteDisconnected'
$script:mockage='12'
if((proof $false $true) -cne 'RECOVERY_HALTED'){throw 'cc07_recover_mixed_case_fail_refused'}
$action='start'
write-output 'cc07_native_halted_recover=pass'

# Transitional ARMED/HALTED is unacceptable for START proof.
$script:mockswitch='ARMED'
$script:mockcycle='HALTED'
$script:mockcode='HALTED_NO_NEW_ENTRIES'
$script:mocktask='Running'
$script:mockage='12'
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockexit=1
$allowed=$false
try{$r=proof;$allowed=$true}catch{}
if($allowed){throw 'cc07_armed_old_cycle_not_refused'}
$r=proof $true
if($r -cne 'ARMED'){throw 'cc07_pause_transitional_not_accepted'}
write-output 'cc07_native_transitional_pause_only=pass'

# A HALTED switch is permission state; fresh PASS/PENDING cycles prove only
# continuing local protection and must not break PAUSE or its postflight.
$action='pause'
$script:mockswitch='HALTED'
$script:mocktask='Running'
$script:mockcycle='PASS'
$script:mockcode=''
$script:mockage='12'
$script:mockerror='V20_08_5_HEALTH_PARTIAL'
$script:mockexit=1
if((proof) -cne 'HALTED'){throw 'cc07_halted_pass_cycle_refused'}
$script:mockcycle='PENDING'
$script:mockcode='R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK'
if((proof) -cne 'HALTED'){throw 'cc07_halted_protect3_pending_refused'}
$script:mockcode='PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP'
if((proof) -cne 'HALTED'){throw 'cc07_halted_retained_stop_pending_refused'}
$script:mockcode='UNRECOGNIZED_PENDING'
$refused=$false
try{[void](proof)}catch{$refused=$true}
if(-not $refused){throw 'cc07_unknown_pending_accepted'}
$script:mockcycle='UNKNOWN'
$script:mockcode='UNRECOGNIZED_STATE'
$refused=$false
try{[void](proof)}catch{$refused=$true}
if(-not $refused){throw 'cc07_halted_unknown_cycle_accepted'}
write-output 'cc07_native_halted_pass_pending=pass'

# Market-closed protected polling runs every 120s. Accept only its exact code.
$script:mockswitch='ARMED'
$script:mockcycle='PASS'
$script:mockcode='MOEX_CLOSED_PROTECTED_MONITOR'
$script:mocktask='Running'
$script:mockage='120'
$script:mockerror=''
$script:mockexit=0
if((proof) -cne 'ARMED'){throw 'cc07_protected_120s_refused'}
$script:mockage='181'
$refused=$false
try{[void](proof)}catch{$refused=$true}
if(-not $refused){throw 'cc07_protected_stale_accepted'}
$script:mockage='120'
$script:mockcode='NONE'
$refused=$false
try{[void](proof)}catch{$refused=$true}
if(-not $refused){throw 'cc07_unprotected_120s_accepted'}
write-output 'cc07_native_protected_poll=pass'

'''
    script = tmp_path / "cc07-native-proof-test.ps1"
    script.write_text(payload, encoding="utf-8-sig")
    environment = os.environ.copy()
    environment["cc07_source_file"] = str(PATH)
    completed = subprocess.run(
        ["powershell.exe", "-noprofile", "-noninteractive",
         "-executionpolicy", "bypass", "-file", str(script)],
        cwd=tmp_path, env=environment,
        capture_output=True, text=True, timeout=25, check=False
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    for case in ("expected_halted", "unexpected_nonzero",
                 "healthy_exit_but_halted", "stale_halted", "not_running"):
        assert "cc07_native_" + case + "=pass" in completed.stdout
    assert "cc07_native_ready_start_only=pass" in completed.stdout
    assert "cc07_native_protected_poll=pass" in completed.stdout
    assert "cc07_native_risk_recovery=pass" in completed.stdout
    assert "cc07_native_recover=pass" in completed.stdout
    assert "cc07_native_halted_recover=pass" in completed.stdout
    assert "cc07_native_halted_pass_pending=pass" in completed.stdout

def test_stopped_task_start_only_guard():
    assert "if($allowStoppedStart -and $task.count -eq 1" in SCRIPT
    assert "cc07_stopped_switch_not_halted" in SCRIPT
    assert "cc07_stopped_check_not_partial" in SCRIPT
    assert "cc07_stopped_cycle_untrusted" in SCRIPT
    assert "cc07_stopped_risk_halt_untrusted" in SCRIPT
    assert "cc07_recovery_error_code_untrusted" in SCRIPT
    assert "cc07_recovery_halt_code_untrusted" in SCRIPT
    assert "cc07_recovery_cycle_stale" in SCRIPT
    assert "cc07_recovery_not_required" in SCRIPT
    assert "HALT_V20_LIVE_POST_FILL_RISK_HALTED" in SCRIPT
    assert "$state=proof ($action -eq 'pause') ($action -in @('start','recover'))" in SCRIPT
    assert "if($action -ne 'pause'){release}" in SCRIPT
    assert "($action -eq 'start' -and $state -eq 'READY_HALTED')){flat}" in SCRIPT


def test_start_flat_gate_matches_worker_state_without_real_v20(tmp_path):
    import os
    import subprocess
    import pytest
    if os.name != "nt":
        pytest.skip("native Windows PowerShell only")
    payload = r'''
$ErrorActionPreference='Stop'
$source=Get-Content -LiteralPath $env:CC07_SOURCE_FILE -Raw -Encoding UTF8
$needle='if($action -in @(''stop'',''restart'',''recover'') -or'
$start=$source.IndexOf($needle,[StringComparison]::Ordinal)
$end=$source.IndexOf('{flat}',$start,[StringComparison]::Ordinal)+6
if($start -lt 0 -or $end -lt 6){throw 'CC07_FLAT_GATE_NOT_FOUND'}
$gate=$source.Substring($start,$end-$start)
function flat {$script:flatCalls++}
$cases=@(
 @('start','HALTED',0),
 @('start','READY_HALTED',1),
 @('stop','HALTED',1),
 @('restart','HALTED',1),
 @('recover','RECOVERY_HALTED',1)
)
foreach($case in $cases){
 $action=[string]$case[0]
 $state=[string]$case[1]
 $script:flatCalls=0
 Invoke-Expression $gate
 if($script:flatCalls -ne [int]$case[2]){throw ('CC07_FLAT_GATE_WRONG_'+$action+'_'+$state)}
}
Write-Output 'CC07_BASE15_START_FLAT_SCOPE=PASS_NO_V20_NO_FINAM'
'''
    script = tmp_path / "cc07-base15-flat-gate.ps1"
    script.write_text(payload, encoding="utf-8-sig")
    environment = dict(os.environ, CC07_SOURCE_FILE=str(PATH))
    completed = subprocess.run(
        ["powershell.exe", "-noprofile", "-noninteractive",
         "-executionpolicy", "bypass", "-file", str(script)],
        cwd=tmp_path, env=environment, capture_output=True, text=True,
        timeout=15, check=False)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "CC07_BASE15_START_FLAT_SCOPE=PASS_NO_V20_NO_FINAM" in completed.stdout


def test_stock_start_accepts_only_clean_or_protected_arm_proof(tmp_path):
    import os
    import subprocess
    import pytest
    if os.name != "nt":
        pytest.skip("native Windows PowerShell only")
    stock = ROOT.parent / "V20_TradingSystem_M15/V20-08/v20-08-live-operator.ps1"
    payload = r'''
$ErrorActionPreference='Stop'
$source=Get-Content -LiteralPath $env:STOCK_OPERATOR_FILE -Raw -Encoding UTF8
$needle='    $up=@(call-launcher $name ''arm'')'
$start=$source.IndexOf($needle,[StringComparison]::Ordinal)
if($start -lt 0){throw 'STOCK_START_BLOCK_NOT_FOUND'}
$end=$source.IndexOf("`n",$start)
$next=$source.IndexOf('    Write-Output',$end+1,[StringComparison]::Ordinal)
$end=$source.IndexOf("`n",$next)
$block=$source.Substring($start,$end-$start)
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$name='v20-shallow'
function call-launcher {
 return @('v20_08_4_switch=ARMED_'+$name+'_'+$script:marker)
}
foreach($marker in @('BROKER_CLEAN','BROKER_PROTECTED')){
 $script:marker=$marker
 $result=Invoke-Expression $block
 if($result -cne 'v20_08_5_v20-shallow=PASS_RUNNING_ARMED'){throw 'STOCK_VALID_MARKER_REFUSED'}
}
$script:marker='UNRECOGNIZED'
$refused=$false
try{Invoke-Expression $block}catch{$refused=$_.Exception.Message -ceq 'V20_08_5_START_ARM_FAIL'}
if(-not $refused){throw 'STOCK_UNKNOWN_MARKER_ACCEPTED'}
Write-Output 'V20_BASE15_STOCK_START_PROTECTED=PASS_NO_FINAM'
'''
    script = tmp_path / "v20-base15-stock-start.ps1"
    script.write_text(payload, encoding="utf-8-sig")
    environment = dict(os.environ, STOCK_OPERATOR_FILE=str(stock))
    completed = subprocess.run(
        ["powershell.exe", "-noprofile", "-noninteractive",
         "-executionpolicy", "bypass", "-file", str(script)],
        cwd=tmp_path, env=environment, capture_output=True, text=True,
        timeout=15, check=False)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "V20_BASE15_STOCK_START_PROTECTED=PASS_NO_FINAM" in completed.stdout
