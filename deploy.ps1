#Requires -Version 5.1
# Only run a local portable build. Dot-sourcing defines functions for offline tests.
param([switch]$Check)
$ErrorActionPreference = 'Stop'

function Get-GuardExecutable([string]$Root) {
    foreach ($relative in 'WindowGuard.exe', 'build\dist\WindowGuard\WindowGuard.exe') {
        $path = [IO.Path]::Combine($Root, $relative)
        if ([IO.File]::Exists($path)) { return $path }
    }
    throw '未找到 WindowGuard.exe。请先运行 .\build.ps1 构建独立版，或解压完整便携包。 / Build with .\build.ps1 first or extract the complete portable folder.'
}

function Test-GuardRunning {
    $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
    return [bool](Get-Process -Name WindowGuard,WindowGuardZD -ErrorAction SilentlyContinue |
        Where-Object { $_.SessionId -eq $session })
}

function Start-PortableProcess([string]$Path, [string]$Arguments = '') {
    # Keep paths literal, including spaces and square brackets.
    $info = [Diagnostics.ProcessStartInfo]::new($Path, $Arguments)
    $info.WorkingDirectory = [IO.Path]::GetDirectoryName($Path)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    if ($Arguments -eq '--check') { $info.WindowStyle = 'Hidden' }
    return [Diagnostics.Process]::Start($info)
}

function Invoke-Deployment([string]$Root, [switch]$Check) {
    $guard = Get-GuardExecutable -Root $Root
    $folder = [IO.Path]::GetDirectoryName($guard)
    if (![IO.Directory]::Exists([IO.Path]::Combine($folder, '_internal'))) { return 2 }

    # A read-only check exits before attempting to create an application instance.
    if ($Check) {
        $process = Start-PortableProcess -Path $guard -Arguments '--check'
        try {
            if (!$process.WaitForExit(15000)) { throw 'Window Guard self-check timed out.' }
            return $process.ExitCode
        } finally { $process.Dispose() }
    }

    if (Test-GuardRunning) {
        Write-Host '当前会话已有 Window Guard 正在运行。 / Window Guard is already running.'
        return 0
    }
    $process = Start-PortableProcess -Path $guard
    try {
        if ($process.WaitForExit(500)) { return $process.ExitCode }
        return 0
    } finally { $process.Dispose() }
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        if ($args.Count -eq 1 -and $args[0] -eq '--check') { $Check = $true }
        elseif ($args.Count) { throw 'Usage: .\deploy.ps1 [-Check]' }
        if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitOperatingSystem) {
            throw 'Windows 10/11 x64 is required.'
        }
        # Keep the previous launcher lock to serialize clicks across versions.
        $lock = [Threading.Mutex]::new($false, 'Local\WindowGuardZD-Deploy')
        try {
            try { $acquired = $lock.WaitOne(30000) }
            catch [Threading.AbandonedMutexException] { $acquired = $true }
            if (!$acquired) { throw 'Another launch is still in progress.' }
            try { $code = Invoke-Deployment -Root $PSScriptRoot -Check:$Check }
            finally { $lock.ReleaseMutex() }
        } finally { $lock.Dispose() }
        if ($Check) { Write-Host "WindowGuard --check: $code" }
        if ($code -eq 2) { [Console]::Error.WriteLine('缺少程序资源，请保留完整的 _internal 目录。 / Missing application resources.') }
        exit $code
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        exit 1
    }
}
