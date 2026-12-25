param([string]$Compiler = 'g++', [string]$ArduinoCli = 'arduino-cli', [string]$ArduinoJsonSource = '', [ValidateSet(38,48)][int]$BuiltinRgbPin = 48, [switch]$Cam, [switch]$Unified)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (($Cam -or $Unified) -and $BuiltinRgbPin -ne 48) { throw 'The CAM and unified profiles require GPIO48.' }
if ($Cam -and $Unified) { throw 'Choose one board variant.' }
if (!$ArduinoJsonSource) {
    $installedLibraries = & $ArduinoCli lib list --format json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot query Arduino libraries.' }
    $jsonLibrary = $installedLibraries.installed_libraries | Where-Object { $_.library.name -eq 'ArduinoJson' -and $_.library.version -eq '7.4.3' } | Select-Object -First 1
    if (!$jsonLibrary) { throw 'ArduinoJson 7.4.3 not found; supply -ArduinoJsonSource.' }
    $ArduinoJsonSource = $jsonLibrary.library.source_dir
}
if (!(Test-Path -LiteralPath (Join-Path $ArduinoJsonSource 'ArduinoJson.h'))) { throw 'ArduinoJsonSource must contain ArduinoJson.h.' }
$coreDirectory = Join-Path $projectRoot 'firmware\ai_maker_s3'
$nativeDirectory = Join-Path $projectRoot 'tests\native'
$outputDirectory = Join-Path $projectRoot $(if ($Cam) { 'build-native/cam' } elseif ($Unified) { 'build-native/unified' } else { 'build-native' })
$boardFlags = @(if ($Cam) { '-DAI_MAKER_CAM_BOARD' } elseif ($Unified) { '-DAI_MAKER_UNIFIED_BOARD' })
New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
$coreSources = @('device_core.cpp', 'device_pages.cpp', 'device_audio.cpp', 'device_program.cpp', 'device_program_pages.cpp', 'device_program_tests.cpp', 'device_restore.cpp', 'device_wifi.cpp', 'device_clock.cpp', 'device_sd.cpp', 'device_sd_files.cpp', 'device_peripherals.cpp', 'device_wireless.cpp', 'wireless_types.cpp', 'wireless_frame.cpp', 'wireless_presence.cpp', 'wireless_events.cpp', 'program_model.cpp', 'page_model.cpp') | ForEach-Object { Join-Path $coreDirectory $_ }
$coreSources += 'device_camera.cpp', 'device_camera_config.cpp', 'device_camera_display.cpp', 'device_web.cpp', 'device_voice_assistant.cpp', 'device_motion.cpp' | ForEach-Object { Join-Path $coreDirectory $_ }
$coreObjects = @()
foreach ($source in $coreSources) {
    $object = Join-Path $outputDirectory (([IO.Path]::GetFileNameWithoutExtension($source)) + '.o')
    & $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" @boardFlags '-I' $ArduinoJsonSource '-I' $coreDirectory '-c' $source '-o' $object
    if ($LASTEXITCODE -ne 0) { throw "Native compilation failed: $source" }
    $coreObjects += $object
}
if ($Cam) {
    $cameraTest = Join-Path $outputDirectory 'test_camera_core.exe'
    & $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-DAI_MAKER_CAM_BOARD' '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_camera_core.cpp') '-o' $cameraTest
    if ($LASTEXITCODE -ne 0) { throw 'CAM core test build failed.' }
    & $cameraTest
    if ($LASTEXITCODE -ne 0) { throw 'CAM core test failed.' }
    return
}
if ($Unified) {
    foreach ($name in @('test_unified_board', 'test_program_tests', 'test_voice_assistant')) {
        $unifiedTest = Join-Path $outputDirectory "$name.exe"
        & $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' @boardFlags '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory "$name.cpp") '-o' $unifiedTest
        if ($LASTEXITCODE -ne 0) { throw "$name build failed." }
        & $unifiedTest
        if ($LASTEXITCODE -ne 0) { throw "$name failed." }
    }
    return
}
foreach ($program in @(@('test_core.cpp', 'test_core.exe'), @('native_main.cpp', 'ai_maker_native.exe'), @('test_display_core.cpp', 'test_display_core.exe'), @('test_page_model.cpp', 'test_page_model.exe'), @('test_pages_core.cpp', 'test_pages_core.exe'), @('test_audio_core.cpp', 'test_audio_core.exe'), @('test_program_model.cpp', 'test_program_model.exe'), @('test_program_core.cpp', 'test_program_core.exe'), @('test_counter_model.cpp', 'test_counter_model.exe'), @('test_counter_core.cpp', 'test_counter_core.exe'))) {
    & $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory $program[0]) '-o' (Join-Path $outputDirectory $program[1])
    if ($LASTEXITCODE -ne 0) { throw "Native compilation failed: $($program[0])" }
}
& (Join-Path $outputDirectory 'test_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Native core behavior tests failed.' }
& (Join-Path $outputDirectory 'test_display_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Native display behavior tests failed.' }
& (Join-Path $outputDirectory 'test_page_model.exe')
if ($LASTEXITCODE -ne 0) { throw 'Native page model tests failed.' }
& (Join-Path $outputDirectory 'test_pages_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Native page runtime tests failed.' }
& (Join-Path $outputDirectory 'test_audio_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Native audio runtime tests failed.' }
& (Join-Path $outputDirectory 'test_program_model.exe')
if ($LASTEXITCODE -ne 0) { throw 'Saved program validation tests failed.' }
& (Join-Path $outputDirectory 'test_program_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Saved program runtime tests failed.' }
& (Join-Path $outputDirectory 'test_counter_model.exe')
if ($LASTEXITCODE -ne 0) { throw 'Counter model tests failed.' }
& (Join-Path $outputDirectory 'test_counter_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Counter runtime tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_program_pages_core.cpp') '-o' (Join-Path $outputDirectory 'test_program_pages_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Page-program runtime test compilation failed.' }
& (Join-Path $outputDirectory 'test_program_pages_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Page-program runtime tests failed.' }
foreach ($testName in @('test_interactive_program', 'test_clock_core', 'test_session_pins', 'test_wireless_core', 'test_wireless_frame', 'test_wireless_presence', 'test_wireless_indicator', 'test_wireless_events', 'test_distributed_core')) {
    & $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory "$testName.cpp") '-o' (Join-Path $outputDirectory "$testName.exe")
    if ($LASTEXITCODE -ne 0) { throw "Native compilation failed: $testName" }
    & (Join-Path $outputDirectory "$testName.exe")
    if ($LASTEXITCODE -ne 0) { throw "Native test failed: $testName" }
}
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_restore_core.cpp') '-o' (Join-Path $outputDirectory 'test_restore_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Restore runtime test compilation failed.' }
& (Join-Path $outputDirectory 'test_restore_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Restore runtime tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-I' (Join-Path $nativeDirectory 'reset_stubs') '-I' $coreDirectory (Join-Path $coreDirectory 'teaching_reset.cpp') (Join-Path $nativeDirectory 'test_teaching_reset.cpp') '-o' (Join-Path $outputDirectory 'test_teaching_reset.exe')
if ($LASTEXITCODE -ne 0) { throw 'Teaching reset storage test compilation failed.' }
& (Join-Path $outputDirectory 'test_teaching_reset.exe')
if ($LASTEXITCODE -ne 0) { throw 'Teaching reset storage tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-I' (Join-Path $nativeDirectory 'recovery_stubs') '-I' $coreDirectory (Join-Path $coreDirectory 'recovery_image.cpp') (Join-Path $nativeDirectory 'test_recovery_image.cpp') '-o' (Join-Path $outputDirectory 'test_recovery_image.exe')
if ($LASTEXITCODE -ne 0) { throw 'Recovery image test compilation failed.' }
& (Join-Path $outputDirectory 'test_recovery_image.exe')
if ($LASTEXITCODE -ne 0) { throw 'Recovery image tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_wifi_core.cpp') '-o' (Join-Path $outputDirectory 'test_wifi_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Wi-Fi provisioning test compilation failed.' }
& (Join-Path $outputDirectory 'test_wifi_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'Wi-Fi provisioning tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-I' (Join-Path $nativeDirectory 'rgb_stubs') '-I' $coreDirectory (Join-Path $coreDirectory 'board_rgb.cpp') (Join-Path $nativeDirectory 'test_board_rgb.cpp') '-o' (Join-Path $outputDirectory 'test_board_rgb.exe')
if ($LASTEXITCODE -ne 0) { throw 'RGB driver test compilation failed.' }
& (Join-Path $outputDirectory 'test_board_rgb.exe')
if ($LASTEXITCODE -ne 0) { throw 'RGB driver fault tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-I' (Join-Path $nativeDirectory 'display_stubs') '-I' $ArduinoJsonSource '-I' $coreDirectory (Join-Path $coreDirectory 'board_display.cpp') (Join-Path $nativeDirectory 'test_board_display.cpp') '-o' (Join-Path $outputDirectory 'test_board_display.exe')
if ($LASTEXITCODE -ne 0) { throw 'Display driver test compilation failed.' }
& (Join-Path $outputDirectory 'test_board_display.exe')
if ($LASTEXITCODE -ne 0) { throw 'Display driver fault tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-I' (Join-Path $nativeDirectory 'audio_stubs') '-I' $coreDirectory (Join-Path $coreDirectory 'board_audio.cpp') (Join-Path $nativeDirectory 'test_board_audio.cpp') '-o' (Join-Path $outputDirectory 'test_board_audio.exe')
if ($LASTEXITCODE -ne 0) { throw 'Audio driver test compilation failed.' }
& (Join-Path $outputDirectory 'test_board_audio.exe')
if ($LASTEXITCODE -ne 0) { throw 'Audio driver fault tests failed.' }

# SD uses a dedicated fake platform; no card, filesystem or serial port is used.
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_sd_core.cpp') '-o' (Join-Path $outputDirectory 'test_sd_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD core compilation failed.' }
& (Join-Path $outputDirectory 'test_sd_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD core tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-DAI_MAKER_SD_FILES_TEST_PLATFORM' '-I' (Join-Path $nativeDirectory 'sd_stubs') '-I' $coreDirectory (Join-Path $coreDirectory 'board_sd.cpp') (Join-Path $coreDirectory 'board_sd_files.cpp') (Join-Path $nativeDirectory 'sd_stubs/sd_files_platform.cpp') (Join-Path $nativeDirectory 'test_board_sd.cpp') '-o' (Join-Path $outputDirectory 'test_board_sd.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD driver compilation failed.' }
& (Join-Path $outputDirectory 'test_board_sd.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD driver fault tests failed.' }


# Wireless branches retain both directions of SD/indicator GPIO ownership.
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_sd_wireless.cpp') '-o' (Join-Path $outputDirectory 'test_sd_wireless.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD/wireless core compilation failed.' }
& (Join-Path $outputDirectory 'test_sd_wireless.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD/wireless resource tests failed.' }

# Bounded FAT APIs: protocol tests plus production driver on an in-memory FS.
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-I' $ArduinoJsonSource '-I' $coreDirectory @coreObjects (Join-Path $nativeDirectory 'test_sd_files_core.cpp') '-o' (Join-Path $outputDirectory 'test_sd_files_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD file protocol compilation failed.' }
& (Join-Path $outputDirectory 'test_sd_files_core.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD file protocol tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' "-DAI_MAKER_RGB_PIN=$BuiltinRgbPin" '-DAI_MAKER_SD_FILES_TEST_PLATFORM' '-I' (Join-Path $nativeDirectory 'sd_stubs') '-I' $coreDirectory (Join-Path $coreDirectory 'board_sd.cpp') (Join-Path $coreDirectory 'board_sd_files.cpp') (Join-Path $nativeDirectory 'sd_stubs/sd_files_platform.cpp') (Join-Path $nativeDirectory 'test_board_sd_files.cpp') '-o' (Join-Path $outputDirectory 'test_board_sd_files.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD file driver compilation failed.' }
& (Join-Path $outputDirectory 'test_board_sd_files.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD file driver tests failed.' }
& $Compiler '-std=c++17' '-Wall' '-Wextra' '-Werror' '-DAI_MAKER_SD_DMA_GUARD' '-I' (Join-Path $nativeDirectory 'sd_stubs') (Join-Path $coreDirectory 'sdmmc_dma_guard.cpp') (Join-Path $nativeDirectory 'test_sd_dma_guard.cpp') '-o' (Join-Path $outputDirectory 'test_sd_dma_guard.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD DMA guard compilation failed.' }
& (Join-Path $outputDirectory 'test_sd_dma_guard.exe')
if ($LASTEXITCODE -ne 0) { throw 'SD DMA guard tests failed.' }
