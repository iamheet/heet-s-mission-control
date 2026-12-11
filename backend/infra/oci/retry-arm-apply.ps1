# Retries `terraform apply` for the free ARM (A1.Flex) Jarvis backend
# instance until OCI finally has capacity. OCI's free ARM tier is
# commonly oversubscribed; this just keeps trying on a schedule instead
# of someone re-running it by hand.
#
# Scheduled via Windows Task Scheduler (task name: JarvisArmRetry) to run
# every 10 minutes. On success, unregisters itself so it stops retrying.
# Logs every attempt (success or failure) to retry-arm-apply.log next to
# this script.
#
# -no-color + TF_IN_AUTOMATION=true: Task Scheduler runs this with no
# real console host, so Terraform's ANSI color codes corrupt the output
# capture and throw a PowerShell-level exception. Plain text avoids that.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:TF_IN_AUTOMATION = "true"

$logFile = Join-Path $PSScriptRoot "retry-arm-apply.log"

function Log($msg) {
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $logFile -Value "[$timestamp] $msg" -Encoding utf8
}

$terraformExe = "C:\ProgramData\chocolatey\bin\terraform.exe"

try {
    # terraform writes informational lines to stderr too; with
    # $ErrorActionPreference="Stop" (set above, for real PS errors)
    # PowerShell turns *any* stderr line from a native exe into a
    # terminating error when merged via 2>&1 — must relax it just for
    # this call or the script aborts before capturing real output.
    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    # Splat an explicit array rather than one inline string — avoids any
    # ambiguity in how PowerShell tokenizes args for a native exe.
    $tfArgs = @("apply", "-no-color", "-target=oci_core_instance.jarvis_backend_arm_free", "-auto-approve")
    $output = & $terraformExe @tfArgs 2>&1 | Out-String
    $exitCode = $LASTEXITCODE
    $ErrorActionPreference = $prevEAP

    if ($exitCode -eq 0 -and $output -notmatch "Out of host capacity") {
        Log "SUCCESS - ARM instance applied. Output:`n$output"
        Log "Disabling the JarvisArmRetry scheduled task (no longer needed)."
        try {
            Unregister-ScheduledTask -TaskName "JarvisArmRetry" -Confirm:$false
            Log "Scheduled task JarvisArmRetry removed."
        } catch {
            Log "Could not auto-remove the scheduled task: $($_.Exception.Message). Remove it manually with: Unregister-ScheduledTask -TaskName JarvisArmRetry"
        }
    } else {
        Log "Still no capacity (exit=$exitCode). Output tail:`n$($output.Substring([Math]::Max(0, $output.Length - 500)))"
    }
} catch {
    Log "Attempt errored: $($_.Exception.GetType().FullName): $($_.Exception.Message)"
    if ($_.Exception.InnerException) {
        Log "Inner: $($_.Exception.InnerException.Message)"
    }
}
