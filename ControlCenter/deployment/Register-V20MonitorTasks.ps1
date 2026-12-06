[CmdletBinding()]
param([switch]$Register,[switch]$Rollback)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
Import-Module Microsoft.PowerShell.Utility -Force -ErrorAction Stop
$root='C:\Control Center'
$monitorName='ControlCenter-V20-Monitor'
$diagnosticsName='ControlCenter-V20-Diagnostics'
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
need (-not ($Register -and $Rollback)) 'CC_MONITOR_TASK_MODE_INVALID'
$monitorAction=New-ScheduledTaskAction -Execute (Join-Path $root 'venv\Scripts\python.exe') -Argument ('-I -B "'+(Join-Path $root 'v20-preview-d80f2446\v20_monitor.py')+'"') -WorkingDirectory (Join-Path $root 'v20-preview-d80f2446')
$diagnosticsAction=New-ScheduledTaskAction -Execute (Join-Path $root 'agent-tools\python312\python.exe') -Argument ('-I -B "'+(Join-Path $root 'autonomous\engineering_agent.py')+'"') -WorkingDirectory (Join-Path $root 'autonomous')
if($Rollback){
    foreach($pair in @(@($monitorName,'v20_monitor.py'),@($diagnosticsName,'engineering_agent.py'))){
        $task=Get-ScheduledTask -TaskName $pair[0] -TaskPath '\' -ErrorAction SilentlyContinue
        if($null -ne $task){
            need ($task.Actions[0].Arguments -match [regex]::Escape($pair[1])) 'CC_MONITOR_FOREIGN_TASK'
            Unregister-ScheduledTask -TaskName $pair[0] -TaskPath '\' -Confirm:$false -ErrorAction Stop
        }
    }
    Write-Output 'CC_MONITOR_TASK_ROLLBACK=PASS_NEW_TASKS_ONLY'
    return
}
$periodic=New-ScheduledTaskTrigger -Once -At '00:07' -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
$periodicSecond=New-ScheduledTaskTrigger -Once -At '00:37' -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
$daily=New-ScheduledTaskTrigger -Daily -At '18:00'
$monitorSettings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$diagnosticsSettings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if(-not $Register){
    Write-Output 'CC_MONITOR_TASK_PREVIEW=00:07_EVERY_30M_AND_18:00_MSK_IGNORENEW_NO_REGISTRATION'
    Write-Output ('monitor_action='+$monitorAction.Execute+' '+$monitorAction.Arguments)
    Write-Output ('diagnostics_action='+$diagnosticsAction.Execute+' '+$diagnosticsAction.Arguments)
    return
}
need (-not (Get-ScheduledTask -TaskName $monitorName -TaskPath '\' -ErrorAction SilentlyContinue)) 'CC_MONITOR_TASK_ALREADY_EXISTS'
need (-not (Get-ScheduledTask -TaskName $diagnosticsName -TaskPath '\' -ErrorAction SilentlyContinue)) 'CC_DIAGNOSTICS_TASK_ALREADY_EXISTS'
$monitorCredential=Get-Credential -UserName "$env:COMPUTERNAME\alkos" -Message 'Monitor principal: checks and SMTP only, no trading actions'
$diagnosticsCredential=Get-Credential -UserName "$env:COMPUTERNAME\ccpanel" -Message 'AppContainer diagnostics principal'
$monitorUser=$monitorCredential.UserName
$diagnosticsUser=$diagnosticsCredential.UserName
$account=Get-LocalUser -Name ($diagnosticsUser.Split('\')[-1]) -ErrorAction Stop
need ($account.Enabled) 'CC_DIAGNOSTICS_ACCOUNT_DISABLED'
$adminGroup=(Get-LocalGroup -SID 'S-1-5-32-544').Name
need (-not (Get-LocalGroupMember -Group $adminGroup | Where-Object {$_.SID.Value -eq $account.SID.Value})) 'CC_DIAGNOSTICS_ACCOUNT_PRIVILEGED'
$monitorPrincipal=New-ScheduledTaskPrincipal -UserId $monitorUser -LogonType Password -RunLevel Highest
$diagnosticsPrincipal=New-ScheduledTaskPrincipal -UserId $diagnosticsUser -LogonType Password -RunLevel Limited
$monitorTask=New-ScheduledTask -Action $monitorAction -Trigger @($periodic,$periodicSecond,$daily) -Principal $monitorPrincipal -Settings $monitorSettings -Description 'CC-only READONLY checks, SMTP alerts and daily 18:00 MSK report; no V20/FINAM/Task mutations'
$diagnosticsTask=New-ScheduledTask -Action $diagnosticsAction -Principal $diagnosticsPrincipal -Settings $diagnosticsSettings -Description 'On-demand AppContainer engineering worker; upstream read-only and fork-only PRs'
$monitorCreated=$false
try{
    Register-ScheduledTask -TaskName $monitorName -TaskPath '\' -InputObject $monitorTask -User $monitorUser -Password $monitorCredential.GetNetworkCredential().Password -ErrorAction Stop|Out-Null
    $monitorCreated=$true
    Register-ScheduledTask -TaskName $diagnosticsName -TaskPath '\' -InputObject $diagnosticsTask -User $diagnosticsUser -Password $diagnosticsCredential.GetNetworkCredential().Password -ErrorAction Stop|Out-Null
}catch{
    if($monitorCreated){Unregister-ScheduledTask -TaskName $monitorName -TaskPath '\' -Confirm:$false -ErrorAction SilentlyContinue}
    throw
}
Write-Output 'CC_MONITOR_TASKS=REGISTERED_MONITOR_NOT_STARTED_AGENT_NOT_ACTIVATED'
