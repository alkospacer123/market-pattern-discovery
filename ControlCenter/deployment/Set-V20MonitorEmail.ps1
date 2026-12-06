[CmdletBinding()]
param([switch]$SendTest)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
Import-Module Microsoft.PowerShell.Utility -Force -ErrorAction Stop
$root='C:\Control Center'
$private=Join-Path $root 'data\private'
$isAdmin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if(-not $isAdmin){throw 'CC_MONITOR_EMAIL_ADMIN_REQUIRED'}
$hostName=Read-Host 'SMTP host'
$portText=Read-Host 'SMTP port [587]'
$port=if([string]::IsNullOrWhiteSpace($portText)){587}else{[int]$portText}
$security=Read-Host 'TLS mode (starttls or ssl) [starttls]'
if([string]::IsNullOrWhiteSpace($security)){$security='starttls'}
$sender=Read-Host 'Sender address'
$recipientsText=Read-Host 'Recipients, comma separated'
$username=Read-Host 'SMTP username (may be empty)'
$secret=Read-Host 'SMTP application password' -AsSecureString
if($hostName -notmatch '^[A-Za-z0-9.-]+$' -or $port -lt 1 -or $port -gt 65535 -or
   $security -notin @('starttls','ssl') -or [string]::IsNullOrWhiteSpace($sender) -or
   $sender.Contains("`r") -or $sender.Contains("`n")){throw 'CC_MONITOR_EMAIL_INPUT_INVALID'}
$recipients=@($recipientsText.Split(',', [StringSplitOptions]::RemoveEmptyEntries) | ForEach-Object {$_.Trim()})
if($recipients.Count -lt 1 -or $recipients.Count -gt 5 -or ($recipients|Where-Object{$_ -match '[\r\n]'})){throw 'CC_MONITOR_EMAIL_RECIPIENTS_INVALID'}
Add-Type -AssemblyName System.Security
$ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try{
    $plain=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    $bytes=[Text.Encoding]::UTF8.GetBytes($plain)
    $encrypted=[Security.Cryptography.ProtectedData]::Protect($bytes,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
}finally{
    if($null -ne $ptr -and $ptr -ne [IntPtr]::Zero){[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)}
    if($null -ne $plain){$plain=$null}
}
$blobPath=Join-Path $private 'v20-monitor-smtp.dpapi'
$policyPath=Join-Path $private 'v20-monitor-policy.json'
function write-atomic([string]$path,[byte[]]$data){
    $temp=$path+'.tmp-'+[guid]::NewGuid().ToString('N')
    $stream=$null
    try{
        $stream=[IO.File]::Open($temp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        $stream.Write($data,0,$data.Length);$stream.Flush($true);$stream.Dispose();$stream=$null
        if(Test-Path -LiteralPath $path -PathType Leaf){
            $backup=$path+'.'+[guid]::NewGuid().ToString('N')+'.bak'
            try{[IO.File]::Replace($temp,$path,$backup)}finally{
                if(Test-Path -LiteralPath $backup){Remove-Item -LiteralPath $backup -Force}
            }
        }else{[IO.File]::Move($temp,$path)}
    }finally{
        if($null -ne $stream){$stream.Dispose()}
        if(Test-Path -LiteralPath $temp){Remove-Item -LiteralPath $temp -Force}
    }
}
write-atomic $blobPath $encrypted
$agentEnabled=$false
if(Test-Path -LiteralPath $policyPath){
    $old=Get-Content -LiteralPath $policyPath -Raw -Encoding UTF8|ConvertFrom-Json
    $agentEnabled=[bool]$old.agent_enabled
}
$policy=[ordered]@{schema_id='cc.v20.monitor-policy.v1';email_enabled=$true;agent_enabled=$agentEnabled;
    diagnostics_task='ControlCenter-V20-Diagnostics';host=$hostName;port=$port;security=$security;
    sender=$sender;recipients=$recipients;username=$username;secret_file=$blobPath}
write-atomic $policyPath ([Text.Encoding]::UTF8.GetBytes(($policy|ConvertTo-Json -Depth 4)))
Write-Output 'CC_MONITOR_EMAIL=CONFIGURED_DPAPI_CURRENT_USER'
if($SendTest){
    & (Join-Path $root 'venv\Scripts\python.exe') -I -B (Join-Path $root 'v20-preview-d80f2446\v20_monitor.py') --email-test
    if($LASTEXITCODE -ne 0){throw 'CC_MONITOR_EMAIL_TEST_FAILED'}
    Write-Output 'CC_MONITOR_EMAIL_TEST=SENT'
}
