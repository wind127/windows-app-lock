# Offline. The ZIP holds inert bytes and a local test double instead of the portable launcher.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\one-click\deploy.ps1"
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.IO.Compression

function Set-ExampleArchive([string]$Extra = '', [string]$Repository = 'wind127/windows-app-lock') {
    $stream = [IO.File]::Create($sample)
    try {
        $zip = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Create)
        try {
            $null = $zip.CreateEntry('WindowGuard/WindowGuard.exe')
            $null = $zip.CreateEntry('WindowGuard/_internal/sample.txt')
            if ($Extra) { $null = $zip.CreateEntry($Extra) }
            $writer = [IO.StreamWriter]::new($zip.CreateEntry('WindowGuard/deploy.ps1').Open())
            try {
                $writer.WriteLine('param([switch]$Check)')
                $writer.WriteLine('if ($Check) { $state.calls += "C"; exit $state.checkCode }')
                $writer.WriteLine('$state.calls += "L"; exit $state.startCode')
            } finally { $writer.Dispose() }
        } finally { $zip.Dispose() }
    } finally { $stream.Dispose() }
    $sha = (Get-FileHash -LiteralPath $sample -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllLines($manifest, [string[]]@($Repository, $sha))
}

function Receive-GuardArchive([string]$Url, [string]$Path) {
    if ($Url -cne "https://github.com/wind127/windows-app-lock/releases/download/v2.0.1/$asset") {
        throw 'Wrong download URL'
    }
    $state.downloads++
    [IO.File]::Copy($sample, $Path)
}

function Assert-GuardRejected([string]$Expected) {
    $state.calls = ''
    try {
        $null = Invoke-GuardSetup -Root $folder 6>$null
        throw 'Unexpected success'
    } catch {
        if (!$_.Exception.Message.Contains($Expected)) { throw }
    }
    if ($state.calls) { throw 'Launched after a failed check' }
    if (Get-ChildItem -LiteralPath $folder -Force -Filter '.deploy-*') { throw 'Staging directory leaked' }
}

function Assert-GuardCalls([string]$Expected, [int]$Code, [switch]$Check) {
    $state.calls = ''
    $actual = Invoke-GuardSetup -Root $folder -Check:$Check 6>$null
    if ($state.calls -ne $Expected -or $actual -isnot [int] -or $actual -ne $Code) {
        throw "Unexpected launch sequence $($state.calls) or exit code $actual"
    }
}

function Test-GuardSetup {
    $base = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'build'))
    $folder = Join-Path $base ('guard [setup] ' + [guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($folder)
    try {
        $sample = Join-Path $folder 'fixture.zip'
        $manifest = Join-Path $folder 'portable.txt'
        $asset = 'WindowGuard-v2.0.1-windows-x64.zip'
        $offline = Join-Path $folder $asset
        $state = @{ calls=''; downloads=0; checkCode=0; startCode=0 }
        Set-ExampleArchive -Repository 'example/other'
        Assert-GuardRejected 'Invalid portable.txt'
        if ($state.downloads) { throw 'Wrong repository contacted' }
        Set-ExampleArchive
        [IO.File]::AppendAllText($sample, 'modified')
        Assert-GuardRejected 'SHA-256 mismatch'
        foreach ($path in '../outside', 'WindowGuard/../../outside', 'WindowGuard/\bad',
                 'WindowGuard/other:alt', 'Other/file', 'WindowGuard/data/settings') {
            Set-ExampleArchive $path
            Assert-GuardRejected 'Unexpected portable ZIP path'
        }
        $target = Join-Path $folder 'WindowGuard'
        if (Test-Path -LiteralPath $target) { throw 'Failed install created a target' }
        Set-ExampleArchive
        $state.downloads = 0
        Assert-GuardCalls C 0 -Check
        Assert-GuardCalls CL 0
        $state.checkCode = 2
        Assert-GuardCalls C 2
        $state.checkCode = 0
        $state.startCode = 5
        Assert-GuardCalls CL 5
        if ($state.downloads -ne 1) { throw 'Fresh install or reuse download count mismatch' }
        $data = [IO.Directory]::CreateDirectory((Join-Path $target 'data'))
        $local = Join-Path $data.FullName 'local.txt'
        [IO.File]::WriteAllText($local, 'keep')
        Assert-GuardCalls C 0 -Check
        [IO.File]::WriteAllText((Join-Path $target '_internal\sample.txt'), 'modified')
        Assert-GuardRejected 'Existing WindowGuard folder'
        if ([IO.File]::ReadAllText($local) -ne 'keep') { throw 'Existing data changed' }

        $folder = Join-Path $folder 'offline'
        $null = [IO.Directory]::CreateDirectory($folder)
        [IO.File]::Copy($sample, (Join-Path $folder $asset))
        [IO.File]::Copy($manifest, (Join-Path $folder 'portable.txt'))
        Assert-GuardCalls C 0 -Check
        if ($state.downloads -ne 1) { throw 'Unexpected download on offline install' }
    } finally {
        if ((Split-Path -Leaf $folder) -eq 'offline') { $folder = Split-Path -Parent $folder }
        $created = Get-Item -LiteralPath $folder -Force
        if ($created.Parent.FullName -ne $base -or $created.Name -notmatch '^guard \[setup\] [a-f0-9]{32}$' -or
            ($created.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected fixture path' }
        Remove-Item -LiteralPath $created.FullName -Recurse -Force
    }
}

Test-GuardSetup
Write-Output 'Offline one-click tests passed.'
