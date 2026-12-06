[CmdletBinding()]
param(
    [ValidateSet('preview','install','rollback')][string]$mode='preview',
    [string]$PackageRoot,
    [string]$BackupRoot,
    [string]$InstallRoot='C:\Control Center',
    [switch]$ProvisionAgent,
    [switch]$SkipTasks
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
Import-Module Microsoft.PowerShell.Utility -Force -ErrorAction Stop
$root=$InstallRoot
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
function hash([string]$path){
    $sha=[Security.Cryptography.SHA256]::Create()
    $stream=$null
    try{
        $stream=[IO.File]::OpenRead($path)
        return ([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-','').ToLowerInvariant()
    }finally{
        if($null -ne $stream){$stream.Dispose()}
        $sha.Dispose()
    }
}
function target([string]$path){
    if($path.StartsWith('panel/')){return Join-Path $root ('v20-preview-d80f2446\'+$path.Substring(6).Replace('/','\'))}
    if($path.StartsWith('autonomous/')){return Join-Path $root ($path.Replace('/','\'))}
    if($path.StartsWith('deployment/')){return Join-Path $root ('monitoring-deployment\'+$path.Substring(11).Replace('/','\'))}
    if($path -ceq 'v20-monitor-manifest.json'){return Join-Path $root 'monitoring-deployment\v20-monitor-manifest.json'}
    throw 'CC_MONITOR_PACKAGE_PATH_INVALID'
}
function write-atomic([string]$path,[byte[]]$data){
    $parent=Split-Path -Parent $path
    if(-not (Test-Path -LiteralPath $parent -PathType Container)){New-Item -ItemType Directory -Path $parent -Force|Out-Null}
    need (-not ((Get-Item -LiteralPath $parent -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) 'CC_MONITOR_REPARSE_PARENT'
    $temp=Join-Path $parent ('.cc-monitor-'+[guid]::NewGuid().ToString('N')+'.tmp')
    $stream=$null
    try{
        $stream=[IO.File]::Open($temp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        $stream.Write($data,0,$data.Length)
        $stream.Flush($true)
        $stream.Dispose();$stream=$null
        [IO.File]::Move($temp,$path)
    }finally{
        if($null -ne $stream){$stream.Dispose()}
        if(Test-Path -LiteralPath $temp){Remove-Item -LiteralPath $temp -Force}
    }
}
function grant([string]$path,[string]$sid,[string]$rights){
    & icacls.exe $path /grant:r ('*'+$sid+':(OI)(CI)'+$rights) | Out-Null
    need ($LASTEXITCODE -eq 0) 'CC_MONITOR_ACL_FAILED'
}
function copy-tool-tree([string]$source,[string]$destination,[string[]]$pins){
    if(Test-Path -LiteralPath $destination){
        foreach($pin in $pins){need ((hash (Join-Path $destination $pin)) -ceq (hash (Join-Path $source $pin))) 'CC_MONITOR_TOOL_IDENTITY_MISMATCH'}
        return
    }
    need (Test-Path -LiteralPath $source -PathType Container) 'CC_MONITOR_TOOL_SOURCE_MISSING'
    Copy-Item -LiteralPath $source -Destination $destination -Recurse -ErrorAction Stop
    foreach($pin in $pins){need ((hash (Join-Path $destination $pin)) -ceq (hash (Join-Path $source $pin))) 'CC_MONITOR_TOOL_COPY_MISMATCH'}
}
function remove-new-tasks {
    $map=@{'ControlCenter-V20-Monitor'='v20_monitor.py';'ControlCenter-V20-Diagnostics'='engineering_agent.py'}
    foreach($name in $map.Keys){
        $task=Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
        if($null -ne $task){
            need (($task.Actions[0].Arguments -match [regex]::Escape($map[$name]))) 'CC_MONITOR_FOREIGN_TASK'
            Unregister-ScheduledTask -TaskName $name -TaskPath '\' -Confirm:$false -ErrorAction Stop
        }
    }
}
need ([IO.Path]::IsPathRooted($root)) 'CC_MONITOR_INSTALL_ROOT_INVALID'
need ($PSBoundParameters.ContainsKey('PackageRoot') -or $mode -eq 'rollback') 'CC_MONITOR_PACKAGE_REQUIRED'
$manifestPath=if($mode -eq 'rollback'){Join-Path $BackupRoot 'backup.json'}else{Join-Path $PackageRoot 'v20-monitor-manifest.json'}
need (Test-Path -LiteralPath $manifestPath -PathType Leaf) 'CC_MONITOR_MANIFEST_MISSING'
$manifest=Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if($mode -eq 'rollback'){
    need ($manifest.schema -ceq 'cc.v20.monitor-backup.v1') 'CC_MONITOR_BACKUP_INVALID'
    $records=@($manifest.records)
    foreach($record in $records){
        if(-not $record.existed){
            $current=$record.target
            if(Test-Path -LiteralPath $current){need ((hash $current) -ceq $record.new_sha256) 'CC_MONITOR_ROLLBACK_TARGET_CHANGED'}
        }
    }
    foreach($record in $records){
        if(-not $record.existed -and (Test-Path -LiteralPath $record.target)){
            Remove-Item -LiteralPath $record.target -Force -ErrorAction Stop
        }
    }
    if(-not $SkipTasks){remove-new-tasks}
    Write-Output 'CC_MONITOR_ROLLBACK=PASS_NEW_FILES_ONLY_DATA_RETAINED'
    return
}
need ($manifest.schema -ceq 'cc.v20.monitor-package.v1') 'CC_MONITOR_MANIFEST_INVALID'
need ($manifest.ttl_seconds -eq 300 -and $manifest.v20_runtime_changes -eq $false -and $manifest.existing_tasks_changes -eq $false) 'CC_MONITOR_BOUNDARY_INVALID'
$rows=@()
foreach($file in $manifest.files){
    $source=Join-Path $PackageRoot $file.package_path
    need (Test-Path -LiteralPath $source -PathType Leaf) 'CC_MONITOR_PACKAGE_FILE_MISSING'
    need ((hash $source) -ceq $file.raw_sha256) 'CC_MONITOR_PACKAGE_HASH_MISMATCH'
    $destination=target $file.package_path
    $exists=Test-Path -LiteralPath $destination -PathType Leaf
    if($exists){need ((hash $destination) -ceq $file.raw_sha256) 'CC_MONITOR_TARGET_EXISTS_DIFFERENT'}
    $rows+=,[pscustomobject]@{package_path=$file.package_path;source=$source;target=$destination;existed=$exists;new_sha256=$file.raw_sha256}
}
if($mode -eq 'preview'){
    foreach($row in $rows){Write-Output ('preview_target='+$row.target+' existed='+$row.existed)}
    Write-Output 'CC_MONITOR_PREVIEW=PASS_NO_WRITE_NO_TASKS_NO_AGENT_ACTIVATION'
    return
}
need ($PSBoundParameters.ContainsKey('BackupRoot') -and -not (Test-Path -LiteralPath $BackupRoot)) 'CC_MONITOR_BACKUP_ROOT_INVALID'
New-Item -ItemType Directory -Path $BackupRoot -ErrorAction Stop|Out-Null
$backup=[ordered]@{schema='cc.v20.monitor-backup.v1';package_manifest_sha256=(hash $manifestPath);records=$rows}
$backupText=$backup|ConvertTo-Json -Depth 6
[IO.File]::WriteAllText((Join-Path $BackupRoot 'backup.json'),$backupText,[Text.UTF8Encoding]::new($false))
need ((hash (Join-Path $BackupRoot 'backup.json')).Length -eq 64) 'CC_MONITOR_BACKUP_WRITE_FAILED'
foreach($row in $rows){
    if(-not $row.existed){write-atomic $row.target ([IO.File]::ReadAllBytes($row.source))}
    need ((hash $row.target) -ceq $row.new_sha256) 'CC_MONITOR_TARGET_VERIFY_FAILED'
}
$monitorData=Join-Path $root 'data\monitoring'
$engineering=Join-Path $root 'data\engineering'
$privatePolicy=Join-Path $root 'data\private\v20-monitor-policy.json'
foreach($folder in @($monitorData,(Join-Path $monitorData 'history'),(Join-Path $monitorData 'outbox'),$engineering,(Join-Path $engineering 'requests'),(Join-Path $engineering 'incidents'),(Join-Path $engineering 'home'))){
    if(-not (Test-Path -LiteralPath $folder)){New-Item -ItemType Directory -Path $folder -Force|Out-Null}
}
if(-not (Test-Path -LiteralPath $privatePolicy)){
    write-atomic $privatePolicy ([IO.File]::ReadAllBytes((Join-Path $PackageRoot 'deployment\v20-monitor-policy.example.json')))
}
$currentSid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $monitorData /inheritance:r /grant:r ('*S-1-5-18:(OI)(CI)F') ('*S-1-5-32-544:(OI)(CI)F') ('*'+$currentSid+':(OI)(CI)F')|Out-Null
need ($LASTEXITCODE -eq 0) 'CC_MONITOR_DATA_ACL_FAILED'
if($ProvisionAgent){
    $tools=Join-Path $root 'agent-tools'
    $pythonSource=Join-Path $root 'runtime\python312'
    $kimiSource=Join-Path $env:USERPROFILE '.kimi-code\bin'
    $ghSource='C:\Program Files\GitHub CLI'
    $gitSource='C:\Program Files\Git'
    copy-tool-tree $pythonSource (Join-Path $tools 'python312') @('python.exe','python312.dll')
    copy-tool-tree $kimiSource (Join-Path $tools 'kimi') @('kimi.exe','rg.exe')
    copy-tool-tree $ghSource (Join-Path $tools 'gh') @('gh.exe')
    copy-tool-tree $gitSource (Join-Path $tools 'git') @('cmd\git.exe','bin\bash.exe','mingw64\bin\git-remote-https.exe')
    $account=Get-LocalUser -Name 'ccpanel' -ErrorAction Stop
    $panelSid=$account.SID.Value
    $packageSid=& (Join-Path $tools 'python312\python.exe') -I -B -c "import sys;sys.path.insert(0,r'C:\Control Center\autonomous');from sandbox import package_sid;print(package_sid('ControlCenter.V20.Engineering'))"
    need ($LASTEXITCODE -eq 0 -and $packageSid -match '^S-1-15-2-') 'CC_MONITOR_APPCONTAINER_SID_FAILED'
    foreach($folder in @((Join-Path $root 'autonomous'),$tools)){
        grant $folder $panelSid 'RX'
        grant $folder $packageSid 'RX'
    }
    grant $engineering $panelSid 'F'
    grant $engineering $packageSid 'F'
    $kimiHome=Join-Path $engineering 'home\kimi'
    if(-not (Test-Path -LiteralPath $kimiHome)){New-Item -ItemType Directory -Path $kimiHome -Force|Out-Null}
    $kimiConfig=Join-Path $kimiHome 'config.toml'
    if(-not (Test-Path -LiteralPath $kimiConfig)){
        write-atomic $kimiConfig ([IO.File]::ReadAllBytes((Join-Path $PackageRoot 'autonomous\kimi-config.toml')))
    }
    Write-Output 'CC_MONITOR_AGENT_TOOLS=PROVISIONED_NOT_ACTIVATED'
}
Write-Output 'CC_MONITOR_INSTALL=PASS_NEW_FILES_ONLY_NO_TASK_REGISTRATION_NO_AGENT_ACTIVATION'
