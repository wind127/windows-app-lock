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
if (Test-Path -LiteralPath "$BuildRoot\dist\WindowGuard"){throw 'Choose a fresh build directory.'}
& "$PSScriptRoot\test_deploy.ps1"
& "$PSScriptRoot\test_one_click.ps1"
& $Python -B -m unittest test_i18n test_guard_history test_desktop_controls test_protection test_runtime test_app_icons
if ($LASTEXITCODE) {throw 'Unit test failure'}
& $Python -B -X utf8 -c "import sys,os; from test_desktop import run_isolated; r=run_isolated([sys.executable,'-B','test_isolated_ui.py'],os.environ.copy(),timeout=90); print(r.stdout,r.stderr); sys.exit(r.returncode)"
if ($LASTEXITCODE) {throw 'Isolated GUI test failure'}
# Keep DLLs belonging to unrelated applications out of the portable package.
$interpreter=(Get-Command -Name $Python -CommandType Application -ErrorAction Stop).Source
$savedPath,$savedEpoch,$savedSeed=$env:PATH,$env:SOURCE_DATE_EPOCH,$env:PYTHONHASHSEED
try {
  $env:PATH="$(Split-Path -Parent $interpreter);$env:SystemRoot\System32;$env:SystemRoot"
  $env:SOURCE_DATE_EPOCH='1798356090'
  $env:PYTHONHASHSEED='0'
  & $interpreter -B -m PyInstaller --log-level WARN --workpath "$BuildRoot\work" --distpath "$BuildRoot\dist" "$PSScriptRoot\WindowGuard.spec"
} finally {
  $env:PATH,$env:SOURCE_DATE_EPOCH,$env:PYTHONHASHSEED=$savedPath,$savedEpoch,$savedSeed
}
if($LASTEXITCODE){throw 'Build failure'}
$dest=Join-Path $BuildRoot 'dist\WindowGuard'
Copy-Item -LiteralPath "$PSScriptRoot\LICENSE" -Destination $dest
Copy-Item -LiteralPath "$PSScriptRoot\Deploy.cmd","$PSScriptRoot\deploy.ps1" -Destination $dest
if(Test-Path -LiteralPath "$PSScriptRoot\使用说明.md"){ Copy-Item -LiteralPath "$PSScriptRoot\使用说明.md" -Destination $dest }
$exit=(Start-Process -FilePath "$dest\WindowGuard.exe" -ArgumentList '--check' -WindowStyle Hidden -Wait -PassThru).ExitCode
if ($exit -ne 0){throw "Self-check failed ($exit)"}
Write-Output "Build output $dest"
