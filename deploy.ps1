#Requires -Version 5.1
# Invoked by Deploy.cmd or directly from PowerShell. Dot-source for offline tests.
param([string]$ZoneDeckPath)

# A PowerShell 7 terminal can pass its own module path to Windows PowerShell
# through cmd.exe. Restore the built-in 5.1 commands in this process only.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($PSVersionTable.PSEdition -eq 'Desktop') {
    foreach ($module in 'Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security') {
        Import-Module "$PSHOME\Modules\$module\$module.psd1"
    }
}

function Save-ReleaseFile([Uri]$Uri, [string]$Path) {
    # Windows PowerShell's Invoke-WebRequest treats brackets in OutFile as wildcards.
    Add-Type -AssemblyName System.Net.Http
    $client = [Net.Http.HttpClient]::new()
    try {
        $client.Timeout = [TimeSpan]::FromSeconds(180)
        $client.MaxResponseContentBufferSize = 32MB
        $client.DefaultRequestHeaders.UserAgent.ParseAdd('WindowGuardZD-Setup/1.0')
        $name = [IO.Path]::GetFileName($Path)
        for ($attempt = 1; $attempt -le 2; $attempt++) {
            try {
                $bytes = $client.GetByteArrayAsync($Uri).GetAwaiter().GetResult()
                break
            } catch {
                if ($attempt -eq 2) {
                    throw "Download failed for $name. Check your GitHub connection and retry. $($_.Exception.GetBaseException().Message)"
                }
                Write-Warning "Download interrupted for $name. Retrying once ..."
                Start-Sleep -Seconds 2
            }
        }
        [IO.File]::WriteAllBytes($Path, $bytes)
    } finally { $client.Dispose() }
}

function Get-GuardPayloadHash([string]$Folder) {
    # Pin all executable code independently of the ZIP that includes this script.
    $root = [IO.Path]::GetFullPath($Folder).TrimEnd('\') + '\'
    $internal = Join-Path $root '_internal'
    if (![IO.Directory]::Exists($internal)) { throw 'Unexpected Window Guard build: missing _internal.' }
    [string[]]$files = @((Join-Path $root 'WindowGuardZD.exe')) + [IO.Directory]::GetFiles($internal, '*', 'AllDirectories')
    [Array]::Sort($files, [StringComparer]::Ordinal)
    $index = [Text.StringBuilder]::new()
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        foreach ($path in $files) {
            $stream = [IO.File]::OpenRead($path)
            try { $digest = [BitConverter]::ToString($sha.ComputeHash($stream)) }
            finally { $stream.Dispose() }
            $null = $index.Append($path.Substring($root.Length)).Append([char]0).Append($digest).Append([char]10)
        }
        return [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($index.ToString()))).Replace('-', '')
    } finally { $sha.Dispose() }
}

function Install-Portable {
    param([string]$Parent, [string]$Name, [string]$Uri, [string]$Sha256,
          [switch]$CheckManifest, [string]$PayloadHash)

    $dest = Join-Path $Parent $Name
    if (Test-Path -LiteralPath $dest) {
        throw "Incomplete or occupied directory. Keep your data and use a fresh folder: $dest"
    }
    $stage = Join-Path $Parent ('.deploy-' + [Guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $stage
    try {
        $file = [IO.Path]::GetFileName($Uri)
        $zip = Join-Path $stage $file
        Write-Host "Downloading $file (GitHub) ..."
        if ($CheckManifest) {
            $manifest = Join-Path $stage 'SHA256SUMS.txt'
            $sumsUri = [Uri]::new([Uri]$Uri, 'SHA256SUMS.txt')
            Save-ReleaseFile -Uri $sumsUri -Path $manifest
            $pattern = '^([0-9a-fA-F]{64})\s+\*?' + [regex]::Escape($file) + '$'
            $entries = @(foreach ($line in [IO.File]::ReadAllLines($manifest)) {
                if ($line -cmatch $pattern) { $Matches[1] }
            })
            if ($entries.Count -ne 1 -or ($Sha256 -and $Sha256 -ne $entries[0])) {
                throw "SHA256SUMS.txt must contain exactly one matching entry for $file."
            }
            $Sha256 = $entries[0]
        }
        Save-ReleaseFile -Uri $Uri -Path $zip
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $Sha256) {
            throw "SHA-256 mismatch for $file. Nothing was extracted."
        }
        Write-Host "SHA-256 OK: $file"
        # Only extract a pinned archive. Publish a complete directory in one
        # same-volume move, never merging with an existing profile.
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, $stage)
        $folder = Join-Path $stage $Name
        if (!(Test-Path -LiteralPath (Join-Path $folder "$Name.exe") -PathType Leaf)) {
            throw "Missing $Name.exe in $file."
        }
        if ($PayloadHash -and (Get-GuardPayloadHash $folder) -ne $PayloadHash) {
            throw 'Unexpected Window Guard build. The executable or runtime files do not match.'
        }
        [IO.Directory]::Move($folder, $dest)
    } finally {
        # This invocation owns only the randomly named staging directory.
        [IO.Directory]::Delete($stage, $true)
    }
    return (Join-Path $dest "$Name.exe")
}

function Get-GuardExecutable([string]$Root) {
    # In a build the launcher ships alongside its own executable. In a checkout
    # only reuse the pinned release installed in the child directory.
    $bundled = Join-Path $Root 'WindowGuardZD.exe'
    if (Test-Path -LiteralPath $bundled -PathType Leaf) { return $bundled }
    $payload = '420c6218193410bcc8d3f50f7a7bdb9629262ce24211c17bc95ee862a3c3dad2'
    $cached = Join-Path $Root 'WindowGuardZD\WindowGuardZD.exe'
    if (Test-Path -LiteralPath $cached -PathType Leaf) {
        if ((Get-GuardPayloadHash ([IO.Path]::GetDirectoryName($cached))) -ne $payload) {
            throw "Unexpected Window Guard build. Keep your data and use a fresh folder: $cached"
        }
        return $cached
    }
    $url = 'https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/WindowGuardZD-1.3.0-windows-x64.zip'
    return Install-Portable -Parent $Root -Name WindowGuardZD -Uri $url -CheckManifest -PayloadHash $payload
}

function Start-PortableProcess([string]$Path, [string]$Arguments = '') {
    # Use literal paths even for folders such as "Tools [portable]".
    $info = [Diagnostics.ProcessStartInfo]::new($Path, $Arguments)
    $info.WorkingDirectory = [IO.Path]::GetDirectoryName($Path)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.WindowStyle = 'Hidden'
    return [Diagnostics.Process]::Start($info)
}

function Invoke-GuardCheck([string]$Guard) {
    $folder = [IO.Path]::GetDirectoryName($Guard)
    if (!(Test-Path -LiteralPath (Join-Path $folder '_internal') -PathType Container)) { return 2 }
    $process = Start-PortableProcess -Path $Guard -Arguments '--check --require-zone'
    try {
        if (!$process.WaitForExit(15000)) { throw 'Window Guard self-check timed out.' }
        return $process.ExitCode
    } finally {
        $process.Dispose()
    }
}

function Test-ZoneDeckRunning {
    $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
    return [bool](Get-Process -Name ZoneDeck -ErrorAction SilentlyContinue |
        Where-Object { $_.SessionId -eq $session })
}

function Get-ZoneDeckFolders([string]$Root, [string]$Guard) {
    # Inno Setup can install per-user or per-machine, in a custom folder.
    $key = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{BA8E9784-B92D-48EE-B447-99709232260B}_is1'
    foreach ($scope in 'CurrentUser','LocalMachine') {
        foreach ($view in 'Registry64','Registry32') {
            $baseKey = [Microsoft.Win32.RegistryKey]::OpenBaseKey($scope, $view)
            try {
                $entry = $baseKey.OpenSubKey($key)
                if ($entry) {
                    try {
                        $entry.GetValue('InstallLocation')
                        $entry.GetValue('Inno Setup: App Path')
                    } finally { $entry.Dispose() }
                }
            } finally { $baseKey.Dispose() }
        }
    }
    foreach ($base in @($env:ProgramW6432, $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
        if ($base) { Join-Path $base 'ZoneDeck' }
    }
    Join-Path $env:LOCALAPPDATA 'Programs\ZoneDeck'
    Join-Path ([IO.Path]::GetDirectoryName($Guard)) 'ZoneDeck'
    Join-Path $Root 'ZoneDeck'
    $Root
}

function Find-ZoneDeck([string]$Root, [string]$Guard, [string]$ZoneDeckPath) {
    if ($ZoneDeckPath) {
        $path = (Get-Item -LiteralPath $ZoneDeckPath).FullName
        if ([IO.Path]::GetFileName($path) -ne 'ZoneDeck.exe' -or !(Test-ZoneDeckFiles $path)) {
            throw 'Use -ZoneDeckPath with the full path to a verified ZoneDeck 4.x installation.'
        }
        return $path
    }
    foreach ($folder in (Get-ZoneDeckFolders $Root $Guard | Select-Object -Unique)) {
        # Stale uninstall entries can refer to a disconnected drive.
        if (!$folder -or $folder -notmatch '^[a-z]:[\\/]') { continue }
        $path = [IO.Path]::Combine($folder, 'ZoneDeck.exe')
        if (![IO.File]::Exists($path)) { continue }
        if (Test-ZoneDeckFiles $path) { return $path }
        Write-Warning "Skipping incomplete, unverified or incompatible ZoneDeck: $path"
    }
}

function Install-ZoneDeck([string]$Guard) {
    $url = 'https://github.com/IvanHanloth/ZoneDeck/releases/download/v4.0.0/ZoneDeck-v4.0.0-portable.zip'
    $hash = 'd3135ecb1d9e2fe8d0567e33c24464d31791101075287851f776fd8f70247fc7'
    return Install-Portable -Parent ([IO.Path]::GetDirectoryName($Guard)) -Name ZoneDeck -Uri $url -Sha256 $hash
}

function Test-ZoneDeckFiles([string]$Path) {
    $folder = [IO.Path]::GetDirectoryName($Path)
    # The agent can start config.exe itself. Check both before launching either.
    $known = @{
        'ZoneDeck.exe' = '9973fcda59f6acfb2a5fca1e0569e62415e44a183c07c25526f2d7fe73e058d8'
        'config.exe' = 'f020e0a11e37331a0f5e1861436486c71c6a4ab7d5688c07d51914c6230b3854'
    }
    foreach ($name in $known.Keys) {
        $file = [IO.Path]::Combine($folder, $name)
        if (![IO.File]::Exists($file)) { return $false }
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -eq $known[$name]) { continue }
        # Accept signed updates without pinning existing users to an older build.
        $version = [Diagnostics.FileVersionInfo]::GetVersionInfo($file)
        $signature = Get-AuthenticodeSignature -LiteralPath $file
        if ($signature.Status -ne 'Valid' -or $version.ProductName -ne 'ZoneDeck' -or $version.ProductMajorPart -ne 4 -or
            $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -ne 'Open Source Developer Haohan SHI') {
            return $false
        }
    }
    return $true
}

function Start-ZoneDeck([string]$Path) {
    if (!(Test-ZoneDeckFiles $Path)) { throw "Cannot verify ZoneDeck.exe and config.exe: $Path" }
    Write-Host "Starting $Path"
    (Start-PortableProcess -Path $Path).Dispose()
}

function Invoke-Deployment([string]$Root, [string]$ZoneDeckPath) {
    $guard = Get-GuardExecutable -Root $Root
    Write-Host "Window Guard: $guard"
    # The live pipe is authoritative, even for a renamed or elevated agent.
    $code = Invoke-GuardCheck -Guard $guard
    if ($code -ne 3) { return $code }
    if (!(Test-ZoneDeckRunning)) {
        $path = Find-ZoneDeck -Root $Root -Guard $guard -ZoneDeckPath $ZoneDeckPath
        if (!$path) { $path = Install-ZoneDeck -Guard $guard }
        # A second launch of ZoneDeck brings up its settings window.
        if (!(Test-ZoneDeckRunning)) { Start-ZoneDeck -Path $path }
    }
    Write-Host 'Waiting for ZoneDeck ...'
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        Start-Sleep -Milliseconds 500
        $code = Invoke-GuardCheck -Guard $guard
        if ($code -ne 3) { break }
    }
    return $code
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitOperatingSystem) {
            throw 'Windows 10/11 x64 is required.'
        }
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        # Serialize simultaneous clicks in this Windows session. A second setup
        # can reuse the completed installation without racing downloads or starts.
        $lock = [Threading.Mutex]::new($false, 'Local\WindowGuardZD-Deploy')
        try {
            try { $acquired = $lock.WaitOne(120000) }
            catch [Threading.AbandonedMutexException] { $acquired = $true }
            if (!$acquired) { throw 'Another setup is still running.' }
            try { $code = Invoke-Deployment -Root $PSScriptRoot -ZoneDeckPath $ZoneDeckPath }
            finally { $lock.ReleaseMutex() }
        } finally { $lock.Dispose() }
        switch ($code) {
            0 { Write-Host '已连接 ZoneDeck。配置工作区后，打开 WindowGuardZD.exe 设置保护。 / Connected. Configure your workspace and open WindowGuardZD.exe.' }
            2 { Write-Host '联动版资源缺失，请检查 _internal 目录。 / Missing Window Guard resources. Check _internal.' }
            3 { Write-Host 'ZoneDeck 未响应。请检查它是否正常运行，再重试。 / ZoneDeck did not respond. Check the running instance and retry.' }
            default { Write-Host 'Window Guard self-check failed.' }
        }
        Write-Host "WindowGuardZD --check --require-zone: $code"
        exit $code
    } catch {
        [Console]::Error.WriteLine("Deployment failed: " + $_.Exception.Message)
        exit 1
    }
}
