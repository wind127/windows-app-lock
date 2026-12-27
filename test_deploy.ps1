# Offline orchestration tests for Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\deploy.ps1"

function Assert-Deployment {
    param(
        [string]$Name, [int[]]$Checks, [string]$Events,
        [switch]$Running, [switch]$Installed, [switch]$Race,
        [string]$ExplicitPath = '', [string]$FailAt = ''
    )

    # Function-local doubles disappear after this case, including Start-Sleep.
    $fixture = @{
        Guard = Join-Path $PSScriptRoot 'Test Guard\WindowGuardZD.exe'
        Local = Join-Path $PSScriptRoot 'Portable\ZoneDeck.exe'
        Requested = $ExplicitPath
        Present = $Installed
        Running = $Running
        Race = $Race
        Failure = $FailAt
        Results = [Collections.Generic.Queue[int]]::new($Checks)
        Calls = [Collections.Generic.List[string]]::new()
    }
    function Record-Call([string]$Action) {
        $fixture.Calls.Add($Action)
        if ($Action -eq $fixture.Failure) { throw "Mock failure at $Action" }
    }
    function Get-GuardExecutable($Root) {
        Record-Call 'guard'
        return $fixture.Guard
    }
    function Invoke-GuardCheck($Guard) {
        if ($Guard -ne $fixture.Guard) { throw 'Checked the wrong executable' }
        Record-Call 'check'
        return $fixture.Results.Dequeue()
    }
    function Test-ZoneDeckRunning {
        Record-Call 'detect'
        return [bool]$fixture.Running
    }
    function Find-ZoneDeck($Root, $Guard, $ZoneDeckPath) {
        if ($ZoneDeckPath -ne $fixture.Requested) { throw 'Lost the requested path' }
        Record-Call 'find'
        if ($ZoneDeckPath) { return $ZoneDeckPath }
        if ($fixture.Present) { return $fixture.Local }
    }
    function Install-ZoneDeck($Guard) {
        Record-Call 'install'
        if ($fixture.Race) { $fixture.Running = $true }
        return $fixture.Local
    }
    function Start-ZoneDeck($Path) {
        $expected = if ($fixture.Requested) { $fixture.Requested } else { $fixture.Local }
        if ($Path -ne $expected) { throw 'Started the wrong executable' }
        Record-Call 'start'
    }
    function Start-Sleep {}

    try {
        $result = Invoke-Deployment -Root $PSScriptRoot -ZoneDeckPath $ExplicitPath 6>$null
        if ($FailAt) { throw "Expected a failure at $FailAt" }
        if ($result -isnot [int] -or $result -ne $Checks[-1]) {
            throw "$Name returned '$result', expected $($Checks[-1])"
        }
    } catch {
        if (!$FailAt -or $_.Exception.Message -ne "Mock failure at $FailAt") { throw }
    }
    $actual = $fixture.Calls -join ' '
    if ($fixture.Results.Count -or $actual -ne $Events) {
        throw "$Name called '$actual', expected '$Events'"
    }
}

Assert-Deployment 'Already connected' 0 'guard check'
Assert-Deployment 'Missing resources' 2 'guard check'
Assert-Deployment 'Unexpected status' 9 'guard check'
Assert-Deployment 'Running but not ready' (3, 3, 0) 'guard check detect check check' -Running
Assert-Deployment 'Not installed' (3, 3, 0) 'guard check detect find install detect start check check'
Assert-Deployment 'Installed' (3, 0) 'guard check detect find detect start check' -Installed
Assert-Deployment 'Explicit' (3, 0) 'guard check detect find detect start check' -ExplicitPath (Join-Path $PSScriptRoot 'My apps\ZoneDeck.exe')
Assert-Deployment 'Concurrent launch' (3, 0) 'guard check detect find install detect check' -Race
Assert-Deployment 'Permanent failure' (3, 2) 'guard check detect check' -Running
Assert-Deployment 'Timeout' (@(3) * 16) ('guard check detect' + ' check' * 15) -Running
Assert-Deployment 'Invalid path' 3 'guard check detect find' -ExplicitPath (Join-Path $PSScriptRoot 'missing.exe') -FailAt find
Assert-Deployment 'Download failure' 3 'guard check detect find install' -FailAt install
Assert-Deployment 'Launch failure' 3 'guard check detect find detect start' -Installed -FailAt start

function Assert-Rejected([scriptblock]$Action, [string]$Message) {
    try { & $Action 6>$null }
    catch {
        if ($_.Exception.Message -notlike $Message) { throw }
        return
    }
    throw "Expected rejection: $Message"
}

function Test-PortableInstall {
    # Exercise the real file handling with a local ZIP. Never execute the fixture.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $temp = Join-Path $PSScriptRoot ('build\test [portable] ' + [guid]::NewGuid().ToString('N'))
    $source = Join-Path $temp 'src'
    $fixtureZip = Join-Path $temp 'fixture.zip'
    $url = 'https://example.invalid/fixture.zip'
    function Save-ReleaseFile($Uri, $Path) {
        if ($Uri -eq $url) { [IO.File]::Copy($fixtureZip, $Path) }
        else { [IO.File]::WriteAllText($Path, $fixtureManifest) }
    }
    $null = [IO.Directory]::CreateDirectory((Join-Path $source 'WindowGuardZD'))
    try {
        [IO.File]::WriteAllText((Join-Path $source 'WindowGuardZD\WindowGuardZD.exe'), 'fixture')
        [IO.Compression.ZipFile]::CreateFromDirectory($source, $fixtureZip)
        $hash = (Get-FileHash -LiteralPath $fixtureZip -Algorithm SHA256).Hash
        $fixtureManifest = "$hash  other.zip"
        Assert-Rejected { Install-Portable $temp WindowGuardZD $url $hash -CheckManifest } 'SHA256SUMS*'
        Assert-Rejected { Install-Portable $temp WindowGuardZD $url ('0' * 64) } 'SHA-256 mismatch*'
        $fixtureManifest = "$hash  fixture.zip" + [char]10 + "$hash  fixture.zip"
        Assert-Rejected { Install-Portable $temp WindowGuardZD $url -CheckManifest } 'SHA256SUMS*'
        $fixtureManifest = "$hash  other.zip" + [char]10 + "$hash  fixture.zip"
        Assert-Rejected { Install-Portable $temp WindowGuardZD $url -CheckManifest -PayloadHash $hash } 'Unexpected Window Guard build*'
        $guard = Install-Portable $temp WindowGuardZD $url -CheckManifest 6>$null
        if ([IO.File]::ReadAllText($guard) -ne 'fixture') { throw 'Unexpected archive contents' }
        if ((Invoke-GuardCheck $guard) -ne 2) { throw 'Missing _internal was not detected' }
        Assert-Rejected { Get-GuardExecutable $temp } 'Unexpected Window Guard build*'
        $fakeRoot = [IO.Path]::GetDirectoryName($guard)
        $lib = [IO.Directory]::CreateDirectory((Join-Path $fakeRoot '_internal')).FullName
        $before = Get-GuardPayloadHash $fakeRoot
        [IO.File]::WriteAllText((Join-Path $lib 'added.dll'), 'fixture')
        if ((Get-GuardPayloadHash $fakeRoot) -eq $before) { throw 'Runtime change went unnoticed' }
        Assert-Rejected { Install-Portable $temp WindowGuardZD $url $hash } 'Incomplete or occupied*'
        if ((Get-ChildItem -LiteralPath $temp -Filter '.deploy-*' -Force)) { throw 'Staging directory left behind' }

        $bad = Join-Path $temp 'broken'
        $good = Join-Path $temp 'good'
        foreach ($folder in $bad, $good) {
            $null = [IO.Directory]::CreateDirectory($folder)
            [IO.File]::WriteAllText((Join-Path $folder 'ZoneDeck.exe'), 'fixture')
        }
        function Get-ZoneDeckFolders { $bad; $good }
        function Test-ZoneDeckFiles($Path) { return $Path -eq (Join-Path $good 'ZoneDeck.exe') }
        $found = Find-ZoneDeck $temp $guard '' 3>$null
        if ($found -ne (Join-Path $good 'ZoneDeck.exe')) { throw 'Stale entry blocked a valid copy' }
        Assert-Rejected { Find-ZoneDeck $temp $guard (Join-Path $bad 'ZoneDeck.exe') } 'Use -ZoneDeckPath*'
    } finally {
        [IO.Directory]::Delete($temp, $true)
    }
}

Test-PortableInstall
Write-Output 'Offline deployment tests passed.'
