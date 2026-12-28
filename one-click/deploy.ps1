#Requires -Version 5.1
# The release package supplies portable.txt after the portable ZIP is built.
param([switch]$Check)
$ErrorActionPreference = 'Stop'

function Receive-GuardArchive([string]$Url, [string]$Path) {
    if ($PSVersionTable.PSVersion.Major -eq 5) {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    }
    # WebClient uses the system proxy and keeps square brackets in filenames literal.
    $client = [Net.WebClient]::new()
    try { $client.DownloadFile($Url, $Path) } finally { $client.Dispose() }
}

function Expand-GuardArchive([string]$Path, [string]$Digest, [string]$Stage) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Add-Type -AssemblyName System.IO.Compression
    $stream = [IO.File]::OpenRead($Path)
    try {
        if ((Get-FileHash -InputStream $stream -Algorithm SHA256).Hash -ne $Digest) {
            throw 'SHA-256 mismatch. 完整便携包校验失败。'
        }
        $stream.Position = 0
        $zip = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Read)
        try {
            foreach ($entry in $zip.Entries) {
                $name = $entry.FullName
                if (!$name.StartsWith('WindowGuard/', [StringComparison]::Ordinal) -or
                    $name -match '[:\\]|//|[. ](/|$)|^WindowGuard/data(/|$)') {
                    throw 'Unexpected portable ZIP path.'
                }
            }
            [IO.Compression.ZipFileExtensions]::ExtractToDirectory($zip, $Stage)
        } finally { $zip.Dispose() }
    } finally { $stream.Dispose() }
}

function Get-GuardFingerprint([string]$Folder, [string]$Digest) {
    # Detect an incomplete install or changed runtime on reuse. Never enumerate data/.
    $runtime = Join-Path $Folder '_internal'
    $files = [string[]]@((Join-Path $Folder 'WindowGuard.exe'), (Join-Path $Folder 'deploy.ps1'))
    if (!(Test-Path -LiteralPath $runtime -PathType Container)) { throw 'Missing _internal directory.' }
    $files += @(Get-ChildItem -LiteralPath $runtime -Force -File -Recurse | ForEach-Object { $_.FullName })
    [Array]::Sort($files, [StringComparer]::Ordinal)
    $hash = [Security.Cryptography.SHA256]::Create()
    $list = [Text.StringBuilder]::new($Digest.ToUpperInvariant())
    try {
        foreach ($file in $files) {
            $inputFile = [IO.File]::OpenRead($file)
            try { $hex = [BitConverter]::ToString($hash.ComputeHash($inputFile)) }
            finally { $inputFile.Dispose() }
            $null = $list.Append($file.Substring($Folder.Length)).Append(':').Append($hex)
        }
        return [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($list.ToString())))
    } finally { $hash.Dispose() }
}

function Install-GuardPortable([string]$Root) {
    $asset = 'WindowGuard-v2.0.1-windows-x64.zip'
    $manifest = [IO.File]::ReadAllLines((Join-Path $Root 'portable.txt'))
    if ($manifest.Count -ne 2 -or $manifest[0] -cne 'wind127/windows-app-lock' -or
        $manifest[1] -notmatch '^[A-Fa-f0-9]{64}$') { throw 'Invalid portable.txt.' }
    $repo, $digest = $manifest
    $target = Join-Path $Root 'WindowGuard'
    if (Test-Path -LiteralPath $target) {
        $stamp = Join-Path $target '.install.sha256'
        if (!(Test-Path -LiteralPath $stamp -PathType Leaf) -or
            [IO.File]::ReadAllText($stamp) -cne (Get-GuardFingerprint $target $digest)) {
            throw 'Existing WindowGuard folder differs. 请在新目录解压，现有文件不会被覆盖。'
        }
        return $target
    }
    $stage = Join-Path $Root ('.deploy-' + [guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($stage)
    try {
        $zip = Join-Path $Root $asset
        if (![IO.File]::Exists($zip)) {
            $zip = Join-Path $stage $asset
            Write-Host "Downloading $asset ..."
            Receive-GuardArchive "https://github.com/$repo/releases/download/v2.0.1/$asset" $zip
        }
        Expand-GuardArchive $zip $digest $stage
        $app = Join-Path $stage 'WindowGuard'
        [IO.File]::WriteAllText((Join-Path $app '.install.sha256'), (Get-GuardFingerprint $app $digest))
        [IO.Directory]::Move($app, $target)
        return $target
    } finally {
        $scratch = Get-Item -LiteralPath $stage -Force
        if ($scratch.Parent.FullName -ne $Root -or $scratch.Name -notmatch '^\.deploy-[a-f0-9]{32}$' -or
            ($scratch.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected staging directory.' }
        Remove-Item -LiteralPath $scratch.FullName -Force -Recurse
    }
}

function Invoke-GuardSetup([string]$Root, [switch]$Check) {
    $folder = Install-GuardPortable $Root
    $launcher = Join-Path $folder 'deploy.ps1'
    & $launcher -Check
    if ($LASTEXITCODE -ne 0 -or $Check) { return $LASTEXITCODE }
    # The verified portable launcher handles existing instances in this session.
    & $launcher
    return $LASTEXITCODE
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        if ($args.Count -eq 1 -and $args[0] -eq '--check') { $Check = $true }
        elseif ($args.Count) { throw 'Usage: .\deploy.ps1 [-Check]' }
        if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitOperatingSystem) { throw 'Windows x64 is required.' }
        $lock = [Threading.Mutex]::new($false, 'Local\WindowGuard-OneClick')
        try {
            try { $acquired = $lock.WaitOne(30000) }
            catch [Threading.AbandonedMutexException] { $acquired = $true }
            if (!$acquired) { throw 'Another installation is still in progress.' }
            try { $code = Invoke-GuardSetup -Root $PSScriptRoot -Check:$Check }
            finally { $lock.ReleaseMutex() }
        } finally { $lock.Dispose() }
        exit $code
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        exit 1
    }
}
