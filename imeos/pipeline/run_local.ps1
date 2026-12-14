# Daily RegIntel update from a residential connection.
# BPK's WAF blocks GitHub-hosted runners (403), so this runs on the owner's PC via Task Scheduler
# from a dedicated clone (default D:\ketikyuk-regintel-bot) that nobody edits by hand.
# Native tools write warnings to stderr (pypdf, git), which Windows PowerShell 5.1 turns into
# terminating errors under "Stop" -- so we keep "Continue" and check exit codes instead.
# -Force: run even if today's run already finished (e.g. by hand after a pipeline change).
param([switch]$Force)
$ErrorActionPreference = "Continue"
# With Windows Terminal as the default console, the scheduled run still opens a window, and closing it
# kills the job mid-crawl (^C, 0xC000013A). Re-launch once in a headless console that has no window.
if (-not $env:REGINTEL_CHILD) {
    $env:REGINTEL_CHILD = "1"
    $argv = @("--headless", "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"")
    if ($Force) { $argv += "-Force" }
    Start-Process conhost.exe -WindowStyle Hidden -ArgumentList $argv
    exit 0
}
$repo = (Resolve-Path "$PSScriptRoot\..\..").Path
$logDir = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("run_" + (Get-Date -Format "yyyy-MM-dd") + ".log")
$env:PYTHONIOENCODING = "utf8"
# Redirected stdout is block-buffered, so the log stayed empty for the whole crawl; flush each line.
$env:PYTHONUNBUFFERED = "1"

# Appended through cmd like every other line: Add-Content fails ("used by another process") while
# any program holds the log open, e.g. a tail -F watching the run (the 2026-12-14 run lost its marker).
function Say($msg) { cmd /c "echo $(Get-Date -Format 'HH:mm:ss')  $msg>> `"$log`"" }
function Run($exe, [string[]]$argv) {
    # cmd /c keeps stderr as plain text in the log instead of PowerShell error records
    $line = "`"$exe`" " + (($argv | ForEach-Object { "`"$_`"" }) -join " ")
    cmd /c "$line >> `"$log`" 2>&1"
    return $LASTEXITCODE
}
function Fail($msg) { Say "FAILED: $msg"; exit 1 }

# The task is meant to fire every 2 hours from 07:00 (see README): the PC is often asleep at 07:00, and
# Windows did not start missed runs after waking (8-14 Dec 2026: none ran). So skip if today's run already
# succeeded; a run that failed or was cut off (an update restart killed one) is tried again at the next slot.
$today = Get-Date -Format "yyyy-MM-dd"
$done = (Test-Path $log) -and (Select-String -Path $log -Pattern "  (pushed|no changes)$" -Quiet)
# The day's data commit in this clone counts too, in case the marker line was lost.
if (-not $done) { $done = [bool](git -C $repo log -1 --since="$today 00:00" --format=%h --grep="RegIntel data update $today") }
if (-not $Force -and $done) { exit 0 }
# The scheduled parent exits as soon as it has started this child, so Task Scheduler cannot see that a
# run is still going: hold a named mutex for the child's lifetime (Windows frees it if the process dies).
$mutex = New-Object System.Threading.Mutex($false, "Local\ketikyuk-regintel-daily")
try { $owned = $mutex.WaitOne(0) } catch { $owned = $true }  # throws only when a killed run abandoned it
if (-not $owned) { exit 0 }

Say "start (pid $PID)"
Set-Location $repo
Say "pull"
# --autostash: an interrupted run leaves crawl state uncommitted; keep it and carry on.
if ((Run "git" @("pull", "--rebase", "--autostash", "--quiet", "origin", "master")) -ne 0) { Fail "git pull" }

Say "crawl + build"
Set-Location $PSScriptRoot
if ((Run "python" @("-W", "ignore", "run_daily.py")) -ne 0) { Fail "run_daily.py" }

Set-Location $repo
Run "git" @("add", "imeos/data/regintel", "imeos/pipeline/state") | Out-Null
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Say "no changes"; exit 0 }
if ((Run "git" @("commit", "--quiet", "-m", ("RegIntel data update " + (Get-Date -Format "yyyy-MM-dd") + " (local)"))) -ne 0) { Fail "git commit" }
if ((Run "git" @("pull", "--rebase", "--autostash", "--quiet", "origin", "master")) -ne 0) { Fail "git pull before push" }
if ((Run "git" @("push", "--quiet", "origin", "master")) -ne 0) { Fail "git push" }
Say "pushed"
