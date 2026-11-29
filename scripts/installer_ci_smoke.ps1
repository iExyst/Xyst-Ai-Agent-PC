$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or -not $env:RUNNER_TEMP) {
    throw 'This install/uninstall test is restricted to a disposable GitHub Actions runner.'
}
$xaaRunnerRoot = [IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\') + '\'
$xaaLocalAppData = [IO.Path]::GetFullPath((Join-Path $env:RUNNER_TEMP 'xaa-isolated-localappdata'))
if (-not $xaaLocalAppData.StartsWith($xaaRunnerRoot, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $xaaLocalAppData)) {
    throw 'Isolated application data profile must be a new directory under RUNNER_TEMP.'
}
New-Item -ItemType Directory -Path $xaaLocalAppData | Out-Null
$xaaRoamingAppData = [IO.Path]::GetFullPath((Join-Path $env:RUNNER_TEMP 'xaa-isolated-appdata'))
if (-not $xaaRoamingAppData.StartsWith($xaaRunnerRoot, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $xaaRoamingAppData)) {
    throw 'Isolated roaming application data profile must be a new directory under RUNNER_TEMP.'
}
New-Item -ItemType Directory -Path $xaaRoamingAppData | Out-Null
$xaaPriorLocalAppData = $env:LOCALAPPDATA
$xaaPriorAppData = $env:APPDATA
$xaaPriorTestConfigDirectory = $env:XAA_TEST_CONFIG_DIR
$xaaPriorExpectedCloseBehavior = $env:XAA_NATIVE_EXPECT_CLOSE_BEHAVIOR
$xaaPriorNativeDesktopPath = $env:XAA_NATIVE_DESKTOP_PATH
$xaaPriorNativeEnginePath = $env:XAA_NATIVE_ENGINE_PATH
$xaaPriorNativeManifestPath = $env:XAA_NATIVE_MANIFEST_PATH
$xaaPriorNativeStage = $env:XAA_NATIVE_STAGE
$xaaPriorNativeDebugPort = $env:XAA_NATIVE_DEBUG_PORT
$xaaPriorFrozenApiExecutable = $env:XAA_FROZEN_API_EXECUTABLE
$xaaPriorFrozenScheduleWriteRoot = $env:XAA_FROZEN_SCHEDULE_WRITE_ROOT
$xaaPriorMcpFixturePython = $env:XAA_NATIVE_MCP_PYTHON
$xaaPriorUvProjectEnvironment = $env:UV_PROJECT_ENVIRONMENT
$xaaPriorUvLinkMode = $env:UV_LINK_MODE
$env:LOCALAPPDATA = $xaaLocalAppData
$env:APPDATA = $xaaRoamingAppData
$xaaProductName = (Get-Content -LiteralPath 'apps/desktop/src-tauri/tauri.conf.json' -Raw | ConvertFrom-Json).productName
$xaaInstallDir = [IO.Path]::GetFullPath((Join-Path $xaaLocalAppData $xaaProductName))
$xaaInstallParent = [IO.Path]::GetFullPath($xaaLocalAppData).TrimEnd('\') + '\'
if (-not $xaaInstallDir.StartsWith($xaaInstallParent, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $xaaInstallDir)) {
    throw 'Per-user installer test destination must be a new directory under isolated LOCALAPPDATA.'
}
$xaaManifest = Get-Content -LiteralPath 'build/installer/manifest.json' -Raw | ConvertFrom-Json
$xaaInstallerName = $xaaManifest.artifacts.installer.filename
if ([IO.Path]::GetFileName($xaaInstallerName) -ne $xaaInstallerName) { throw 'Installer manifest filename escaped its staging directory.' }
$xaaInstaller = (Resolve-Path -LiteralPath (Join-Path 'build/installer' $xaaInstallerName)).Path
if ((Get-FileHash -LiteralPath $xaaInstaller -Algorithm SHA256).Hash -ne $xaaManifest.artifacts.installer.sha256) { throw 'Installer checksum mismatch.' }
$xaaPriorInstaller = $null
$xaaPriorManifest = $null
$xaaPriorPath = Get-ChildItem -LiteralPath 'build/prior-installer' -Filter 'manifest.json' -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if ($xaaPriorPath) {
    $xaaPriorManifest = Get-Content -LiteralPath $xaaPriorPath.FullName -Raw | ConvertFrom-Json
    if ([version]$xaaPriorManifest.version -ge [version]$xaaManifest.version) { throw 'Upgrade fixture must be older than the current package.' }
    $xaaPriorName = $xaaPriorManifest.artifacts.installer.filename
    if ([IO.Path]::GetFileName($xaaPriorName) -ne $xaaPriorName) { throw 'Prior installer manifest filename escaped its directory.' }
    $xaaPriorInstaller = Join-Path $xaaPriorPath.DirectoryName $xaaPriorName
    if (-not (Test-Path -LiteralPath $xaaPriorInstaller) -or (Get-FileHash -LiteralPath $xaaPriorInstaller -Algorithm SHA256).Hash -ne $xaaPriorManifest.artifacts.installer.sha256) { throw 'Prior installer checksum mismatch.' }
}
$xaaDataDir = Join-Path $env:LOCALAPPDATA 'XAA'
$xaaDesktop = Join-Path $xaaInstallDir 'xaa-desktop.exe'
$xaaStartupRegistryPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$xaaStartupValueName = 'Xyst AI Agent'
$xaaStartupCommand = '"' + $xaaDesktop + '" --background'
$xaaMarker = Join-Path $xaaDataDir 'installer-preservation-fixture.txt'
if (Test-Path -LiteralPath $xaaMarker) { throw 'Data fixture already exists.' }
New-Item -ItemType Directory -Path $xaaDataDir -Force | Out-Null
[IO.File]::WriteAllText($xaaMarker, 'XAA installer preservation fixture')
$xaaMarkerHash = (Get-FileHash -LiteralPath $xaaMarker -Algorithm SHA256).Hash
$xaaAcceptanceRoot = [IO.Path]::GetFullPath((Join-Path (Get-Location).Path ('.acceptance\installed-backup-' + [guid]::NewGuid().ToString('N'))))
$xaaAcceptanceParent = [IO.Path]::GetFullPath((Join-Path (Get-Location).Path '.acceptance')).TrimEnd('\') + '\'
if (-not $xaaAcceptanceRoot.StartsWith($xaaAcceptanceParent, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $xaaAcceptanceRoot)) { throw 'Installed backup evidence path must be new and inside .acceptance.' }
New-Item -ItemType Directory -Path $xaaAcceptanceRoot | Out-Null
$xaaBackupFixture = Join-Path $xaaAcceptanceRoot 'fixture.json'
$xaaDesktopSettings = Join-Path $xaaRoamingAppData 'dev.xyst.xaa\desktop-settings.json'
$xaaReport = @{ passed = $false; environment = 'disposable hosted Windows runner'; unsigned = $true; install_scope = 'currentUser'; default_install_directory = $xaaInstallDir }
if ($xaaManifest.install_mode -ne 'currentUser') { throw 'Installer manifest does not declare the current-user install mode.' }
$xaaReport.install_scope = $xaaManifest.install_mode
try {
    if ($xaaPriorInstaller) {
        # The archived 0.1.0 installer predates the currentUser release mode and
        # needs an explicit target to seed the upgrade fixture in this profile.
        # The package under test below is installed without /D and must choose
        # its own declared per-user default directory.
        $xaaPriorSetup = Start-Process -FilePath $xaaPriorInstaller -ArgumentList @('/S', "/D=$xaaInstallDir") -WindowStyle Hidden -Wait -PassThru
        if ($xaaPriorSetup.ExitCode -ne 0) { throw "Prior installer exit code $($xaaPriorSetup.ExitCode)" }
        $xaaReport.prior_version = $xaaPriorManifest.version
        $xaaReport.prior_install_verified = (Test-Path -LiteralPath (Join-Path $xaaInstallDir 'xaa-engine.exe'))
        if (-not $xaaReport.prior_install_verified) { throw 'Prior installer did not install its engine.' }
        # Seed a populated schema-35 profile while the predecessor package is installed.
        # The current package's backup/restore acceptance later proves its run, task,
        # schedule, preference, events, artifact metadata and bytes survived the upgrade.
        uv run python scripts/installed_backup_fixture.py seed --directory $xaaDataDir --report $xaaBackupFixture
        if ($LASTEXITCODE -ne 0) { throw 'Could not seed user data before the version upgrade.' }
        $xaaSeededProfile = Get-Content -LiteralPath $xaaBackupFixture -Raw | ConvertFrom-Json
        if ($xaaSeededProfile.seeded_schema_version -ne 35 -or $xaaSeededProfile.schema_downgrade_integrity -ne 'ok' -or $xaaSeededProfile.schema_downgrade_foreign_key_violations -ne 0) {
            throw 'The pre-upgrade database fixture is not a valid schema-35 profile.'
        }
        $xaaReport.upgrade_fixture_schema_version = $xaaSeededProfile.seeded_schema_version
        $xaaReport.upgrade_fixture_integrity = $xaaSeededProfile.schema_downgrade_integrity
        $xaaReport.upgrade_fixture_foreign_key_violations = $xaaSeededProfile.schema_downgrade_foreign_key_violations
        $xaaReport.upgrade_data_fixture_seeded_before_upgrade = $true
        $xaaExistingStartup = Get-Item -LiteralPath $xaaStartupRegistryPath -ErrorAction SilentlyContinue
        if ($xaaExistingStartup -and $xaaExistingStartup.GetValueNames() -contains $xaaStartupValueName) { throw 'Refusing to replace an existing sign-in startup value.' }
        New-Item -Path $xaaStartupRegistryPath -Force | Out-Null
        New-ItemProperty -LiteralPath $xaaStartupRegistryPath -Name $xaaStartupValueName -Value $xaaStartupCommand -PropertyType String | Out-Null
        $xaaReport.startup_entry_seeded_before_upgrade = $true
    }
    [IO.File]::WriteAllText($xaaMarker, 'XAA upgrade preservation fixture')
    $xaaMarkerHash = (Get-FileHash -LiteralPath $xaaMarker -Algorithm SHA256).Hash
    # Stop and verify only X.A.A. processes whose image path is inside this
    # disposable install directory before the in-place update. The installer
    # disables silent file skipping and retains its update log for diagnosis.
    $xaaInstallRoot = [IO.Path]::GetFullPath($xaaInstallDir).TrimEnd('\') + '\'
    $xaaUpgradeProcesses = @(
        Get-CimInstance -ClassName Win32_Process -Filter "Name = 'xaa-desktop.exe' OR Name = 'xaa-engine.exe'" |
            Where-Object {
                $_.ExecutablePath -and
                [IO.Path]::GetFullPath($_.ExecutablePath).StartsWith($xaaInstallRoot, [StringComparison]::OrdinalIgnoreCase)
            }
    )
    $xaaReport.upgrade_processes_before_update = @(
        $xaaUpgradeProcesses | ForEach-Object { @{ name = $_.Name; process_id = $_.ProcessId } }
    )
    foreach ($xaaUpgradeProcess in $xaaUpgradeProcesses) {
        Stop-Process -Id $xaaUpgradeProcess.ProcessId -Force
        Wait-Process -Id $xaaUpgradeProcess.ProcessId -Timeout 10 -ErrorAction SilentlyContinue
    }
    $xaaRemainingUpgradeProcesses = @(
        Get-CimInstance -ClassName Win32_Process -Filter "Name = 'xaa-desktop.exe' OR Name = 'xaa-engine.exe'" |
            Where-Object {
                $_.ExecutablePath -and
                [IO.Path]::GetFullPath($_.ExecutablePath).StartsWith($xaaInstallRoot, [StringComparison]::OrdinalIgnoreCase)
            }
    )
    if ($xaaRemainingUpgradeProcesses.Count -gt 0) { throw 'An X.A.A. process from the disposable install directory remained active before upgrade.' }
    $xaaReport.upgrade_processes_stopped_before_update = $true
    $xaaUpgradeInstallerLog = Join-Path $xaaAcceptanceRoot 'upgrade-installer.log'
    $xaaSetup = Start-Process -FilePath $xaaInstaller -ArgumentList @('/S', '/UPDATE', "/LOG=$xaaUpgradeInstallerLog") -WindowStyle Hidden -Wait -PassThru
    $xaaReport.upgrade_installer_log = $xaaUpgradeInstallerLog
    if ($xaaSetup.ExitCode -ne 0) {
        $xaaReport.upgrade_installer_exit_code = $xaaSetup.ExitCode
        if (Test-Path -LiteralPath $xaaUpgradeInstallerLog) {
            $xaaReport.upgrade_installer_log_tail = @(Get-Content -LiteralPath $xaaUpgradeInstallerLog -Tail 100)
        }
        throw "Installer exit code $($xaaSetup.ExitCode)"
    }
    $xaaEngine = Join-Path $xaaInstallDir 'xaa-engine.exe'
    if (-not (Test-Path -LiteralPath $xaaDesktop) -or -not (Test-Path -LiteralPath $xaaEngine)) { throw 'Installed desktop or bundled engine missing.' }
    $xaaDesktopHash = (Get-FileHash -LiteralPath $xaaDesktop -Algorithm SHA256).Hash
    $xaaEngineHash = (Get-FileHash -LiteralPath $xaaEngine -Algorithm SHA256).Hash
    $xaaReport.installed_binary_hashes = @{
        desktop = @{ expected = $xaaManifest.artifacts.desktop.sha256; actual = $xaaDesktopHash }
        engine = @{ expected = $xaaManifest.artifacts.engine.sha256; actual = $xaaEngineHash }
    }
    if ($xaaDesktopHash -ne $xaaManifest.artifacts.desktop.sha256 -or $xaaEngineHash -ne $xaaManifest.artifacts.engine.sha256) {
        throw "Installed binary checksums do not match the manifest. Desktop expected $($xaaManifest.artifacts.desktop.sha256), actual $xaaDesktopHash; engine expected $($xaaManifest.artifacts.engine.sha256), actual $xaaEngineHash."
    }
    $xaaReport.installed_binary_hashes_match = $true
    $xaaReadinessOutput = & uv run python scripts/installed_skill_readiness_diagnostic.py --engine $xaaEngine
    if ($LASTEXITCODE -ne 0) { throw 'Installed Agent Skill dependency readiness acceptance failed.' }
    $xaaReadinessAcceptance = ($xaaReadinessOutput | Out-String | ConvertFrom-Json)
    if (-not $xaaReadinessAcceptance.graceful_shutdown -or $xaaReadinessAcceptance.model_inference_requested -or -not $xaaReadinessAcceptance.dependencies_unresolved -or $xaaReadinessAcceptance.unverified_dependency_count -lt 1 -or 'packaging>=26.3,<27' -notin $xaaReadinessAcceptance.available_python_dependency_specs -or 'packaging==0.0' -notin $xaaReadinessAcceptance.incompatible_python_dependency_specs -or 'xaa-readiness-missing-fixture-20261113==99.0' -notin $xaaReadinessAcceptance.missing_python_dependency_specs) {
        throw 'Installed Agent Skill dependency readiness evidence was incomplete.'
    }
    $xaaReport.installed_skill_readiness_acceptance = $xaaReadinessAcceptance
    $xaaReport.default_per_user_install_directory_verified = (Test-Path -LiteralPath $xaaInstallDir) -and $xaaInstallDir.StartsWith($xaaInstallParent, [StringComparison]::OrdinalIgnoreCase)
    if (-not $xaaReport.default_per_user_install_directory_verified) { throw 'Installer did not use the isolated per-user default install directory.' }
    if (-not $xaaPriorInstaller) {
        $xaaExistingStartup = Get-Item -LiteralPath $xaaStartupRegistryPath -ErrorAction SilentlyContinue
        if ($xaaExistingStartup -and $xaaExistingStartup.GetValueNames() -contains $xaaStartupValueName) { throw 'Refusing to replace an existing sign-in startup value.' }
        New-Item -Path $xaaStartupRegistryPath -Force | Out-Null
        New-ItemProperty -LiteralPath $xaaStartupRegistryPath -Name $xaaStartupValueName -Value $xaaStartupCommand -PropertyType String | Out-Null
        $xaaReport.startup_entry_seeded_after_install = $true
    }
    $xaaStartupEntry = (Get-Item -LiteralPath $xaaStartupRegistryPath).GetValue($xaaStartupValueName)
    $xaaReport.startup_entry_preserved_through_upgrade = $xaaStartupEntry -eq $xaaStartupCommand
    if (-not $xaaReport.startup_entry_preserved_through_upgrade) { throw 'The installer did not preserve the sign-in startup entry.' }
    $xaaBrowserOutput = & uv run python scripts/installed_browser_diagnostic.py --engine $xaaEngine
    if ($LASTEXITCODE -ne 0) { throw 'Installed browser worker acceptance failed.' }
    $xaaBrowserAcceptance = ($xaaBrowserOutput | Out-String | ConvertFrom-Json)
    if (-not $xaaBrowserAcceptance.result -or $xaaBrowserAcceptance.result.status -ne 'ok' -or -not $xaaBrowserAcceptance.result.screenshot_sha256 -or -not $xaaBrowserAcceptance.result.download.artifact_integrity_verified -or -not $xaaBrowserAcceptance.result.download.rfc_9110_marker_verified -or $xaaBrowserAcceptance.result.download.size_bytes -le 0 -or -not $xaaBrowserAcceptance.result.download.sha256) {
        throw 'Installed browser read, screenshot, or managed download evidence was incomplete.'
    }
    $xaaReport.installed_browser_acceptance = $xaaBrowserAcceptance
    foreach ($xaaNoticeName in @('LICENSE', 'THIRD_PARTY_NOTICES.md', 'dependency-inventory.md', 'release-notes-0.1.1.md')) {
        $xaaNotice = Join-Path $xaaInstallDir $xaaNoticeName
        $xaaNoticeMetadata = $xaaManifest.notices.$xaaNoticeName
        if (-not $xaaNoticeMetadata -or -not (Test-Path -LiteralPath $xaaNotice)) { throw "Installed release notice missing: $xaaNoticeName" }
        if ((Get-FileHash -LiteralPath $xaaNotice -Algorithm SHA256).Hash -ne $xaaNoticeMetadata.sha256) { throw "Installed release notice checksum mismatch: $xaaNoticeName" }
    }
    $xaaReport.installed_release_notices_verified = $true
    $xaaReport.upgrade_verified = [bool]$xaaPriorInstaller
    $xaaAcpHelp = & $xaaEngine --cli acp --help 2>&1
    if ($LASTEXITCODE -ne 0 -or -not (($xaaAcpHelp | Out-String) -match 'usage: xaa acp')) { throw 'Installed ACP CLI entry point failed.' }
    $xaaReport.installed_acp_cli_verified = $true
    if (-not (Test-Path -LiteralPath $xaaBackupFixture)) {
        uv run python scripts/installed_backup_fixture.py seed --directory $xaaDataDir --report $xaaBackupFixture
        if ($LASTEXITCODE -ne 0) { throw 'Could not seed disposable installed backup data.' }
    }
    # WebView2 150+ ignores WEBVIEW2_* environment overrides in elevated hosts.
    # Use the documented app-specific HKLM channel only on this disposable runner.
    # https://github.com/MicrosoftEdge/WebView2Feedback/issues/5645
    $xaaIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $xaaElevated = ([Security.Principal.WindowsPrincipal]::new($xaaIdentity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    $xaaReport.runner_elevated = $xaaElevated
    $xaaDebugPolicy = 'HKLM:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
    $xaaDebugPolicyOwned = $false
    try {
        if ($xaaElevated) {
            $xaaExistingPolicy = Get-Item -LiteralPath $xaaDebugPolicy -ErrorAction SilentlyContinue
            if ($xaaExistingPolicy -and $xaaExistingPolicy.GetValueNames() -contains 'xaa-desktop.exe') { throw 'Refusing to replace existing app debugging configuration.' }
            New-Item -Path $xaaDebugPolicy -Force | Out-Null
            New-ItemProperty -LiteralPath $xaaDebugPolicy -Name 'xaa-desktop.exe' -Value '--remote-debugging-port=19222 --use-fake-device-for-media-stream --use-fake-ui-for-media-stream' -PropertyType String | Out-Null
            $xaaDebugPolicyOwned = $true
        }
        $env:XAA_NATIVE_ACCEPTANCE_ROOT = $xaaAcceptanceRoot
        $env:XAA_NATIVE_BACKUP_FIXTURE = $xaaBackupFixture
        $env:XAA_NATIVE_BOOT_RECOVERY = '1'
        $env:XAA_TEST_CONFIG_DIR = Split-Path -Parent $xaaDesktopSettings
        $env:XAA_NATIVE_EXPECT_CLOSE_BEHAVIOR = 'keep_running'
        $env:XAA_NATIVE_BROWSER_CANCEL_DEBUG_PORT = '19222'
        $xaaBrowserCancelOutput = & node scripts/native_browser_cancel_smoke.mjs $xaaDesktop
        $xaaCancelExitCode = $LASTEXITCODE
        if ($xaaCancelExitCode -ne 0) { throw 'Installed desktop browser cancellation acceptance failed.' }
        $xaaCancelAcceptance = ($xaaBrowserCancelOutput | Out-String | ConvertFrom-Json)
        if (-not $xaaCancelAcceptance.passed -or -not $xaaCancelAcceptance.cancel_request_observed -or $xaaCancelAcceptance.final_run_state -ne 'cancelled' -or $xaaCancelAcceptance.saved_browser_result.status -ne 'cancelled' -or -not $xaaCancelAcceptance.installed_microphone_capture.passed -or -not $xaaCancelAcceptance.installed_microphone_capture.microphone_selection_verified -or -not $xaaCancelAcceptance.installed_microphone_capture.microphone_tracks_ended_after_capture -or -not $xaaCancelAcceptance.installed_microphone_capture.submitted_for_transcription -or -not $xaaCancelAcceptance.installed_microphone_capture.transcription_payload_verified -or -not $xaaCancelAcceptance.installed_microphone_capture.transcript_artifact_persisted -or -not $xaaCancelAcceptance.installed_microphone_capture.transcript_artifact_matches_service_response -or -not $xaaCancelAcceptance.provider_model_estimate.passed -or $xaaCancelAcceptance.provider_model_estimate.status -ne 'unavailable' -or -not $xaaCancelAcceptance.provider_model_estimate.no_model_load_requested -or -not $xaaCancelAcceptance.browser_form_submission.passed -or $xaaCancelAcceptance.browser_form_submission.tool_status -ne 'ok' -or -not $xaaCancelAcceptance.browser_form_submission.synthetic_value_echoed -or -not $xaaCancelAcceptance.browser_form_submission.response_untrusted -or -not $xaaCancelAcceptance.browser_form_submission.accepted_through_desktop_review -or -not $xaaCancelAcceptance.workspace_task.passed -or $xaaCancelAcceptance.workspace_task.final_run_state -ne 'completed' -or -not $xaaCancelAcceptance.workspace_task.saved_read_contains_fixture_marker -or -not $xaaCancelAcceptance.workspace_task.accepted_through_desktop_review -or -not $xaaCancelAcceptance.launch_credentials_clean -or $xaaCancelAcceptance.model_inference_requested) {
            throw 'Installed desktop voice transcription, provider estimate, browser cancellation/form-submission, or workspace evidence was incomplete.'
        }
        $xaaReport.installed_desktop_browser_cancellation = $xaaCancelAcceptance
        $xaaEstimatorFixtureProfile = Join-Path $xaaAcceptanceRoot 'lms-estimator-fixture-profile'
        $xaaEstimatorFixtureBin = Join-Path $xaaEstimatorFixtureProfile '.lmstudio\bin'
        New-Item -ItemType Directory -Path $xaaEstimatorFixtureBin -Force | Out-Null
        & rustc tests/fixtures/lms_estimator_stub.rs --edition 2021 -D warnings -o (Join-Path $xaaEstimatorFixtureBin 'lms.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Could not build the estimate-only LM Studio CLI fixture.' }
        $env:XAA_NATIVE_ESTIMATOR_FIXTURE_PROFILE = $xaaEstimatorFixtureProfile
        $env:XAA_NATIVE_BROWSER_CANCEL_DEBUG_PORT = '19222'
        $xaaEstimateUiOutput = & node scripts/native_browser_cancel_smoke.mjs $xaaDesktop
        $xaaEstimateUiExitCode = $LASTEXITCODE
        if ($xaaEstimateUiExitCode -ne 0) { throw 'Installed desktop successful provider-estimate acceptance failed.' }
        $xaaEstimateUiAcceptance = ($xaaEstimateUiOutput | Out-String | ConvertFrom-Json)
        $xaaExpectedEstimateInvocation = @('load', '--estimate-only', 'xaa-native-browser-cancel-fixture', '--host', '127.0.0.1', '--port')
        if (-not $xaaEstimateUiAcceptance.passed -or -not $xaaEstimateUiAcceptance.provider_model_estimate.passed -or $xaaEstimateUiAcceptance.provider_model_estimate.status -ne 'estimated' -or -not $xaaEstimateUiAcceptance.provider_model_estimate.no_model_load_requested -or -not $xaaEstimateUiAcceptance.launch_credentials_clean -or $xaaEstimateUiAcceptance.model_inference_requested -or ($xaaEstimateUiAcceptance.provider_model_estimate.cli_invocation.Count -ne 7)) {
            throw 'Installed desktop did not display and verify the successful estimate-only CLI response.'
        }
        for ($xaaArgumentIndex = 0; $xaaArgumentIndex -lt $xaaExpectedEstimateInvocation.Count; $xaaArgumentIndex++) {
            if ($xaaEstimateUiAcceptance.provider_model_estimate.cli_invocation[$xaaArgumentIndex] -ne $xaaExpectedEstimateInvocation[$xaaArgumentIndex]) {
                throw 'Installed desktop called the estimate CLI with unexpected arguments.'
            }
        }
        if ($xaaEstimateUiAcceptance.provider_model_estimate.cli_invocation[6] -notmatch '^\d+$') { throw 'Installed desktop did not pass the fixture server port separately.' }
        $xaaReport.installed_desktop_successful_provider_estimate = $xaaEstimateUiAcceptance.provider_model_estimate
        Remove-Item Env:XAA_NATIVE_ESTIMATOR_FIXTURE_PROFILE -ErrorAction SilentlyContinue
        $env:XAA_NATIVE_BROWSER_CANCEL_DEBUG_PORT = '19222'
        & node scripts/native_boot_smoke.mjs $xaaDesktop
        $xaaBootExitCode = $LASTEXITCODE
        if ($xaaBootExitCode -ne 0) { throw 'Installed application boot/shutdown test failed.' }
        $env:XAA_NATIVE_EMERGENCY_STOP_DEBUG_PORT = '19222'
        $xaaEmergencyStopOutput = & node scripts/native_emergency_stop_smoke.mjs $xaaDesktop
        $xaaEmergencyStopExitCode = $LASTEXITCODE
        if ($xaaEmergencyStopExitCode -ne 0) { throw 'Installed application emergency-stop acceptance failed.' }
        $xaaEmergencyStopEnvelope = ($xaaEmergencyStopOutput | Out-String | ConvertFrom-Json)
        $xaaEmergencyStopAcceptance = $xaaEmergencyStopEnvelope.report
        if (-not $xaaEmergencyStopAcceptance.passed -or $xaaEmergencyStopAcceptance.emergency_stop_response.body.status -ne 'stopping' -or $xaaEmergencyStopAcceptance.persisted_run.state -ne 'paused' -or $xaaEmergencyStopAcceptance.persisted_run.last_state_event.reason -ne 'emergency_stop' -or -not $xaaEmergencyStopAcceptance.engine_stopped -or -not $xaaEmergencyStopAcceptance.graceful_shutdown -or -not $xaaEmergencyStopAcceptance.restarted_paused_run_visible -or -not $xaaEmergencyStopAcceptance.manual_resume_available -or $xaaEmergencyStopAcceptance.automatic_resume_requested -or $xaaEmergencyStopAcceptance.model_inference_requested) {
            throw 'Installed emergency-stop evidence did not confirm durable run recovery, explicit manual resume and clean engine shutdown.'
        }
        $xaaReport.native_emergency_stop = $xaaEmergencyStopAcceptance
        $env:XAA_NATIVE_SCHEDULE_RESTART_ROOT = Join-Path $xaaAcceptanceRoot 'native-schedule-restart'
        $xaaScheduleRestartOutput = & node scripts/native_schedule_restart_smoke.mjs $xaaDesktop
        $xaaScheduleRestartExitCode = $LASTEXITCODE
        if ($xaaScheduleRestartExitCode -ne 0) { throw 'Installed scheduled cold-restart acceptance failed.' }
        $xaaScheduleRestartAcceptance = ($xaaScheduleRestartOutput | Out-String | ConvertFrom-Json)
        if (-not $xaaScheduleRestartAcceptance.passed -or $xaaScheduleRestartAcceptance.full_desktop_process_restarts -ne 2 -or $xaaScheduleRestartAcceptance.state_after_both_starts -ne 'missed' -or $xaaScheduleRestartAcceptance.execution_count_after_both_starts -ne 1 -or $xaaScheduleRestartAcceptance.run_count -ne 0 -or $xaaScheduleRestartAcceptance.model_inference_requested -or $xaaScheduleRestartAcceptance.telegram_delivery_requested) {
            throw 'Installed scheduled cold-restart evidence was incomplete.'
        }
        $xaaReport.native_schedule_restart = $xaaScheduleRestartAcceptance
        $env:XAA_FROZEN_API_EXECUTABLE = $xaaEngine
        $env:XAA_FROZEN_SCHEDULE_WRITE_ROOT = Join-Path $xaaAcceptanceRoot 'frozen-scheduled-write'
        $xaaScheduledWriteOutput = & uv run python scripts/frozen_scheduled_write_diagnostic.py
        if ($LASTEXITCODE -ne 0) { throw 'Installed scheduled workspace-write acceptance failed.' }
        $xaaScheduledWriteAcceptance = ($xaaScheduledWriteOutput | Out-String | ConvertFrom-Json)
        if (-not $xaaScheduledWriteAcceptance.passed -or $xaaScheduledWriteAcceptance.engine_sha256 -ne $xaaEngineHash -or $xaaScheduledWriteAcceptance.schedule_mode -ne 'authorized_automation' -or $xaaScheduledWriteAcceptance.run_state -ne 'completed' -or $xaaScheduledWriteAcceptance.execution_state -ne 'completed' -or $xaaScheduledWriteAcceptance.workspace_create_proposals -ne 1 -or -not $xaaScheduledWriteAcceptance.workspace_file_created -or $xaaScheduledWriteAcceptance.command_grant -or -not $xaaScheduledWriteAcceptance.durable_tool_completion -or -not $xaaScheduledWriteAcceptance.owner_review_submitted -or -not $xaaScheduledWriteAcceptance.graceful_shutdown -or $xaaScheduledWriteAcceptance.live_model_inference_requested) {
            throw 'Installed scheduled workspace-write evidence was incomplete or did not use the installed engine.'
        }
        $xaaReport.installed_scheduled_write_acceptance = $xaaScheduledWriteAcceptance
        $xaaRestartDebugPort = 19227
        $env:XAA_NATIVE_DEBUG_PORT = [string]$xaaRestartDebugPort
        if ($xaaElevated) {
            Set-ItemProperty -LiteralPath $xaaDebugPolicy -Name 'xaa-desktop.exe' -Value "--remote-debugging-port=$xaaRestartDebugPort"
        }
        $xaaStreamRestartOutput = & node scripts/native_restart_smoke.mjs $xaaDesktop
        $xaaStreamRestartExitCode = $LASTEXITCODE
        if ($xaaStreamRestartExitCode -ne 0) { throw 'Installed desktop streamed-output restart acceptance failed.' }
        $xaaStreamRestartAcceptance = Get-Content -LiteralPath 'build/installer/native-restart-acceptance.json' -Raw | ConvertFrom-Json
        if (-not $xaaStreamRestartAcceptance.passed -or -not $xaaStreamRestartAcceptance.streamed_command_output_restored_after_restart -or -not $xaaStreamRestartAcceptance.restored_command_output_marker -or $xaaStreamRestartAcceptance.candidate_count -ne 1 -or $xaaStreamRestartAcceptance.final_state -ne 'verifying' -or $xaaStreamRestartAcceptance.tool_effects -ne 0 -or -not $xaaStreamRestartAcceptance.workspace_unchanged -or -not $xaaStreamRestartAcceptance.launch_credentials_cleaned -or $xaaStreamRestartAcceptance.model_requests -lt 1 -or -not $xaaStreamRestartAcceptance.native_chat_attachment.artifact_bytes_verified -or $xaaStreamRestartAcceptance.native_chat_attachment.media_type -ne 'application/pdf' -or $xaaStreamRestartAcceptance.native_chat_attachment.download_filename -ne 'native-review.pdf' -or $xaaStreamRestartAcceptance.native_chat_attachment.live_model_inference -or -not $xaaStreamRestartAcceptance.native_chat_audio_attachment.artifact_bytes_verified -or $xaaStreamRestartAcceptance.native_chat_audio_attachment.media_type -ne 'audio/wav' -or $xaaStreamRestartAcceptance.native_chat_audio_attachment.download_filename -ne 'native-note.wav' -or $xaaStreamRestartAcceptance.native_chat_audio_attachment.live_model_inference -or -not $xaaStreamRestartAcceptance.native_chat_csv_attachment.artifact_bytes_verified -or $xaaStreamRestartAcceptance.native_chat_csv_attachment.media_type -ne 'text/csv' -or $xaaStreamRestartAcceptance.native_chat_csv_attachment.download_filename -ne 'inventory.csv' -or $xaaStreamRestartAcceptance.native_chat_csv_attachment.live_model_inference -or $xaaStreamRestartAcceptance.desktop_sha256 -ne $xaaDesktopHash -or $xaaStreamRestartAcceptance.engine_sha256 -ne $xaaEngineHash) {
            throw 'Installed desktop streamed-output restart evidence was incomplete or did not use the installed binaries.'
        }
        $xaaExpectedChatDocuments = @(
            @{ media_type = 'text/plain'; download_filename = 'notes.txt' },
            @{ media_type = 'text/markdown'; download_filename = 'notes.md' },
            @{ media_type = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'; download_filename = 'brief.docx' },
            @{ media_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'; download_filename = 'budget.xlsx' }
        )
        if ($xaaStreamRestartAcceptance.native_chat_document_attachments.Count -ne $xaaExpectedChatDocuments.Count) {
            throw 'Installed desktop saved-chat document acceptance did not verify all supported document types.'
        }
        foreach ($xaaExpectedChatDocument in $xaaExpectedChatDocuments) {
            $xaaVerifiedChatDocument = @($xaaStreamRestartAcceptance.native_chat_document_attachments | Where-Object {
                $_.media_type -eq $xaaExpectedChatDocument.media_type -and $_.download_filename -eq $xaaExpectedChatDocument.download_filename
            })
            if ($xaaVerifiedChatDocument.Count -ne 1 -or -not $xaaVerifiedChatDocument[0].artifact_bytes_verified -or $xaaVerifiedChatDocument[0].live_model_inference) {
                throw "Installed desktop saved-chat download evidence was incomplete for $($xaaExpectedChatDocument.download_filename)."
            }
        }
        $xaaReport.installed_streamed_output_restart = $xaaStreamRestartAcceptance

        # Verify the complete fresh-profile onboarding path against the binaries
        # installed by this package, using a deterministic loopback model fixture.
        $xaaOnboardingOutput = & node scripts/native_restart_smoke.mjs $xaaDesktop --onboarding
        $xaaOnboardingExitCode = $LASTEXITCODE
        if ($xaaOnboardingExitCode -ne 0) { throw 'Installed fresh-profile onboarding acceptance failed.' }
        $xaaOnboardingAcceptance = Get-Content -LiteralPath 'build/installer/native-onboarding-acceptance.json' -Raw | ConvertFrom-Json
        if (-not $xaaOnboardingAcceptance.passed -or $xaaOnboardingAcceptance.live_model_inference -or -not $xaaOnboardingAcceptance.initial_profile_empty -or -not $xaaOnboardingAcceptance.harmless_tool_round_trip -or $xaaOnboardingAcceptance.onboarding_read_tool -ne 'workspace.read_file' -or -not $xaaOnboardingAcceptance.exact_read_evidence -or $xaaOnboardingAcceptance.observe_mode -ne 'observe' -or $xaaOnboardingAcceptance.command_grant -or -not $xaaOnboardingAcceptance.owner_final_review -or $xaaOnboardingAcceptance.final_run_state -ne 'completed' -or -not $xaaOnboardingAcceptance.workspace_unchanged -or -not $xaaOnboardingAcceptance.launch_credentials_cleaned -or $xaaOnboardingAcceptance.desktop_sha256 -ne $xaaDesktopHash -or $xaaOnboardingAcceptance.engine_sha256 -ne $xaaEngineHash) {
            throw 'Installed fresh-profile onboarding evidence was incomplete or did not use the installed binaries.'
        }
        $xaaReport.installed_native_onboarding = $xaaOnboardingAcceptance

        # Exercise MCP configuration, process limits and AppContainer isolation using the
        # actual binaries installed by the unsigned package, not the build stage.
        $xaaMcpDebugPort = 19228
        $env:XAA_NATIVE_STAGE = 'native-release'
        $env:XAA_NATIVE_DEBUG_PORT = [string]$xaaMcpDebugPort
        $env:XAA_NATIVE_DESKTOP_PATH = $xaaDesktop
        $env:XAA_NATIVE_ENGINE_PATH = $xaaEngine
        $env:XAA_NATIVE_MANIFEST_PATH = (Resolve-Path -LiteralPath 'build/installer/manifest.json').Path
        $xaaMcpFixtureRuntime = [IO.Path]::GetFullPath((Join-Path $env:RUNNER_TEMP 'xaa-mcp-fixture-runtime'))
        $xaaRunnerTempRoot = [IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\') + '\'
        if (-not $xaaMcpFixtureRuntime.StartsWith($xaaRunnerTempRoot, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $xaaMcpFixtureRuntime)) {
            throw 'MCP fixture runtime must be a new directory under RUNNER_TEMP.'
        }
        try {
            # The AppContainer fixture needs a runtime whose files the runner identity owns.
            # Copy mode avoids retaining protected ACLs from the global uv package cache.
            $env:UV_PROJECT_ENVIRONMENT = $xaaMcpFixtureRuntime
            $env:UV_LINK_MODE = 'copy'
            uv sync --locked --no-dev --no-install-project
            if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated MCP fixture runtime.' }
        } finally {
            if ($null -eq $xaaPriorUvProjectEnvironment) { Remove-Item Env:UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue } else { $env:UV_PROJECT_ENVIRONMENT = $xaaPriorUvProjectEnvironment }
            if ($null -eq $xaaPriorUvLinkMode) { Remove-Item Env:UV_LINK_MODE -ErrorAction SilentlyContinue } else { $env:UV_LINK_MODE = $xaaPriorUvLinkMode }
        }
        $env:XAA_NATIVE_MCP_PYTHON = Join-Path $xaaMcpFixtureRuntime 'Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $env:XAA_NATIVE_MCP_PYTHON)) { throw 'MCP fixture runtime did not contain its Python executable.' }
        & $env:XAA_NATIVE_MCP_PYTHON -c 'from mcp.server.mcpserver import MCPServer'
        if ($LASTEXITCODE -ne 0) { throw 'MCP fixture runtime could not import the pinned SDK.' }
        if ($xaaElevated) {
            Set-ItemProperty -LiteralPath $xaaDebugPolicy -Name 'xaa-desktop.exe' -Value "--remote-debugging-port=$xaaMcpDebugPort"
        }
        $xaaMcpOutput = & node scripts/native_mcp_smoke.mjs
        if ($LASTEXITCODE -ne 0) { throw 'Installed desktop MCP process-limit acceptance failed.' }
        $xaaMcpAcceptance = ($xaaMcpOutput | Out-String | ConvertFrom-Json)
        $xaaMcpLimits = $xaaMcpAcceptance.native_process_limits
        $xaaMcpIsolation = $xaaMcpAcceptance.network_isolation
        if (-not $xaaMcpAcceptance.passed -or -not $xaaMcpAcceptance.real_fixture_process -or $xaaMcpAcceptance.desktop_sha256 -ne $xaaDesktopHash -or $xaaMcpAcceptance.engine_sha256 -ne $xaaEngineHash -or $xaaMcpLimits.default_memory_limit_mb -ne 2048 -or $xaaMcpLimits.default_cpu_limit_percent -ne 80 -or $xaaMcpLimits.edited_memory_limit_mb -ne 1536 -or $xaaMcpLimits.edited_cpu_limit_percent -ne 70 -or -not $xaaMcpLimits.retained_after_connection -or -not $xaaMcpIsolation.persisted -or -not $xaaMcpIsolation.parent_loopback_reachable -or -not $xaaMcpIsolation.isolated_server_blocked -or -not $xaaMcpIsolation.disconnected_cleanly -or -not $xaaMcpAcceptance.typescript_sdk_modern_stdio -or -not $xaaMcpAcceptance.typescript_stdio_catalog_notifications -or -not $xaaMcpAcceptance.typescript_http_catalog_notifications -or $xaaMcpAcceptance.model_inference_requested) {
            throw 'Installed MCP SDK interoperability, process-limit, or AppContainer network-isolation evidence was incomplete or did not use the installed binaries.'
        }
        $xaaReport.installed_mcp_process_limits = $xaaMcpAcceptance
        $xaaReport.installed_mcp_network_isolation = $xaaMcpIsolation
    } finally {
        if ($xaaDebugPolicyOwned) {
            Remove-ItemProperty -LiteralPath $xaaDebugPolicy -Name 'xaa-desktop.exe'
            $xaaReport.debugging_configuration_removed = -not ((Get-Item -LiteralPath $xaaDebugPolicy).GetValueNames() -contains 'xaa-desktop.exe')
            if (-not $xaaReport.debugging_configuration_removed) { throw 'App debugging configuration cleanup failed.' }
        }
    }
    if ($xaaBootExitCode -ne 0) { throw 'Installed application boot/shutdown test failed.' }
    $xaaReport.native_acceptance = Get-Content -LiteralPath (Join-Path $xaaAcceptanceRoot 'report.json') -Raw | ConvertFrom-Json
    if ($xaaReport.native_acceptance.initial_close_behavior -ne 'keep_running') { throw 'Installed desktop did not load its isolated default close behavior.' }
    $xaaReport.installed_backup_restore_verified = [bool]$xaaReport.native_acceptance.installed_backup_restore_verified
    if (-not $xaaReport.installed_backup_restore_verified -or -not $xaaReport.native_acceptance.backup_acceptance.verification.passed) { throw 'Installed backup/restore evidence was incomplete.' }
    if (-not $xaaReport.native_acceptance.installed_desktop_restore_ui_verified -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.restored_database_and_artifacts_verified -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.active_profile_unchanged_before_switch -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.profile_switch_disabled_before_confirmation -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.profile_switch_enabled_after_confirmation -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.profile_activation_invoked -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.desktop_restarted -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.restored_run_available_after_restart -or -not $xaaReport.native_acceptance.desktop_restore_acceptance.restored_profile_reverified_after_restart) { throw 'Installed desktop restore and profile activation acceptance was incomplete.' }
    if (-not $xaaReport.native_acceptance.owner_reviewed_startup_recovery.passed -or -not $xaaReport.native_acceptance.owner_reviewed_startup_recovery.cold_desktop_start -or -not $xaaReport.native_acceptance.owner_reviewed_startup_recovery.owner_recovery_confirmed_in_ui -or $xaaReport.native_acceptance.owner_reviewed_startup_recovery.resolved_call_ids.Count -ne 3 -or $xaaReport.native_acceptance.owner_reviewed_startup_recovery.automatic_resume) { throw 'Installed desktop startup recovery did not restore and complete all owner-reviewed writes on cold start.' }
    $xaaReport.upgrade_data_verified = [bool]$xaaPriorInstaller -and [bool]$xaaReport.upgrade_data_fixture_seeded_before_upgrade -and $xaaReport.installed_backup_restore_verified
    $xaaReport.installed_binaries_present = $true
    $xaaReport.installed_boot_verified = $true
} finally {
    $xaaInstallerLogDirectory = Join-Path (Get-Location).Path 'build/installer'
    $xaaUninstaller = Join-Path $xaaInstallDir 'uninstall.exe'
    if (Test-Path -LiteralPath $xaaUninstaller) {
        $xaaUninstall = Start-Process -FilePath $xaaUninstaller -ArgumentList '/S' -WindowStyle Hidden -Wait -PassThru
        $xaaReport.uninstaller_exit_code = $xaaUninstall.ExitCode
        for ($xaaAttempt = 0; $xaaAttempt -lt 40 -and (Test-Path -LiteralPath (Join-Path $xaaInstallDir 'xaa-desktop.exe')); $xaaAttempt++) { Start-Sleep -Milliseconds 250 }
        $xaaReport.binaries_removed = -not (Test-Path -LiteralPath (Join-Path $xaaInstallDir 'xaa-desktop.exe')) -and -not (Test-Path -LiteralPath (Join-Path $xaaInstallDir 'xaa-engine.exe'))
    }
    $xaaStartupKeyAfterUninstall = Get-Item -LiteralPath $xaaStartupRegistryPath -ErrorAction SilentlyContinue
    $xaaReport.startup_entry_removed_on_uninstall = -not $xaaStartupKeyAfterUninstall -or $xaaStartupValueName -notin $xaaStartupKeyAfterUninstall.GetValueNames()
    $xaaReport.user_data_preserved = (Test-Path -LiteralPath $xaaMarker) -and (Get-FileHash -LiteralPath $xaaMarker -Algorithm SHA256).Hash -eq $xaaMarkerHash
    $xaaReport.desktop_settings_preserved = $false
    if (Test-Path -LiteralPath $xaaDesktopSettings) {
        try { $xaaReport.desktop_settings_preserved = (Get-Content -LiteralPath $xaaDesktopSettings -Raw | ConvertFrom-Json).close_behavior -eq 'exit_on_close' } catch { $xaaReport.desktop_settings_preserved = $false }
    }
    $xaaReport.passed = $xaaReport.default_per_user_install_directory_verified -and $xaaReport.installed_boot_verified -and $xaaReport.native_schedule_restart.passed -and $xaaReport.installed_scheduled_write_acceptance.passed -and $xaaReport.installed_streamed_output_restart.passed -and $xaaReport.installed_native_onboarding.passed -and $xaaReport.installed_desktop_browser_cancellation.passed -and $xaaReport.installed_mcp_process_limits.passed -and $xaaReport.installed_acp_cli_verified -and $xaaReport.installed_skill_readiness_acceptance.graceful_shutdown -and -not $xaaReport.installed_skill_readiness_acceptance.model_inference_requested -and $xaaReport.installed_browser_acceptance.result.status -eq 'ok' -and $xaaReport.installed_release_notices_verified -and $xaaReport.installed_backup_restore_verified -and $xaaReport.startup_entry_preserved_through_upgrade -and $xaaReport.startup_entry_removed_on_uninstall -and $xaaReport.binaries_removed -and $xaaReport.user_data_preserved -and $xaaReport.desktop_settings_preserved -and $xaaReport.uninstaller_exit_code -eq 0 -and ((-not $xaaPriorInstaller) -or ($xaaReport.upgrade_verified -and $xaaReport.prior_install_verified -and $xaaReport.upgrade_data_verified -and $xaaReport.startup_entry_seeded_before_upgrade))
    $xaaReport | ConvertTo-Json | Set-Content -LiteralPath 'build/installer/install-smoke.json' -Encoding utf8
    if ($xaaReport.startup_entry_seeded_before_upgrade -or $xaaReport.startup_entry_seeded_after_install) {
        $xaaStartupKeyForCleanup = Get-Item -LiteralPath $xaaStartupRegistryPath -ErrorAction SilentlyContinue
        if ($xaaStartupKeyForCleanup -and $xaaStartupValueName -in $xaaStartupKeyForCleanup.GetValueNames()) {
            Remove-ItemProperty -LiteralPath $xaaStartupRegistryPath -Name $xaaStartupValueName
        }
    }
    Remove-Item Env:XAA_NATIVE_ACCEPTANCE_ROOT -ErrorAction SilentlyContinue
    Remove-Item Env:XAA_NATIVE_BACKUP_FIXTURE -ErrorAction SilentlyContinue
    Remove-Item Env:XAA_NATIVE_SCHEDULE_RESTART_ROOT -ErrorAction SilentlyContinue
    if ($null -eq $xaaPriorFrozenApiExecutable) { Remove-Item Env:XAA_FROZEN_API_EXECUTABLE -ErrorAction SilentlyContinue } else { $env:XAA_FROZEN_API_EXECUTABLE = $xaaPriorFrozenApiExecutable }
    if ($null -eq $xaaPriorFrozenScheduleWriteRoot) { Remove-Item Env:XAA_FROZEN_SCHEDULE_WRITE_ROOT -ErrorAction SilentlyContinue } else { $env:XAA_FROZEN_SCHEDULE_WRITE_ROOT = $xaaPriorFrozenScheduleWriteRoot }
    if ($null -eq $xaaPriorMcpFixturePython) { Remove-Item Env:XAA_NATIVE_MCP_PYTHON -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_MCP_PYTHON = $xaaPriorMcpFixturePython }
    if ($null -eq $xaaPriorUvProjectEnvironment) { Remove-Item Env:UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue } else { $env:UV_PROJECT_ENVIRONMENT = $xaaPriorUvProjectEnvironment }
    if ($null -eq $xaaPriorUvLinkMode) { Remove-Item Env:UV_LINK_MODE -ErrorAction SilentlyContinue } else { $env:UV_LINK_MODE = $xaaPriorUvLinkMode }
    Remove-Item Env:XAA_NATIVE_DEBUG_PORT -ErrorAction SilentlyContinue
    if ($null -eq $xaaPriorNativeDesktopPath) { Remove-Item Env:XAA_NATIVE_DESKTOP_PATH -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_DESKTOP_PATH = $xaaPriorNativeDesktopPath }
    if ($null -eq $xaaPriorNativeEnginePath) { Remove-Item Env:XAA_NATIVE_ENGINE_PATH -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_ENGINE_PATH = $xaaPriorNativeEnginePath }
    if ($null -eq $xaaPriorNativeManifestPath) { Remove-Item Env:XAA_NATIVE_MANIFEST_PATH -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_MANIFEST_PATH = $xaaPriorNativeManifestPath }
    if ($null -eq $xaaPriorNativeStage) { Remove-Item Env:XAA_NATIVE_STAGE -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_STAGE = $xaaPriorNativeStage }
    if ($null -eq $xaaPriorNativeDebugPort) { Remove-Item Env:XAA_NATIVE_DEBUG_PORT -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_DEBUG_PORT = $xaaPriorNativeDebugPort }
    if ($null -eq $xaaPriorTestConfigDirectory) { Remove-Item Env:XAA_TEST_CONFIG_DIR -ErrorAction SilentlyContinue } else { $env:XAA_TEST_CONFIG_DIR = $xaaPriorTestConfigDirectory }
    if ($null -eq $xaaPriorExpectedCloseBehavior) { Remove-Item Env:XAA_NATIVE_EXPECT_CLOSE_BEHAVIOR -ErrorAction SilentlyContinue } else { $env:XAA_NATIVE_EXPECT_CLOSE_BEHAVIOR = $xaaPriorExpectedCloseBehavior }
    $env:LOCALAPPDATA = $xaaPriorLocalAppData
    $env:APPDATA = $xaaPriorAppData
}
if (-not $xaaReport.passed) { throw 'Install/uninstall or data preservation verification failed.' }
