param([Parameter(Mandatory = $true)][string]$AcceptanceId)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($AcceptanceId -notmatch '^[0-9]{1,20}$') { throw 'Acceptance ID must be the numeric workflow run ID.' }
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$acceptanceRoot = [IO.Path]::GetFullPath((Join-Path $repoRoot ('.acceptance/docker-cross-user-' + $AcceptanceId)))
$acceptancePrefix = [IO.Path]::GetFullPath((Join-Path $repoRoot '.acceptance')).TrimEnd('\') + '\'
if (-not $acceptanceRoot.StartsWith($acceptancePrefix, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $acceptanceRoot)) {
    throw 'Cross-user Docker fixture must be a new directory under .acceptance.'
}
$pythonCommand = Get-Command python.exe -ErrorAction Stop
$python = [IO.Path]::GetFullPath($pythonCommand.Source)
$probeSource = [IO.Path]::GetFullPath((Join-Path $repoRoot 'scripts/docker_budget_mutex_probe.py'))
$mutexModuleSource = [IO.Path]::GetFullPath((Join-Path $repoRoot 'engine/xaa/runtime/docker_resource_budget.py'))
if (-not (Test-Path -LiteralPath $probeSource) -or -not (Test-Path -LiteralPath $mutexModuleSource)) { throw 'The Windows mutex acceptance sources are missing.' }
$username = 'xaa_lock_' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$account = $null
$password = $null
$holder = $null
$failure = $null
$reportPath = Join-Path $acceptanceRoot 'report.json'
$report = [ordered]@{
    passed = $false
    lock_name = 'Global\XAA-Docker-Resource-Budget-v1'
    first_user = "$env:COMPUTERNAME\$env:USERNAME"
    second_user = "$env:COMPUTERNAME\$username"
    second_user_is_standard = $false
    cross_user_contender_timed_out = $false
    released_lock_was_reacquired = $false
    account_cleanup_verified = $false
    profile_cleanup_verified = $false
    error = $null
}

function Quote-PowerShellLiteral([string]$Value) { return "'" + $Value.Replace("'", "''") + "'" }

try {
    New-Item -ItemType Directory -Path $acceptanceRoot | Out-Null
    $pythonModuleRoot = Join-Path $acceptanceRoot 'python'
    $runtimeModuleRoot = Join-Path $pythonModuleRoot 'xaa/runtime'
    New-Item -ItemType Directory -Path $runtimeModuleRoot -Force | Out-Null
    Copy-Item -LiteralPath $probeSource -Destination (Join-Path $acceptanceRoot 'docker_budget_mutex_probe.py')
    Copy-Item -LiteralPath $mutexModuleSource -Destination (Join-Path $runtimeModuleRoot 'docker_resource_budget.py')
    Set-Content -LiteralPath (Join-Path $pythonModuleRoot 'xaa/__init__.py') -Value '' -NoNewline
    Set-Content -LiteralPath (Join-Path $runtimeModuleRoot '__init__.py') -Value '' -NoNewline
    $probe = Join-Path $acceptanceRoot 'docker_budget_mutex_probe.py'
    if (Get-LocalUser -Name $username -ErrorAction SilentlyContinue) { throw 'Random test account already exists.' }
    $randomBytes = [byte[]]::new(32)
    [Security.Cryptography.RandomNumberGenerator]::Fill($randomBytes)
    $passwordText = [Convert]::ToBase64String($randomBytes) + 'aA9!'
    [Array]::Clear($randomBytes, 0, $randomBytes.Length)
    $password = ConvertTo-SecureString -String $passwordText -AsPlainText -Force
    $passwordText = $null
    $account = New-LocalUser -Name $username -Password $password -PasswordNeverExpires -UserMayNotChangePassword -Description 'XAA cross-account resource-lock acceptance'
    $usersSid = (Get-LocalGroup -SID 'S-1-5-32-545').SID.Value
    $adminsSid = (Get-LocalGroup -SID 'S-1-5-32-544').SID.Value
    if (-not @(Get-LocalGroupMember -SID $usersSid -ErrorAction SilentlyContinue | Where-Object { $_.SID.Value -eq $account.SID.Value }).Count) {
        Add-LocalGroupMember -SID $usersSid -Member $account
    }
    if (@(Get-LocalGroupMember -SID $adminsSid -ErrorAction SilentlyContinue | Where-Object { $_.SID.Value -eq $account.SID.Value }).Count) {
        throw 'Disposable test account unexpectedly belongs to Administrators.'
    }
    $report.second_user_is_standard = $true

    $acl = Get-Acl -LiteralPath $acceptanceRoot
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $account.SID,
        [Security.AccessControl.FileSystemRights]::Modify,
        [Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',
        [Security.AccessControl.PropagationFlags]::None,
        [Security.AccessControl.AccessControlType]::Allow
    )
    $acl.SetAccessRule($rule)
    Set-Acl -LiteralPath $acceptanceRoot -AclObject $acl

    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $python
    $start.WorkingDirectory = $acceptanceRoot
    $start.UseShellExecute = $false
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    [void]$start.ArgumentList.Add($probe)
    [void]$start.ArgumentList.Add('hold')
    [void]$start.ArgumentList.Add($pythonModuleRoot)
    $holder = [Diagnostics.Process]::new()
    $holder.StartInfo = $start
    if (-not $holder.Start()) { throw 'Could not start first-account mutex holder.' }
    $ready = $holder.StandardOutput.ReadLineAsync()
    if (-not $ready.Wait([TimeSpan]::FromSeconds(15)) -or $ready.Result -ne 'ACQUIRED') {
        throw 'First account did not acquire the global mutex.'
    }

    $stdoutPath = Join-Path $acceptanceRoot 'second-user.stdout.txt'
    $stderrPath = Join-Path $acceptanceRoot 'second-user.stderr.txt'
    $pwsh = Join-Path $PSHOME 'pwsh.exe'
    $payload = "& $(Quote-PowerShellLiteral $python) $(Quote-PowerShellLiteral $probe) try $(Quote-PowerShellLiteral $pythonModuleRoot) 1> $(Quote-PowerShellLiteral $stdoutPath) 2> $(Quote-PowerShellLiteral $stderrPath); exit `$LASTEXITCODE"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($payload))
    $credential = [PSCredential]::new("$env:COMPUTERNAME\$username", $password)
    $child = Start-Process -FilePath $pwsh -Credential $credential -LoadUserProfile -ArgumentList @('-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', $encoded) -WorkingDirectory $env:SystemRoot -WindowStyle Hidden -Wait -PassThru
    if ($child.ExitCode -ne 0) { throw "Second-account mutex probe exited $($child.ExitCode): $(Get-Content -Raw $stderrPath -ErrorAction SilentlyContinue)" }
    $contender = (Get-Content -LiteralPath $stdoutPath -Raw).Trim()
    if ($contender -ne 'TIMED_OUT') { throw "Second account did not wait on the first account's Docker admission lock (result: $contender)." }
    $report.cross_user_contender_timed_out = $true

    $holder.StandardInput.WriteLine('release')
    $released = $holder.StandardOutput.ReadLineAsync()
    if (-not $released.Wait([TimeSpan]::FromSeconds(10)) -or $released.Result -ne 'RELEASED') {
        throw 'First account did not release the global mutex cleanly.'
    }
    $retryStdoutPath = Join-Path $acceptanceRoot 'second-user-reacquire.stdout.txt'
    $retryStderrPath = Join-Path $acceptanceRoot 'second-user-reacquire.stderr.txt'
    $retryPayload = "& $(Quote-PowerShellLiteral $python) $(Quote-PowerShellLiteral $probe) try $(Quote-PowerShellLiteral $pythonModuleRoot) 1> $(Quote-PowerShellLiteral $retryStdoutPath) 2> $(Quote-PowerShellLiteral $retryStderrPath); exit `$LASTEXITCODE"
    $retryEncoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($retryPayload))
    $retry = Start-Process -FilePath $pwsh -Credential $credential -LoadUserProfile -ArgumentList @('-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', $retryEncoded) -WorkingDirectory $env:SystemRoot -WindowStyle Hidden -Wait -PassThru
    if ($retry.ExitCode -ne 0) { throw "Second-account reacquisition probe exited $($retry.ExitCode)." }
    if ((Get-Content -LiteralPath $retryStdoutPath -Raw).Trim() -ne 'ACQUIRED') {
        throw 'Second account did not acquire the released global mutex.'
    }
    $report.released_lock_was_reacquired = $true
    $report.passed = $true
} catch {
    $failure = $_.Exception.Message
} finally {
    if ($holder -and -not $holder.HasExited) {
        try { $holder.StandardInput.WriteLine('stop'); if (-not $holder.WaitForExit(10000)) { $holder.Kill($true); $holder.WaitForExit() } } catch { }
    }
    if ($holder) {
        try { $holder.Dispose() } catch { }
    }
    if ($account) {
        try {
            $profile = Get-CimInstance -ClassName Win32_UserProfile -Filter "SID='$($account.SID.Value)'" -ErrorAction SilentlyContinue
            if ($profile) {
                $usersRoot = [IO.Path]::GetFullPath((Join-Path $env:SystemDrive 'Users')).TrimEnd('\') + '\'
                $profilePath = [IO.Path]::GetFullPath($profile.LocalPath).TrimEnd('\')
                if (-not $profilePath.StartsWith($usersRoot, [StringComparison]::OrdinalIgnoreCase) -or $profilePath -notmatch ('\\' + [regex]::Escape($username) + '(\.|$)')) {
                    throw 'Refusing to remove a profile outside the generated test account path.'
                }
                Remove-CimInstance -InputObject $profile
                if (Test-Path -LiteralPath $profilePath) { Remove-Item -LiteralPath $profilePath -Recurse -Force }
            }
            $report.profile_cleanup_verified = -not (Get-CimInstance -ClassName Win32_UserProfile -Filter "SID='$($account.SID.Value)'" -ErrorAction SilentlyContinue)
            if (-not $report.profile_cleanup_verified) { throw 'Disposable test profile remains after cleanup.' }
        } catch {
            if ($failure) { $failure += " Profile cleanup failed: $($_.Exception.Message)" } else { $failure = "Profile cleanup failed: $($_.Exception.Message)" }
        }
        try {
            if (Get-LocalUser -Name $username -ErrorAction SilentlyContinue) { Remove-LocalUser -Name $username }
            $report.account_cleanup_verified = -not [bool](Get-LocalUser -Name $username -ErrorAction SilentlyContinue)
            if (-not $report.account_cleanup_verified) { throw 'Disposable local account remains after cleanup.' }
        } catch {
            if ($failure) { $failure += " Account cleanup failed: $($_.Exception.Message)" } else { $failure = "Account cleanup failed: $($_.Exception.Message)" }
        }
    }
    if ($password) { $password.Dispose() }
    if ($failure) { $report.passed = $false; $report.error = $failure }
    $report | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $reportPath -Encoding utf8
}

if (-not $report.passed) { throw "Cross-account Docker admission acceptance failed: $($report.error)" }
Write-Output "Cross-account Docker mutex acceptance passed. Report: $reportPath"
