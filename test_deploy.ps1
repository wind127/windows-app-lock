# Offline tests for Windows PowerShell 5.1 and PowerShell 7. Never start an EXE.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\deploy.ps1"

function Assert-Deployment {
    param(
        [string]$Case, [string]$ExpectedAction, [int]$ExpectedCode = 0,
        [string]$Running = '', [switch]$OtherSession,
        [switch]$Check, [int]$ExitCode = 0, [switch]$Timeout
    )
    $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
    $fixture = @{ launches=0; disposed=0; detected=0; action='skip' }
    function Get-Process([string[]]$Name) {
        $fixture.detected++
        if ($Name -contains $Running) {
            [pscustomobject]@{ SessionId = $session + [int]$OtherSession.IsPresent }
        }
    }
    function Start-PortableProcess([string]$Path, [string]$Arguments = '') {
        if ($Path -ne $expectedExe) { throw "$Case selected an unexpected file" }
        $fixture.launches++
        if ($Arguments -eq '--check') { $fixture.action='check' }
        elseif (!$Arguments) { $fixture.action='start' }
        else { throw "$Case passed unexpected arguments" }
        $fake = [pscustomobject]@{ ExitCode=$ExitCode }
        $fake | Add-Member -MemberType ScriptMethod -Name WaitForExit -Value {
            param($milliseconds)
            if ($milliseconds -le 0) { throw 'Missing wait bound' }
            return !$Timeout -and ($Check -or $ExitCode -ne 0)
        }
        $fake | Add-Member -MemberType ScriptMethod -Name Dispose -Value { $fixture.disposed++ }
        return $fake
    }

    try {
        $code = Invoke-Deployment -Root $folder -Check:$Check 6>$null
        if ($Timeout) { throw 'Expected a timeout' }
    } catch {
        if (!$Timeout -or $_.Exception.Message -ne 'Window Guard self-check timed out.') { throw }
        $code = $ExpectedCode
    }
    $calls = [int]($ExpectedAction -ne 'skip')
    if ($code -isnot [int] -or $code -ne $ExpectedCode -or $fixture.action -ne $ExpectedAction -or
        $fixture.launches -ne $calls -or $fixture.disposed -ne $calls -or ($Check -and $fixture.detected)) {
        throw "Failed offline case: $Case"
    }
}

function Test-LocalLaunch {
    # Real inert files exercise literal paths, folder precedence and missing resources.
    $base = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'build'))
    $folder = Join-Path $base ('test [portable] ' + [guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($folder)
    try {
        [IO.File]::WriteAllText((Join-Path $folder 'WindowGuardZD.exe'), 'old')
        [IO.File]::WriteAllText((Join-Path $folder 'standalone_guard.py'), 'source')
        try {
            $null = Get-GuardExecutable $folder
            throw 'Expected missing build'
        } catch {
            if ($_.Exception.Message -notlike '*build.ps1*') { throw }
        }

        $built = Join-Path $folder 'build\dist\WindowGuard'
        $null = [IO.Directory]::CreateDirectory((Join-Path $built '_internal'))
        $expectedExe = Join-Path $built 'WindowGuard.exe'
        [IO.File]::WriteAllText($expectedExe, 'fixture')
        Assert-Deployment 'Build directory' start
        Assert-Deployment 'Read-only build check' check -Check

        $expectedExe = Join-Path $folder 'WindowGuard.exe'
        [IO.File]::WriteAllText($expectedExe, 'portable')
        Assert-Deployment 'Missing bundled runtime' skip 2
        Assert-Deployment 'Missing runtime check' skip 2 -Check
        $null = [IO.Directory]::CreateDirectory((Join-Path $folder '_internal'))
        Assert-Deployment 'Portable directory takes precedence' start
        Assert-Deployment 'Current process' skip -Running WindowGuard
        Assert-Deployment 'Previous version' skip -Running WindowGuardZD
        Assert-Deployment 'Different session' start -Running WindowGuard -OtherSession
        Assert-Deployment 'Different process' start -Running Unrelated
        Assert-Deployment 'Independent read-only check' check -Running WindowGuard -Check
        Assert-Deployment 'Self-check failure' check 2 -Check -ExitCode 2
        Assert-Deployment 'Self-check timeout' check -Check -Timeout
        Assert-Deployment 'Early failure' start 5 -ExitCode 5
    } finally {
        $created = Get-Item -LiteralPath $folder -Force
        if ($created.Parent.FullName -ne $base -or $created.Name -notmatch '^test \[portable\] [0-9a-f]{32}$' -or
            ($created.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected fixture path' }
        Remove-Item -LiteralPath $created.FullName -Recurse -Force
    }
}

Test-LocalLaunch
Write-Output 'Offline deployment tests passed.'
