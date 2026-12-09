# CiteVault Windows CLI Installer (for power users who want the `citevault` CLI in PowerShell)
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts/install.ps1

$ErrorActionPreference = "Stop"

Write-Host "==> Checking for uv..." -ForegroundColor Cyan
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv..." -ForegroundColor Yellow
    irm https://astral.sh/uv/install.ps1 | iex
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "==> Installing CiteVault CLI from $RepoRoot..." -ForegroundColor Cyan
uv tool install --force --editable "$RepoRoot"

$DefaultLib = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "CiteVault"
if (-not (Test-Path (Join-Path $DefaultLib "citevault.toml"))) {
    Write-Host "==> Initializing default library at $DefaultLib..." -ForegroundColor Cyan
    citevault init "$DefaultLib"
}

# Create a convenient Desktop launcher script
$Desktop = [Environment]::GetFolderPath("Desktop")
$Launcher = Join-Path $Desktop "CiteVault.cmd"
@"
@echo off
title CiteVault
citevault ui --lib "$DefaultLib" --open
pause
"@ | Set-Content -Path $Launcher -Encoding ASCII

Write-Host ""
Write-Host "CiteVault installed!" -ForegroundColor Green
Write-Host "  CLI     : citevault --help"
Write-Host "  Library : $DefaultLib"
Write-Host "  Launcher: $Launcher"
