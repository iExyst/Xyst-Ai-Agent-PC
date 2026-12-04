param(
    [string]$AcceptanceId = $env:GITHUB_RUN_ID
)

$ErrorActionPreference = 'Stop'
if (-not $AcceptanceId) { $AcceptanceId = [guid]::NewGuid().ToString('N') }
$acceptanceParent = [IO.Path]::GetFullPath((Join-Path (Get-Location).Path '.acceptance')).TrimEnd('\') + '\'
$acceptanceRoot = [IO.Path]::GetFullPath((Join-Path $acceptanceParent ('installed-package-migration-' + $AcceptanceId)))
if (-not $acceptanceRoot.StartsWith($acceptanceParent, [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $acceptanceRoot)) {
    throw 'Package migration evidence path must be new and inside .acceptance.'
}
$dataRoot = Join-Path $acceptanceRoot 'profile'
$profileDirectory = Join-Path $dataRoot 'XAA'
$installRoot = Join-Path $acceptanceRoot 'install'
$localAppData = Join-Path $acceptanceRoot 'local-app-data'
$fixturePath = Join-Path $acceptanceRoot 'fixture.json'
$verificationPath = Join-Path $acceptanceRoot 'verification.json'
$schema1ProfileDirectory = Join-Path $acceptanceRoot 'profile-schema-1\XAA'
$reportPath = Join-Path $acceptanceRoot 'report.json'
$manifestPath = 'build/installer/manifest.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$installerPath = Join-Path 'build/installer' $manifest.artifacts.installer.filename
$report = @{
    passed = $false
    installed_package = $true
    seeded_schema_version = $null
    migrated_schema_version = $null
    schema1_seeded_version = $null
    schema1_migrated_version = $null
    schema1_api_exposed_migrated_run = $false
    schema1_engine_exit_code = $null
    schema1_migration_verified = $false
    model_inference_requested = $false
    physical_microphone_used = $false
    desktop_launched = $false
    files_api_uploaded = $false
    files_api_listed = $false
    files_api_metadata_retrieved = $false
    files_api_content_verified = $false
    files_api_restart_exit_code = $null
    files_api_survived_restart = $false
    files_api_content_survived_restart = $false
    files_api_deleted = $false
    files_api_deleted_file_returns_404 = $false
    engine_sha256 = $manifest.artifacts.engine.sha256
    installer_sha256 = $manifest.artifacts.installer.sha256
    acceptance_root = $acceptanceRoot
}
$previousLocalAppData = $env:LOCALAPPDATA
$previousDataRoot = $env:XAA_DATA_DIR
$previousApiToken = $env:XAA_API_TOKEN
$previousApiPort = $env:XAA_API_PORT
$engineProcess = $null
$engineExitCode = $null
$uninstallerExitCode = $null
$binariesRemoved = $false
$migrationVerified = $false

New-Item -ItemType Directory -Path $acceptanceRoot | Out-Null
New-Item -ItemType Directory -Path $localAppData | Out-Null
try {
    if (-not (Test-Path -LiteralPath $installerPath)) { throw 'The staged package installer is missing.' }
    if ((Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash -ne $manifest.artifacts.installer.sha256) {
        throw 'The staged package installer does not match its manifest.'
    }
    $engineName = 'xaa-engine.exe'
    if ($manifest.target -ne 'x86_64-pc-windows-msvc' -or $manifest.artifacts.engine.sha256 -notmatch '^[a-fA-F0-9]{64}$') {
        throw 'The package manifest does not describe a valid x64 Windows engine.'
    }

    $env:LOCALAPPDATA = $localAppData
    $env:XAA_DATA_DIR = $dataRoot
    uv run python scripts/installed_backup_fixture.py seed --directory $profileDirectory --report $fixturePath
    if ($LASTEXITCODE -ne 0) { throw 'Could not seed the populated schema-35 profile.' }
    $fixture = Get-Content -LiteralPath $fixturePath -Raw | ConvertFrom-Json
    if ($fixture.seeded_schema_version -ne 35 -or $fixture.schema_downgrade_integrity -ne 'ok' -or $fixture.schema_downgrade_foreign_key_violations -ne 0 -or @($fixture.post_schema_35_tables_present).Count -ne 0 -or @($fixture.post_schema_35_columns_present.PSObject.Properties | Where-Object { @($_.Value).Count -ne 0 }).Count -ne 0) {
        throw 'The pre-install database is not a valid populated schema-35 profile.'
    }
    $report.seeded_schema_version = $fixture.seeded_schema_version

    $install = Start-Process -FilePath (Resolve-Path -LiteralPath $installerPath).Path -ArgumentList @('/S', "/LOG=$(Join-Path $acceptanceRoot 'install.log')", "/D=$installRoot") -WindowStyle Hidden -Wait -PassThru
    $report.installer_exit_code = $install.ExitCode
    if ($install.ExitCode -ne 0) { throw "Package installer returned $($install.ExitCode)." }
    $enginePath = Join-Path $installRoot $engineName
    $uninstallerPath = Join-Path $installRoot 'uninstall.exe'
    if (-not (Test-Path -LiteralPath $enginePath) -or -not (Test-Path -LiteralPath $uninstallerPath)) {
        throw 'The package did not install the engine and uninstaller.'
    }
    $installedEngineHash = (Get-FileHash -LiteralPath $enginePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($installedEngineHash -ne $manifest.artifacts.engine.sha256.ToLowerInvariant()) {
        throw 'The installed engine does not match the package manifest.'
    }

    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()
    $token = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    $env:XAA_API_TOKEN = $token
    $env:XAA_API_PORT = [string]$port
    $engineProcess = Start-Process -FilePath $enginePath -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $acceptanceRoot 'engine.stdout.log') -RedirectStandardError (Join-Path $acceptanceRoot 'engine.stderr.log')
    $api = "http://127.0.0.1:$port"
    $headers = @{ Authorization = "Bearer $token" }
    $runId = [string]$fixture.run.id
    $ready = $false
    for ($attempt = 0; $attempt -lt 180; $attempt++) {
        $engineProcess.Refresh()
        if ($engineProcess.HasExited) { throw "Installed engine exited early with code $($engineProcess.ExitCode)." }
        try {
            $history = Invoke-RestMethod -Uri "$api/runs?limit=50" -Headers $headers -TimeoutSec 3
            if (@($history.items | Where-Object { $_.id -eq $runId }).Count -gt 0) {
                $ready = $true
                break
            }
        } catch {
            if ($_.Exception.Message -match 'refers to a run that is not present') { throw }
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'The installed engine API did not expose the schema-35 run.' }
    $report.authenticated_api_exposed_migrated_run = $true

    $uploadPath = Join-Path $acceptanceRoot 'files-api-upload.txt'
    $downloadPath = Join-Path $acceptanceRoot 'files-api-download.txt'
    $uploadContent = 'Installed Files API acceptance: persisted local file round trip.'
    [IO.File]::WriteAllText($uploadPath, $uploadContent, [Text.UTF8Encoding]::new($false))
    $uploadFileInfo = Get-Item -LiteralPath $uploadPath
    $uploadedFile = Invoke-RestMethod -Method Post -Uri "$api/v1/files" -Headers $headers -Form @{
        purpose = 'user_data'
        file = $uploadFileInfo
    } -TimeoutSec 15
    $report.files_api_uploaded = (
        $uploadedFile.object -eq 'file' -and
        $uploadedFile.purpose -eq 'user_data' -and
        $uploadedFile.filename -eq $uploadFileInfo.Name -and
        $uploadedFile.bytes -eq [Text.Encoding]::UTF8.GetByteCount($uploadContent)
    )
    if (-not $report.files_api_uploaded) { throw 'The installed Files API did not return the expected upload metadata.' }
    $fileId = [string]$uploadedFile.id

    $listedFiles = Invoke-RestMethod -Uri "$api/v1/files?purpose=user_data&limit=10" -Headers $headers -TimeoutSec 15
    $report.files_api_listed = @($listedFiles.data | Where-Object { $_.id -eq $fileId }).Count -eq 1
    if (-not $report.files_api_listed) { throw 'The installed Files API did not list the uploaded file.' }

    $retrievedFile = Invoke-RestMethod -Uri "$api/v1/files/$fileId" -Headers $headers -TimeoutSec 15
    $report.files_api_metadata_retrieved = (
        $retrievedFile.id -eq $fileId -and $retrievedFile.filename -eq $uploadFileInfo.Name
    )
    if (-not $report.files_api_metadata_retrieved) { throw 'The installed Files API metadata route returned a different file.' }

    Invoke-WebRequest -Uri "$api/v1/files/$fileId/content" -Headers $headers -OutFile $downloadPath -TimeoutSec 15
    $uploadedHash = (Get-FileHash -LiteralPath $uploadPath -Algorithm SHA256).Hash
    $downloadedHash = (Get-FileHash -LiteralPath $downloadPath -Algorithm SHA256).Hash
    $report.files_api_content_verified = $uploadedHash -eq $downloadedHash
    if (-not $report.files_api_content_verified) { throw 'The installed Files API changed the uploaded file bytes.' }

    $shutdown = Invoke-RestMethod -Method Post -Uri "$api/shutdown" -Headers $headers -TimeoutSec 10
    if ($shutdown.status -ne 'stopping') { throw 'Installed engine did not acknowledge pre-restart shutdown.' }
    if (-not $engineProcess.WaitForExit(30000)) { throw 'Installed engine did not stop before Files API restart validation.' }
    $report.files_api_restart_exit_code = $engineProcess.ExitCode
    if ($engineProcess.ExitCode -ne 0) { throw "Installed engine restart shutdown returned $($engineProcess.ExitCode)." }
    $engineProcess = $null

    $engineProcess = Start-Process -FilePath $enginePath -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $acceptanceRoot 'engine-restart.stdout.log') -RedirectStandardError (Join-Path $acceptanceRoot 'engine-restart.stderr.log')
    $restartReady = $false
    for ($attempt = 0; $attempt -lt 180; $attempt++) {
        $engineProcess.Refresh()
        if ($engineProcess.HasExited) { throw "Restarted installed engine exited early with code $($engineProcess.ExitCode)." }
        try {
            $restartedResponse = Invoke-WebRequest -Uri "$api/v1/files/$fileId" -Headers $headers -SkipHttpErrorCheck -TimeoutSec 3
            if ($restartedResponse.StatusCode -eq 404) { throw 'Uploaded Files API record disappeared during restart.' }
            if ($restartedResponse.StatusCode -ne 200) { throw "Restarted Files API returned HTTP $($restartedResponse.StatusCode)." }
            $restartedFile = $restartedResponse.Content | ConvertFrom-Json
            if ($restartedFile.id -eq $fileId) {
                $restartReady = $true
                break
            }
        } catch {
            if ($_.Exception.Message -match 'disappeared during restart|returned HTTP') { throw }
        }
        Start-Sleep -Milliseconds 500
    }
    $report.files_api_survived_restart = $restartReady
    if (-not $report.files_api_survived_restart) { throw 'The uploaded Files API record did not survive an installed engine restart.' }
    $restartDownloadPath = Join-Path $acceptanceRoot 'files-api-download-after-restart.txt'
    Invoke-WebRequest -Uri "$api/v1/files/$fileId/content" -Headers $headers -OutFile $restartDownloadPath -TimeoutSec 15
    $restartDownloadedHash = (Get-FileHash -LiteralPath $restartDownloadPath -Algorithm SHA256).Hash
    $report.files_api_content_survived_restart = $uploadedHash -eq $restartDownloadedHash
    if (-not $report.files_api_content_survived_restart) { throw 'Restarted Files API content did not match the uploaded bytes.' }

    $deletedFile = Invoke-RestMethod -Method Delete -Uri "$api/v1/files/$fileId" -Headers $headers -TimeoutSec 15
    $report.files_api_deleted = $deletedFile.id -eq $fileId -and $deletedFile.deleted -eq $true
    if (-not $report.files_api_deleted) { throw 'The installed Files API did not confirm deletion.' }
    $missingFile = Invoke-WebRequest -Uri "$api/v1/files/$fileId" -Headers $headers -SkipHttpErrorCheck -TimeoutSec 15
    $report.files_api_deleted_file_returns_404 = $missingFile.StatusCode -eq 404
    if (-not $report.files_api_deleted_file_returns_404) { throw 'A deleted installed Files API record remained retrievable.' }

    $shutdown = Invoke-RestMethod -Method Post -Uri "$api/shutdown" -Headers $headers -TimeoutSec 10
    if ($shutdown.status -ne 'stopping') { throw 'Installed engine did not acknowledge authenticated shutdown.' }
    if (-not $engineProcess.WaitForExit(30000)) { throw 'Installed engine did not shut down within 30 seconds.' }
    $engineExitCode = $engineProcess.ExitCode
    $report.engine_exit_code = $engineExitCode
    if ($engineExitCode -ne 0) { throw "Installed engine shutdown returned $engineExitCode." }

    uv run python scripts/installed_backup_fixture.py verify --directory $profileDirectory --fixture $fixturePath --report $verificationPath
    if ($LASTEXITCODE -ne 0) { throw 'The migrated installed profile did not preserve its fixture data.' }
    $verification = Get-Content -LiteralPath $verificationPath -Raw | ConvertFrom-Json
    if (-not $verification.passed -or -not $verification.checks.seeded_from_schema_35 -or -not $verification.checks.current_schema_after_upgrade -or -not $verification.checks.task_matches -or -not $verification.checks.schedule_matches -or -not $verification.checks.preference_matches -or -not $verification.checks.artifact_bytes_match -or -not $verification.checks.push_notification_tables_created -or -not $verification.checks.database_integrity_ok -or -not $verification.checks.foreign_key_check_empty) {
        throw 'Installed package schema-35 migration evidence is incomplete.'
    }
    $report.migrated_schema_version = $verification.current_schema_version
    $report.verification = $verification

    $schema1DataRoot = Join-Path $acceptanceRoot 'profile-schema-1'
    $schema1ProfileDirectory = Join-Path $schema1DataRoot 'XAA'
    $schema1FixturePath = Join-Path $acceptanceRoot 'schema-1-fixture.json'
    $schema1VerificationPath = Join-Path $acceptanceRoot 'schema-1-verification.json'
    uv run python scripts/installed_backup_fixture.py seed-schema-1 --directory $schema1ProfileDirectory --report $schema1FixturePath
    if ($LASTEXITCODE -ne 0) { throw 'Could not seed the populated schema-1 profile.' }
    $schema1Fixture = Get-Content -LiteralPath $schema1FixturePath -Raw | ConvertFrom-Json
    if ($schema1Fixture.seeded_schema_version -ne 1) { throw 'The legacy profile is not schema 1.' }
    $report.schema1_seeded_version = $schema1Fixture.seeded_schema_version

    $env:XAA_DATA_DIR = $schema1DataRoot
    $schema1Listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    $schema1Listener.Start()
    $schema1Port = $schema1Listener.LocalEndpoint.Port
    $schema1Listener.Stop()
    $schema1Token = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    $env:XAA_API_TOKEN = $schema1Token
    $env:XAA_API_PORT = [string]$schema1Port
    $engineProcess = Start-Process -FilePath $enginePath -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $acceptanceRoot 'schema-1-engine.stdout.log') -RedirectStandardError (Join-Path $acceptanceRoot 'schema-1-engine.stderr.log')
    $schema1Api = "http://127.0.0.1:$schema1Port"
    $schema1Headers = @{ Authorization = "Bearer $schema1Token" }
    $schema1Ready = $false
    for ($attempt = 0; $attempt -lt 180; $attempt++) {
        $engineProcess.Refresh()
        if ($engineProcess.HasExited) { throw "Installed schema-1 engine exited early with code $($engineProcess.ExitCode)." }
        try {
            $schema1History = Invoke-RestMethod -Uri "$schema1Api/runs?limit=50" -Headers $schema1Headers -TimeoutSec 3
            if (@($schema1History.items | Where-Object { $_.id -eq $schema1Fixture.run_id }).Count -gt 0) {
                $schema1Ready = $true
                break
            }
        } catch {
            if ($_.Exception.Message -match 'refers to a run that is not present') { throw }
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $schema1Ready) { throw 'The installed engine API did not expose the migrated schema-1 run.' }
    $report.schema1_api_exposed_migrated_run = $true
    $schema1Shutdown = Invoke-RestMethod -Method Post -Uri "$schema1Api/shutdown" -Headers $schema1Headers -TimeoutSec 10
    if ($schema1Shutdown.status -ne 'stopping') { throw 'Installed schema-1 engine did not acknowledge shutdown.' }
    if (-not $engineProcess.WaitForExit(30000)) { throw 'Installed schema-1 engine did not stop within 30 seconds.' }
    $report.schema1_engine_exit_code = $engineProcess.ExitCode
    if ($engineProcess.ExitCode -ne 0) { throw "Installed schema-1 engine shutdown returned $($engineProcess.ExitCode)." }
    $engineProcess = $null

    uv run python scripts/installed_backup_fixture.py verify-schema-1 --directory $schema1ProfileDirectory --fixture $schema1FixturePath --report $schema1VerificationPath
    if ($LASTEXITCODE -ne 0) { throw 'The installed package did not preserve the schema-1 profile.' }
    $schema1Verification = Get-Content -LiteralPath $schema1VerificationPath -Raw | ConvertFrom-Json
    if (-not $schema1Verification.passed -or $schema1Verification.seeded_schema_version -ne 1 -or $schema1Verification.current_schema_version -ne $verification.current_schema_version -or @($schema1Verification.checks.PSObject.Properties | Where-Object { -not $_.Value }).Count -gt 0) {
        throw 'Installed package schema-1 migration evidence is incomplete.'
    }
    $report.schema1_migrated_version = $schema1Verification.current_schema_version
    $report.schema1_verification = $schema1Verification
    $report.schema1_migration_verified = $true
    $migrationVerified = $true
} catch {
    $report.error = $_.Exception.Message
    throw
} finally {
    if ($engineProcess) {
        $engineProcess.Refresh()
        if (-not $engineProcess.HasExited) {
            Stop-Process -Id $engineProcess.Id -Force -ErrorAction SilentlyContinue
            Wait-Process -Id $engineProcess.Id -Timeout 10 -ErrorAction SilentlyContinue
        }
    }
    $uninstallerPath = Join-Path $installRoot 'uninstall.exe'
    $env:XAA_DATA_DIR = $dataRoot
    if (Test-Path -LiteralPath $uninstallerPath) {
        try {
            $uninstall = Start-Process -FilePath $uninstallerPath -ArgumentList '/S' -WindowStyle Hidden -Wait -PassThru
            $uninstallerExitCode = $uninstall.ExitCode
        } catch {
            $report.uninstall_error = $_.Exception.Message
        }
    }
    $report.uninstaller_exit_code = $uninstallerExitCode
    $binariesRemoved = -not (Test-Path -LiteralPath (Join-Path $installRoot 'xaa-desktop.exe')) -and -not (Test-Path -LiteralPath (Join-Path $installRoot 'xaa-engine.exe'))
    $report.binaries_removed = $binariesRemoved
    $report.profile_preserved = Test-Path -LiteralPath (Join-Path $profileDirectory 'xaa.sqlite3')
    $filesApiVerified = $report.files_api_uploaded -and
        $report.files_api_listed -and
        $report.files_api_metadata_retrieved -and
        $report.files_api_content_verified -and
        $report.files_api_survived_restart -and
        $report.files_api_content_survived_restart -and
        $report.files_api_deleted -and
        $report.files_api_deleted_file_returns_404
    $report.passed = $migrationVerified -and $report.schema1_migration_verified -and $filesApiVerified -and $uninstallerExitCode -eq 0 -and $binariesRemoved -and $report.profile_preserved -and (Test-Path -LiteralPath (Join-Path $schema1ProfileDirectory 'xaa.sqlite3'))
    $report | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $reportPath -Encoding utf8
    if ($null -eq $previousLocalAppData) { Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue } else { $env:LOCALAPPDATA = $previousLocalAppData }
    if ($null -eq $previousDataRoot) { Remove-Item Env:XAA_DATA_DIR -ErrorAction SilentlyContinue } else { $env:XAA_DATA_DIR = $previousDataRoot }
    if ($null -eq $previousApiToken) { Remove-Item Env:XAA_API_TOKEN -ErrorAction SilentlyContinue } else { $env:XAA_API_TOKEN = $previousApiToken }
    if ($null -eq $previousApiPort) { Remove-Item Env:XAA_API_PORT -ErrorAction SilentlyContinue } else { $env:XAA_API_PORT = $previousApiPort }
}
if (-not $report.passed) { throw "Installed package migration acceptance failed; see $reportPath." }
Write-Output "Installed package migration acceptance passed: $reportPath"
