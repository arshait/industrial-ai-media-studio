# Homework 2. Checks the settings (without printing secrets) and opens the notebooks in
# JupyterLab. Opening them is free: each notebook stops at its guard cell until you set
# ALLOW_LIVE = True in it and IAMS_ALLOW_LIVE=1 in .env.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-hw2.ps1 [-CheckOnly]
#
#   homework-02\gpu_tools.ipynb   Q1-Q3  GPU Endpoints + Jobs + Token Factory (PAID)
#   homework-02\judge_loop.ipynb  Q4-Q6  Token Factory only (PAID, no GPU)

param([switch]$CheckOnly)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

.venv\Scripts\python.exe scripts\check_settings.py
if ($CheckOnly) { exit 0 }
.venv\Scripts\python.exe -m jupyter lab homework-02
