# CC-07 independent Windows operator: NEVER import or launch from Streamlit.
# Staged source only. No production installation/ARM without separate acceptance.
[CmdletBinding()]
param(
 [ValidateSet('preview','execute')][string]$mode='preview',
 [ValidateSet('v20-shallow','v20-obv','v20-inside')][string]$robot='v20-shallow',
 [ValidateSet('start','pause','stop','restart','recover','reset')][string]$action='pause',
 [string]$requestid=''
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$operator='c:\v20lab\pretrade-08\live-08\v20-08-live-operator.ps1'
$launcher='c:\v20lab\pretrade-08\live-08\v20-08-live-launch.ps1'
$audit='c:\control center\data\control-audit'
$releaseRoot='c:\control center\data\private\cc07-requests'
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
function pin([string]$path,[string]$sha){
 need (test-path -literalpath $path -pathtype leaf) 'cc07_script_missing'
 need (-not [bool]((get-item -literalpath $path -force).attributes -band [io.fileattributes]::reparsepoint)) 'cc07_script_reparse'
 $hash=(& git.exe hash-object -- $path).trim()
 need ($lastexitcode -eq 0 -and $hash -ceq $sha) 'cc07_script_hash_mismatch'
}
function pin-one-of([string]$path,[string[]]$shas){
 need (test-path -literalpath $path -pathtype leaf) 'cc07_script_missing'
 need (-not [bool]((get-item -literalpath $path -force).attributes -band [io.fileattributes]::reparsepoint)) 'cc07_script_reparse'
 $hash=(& git.exe hash-object -- $path).trim()
 need ($lastexitcode -eq 0 -and ($shas -ccontains $hash)) 'cc07_script_hash_mismatch'
}
function trusted([string]$path){
 need (test-path -literalpath $path) 'cc07_trusted_path_missing'
 need (-not [bool]((get-item -literalpath $path -force).attributes -band [io.fileattributes]::reparsepoint)) 'cc07_reparse_forbidden'
 $acl=get-acl -literalpath $path
 need ($acl.getowner([security.principal.securityidentifier]).value -in @('S-1-5-18','S-1-5-32-544')) 'cc07_owner_untrusted'
 $w=[int64][security.accesscontrol.filesystemrights]::write -bor [int64][security.accesscontrol.filesystemrights]::delete -bor [int64][security.accesscontrol.filesystemrights]::changepermissions -bor [int64][security.accesscontrol.filesystemrights]::takeownership
 foreach($ace in $acl.getaccessrules($true,$true,[security.principal.securityidentifier])){
  if($ace.accesscontroltype -eq 'Allow' -and ([int64]$ace.filesystemrights -band $w) -and $ace.identityreference.value -notin @('S-1-5-18','S-1-5-32-544')){throw 'cc07_untrusted_writer'}
 }
}
function proof([bool]$allowArmedHalted=$false,[bool]$allowStoppedStart=$false,$p3After=$null) {
 # Native Windows PowerShell promotes child stderr to terminating errors with
 # ErrorActionPreference Stop. Capture check-only output under Continue and
 # verify the exact exit code and full stock evidence; no broad error masking.
 $previous=$ErrorActionPreference
 try{
  $ErrorActionPreference='Continue'
  $rows=@(& powershell.exe -noprofile -noninteractive -executionpolicy bypass -file $operator -mode check -robot $robot 2>&1)
  $checkexit=$lastexitcode
 }finally{$ErrorActionPreference=$previous}
 $lines=@($rows | foreach-object {[string]$_})
 $task=@($lines | where-object {$_ -match ('^v20_08_5_'+$robot+'_task=')})
 $switch=@($lines | where-object {$_ -match ('^v20_08_5_'+$robot+'_switch=')})
 $age=@($lines | where-object {$_ -match ('^v20_08_5_'+$robot+'_age_seconds=')})
 $cycle=@($lines | where-object {$_ -match ('^v20_08_5_'+$robot+'_cycle=')})
 $code=@($lines | where-object {$_ -match ('^v20_08_5_'+$robot+'_cycle_code=')})
 $banner=@($lines | where-object {$_ -ceq 'NO_ORDER_NO_CANCEL_NO_FINAM_API_NO_SQLITE_OPEN_NO_TASK_MUTATION_NO_REARM=YES'})
 need ($banner.count -eq 1) 'cc07_stock_readonly_banner_missing'
 # A reset only restricts entry. Do not require a live heartbeat from a dead Task.
 if($action -ceq 'reset'){
  need ($task.count -eq 1 -and $task[0] -cmatch '=(Running|Ready)$') 'cc07_reset_task_unknown'
  need ($switch.count -eq 1 -and $switch[0] -cmatch '=(HALTED|ARMED)$') 'cc07_switch_unknown'
  need ($age.count -eq 1 -and $age[0] -match '=-?[0-9]{1,10}$') 'cc07_cycle_age_unknown'
  need ($cycle.count -eq 1 -and $cycle[0] -cmatch '=(PASS|PENDING|HALTED|FAIL|UNKNOWN)$') 'cc07_cycle_unverified'
  $seconds=[long](([string]$age[0]).split('=')[-1])
  need ($seconds -ge -5) 'cc07_cycle_age_unknown'
  $limit=if($code.count -eq 1 -and $code[0] -match '=MOEX_CLOSED_PROTECTED_MONITOR$'){180}else{90}
  $kind=if($task[0] -match '=Ready$'){'READY'}elseif($seconds -gt $limit){'STALE'}else{'RUNNING'}
  $sw=([string]$switch[0]).split('=')[-1]
  $partial=($checkexit -eq 1 -and ($lines -join '|') -match 'V20_08_5_HEALTH_PARTIAL')
  $normal=($checkexit -eq 0 -and $kind -eq 'RUNNING' -and $sw -eq 'ARMED' -and $cycle[0] -match '=(PASS|PENDING)$')
  need ($normal -or $partial) 'cc07_reset_stock_untrusted'
  $prefix='v20_08_5_'+$robot+'_'
  $p3=$prefix+'cycle_code=HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR'
  need ($code.Count -le 1 -and ($cycle[0] -notmatch '=FAIL$' -or
        ($code.Count -eq 1 -and $code[0] -cmatch ('^'+$prefix+'cycle_code=[A-Za-z0-9_]+\z')))) 'cc07_reset_stock_untrusted'
  if($null -ne $p3After -or $code -contains $p3){
   need ($age[0] -cmatch ('^'+$prefix+'age_seconds=-?[0-9]{1,3}\z')) 'cc07_p3_time'
   need ($partial -and $seconds -le 90 -and $task[0] -ceq ($prefix+'task=Running') -and
         $switch[0] -ceq ($prefix+'switch=HALTED') -and $code.Count -eq 1) 'cc07_p3_state'
   $times=@($lines -cmatch ('^'+$prefix+'last_cycle_utc='))
   need ($times.Count -eq 1 -and $times[0] -cmatch '=(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,7})?(?:Z|\+00:00))\z') 'cc07_p3_time'
   $stamp=[datetimeoffset]::Parse($Matches[1],[cultureinfo]::InvariantCulture)
   $elapsed=([datetimeoffset]::UtcNow-$stamp).TotalSeconds
   need ($elapsed -ge -5 -and $elapsed -le 90) 'cc07_p3_time'
   if($null -ne $p3After){
    if($stamp -le $p3After){return 'P3_WAIT'}
    need ($cycle[0] -ceq ($prefix+'cycle=HALTED') -and
          $code[0] -ceq ($prefix+'cycle_code=HALTED_NO_NEW_ENTRIES')) 'cc07_p3_postflight'
   }else{
    need ($cycle[0] -ceq ($prefix+'cycle=FAIL') -and $code[0] -ceq $p3) 'cc07_p3_state'
    return 'P3_HALTED'
   }
  }
  return ($kind+'_'+$sw)
 }
 # RECOVER is explicit one-shot operator action, never a journal reset.
 # The stock V20 ARM independently enforces the durable halt and broker gate.
 # START may also use the existing, independently FLAT-gated recovery path.
 $failedStart=($action -ceq 'start' -and $cycle.count -eq 1 -and $cycle[0] -match '=FAIL$' -and
   $code.count -eq 1 -and ($task.count -eq 1 -and ($task[0] -match '=Running$' -or $code[0] -notmatch '=HALT_V20_LIVE_POST_FILL_RISK_HALTED$')) -and
   $code[0] -notmatch '_(UNKNOWN|UNTRUSTED)$' -and $switch.count -eq 1 -and $switch[0] -match '=HALTED$')
 if($allowStoppedStart -and ($action -ceq 'recover' -or $failedStart) -and $task.count -eq 1 -and
    [string]$task[0] -match '=(Ready|Running)$'){
  need ($switch.count -eq 1 -and [string]$switch[0] -match '=HALTED$') 'cc07_recovery_switch_not_halted'
  need ($checkexit -eq 1 -and ($lines -join '|') -match 'V20_08_5_HEALTH_PARTIAL') 'cc07_recovery_stock_check_untrusted'
  need ($cycle.count -eq 1 -and [string]$cycle[0] -match '=(HALTED|FAIL)$') 'cc07_recovery_requires_halted_or_failed_cycle'
  need ($age.count -eq 1 -and [string]$age[0] -match '=-?[0-9]{1,7}$') 'cc07_recovery_age_unknown'
  need ($code.count -eq 1) 'cc07_recovery_code_missing'
  if([string]$cycle[0] -match '=HALTED$'){
   # Normal worker cycles become HALTED_NO_NEW_ENTRIES after a historical
   # failure or operator PAUSE. Allow explicit recovery, but never infer
   # readiness from stale Running telemetry or a different halt code.
   need ([string]$code[0] -ceq ('v20_08_5_'+$robot+'_cycle_code=HALTED_NO_NEW_ENTRIES')) 'cc07_recovery_halt_code_untrusted'
   if([string]$task[0] -match '=Running$'){
    $seconds=[int](([string]$age[0]).split('=')[-1])
    need ($seconds -ge -5 -and $seconds -le 90) 'cc07_recovery_cycle_stale'
   }
  }else{
   # Preserve mixed-case stock error identifiers (e.g. HALT_RemoteDisconnected).
   # The V20 stock ARM still refuses unresolved durable execution_halt.
   need ([string]$code[0] -cmatch ('^v20_08_5_'+$robot+'_cycle_code=(HALT|FAULT|FINAM)_[A-Za-z0-9_]{3,80}$')) 'cc07_recovery_error_code_untrusted'
  }
  return 'RECOVERY_HALTED'
 }
 # CC-07 STOP leaves a Ready Task without fresh cycles. Only START may
 # recover Ready/HALTED; a stopped START retains the separate FINAM FLAT gate.
 if($allowStoppedStart -and $task.count -eq 1 -and [string]$task[0] -match '=Ready$'){
  need ($switch.count -eq 1 -and [string]$switch[0] -match '=HALTED$') 'cc07_stopped_switch_not_halted'
  need ($checkexit -eq 1 -and ($lines -join '|') -match 'V20_08_5_HEALTH_PARTIAL') 'cc07_stopped_check_not_partial'
  need ($cycle.count -eq 1 -and [string]$cycle[0] -match '=(PASS|PENDING|HALTED|FAIL)$') 'cc07_stopped_cycle_untrusted'
  need ($age.count -eq 1 -and [string]$age[0] -match '=-?[0-9]+$') 'cc07_stopped_cycle_age_unknown'
  if([string]$cycle[0] -match '=HALTED$'){
   need ($code.count -eq 1 -and [string]$code[0] -match '=HALTED_NO_NEW_ENTRIES$') 'cc07_stopped_halt_code_untrusted'
  }elseif([string]$cycle[0] -match '=PENDING$'){
   need ($code.count -eq 1) 'cc07_stopped_pending_code_untrusted'
   $pendingCode=([string]$code[0]).Split('=')[-1]
   need ($pendingCode -cin @('ENTRY_ACK_NEEDS_FILL_AND_STOP','ENTRY_ACK_AWAIT_BROKER_FILL','STOP_ACK_NEEDS_BROKER_PROOF','M15_EXIT_WITNESS_PENDING_RETRY','EXIT_POSTED_AWAIT_BROKER_FLAT','FROZEN_EXIT_ACK_KEEP_STOP_UNTIL_FLAT','STOP_CANCEL_WAIT_BROKER_NO_RETRANSMIT','CANCEL_ACK_REQUIRE_BROKER_NO_STOP_CONFIRMATION','R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK','PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP','PROTECT3_QUOTE_GET_FAILED_KEEP_OLD_STOP')) 'cc07_stopped_pending_code_untrusted'
  }elseif([string]$cycle[0] -match '=FAIL$'){
   # Known post-fill risk HALT may be recovered only by approved START,
   # after a separate fresh FINAM-FLAT proof. Other FAIL states stay blocked.
   need ($code.count -eq 1 -and [string]$code[0] -ceq ('v20_08_5_'+$robot+'_cycle_code=HALT_V20_LIVE_POST_FILL_RISK_HALTED')) 'cc07_stopped_risk_halt_untrusted'
  }else{
   need ($code.count -eq 0 -or ($code.count -eq 1 -and [string]$code[0] -match '=MOEX_CLOSED_PROTECTED_MONITOR$')) 'cc07_stopped_pass_code_untrusted'
  }
  return 'READY_HALTED'
 }
 need ($task.count -eq 1 -and [string]$task[0] -match '=Running$') 'cc07_task_not_running'
 need ($switch.count -eq 1 -and [string]$switch[0] -match '=HALTED$|=ARMED$') 'cc07_switch_unknown'
 need ($age.count -eq 1 -and [string]$age[0] -match '=(-?[0-9]+)$') 'cc07_cycle_age_unknown'
 $seconds=[int](([string]$age[0]).split('=')[-1])
 $ageLimit=if($code.count -eq 1 -and [string]$code[0] -match '=MOEX_CLOSED_PROTECTED_MONITOR$'){180}else{90}
 need ($seconds -ge -5 -and $seconds -le $ageLimit) 'cc07_cycle_stale'
 need ($cycle.count -eq 1) 'cc07_cycle_unverified'
 $switchstate=([string]$switch[0]).split('=')[-1]
 if($switchstate -ceq 'HALTED'){
  # Only the intentionally HALTED stock check may return exit=1.
  need ($checkexit -eq 1 -and ($lines -join '|') -match 'V20_08_5_HEALTH_PARTIAL' -and
   [string]$cycle[0] -match '=(PASS|PENDING|HALTED)$') 'cc07_check_not_expected_halted_partial'
  if([string]$cycle[0] -match '=HALTED$'){
   need ($code.count -eq 1 -and [string]$code[0] -match '=HALTED_NO_NEW_ENTRIES$') 'cc07_check_not_expected_halted_partial'
  }elseif([string]$cycle[0] -match '=PENDING$'){
   need ($code.count -eq 1) 'cc07_running_pending_code_untrusted'
   $pendingCode=([string]$code[0]).Split('=')[-1]
   need ($pendingCode -cin @('ENTRY_ACK_NEEDS_FILL_AND_STOP','ENTRY_ACK_AWAIT_BROKER_FILL','STOP_ACK_NEEDS_BROKER_PROOF','M15_EXIT_WITNESS_PENDING_RETRY','EXIT_POSTED_AWAIT_BROKER_FLAT','FROZEN_EXIT_ACK_KEEP_STOP_UNTIL_FLAT','STOP_CANCEL_WAIT_BROKER_NO_RETRANSMIT','CANCEL_ACK_REQUIRE_BROKER_NO_STOP_CONFIRMATION','R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK','PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP','PROTECT3_QUOTE_GET_FAILED_KEEP_OLD_STOP')) 'cc07_running_pending_code_untrusted'
  }else{
   need ($code.count -eq 0 -or ($code.count -eq 1 -and [string]$code[0] -match '=MOEX_CLOSED_PROTECTED_MONITOR$')) 'cc07_running_pass_code_untrusted'
  }
 }else{
  # Only the PAUSE preflight accepts a recent ARMED switch with an old HALTED
  # cycle. Never report this transitional state as successful START.
  $pending=($checkexit -eq 1 -and ($lines -join '|') -match 'V20_08_5_HEALTH_PARTIAL' -and
   [string]$cycle[0] -match '=HALTED$' -and $code.count -eq 1 -and
   [string]$code[0] -match '=HALTED_NO_NEW_ENTRIES$')
  if(-not ($allowArmedHalted -and $pending)){
   need ($checkexit -eq 0 -and [string]$cycle[0] -match '=(PASS|PENDING)$') 'cc07_armed_check_failed'
  }
 }
 return $switchstate
}
function settle([string]$target){
 # Bounded READONLY observation after one stock action. Never retry ARM,
 # an order, cancellation, restart, PAUSE or Task mutation.
 for($attempt=0;$attempt -lt 12;$attempt++){
  try{
   $got=proof
   need ($got -ceq $target) 'cc07_postflight_wrong_switch'
   return $got
  }catch{
   $code=$_.exception.message
   if($code -notin @('cc07_armed_check_failed','cc07_check_not_expected_halted_partial')){throw}
   if($attempt -eq 11){throw 'cc07_postflight_unsettled'}
   start-sleep -seconds 5
  }
 }
 throw 'cc07_postflight_unsettled'
}
function flat {
 $rows=@(& powershell.exe -noprofile -noninteractive -executionpolicy bypass -file $launcher -mode readonly -robot $robot 2>&1)
 $exitCode=$lastexitcode
 $positions=@($rows -match '^v20_08_4_positions=')
 $orders=@($rows -match '^v20_08_4_active_orders=')
 need ($exitCode -eq 0 -and $positions.count -eq 1 -and $positions[0] -ceq 'v20_08_4_positions=0' -and
       $orders.count -eq 1 -and $orders[0] -ceq 'v20_08_4_active_orders=0') 'cc07_broker_flat_not_proven'
}
function reset-preflight([string]$before,[bool]$uncertain){
 if($uncertain -or $before -like 'STALE_*'){flat}
}
function reset-robot([string]$before){
 # No ARM or RESTART here. For a stalled worker, preserve the two FLAT proofs.
 if($before -like '*_ARMED'){
  $result=@(& powershell.exe -noprofile -noninteractive -executionpolicy bypass -file $operator -mode stop -robot $robot 2>&1)
  need ($lastexitcode -eq 0 -and $result.count -eq 1 -and
        [string]$result[0] -ceq ('v20_08_5_'+$robot+'=HALTED_NEW_ENTRIES_WORKER_UNTOUCHED')) 'cc07_reset_halt_unconfirmed'
 }
 $current=proof
 need ($current -in @('STALE_HALTED','READY_HALTED','RUNNING_HALTED')) 'cc07_reset_switch_unconfirmed'
 if($current -ceq 'STALE_HALTED'){
  need ($before -like 'STALE_*') 'cc07_reset_new_stale'
  flat
  $current=proof
  if($current -ceq 'STALE_HALTED'){
   stop-scheduledtask -taskname $robot -taskpath '\' -erroraction stop
   for($wait=0;$wait -lt 10;$wait++){
    $current=proof
    if($current -ceq 'READY_HALTED'){break}
    start-sleep -seconds 1
   }
   need ($current -ceq 'READY_HALTED') 'cc07_task_still_running'
  }
 }
 need ($current -in @('READY_HALTED','RUNNING_HALTED')) 'cc07_reset_state_unknown'
 return $current
}
function audit([string]$phase,[string]$result){
 $log=join-path $audit 'v20-control.jsonl'
 if(test-path -literalpath $log){trusted $log}
 $row=[ordered]@{schema='cc.v20.audit.v1';utc=[datetimeoffset]::utcnow.tostring('o');request_id=$requestid;robot=$robot;action=$action;actor_sid=$sid;phase=$phase;result=$result}
 $data=[text.utf8encoding]::new($false).getbytes(($row|convertto-json -compress)+[environment]::newline)
 $stream=[io.filestream]::new($log,[io.filemode]::append,[io.fileaccess]::write,[io.fileshare]::none)
 try{$stream.write($data,0,$data.length);$stream.flush($true)}finally{$stream.dispose()}
}
function audit-history {
 $folder=join-path $audit 'archive'
 if(test-path -literalpath $folder){
  trusted $folder
  foreach($item in @(get-childitem -literalpath $folder -file | sort-object Name)){
   need ($item.Name -cmatch '^v20-control-\d{8}T\d{6}\.\d{6}Z-\d{8}T\d{6}\.\d{6}Z-[0-9]{1,12}-[a-f0-9]{64}\.jsonl$') 'cc07_audit_archive_invalid'
   foreach($line in @(get-content -literalpath $item.FullName -encoding utf8)){if($line){$line}}
  }
 }
 $current=join-path $audit 'v20-control.jsonl'
 if(test-path -literalpath $current){
  foreach($line in @(get-content -literalpath $current -encoding utf8)){if($line){$line}}
 }
}
function release {
 need ($requestid -cmatch '^[0-9a-f]{32}$') 'cc07_invalid_request_id'
 $release=join-path $releaseRoot ($requestid+'.release.json')
 trusted $release
 need ((get-item -literalpath $release).Length -le 1024) 'cc07_no_matching_release'
 $script:releaseText=get-content -literalpath $release -raw -encoding utf8
 $r=$script:releaseText | convertfrom-json
 need (-not ($r.psobject.properties.name -match '^p3_')) 'cc07_p3_release'
 need ($r.schema -ceq 'cc.v20.release.v1' -and $r.approved -ceq $true -and $r.robot -ceq $robot -and $r.action -ceq $action -and $r.request_id -ceq $requestid -and $r.actor_sid -ceq $sid) 'cc07_no_matching_release'
 $script:reconcile=($r.psobject.properties.name -contains 'reconcile' -and $r.reconcile -eq $true)
 $now=[datetimeoffset]::utcnow
 $issued=[datetimeoffset]$r.issued_utc
 $expires=[datetimeoffset]$r.expires_utc
 need ($issued -le $now.addseconds(30) -and $expires -ge $now -and $expires -le $issued.addminutes(5)) 'cc07_release_expired'
}
# PG10.8, PR 698 at 4563502d. The launcher checks module pins on disk.
# Check that the runner started after the files were installed and that
# its identity remains stable. This is not an in-memory build attestation.
function p3-worker {
 pin $launcher '831eab320c338a32704d47f12a42ebd8693f78ad'
 $run='-noprofile -noninteractive -executionpolicy bypass -file "'+$launcher+'" -mode run -robot '+$robot
 $pattern='^(?:"(?:[^"]*\\)?powershell\.exe"|(?:[^\s"]*\\)?powershell\.exe)\s+'+[regex]::Escape($run)+'$'
 $procs=@(Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='python.exe'" -ErrorAction Stop)
 $parent=@($procs | Where-Object {$_.Name -eq 'powershell.exe' -and $_.CommandLine -match $pattern})
 need ($parent.Count -eq 1) 'cc07_p3_worker'
 $python='C:\V20Lab\.venv-raw\scripts\python.exe'
 $argsRun='-B -m V20_TradingSystem_M15.v20_runtime.finam_live --root C:\V20Lab --robot '+$robot+' --source-commit dd55f201b3e9a92ce5fa3f927289f5a5ef89366d'
 $children=@($procs | Where-Object {$_.ParentProcessId -eq $parent[0].ProcessId -and $_.Name -eq 'python.exe'})
 need ($children.Count -eq 1 -and $children[0].ExecutablePath -eq $python -and
       $children[0].CommandLine -in @(($python+' '+$argsRun),('"'+$python+'" '+$argsRun))) 'cc07_p3_worker'
 $born=$parent[0].CreationDate.ToUniversalTime()
 need ($children[0].CreationDate.ToUniversalTime() -ge $born) 'cc07_p3_worker'
 $runtime='C:\V20Lab\pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime\'
 foreach($path in @($launcher,($runtime+'finam_live.py'),($runtime+'finam_execution.py'),($runtime+'r070_linked_sltp.py'))){
  $file=Get-Item -LiteralPath $path -Force
  need (-not ($file.Attributes -band [io.fileattributes]::ReparsePoint) -and
        $file.LastWriteTimeUtc -lt $born -and $file.CreationTimeUtc -lt $born) 'cc07_p3_worker'
 }
 return ($born.Ticks.ToString()+':'+$parent[0].ProcessId+':'+$children[0].ProcessId)
}
function p3-info {
 try{
  $rows=@(& powershell.exe -noprofile -noninteractive -executionpolicy bypass -file $launcher -mode p3info -robot $robot 2>&1)
 }catch{throw 'cc07_p3_info'}
 need ($LASTEXITCODE -eq 0 -and $rows.Count -eq 1 -and $rows[0] -is [string] -and
       $rows[0] -cmatch '^p3_case=([0-9a-f]{64})\z') 'cc07_p3_info'
 return $rows[0].Substring(8)
}
function bind-p3([string]$case){
 # Extend only the fresh CC-07 approval, without replacing the ACL-bearing
 # file or extending its expiry. Never accept a preselected case or verdict.
 need ($case -cmatch '^[0-9a-f]{64}\z' -and $action -ceq 'reset') 'cc07_p3_info'
 release
 need (-not $script:reconcile) 'cc07_p3_reconcile'
 $original=$script:releaseText | ConvertFrom-Json
 $issued=[datetimeoffset]$original.issued_utc
 $expires=[datetimeoffset]$original.expires_utc
 $now=[datetimeoffset]::UtcNow
 need ($original.approved -is [bool] -and $issued -le $now -and $expires -gt $now -and
       $expires -le $issued.AddSeconds(90)) 'cc07_p3_release'
 $path=Join-Path $releaseRoot ($requestid+'.release.json')
 $stream=[io.filestream]::new($path,'Open','ReadWrite','None')
 try{
  $bytes=[text.encoding]::ASCII.GetBytes($script:releaseText)
  $seen=[byte[]]::new($bytes.Length)
  need ($stream.Length -eq $bytes.Length -and $stream.Read($seen,0,$seen.Length) -eq $seen.Length -and
        [text.encoding]::ASCII.GetString($seen) -ceq $script:releaseText) 'cc07_p3_release'
  $json=$script:releaseText.TrimEnd()
  need ($json.EndsWith('}')) 'cc07_p3_release'
  $suffix=[text.encoding]::ASCII.GetBytes(',"p3_case":"'+$case+'","p3_verdict":"CHECK_TERMINAL"}')
  $stream.Position=$json.Length-1
  need ($stream.Position+$suffix.Length -le 1024) 'cc07_p3_release'
  $stream.Write($suffix,0,$suffix.Length)
  $stream.SetLength($stream.Position)
  $stream.Flush($true)
 }finally{$stream.Dispose()}
 trusted $path
}
function restore-p3([string]$case,[string]$worker){
 need ((proof) -ceq 'P3_HALTED' -and (p3-worker) -ceq $worker) 'cc07_p3_changed'
 bind-p3 $case
 $prior=$ErrorActionPreference
 try{
  $ErrorActionPreference='Continue'
  $rows=@(& powershell.exe -noprofile -noninteractive -executionpolicy bypass -file $launcher -mode p3reset -robot $robot -requestid $requestid 2>&1)
  $rc=$LASTEXITCODE
 }finally{$ErrorActionPreference=$prior}
 if($rc -ne 0){
  if($rows -ccontains 'v20_08_4_live=HOLD_STOP_NOT_EXACTLY_ACTIVE'){throw 'cc07_p3_account_unverified'}
  $errors=@($rows -cmatch '^v20_08_4_live=HOLD_P3_[A-Z0-9_]{1,60}\z')
  if($errors.Count -eq 1){throw ('cc07_'+$errors[0].Substring(19).ToLowerInvariant())}
  throw 'cc07_p3_failed'
 }
 need ($rows.Count -eq 1 -and $rows[0] -is [string] -and
       $rows[0] -ceq ('p3_reset=RESTORED_HALTED_'+$robot+'_'+$requestid)) 'cc07_p3_result'
 # The prior loop may still be visible. Only observe; never dispatch again.
 $after=[datetimeoffset]::UtcNow
 for($i=0;$i -lt 12;$i++){
  if($i){Start-Sleep -Seconds 4}
  $got=proof -p3After $after
  if($got -ceq 'P3_WAIT'){continue}
  need ($got -ceq 'RUNNING_HALTED' -and (p3-worker) -ceq $worker) 'cc07_p3_postflight'
  return $got
 }
 throw 'cc07_p3_postflight'
}

$entered=$false
$p3Mode=$false
$reconcile=$false
try {
need ($env:os -ceq 'Windows_NT' -and $env:computername -ceq 'URIU-PC') 'cc07_wrong_host'
pin $operator '06a855a449420a23c9017528e58acfa4aaaf8282'
# Known launcher blobs retain the pinned worker contract; BASE+16 adds safe exit diagnostics.
# Do not accept arbitrary V20 changes, bypass its own internal pinning, or mutate V20.
pin-one-of $launcher @(
 '90e2171bd425015b6b7fd7f5d8e97e331e8b64cb',
 'e68eba0b522a08493549a5cd9ed60d27188c700c',
 '0ea762e73b76e64255489e2bb5428c62397a6e55',
 '4e7498d2eacf0930d0ee1bbf6343883735f3aefb',
 'e1de4aad7a98cdc84768c1811131c3ad079d7d90',
 '3f017a7e697a9a9b1907bee0757cee77d33d466d',
 '1f5394203aab6c7c23f7dac95dc1ede99c871f25',
 'b4b9e2cb249075ef0e7a9b3923d6d510958f5295',
 'a1c867e79e96cfd0804ca38b199774ac4a9261cf',
 '39ce25658c39eb017a4ffdca1fcd304f3609a592',
 '99f61a4c1caaaa4a1ae83e495aecd0fcdb9b45da',
 '831eab320c338a32704d47f12a42ebd8693f78ad'
)
$sid=[security.principal.windowsidentity]::getcurrent().user.value
$task=get-scheduledtask -taskname $robot -taskpath '\' -erroraction stop
$taskSid=if([string]$task.principal.userid -match '^S-\d+-'){[string]$task.principal.userid}else{([security.principal.ntaccount]::new([string]$task.principal.userid)).translate([security.principal.securityidentifier]).value}
need ($sid -ceq $taskSid) 'cc07_operator_sid_mismatch'
$state=proof ($mode -eq 'execute' -and $action -eq 'pause') ($action -in @('start','recover'))
if($action -eq 'recover'){need ($state -ceq 'RECOVERY_HALTED') 'cc07_recovery_not_required'}
if($mode -eq 'preview'){
 if($action -eq 'reset'){
  write-output ('cc07_preview=pass robot='+$robot+' action=reset state='+$state)
  write-output 'cc07_no_finam_no_arm_no_task_mutation=yes'
  return
 }
 $previewTask=if($state -ceq 'READY_HALTED'){'ready'}elseif($state -ceq 'RECOVERY_HALTED'){'recovery'}else{'running'}
  $previewSwitch=if($state -in @('READY_HALTED','RECOVERY_HALTED')){'HALTED'}else{$state}
  write-output ('cc07_preview=pass robot='+$robot+' action='+$action+' task='+$previewTask+' switch='+$previewSwitch)
 write-output 'cc07_no_finam_no_arm_no_task_mutation=yes'
 return
}
need ($requestid -cmatch '^[a-z0-9][a-z0-9-]{0,47}$') 'cc07_invalid_request_id'
$identity=[security.principal.windowsprincipal]::new([security.principal.windowsidentity]::getcurrent())
need ($identity.isinrole([security.principal.windowsbuiltinrole]::administrator)) 'cc07_admin_required'
trusted $audit
# PAUSE is the only action that cannot ARM or strand a position. All other
# actions REQUIRE a separate fresh admin-owned approval, never UI input alone.
if($action -ne 'pause'){release}
$expected='cc07 '+$action+' '+$robot+' '+$requestid
$typed=read-host ('type exactly: '+$expected)
need ($typed -ceq $expected) 'cc07_confirmation_refused'
$mutex=[threading.mutex]::new($false,'Global\ControlCenter_CC07_V20')
$locked=$false
try{
 try{$locked=$mutex.waitone(0)}catch [threading.abandonedmutexexception]{throw 'cc07_abandoned_mutex'}
 need $locked 'cc07_command_in_progress'
 $log=join-path $audit 'v20-control.jsonl'
 if(test-path -literalpath $log){
  trusted $log
  need ((get-item -literalpath $log).length -le 4194304) 'cc07_audit_full'
 }
 foreach($line in @(audit-history)){
  $old=$line|convertfrom-json
  need ([string]$old.request_id -cne $requestid) 'cc07_duplicate_request_id'
 }
 $p3Mode=($state -ceq 'P3_HALTED')
 $state=proof ($action -eq 'pause') ($action -in @('start','recover'))
 if($action -eq 'recover'){need ($state -ceq 'RECOVERY_HALTED') 'cc07_recovery_not_required'}
 if($action -ne 'pause'){release}
 if($p3Mode -or $state -ceq 'P3_HALTED'){
  need ($p3Mode -and $state -ceq 'P3_HALTED') 'cc07_p3_changed'
  need (-not $reconcile) 'cc07_p3_reconcile'
  $worker=p3-worker
  $case=p3-info
 }
 if($action -eq 'reset' -and $reconcile){
  # Do not settle an unknown result over a surviving operator process.
  $others=@(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction Stop |
   where-object {$_.ProcessId -ne $PID -and $_.CommandLine -match '(?i)(cc07-v20-operator|v20-08-live-operator|v20-08-live-launch)\.ps1' -and
                 $_.CommandLine -match ('(?i)-robot\s+["'']?('+$robot+'|all)\b')})
  # The registered Task itself keeps one launcher in -mode run alive.
  # Only the exact stock worker is exempt. Any second match still blocks.
  $workerArgs='-noprofile -noninteractive -executionpolicy bypass -file "'+$launcher+'" -mode run -robot '+$robot
  $workerPattern='^(?:"(?:[^"]*\\)?powershell\.exe"|(?:[^\s"]*\\)?powershell\.exe)\s+'+[regex]::Escape($workerArgs)+'$'
  need ($others.count -eq 0 -or ($others.count -eq 1 -and
        [string]$others[0].CommandLine -match $workerPattern)) 'cc07_command_in_progress'
 }
 if($action -eq 'reset'){reset-preflight $state $reconcile}
 if($action -eq 'start' -and $state -eq 'RECOVERY_HALTED'){flat}
 if($action -in @('stop','restart','recover') -or
    ($action -eq 'start' -and $state -eq 'READY_HALTED')){flat}
 audit 'began' 'preflight_pass'
 $entered=$true
 try{
  if($action -eq 'reset'){
   if($p3Mode){
    $verified=restore-p3 $case $worker
    audit 'finished' 'p3_restored_running_halted'
    write-output ('cc09_p3=restored_'+$requestid)
   }else{
    $verified=reset-robot $state
    audit 'finished' ('verified_reset_'+$verified.ToLowerInvariant())
   }
   write-output ('cc09_state='+$verified)
   write-output 'cc07_result=verified_reset'
   return
  }
  if($action -eq 'pause' -and $state -ceq 'HALTED'){
   audit 'finished' 'already_halted_no_change'
   write-output 'cc07_result=already_halted_no_change'
   return
  }
  $modeStock=if($action -in @('pause','stop')){'stop'}elseif($action -eq 'recover'){'start'}else{$action}
  $rows=@(& powershell.exe -noprofile -noninteractive -executionpolicy bypass -file $operator -mode $modeStock -robot $robot 2>&1)
  need ($lastexitcode -eq 0) 'cc07_stock_operator_failed'
  if($action -eq 'stop'){
   # Stop is not V20 "stop": first HALT, then fresh broker flat proof.
   flat
   stop-scheduledtask -taskname $robot -taskpath '\' -erroraction stop
   $after=get-scheduledtask -taskname $robot -taskpath '\' -erroraction stop
   need ($after.state -ne 'Running') 'cc07_task_still_running'
  }else{
   $expected=if($action -eq 'pause'){'HALTED'}else{'ARMED'}
   $after=settle $expected
   if($action -eq 'pause'){need ($after -ceq 'HALTED') 'cc07_pause_not_verified'}
   if($action -in @('start','restart','recover')){need ($after -ceq 'ARMED') 'cc07_arm_not_verified'}
  }
  audit 'finished' ('verified_'+$action)
  write-output ('cc07_result=verified_'+$action)
 }catch{
  if($p3Mode){
   $reason=$_.Exception.Message
   if($reason -cnotmatch '^cc07_p3_[a-z0-9_]{1,60}\z'){$reason='cc07_p3_failed'}
   # An observation is never proof of a failed or committed transaction.
   try{$observed=proof}catch{$observed='unavailable'}
   write-output ('cc09_p3=unknown_'+$requestid+':'+$reason)
   audit 'finished' ('unknown_outcome_reconcile_manually_'+$reason+'_'+$observed)
  }else{
   audit 'finished' 'unknown_outcome_reconcile_manually'
  }
  throw
 }
}finally{
 if($locked){$mutex.releasemutex()}
 $mutex.dispose()
}

}catch{
 # A failed postflight can never be labelled a refusal, even if its code is identical.
 if(-not $entered -and $mode -ceq 'execute' -and $requestid -cmatch '^[a-f0-9]{32}$'){
  $reason=$_.Exception.Message
  if($reason -cnotmatch '^cc07_[a-z0-9_]+$'){$reason='cc07_preflight_unavailable'}
  write-output ('cc09_refused='+$requestid+':'+$reason)
  exit 3
 }
 throw
}
