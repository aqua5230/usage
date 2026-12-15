param(
    # Rebuild PyInstaller's bootloader from its sdist before packaging. The
    # prebuilt bootloader in the PyPI wheel is shared by every PyInstaller app,
    # malware included, so Defender's ML models flag it (#509). Needs MSVC.
    [switch]$CompileBootloader
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot
$DistRoot = Join-Path $RepoRoot "dist"
$OutputDir = Join-Path $DistRoot "usage-windows"
$PyInstallerOutput = Join-Path $DistRoot "usage"
$BuildDir = Join-Path $RepoRoot "build/pyinstaller-windows"
$SpecDir = Join-Path $RepoRoot "build/pyinstaller-spec"
$ManifestFile = Join-Path $PSScriptRoot "usage.manifest"

Remove-Item $OutputDir -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $PyInstallerOutput -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $BuildDir -Recurse -Force -ErrorAction SilentlyContinue

Push-Location $RepoRoot
try {
    if ($CompileBootloader) {
        $PyInstallerVersion = uv run --no-sync python -c "import PyInstaller; print(PyInstaller.__version__)"
        # %TEMP% on GitHub runners is the 8.3 short path C:\Users\RUNNER~1\...,
        # and waf builds relative paths from the long cwd against it, so the
        # compiler is handed source paths that do not exist. Unpack the sdist
        # under the repo instead.
        $SavedTemp, $SavedTmp = $env:TEMP, $env:TMP
        $env:TEMP = $env:TMP = (New-Item -ItemType Directory -Force (Join-Path $BuildDir "tmp")).FullName
        $env:PYINSTALLER_COMPILE_BOOTLOADER = "1"
        try {
            uv pip install --reinstall --no-deps --no-cache --no-binary pyinstaller "pyinstaller==$PyInstallerVersion"
            if ($LASTEXITCODE -ne 0) {
                throw "compiling the PyInstaller bootloader failed"
            }
        } finally {
            $env:TEMP, $env:TMP = $SavedTemp, $SavedTmp
            Remove-Item Env:PYINSTALLER_COMPILE_BOOTLOADER
        }
    }

    $VersionFile = Join-Path $SpecDir "usage-version-info.txt"
    uv run --no-sync python scripts/make_version_file.py $VersionFile

    uv run --no-sync python -m PyInstaller `
        --noconfirm `
        --clean `
        --noupx `
        --windowed `
        --onedir `
        --name usage `
        --icon "$(Join-Path $RepoRoot 'assets/usage.ico')" `
        --version-file $VersionFile `
        --manifest $ManifestFile `
        --distpath $DistRoot `
        --workpath $BuildDir `
        --specpath $SpecDir `
        --add-data "$(Join-Path $RepoRoot 'i18n.json');." `
        --add-data "$(Join-Path $RepoRoot 'pyproject.toml');." `
        --add-data "$(Join-Path $RepoRoot 'assets');assets" `
        --add-data "$(Join-Path $RepoRoot 'claude_pane');claude_pane" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_statusline.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_statusline_agy.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_statusline_grok.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_statusline_codex.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_statusline_forwarder.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_session_resume.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_terse_mode.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_terse_reminder.py');usage_hooks" `
        --add-data "$(Join-Path $RepoRoot 'usage_hooks/usage_quota_aware.py');usage_hooks" `
        --hidden-import wintray.app `
        --hidden-import usage_app.cli `
        --hidden-import pystray `
        --hidden-import webview `
        --hidden-import webview.platforms.edgechromium `
        --hidden-import tui.app `
        --hidden-import installer.session_hooks `
        --hidden-import installer.setup_hook `
        --hidden-import adapters.registry `
        --hidden-import analyzer.reporter `
        --hidden-import ui.html_report `
        --collect-all pystray `
        --collect-all windows_toasts `
        --collect-all webview `
        main.py

    Move-Item $PyInstallerOutput $OutputDir
} finally {
    Pop-Location
}

$Executable = Join-Path $OutputDir "usage.exe"
if (-not (Test-Path $Executable -PathType Leaf)) {
    throw "PyInstaller did not produce $Executable"
}

Copy-Item -LiteralPath (Join-Path $RepoRoot "THIRD_PARTY_NOTICES.md") -Destination $OutputDir

# The exe existing is not proof it works: v0.29.34-36 shipped bundles whose
# hidden-import names still pointed at pre-refactor top-level modules, so the
# packages collected nothing and the app died on launch. Assert the two
# dynamically imported entry modules are actually inside the archive.
$RequiredModules = @('wintray.app', 'tui.app')
$ArchiveToc = uv run --no-sync python -m PyInstaller.utils.cliutils.archive_viewer -l -r $Executable
foreach ($Module in $RequiredModules) {
    if (-not ($ArchiveToc | Select-String -SimpleMatch -Quiet "'$Module'")) {
        throw "packaged exe is missing module: $Module"
    }
}
