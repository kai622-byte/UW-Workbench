# Run as a standard user in a disposable Windows 11 x64 profile. No policy changes.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$setup = (Resolve-Path -LiteralPath $Installer).Path
if ((Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash -ne $Sha256) {
    throw 'Installer checksum mismatch.'
}
$root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'UW Workbench Preview'
$state = Join-Path $root 'State'
$exe = Join-Path $root 'Program\Workbench.exe'
$python = Join-Path $root 'Program\python\python.exe'
$probe = Join-Path $PSScriptRoot 'windows-probe.py'
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\UWWorkbenchPreview'
$link = Join-Path ([Environment]::GetFolderPath('Programs')) 'UW Workbench Preview.lnk'
foreach ($path in @($root,$key,$link)) {
    if (Test-Path -LiteralPath $path) { throw 'Use a fresh disposable account. An installation already exists.' }
}
if (!(Test-Path -LiteralPath $probe)) { throw 'Keep windows-probe.py beside the smoke script.' }

function Invoke-Tool([string]$File, [string[]]$Options, [int]$Expected = 0) {
    $process = Start-Process -FilePath $File -ArgumentList $Options -PassThru
    $null = $process.Handle
    if (!$process.WaitForExit(180000)) { throw "Timed out waiting for $File $Options" }
    if ($process.ExitCode -ne $Expected) { throw "$File $Options returned $($process.ExitCode), expected $Expected" }
}

function Install-Preview {
    Invoke-Tool $setup @('--silent')
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $entry = Get-ItemProperty -LiteralPath $key
    if ($shortcut.TargetPath -ne $exe -or $entry.QuietUninstallString -ne ('"' + $exe + '" --uninstall --silent')) {
        throw 'Incorrect per-user registration.'
    }
    $metadata = Get-Content -Raw -LiteralPath (Join-Path $root 'Program\manifest.json') | ConvertFrom-Json
    if ($metadata.version -ne $entry.DisplayVersion) { throw 'Version mismatch.' }
    $acl = Get-Acl -LiteralPath $root
    if (!$acl.AreAccessRulesProtected -or $acl.Access.Count -ne 1) { throw 'Unexpected permissions.' }
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value) {
        throw 'Wrong owner.'
    }
    Write-Output 'Installation, registration and protected directory passed.'
}

function Wait-Listener($Process, [string]$Phase) {
    $marker = Join-Path $state ($Phase + '.port')
    for ($n = 0; $n -lt 1200; $n++) {
        if ($Process.HasExited) { throw "Launcher exited early with $($Process.ExitCode) during $Phase" }
        if (Test-Path -LiteralPath $marker) {
            $port = [int](Get-Content -LiteralPath $marker -Raw)
            $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen)
            if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1') {
                throw 'Expected only one IPv4 loopback listener.'
            }
            return
        }
        Start-Sleep -Milliseconds 250
    }
    throw "Timed out waiting for $Phase"
}

function Invoke-Probe([string]$Phase) {
    & $python -I -B -X utf8 $probe $Phase $state
    if ($LASTEXITCODE -ne 0) { throw "Failed during $Phase" }
}

function Test-Launch([string]$Mode) {
    $app = Start-Process -FilePath $exe -ArgumentList '--no-browser' -PassThru
    $null = $app.Handle
    try {
        if ($Mode -eq 'first') {
            Wait-Listener $app 'setup'
            Invoke-Probe 'setup'
        }
        Wait-Listener $app 'app'
        Invoke-Tool $setup @('--silent') 2
        Invoke-Tool $exe @('--uninstall','--silent') 2
        Invoke-Tool $exe @('--no-browser') 2
        Invoke-Probe $Mode
    } finally {
        if (!$app.HasExited) {
            Invoke-Tool $exe @('--stop')
            if (!$app.WaitForExit(180000)) { throw 'Graceful stop timed out.' }
        }
    }
    if ($app.ExitCode -ne 0) { throw "Launcher exited with $($app.ExitCode)" }
    foreach ($name in @('app.port','setup.port','setup.code','administrator.code','underwriter.code','database\data\postmaster.pid')) {
        if (Test-Path -LiteralPath (Join-Path $state $name)) { throw "Shutdown left $name" }
    }
    Write-Output 'Exclusive operation and clean shutdown passed.'
}

function Remove-Preview {
    Invoke-Tool $exe @('--uninstall','--silent')
    foreach ($path in @($key,$link,(Join-Path $root 'Program'))) {
        if (Test-Path -LiteralPath $path) { throw 'Removal left registration or program files.' }
    }
    if ((Get-FileHash -LiteralPath $profileFile).Hash -ne $savedHash) { throw 'Profile changed.' }
    foreach ($name in @('applied.sha256','database\cluster.id','originals')) {
        if (!(Test-Path -LiteralPath (Join-Path $state $name))) { throw "Removal lost $name" }
    }
    Write-Output 'Program removed. Paired state preserved.'
}

Install-Preview
Test-Launch 'first'
$profileFile = Join-Path $state 'profile.json'
$savedHash = (Get-FileHash -LiteralPath $profileFile).Hash
$testFile = Join-Path $state 'empty-test-file'
New-Item -ItemType File -Path $testFile | Out-Null
try {
    & "$env:SystemRoot\System32\icacls.exe" $testFile /grant '*S-1-5-32-545:R' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not stage the access test.' }
    Invoke-Tool $exe @('--no-browser') 3
} finally {
    Remove-Item -LiteralPath $testFile
}
$build = Join-Path $root 'build'
$old = [IO.File]::ReadAllText($build)
try {
    [IO.File]::WriteAllText($build, '999999')
    Invoke-Tool $setup @('--silent') 4
} finally {
    [IO.File]::WriteAllText($build, $old)
}
[IO.File]::AppendAllText((Join-Path $root 'Program\setup\setup.html'), 'tampered')
Invoke-Tool $exe @('--no-browser') 5
Install-Preview
Move-Item -LiteralPath (Join-Path $root 'Program') -Destination (Join-Path $root 'Previous')
Install-Preview
Test-Launch 'restart'
Remove-Preview
Install-Preview
Test-Launch 'restart'
Remove-Preview
Write-Output 'Windows smoke passed. Discard the disposable profile after inspection.'
