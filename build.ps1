param(
  [string]$Python='python',
  [string]$BuildRoot=(Join-Path $PSScriptRoot 'build')
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$BuildRoot=[IO.Path]::GetFullPath($BuildRoot)
$env:TEMP=Join-Path $BuildRoot 'tmp'
$env:TMP=$env:TEMP
$env:PYINSTALLER_CONFIG_DIR=Join-Path $BuildRoot 'pyi'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONUTF8='1'
$null=New-Item -ItemType Directory -Path $env:TEMP -Force
if (Test-Path -LiteralPath "$BuildRoot\dist\WindowGuardZD"){throw 'Choose a fresh build directory.'}
& "$PSScriptRoot\test_deploy.ps1"
& $Python -B -m unittest test_guard_history test_zone_status test_protection test_runtime test_app_icons
if ($LASTEXITCODE) {throw 'Unit test failure'}
& $Python -B -X utf8 -c "import sys,os; from test_desktop import run_isolated; r=run_isolated([sys.executable,'-B','test_isolated_ui.py'],os.environ.copy()); print(r.stdout,r.stderr); sys.exit(r.returncode)"
if ($LASTEXITCODE) {throw 'Isolated GUI test failure'}
$spec=Join-Path $BuildRoot 'spec'
$null=New-Item -ItemType Directory -Path $spec -Force
& $Python -B -m PyInstaller --log-level WARN --name WindowGuardZD --onedir --windowed --noupx --icon "$PSScriptRoot\assets\window_guard.ico" --add-data "$PSScriptRoot\assets;assets" --hidden-import pystray._win32 --workpath "$BuildRoot\work" --specpath $spec --distpath "$BuildRoot\dist" "$PSScriptRoot\linked_guard.py"
if($LASTEXITCODE){throw 'Build failure'}
$dest=Join-Path $BuildRoot 'dist\WindowGuardZD'
Copy-Item -LiteralPath "$PSScriptRoot\LICENSE" -Destination $dest
Copy-Item -LiteralPath "$PSScriptRoot\Deploy.cmd","$PSScriptRoot\deploy.ps1" -Destination $dest
if(Test-Path -LiteralPath "$PSScriptRoot\使用说明.md"){ Copy-Item -LiteralPath "$PSScriptRoot\使用说明.md" -Destination $dest }
$exit=(Start-Process -FilePath "$dest\WindowGuardZD.exe" -ArgumentList '--check' -WindowStyle Hidden -Wait -PassThru).ExitCode
if ($exit -ne 0){throw "Self-check failed ($exit)"}
Write-Output "Build output $dest"
