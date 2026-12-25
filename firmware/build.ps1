param(
    [string]$ArduinoCli = 'arduino-cli',
    [ValidateSet('uart', 'native-usb')][string]$Transport = 'native-usb',
    [ValidateSet(38, 48)][int]$BuiltinRgbPin = 48,
    [ValidateSet('generic', 'n16r8-cam', 'n16r8-unified')][string]$Board = 'generic',
    [ValidateSet('unified', 'standalone', 'master', 'slave')][string]$WirelessRole = 'unified',
    [string]$BuildDirectory = '',
    [string]$Esptool = (Join-Path $env:LOCALAPPDATA 'Arduino15/packages/esp32/tools/esptool_py/5.3.1/esptool.exe')
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if ($Board -ne 'generic' -and ($Transport -ne 'native-usb' -or $BuiltinRgbPin -ne 48)) {
    throw 'The N16R8 CAM and unified builds require native USB and the GPIO48 WS2812.'
}
if (!$BuildDirectory) {
    $buildName = if ($BuiltinRgbPin -eq 48) { $Transport } else { "$Transport-rgb$BuiltinRgbPin" }
    if ($Board -eq 'n16r8-cam') { $buildName += '-cam' }
    if ($Board -eq 'n16r8-unified') { $buildName += '-unified' }
    $BuildDirectory = Join-Path $projectRoot "build\$buildName"
}
if ($WirelessRole -ne 'unified') {
    Write-Warning '-WirelessRole is retained for script compatibility; all values now build the same unified firmware. Set roles by USB commands.'
}
$installedCores = & $ArduinoCli core list --format json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Cannot query Arduino cores.' }
if (!($installedCores.platforms | Where-Object { $_.id -eq 'esp32:esp32' -and $_.installed_version -eq '3.3.12' })) {
    throw 'Install the verified esp32:esp32@3.3.12 core before building.'
}
$installedLibraries = & $ArduinoCli lib list --format json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Cannot query Arduino libraries.' }
$jsonLibrary = $installedLibraries.installed_libraries | Where-Object { $_.library.name -eq 'ArduinoJson' -and $_.library.version -eq '7.4.3' } | Select-Object -First 1
if (!$jsonLibrary) { throw 'Install the verified ArduinoJson@7.4.3 library before building.' }
$irremoteVersion = '4.7.1'
$irremoteLibrary = $installedLibraries.installed_libraries | Where-Object { $_.library.name -eq 'IRremote' -and $_.library.version -eq $irremoteVersion } | Select-Object -First 1
if (!$irremoteLibrary) { throw "Run arduino-cli lib install IRremote@$irremoteVersion before building." }
$displayDependencies = [ordered]@{
    'Adafruit GFX Library' = '1.12.6'
    'Adafruit ST7735 and ST7789 Library' = '1.11.0'
    'Adafruit BusIO' = '1.17.4'
    'U8g2_for_Adafruit_GFX' = '1.8.0'
}
$displayLibraries = @()
foreach ($name in $displayDependencies.Keys) {
    $library = $installedLibraries.installed_libraries | Where-Object { $_.library.name -eq $name -and $_.library.version -eq $displayDependencies[$name] } | Select-Object -First 1
    if (!$library) { throw "Install the verified $name@$($displayDependencies[$name]) library before building." }
    $displayLibraries += $library.library.install_dir
}
$cdc = if ($Transport -eq 'native-usb') { 'cdc' } else { 'default' }
$fqbn = "esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=$cdc,FlashSize=16M,PartitionScheme=fatflash,PSRAM=opi"
$boardFlags = switch ($Board) {
    'n16r8-cam' { ' -DAI_MAKER_CAM_BOARD' }
    'n16r8-unified' { ' -DAI_MAKER_UNIFIED_BOARD' }
    default { '' }
}
$compileArguments = @('compile', '--fqbn', $fqbn, '--build-path', $BuildDirectory, '--build-property', 'upload.maximum_size=3145728', '--build-property', "compiler.cpp.extra_flags=-DAI_MAKER_RGB_PIN=$BuiltinRgbPin -DAI_MAKER_SD_DMA_GUARD -fstack-usage$boardFlags", '--build-property', 'compiler.c.elf.extra_flags=-Wl,--wrap=sdmmc_host_check_buffer_alignment', '--library', $jsonLibrary.library.install_dir)
$compileArguments += @('--library', $irremoteLibrary.library.install_dir)
foreach ($directory in $displayLibraries) { $compileArguments += @('--library', $directory) }
$compileArguments += (Join-Path $PSScriptRoot 'ai_maker_s3')
& $ArduinoCli @compileArguments
if ($LASTEXITCODE -ne 0) { throw 'ESP32-S3 compilation failed.' }
# These wrappers run inside nested JSON/RPC paths on Arduino's loop task.
# A local WirelessEvents fallback once silently reserved its 4 KiB assembler
# even when the live queue was used, overflowing the task on nonempty reads.
$stackReport = Join-Path $BuildDirectory 'sketch/board_wireless.cpp.su'
if (!(Test-Path -LiteralPath $stackReport)) { throw 'Wireless stack-usage report is missing.' }
$eventReadStack = @(Get-Content -LiteralPath $stackReport | Where-Object { $_ -match 'BoardWireless::readEvents' })
if ($eventReadStack.Count -ne 1) { throw 'Cannot identify the wireless event-read stack frame.' }
$stackColumns = $eventReadStack[0] -split "`t"
if ($stackColumns.Count -lt 3 -or [int]$stackColumns[1] -gt 512 -or $stackColumns[2] -ne 'static') {
    throw "Wireless event-read stack frame exceeds the 512-byte static budget: $($eventReadStack[0])"
}
$table = Join-Path $BuildDirectory 'ai_maker_s3.ino.partitions.bin'
$app = Join-Path $BuildDirectory 'ai_maker_s3.ino.bin'
if ((Get-Item -LiteralPath $app).Length -gt 0x300000) { throw 'App exceeds 3 MiB partition size.' }
if ((Get-FileHash -LiteralPath (Join-Path $BuildDirectory 'partitions.csv')).Hash -ne (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'ai_maker_s3/partitions.csv')).Hash) { throw 'Build did not use the teaching partition table.' }
# Arduino's generic flash recipe places boot_app0 at 0xe000, inside this layout's NVS.
# Replace generated flash instructions and merged image with this project's layout.
if (!(Test-Path -LiteralPath $Esptool)) { throw 'Set -Esptool to the ESP32 Arduino esptool executable.' }
$boot = Join-Path $BuildDirectory 'ai_maker_s3.ino.bootloader.bin'
$merged = Join-Path $BuildDirectory 'ai_maker_s3.ino.merged.bin'
& $Esptool --chip esp32s3 merge-bin -o $merged --pad-to-size 16MB 0x0 $boot 0x8000 $table 0x10000 $app
if ($LASTEXITCODE -ne 0) { throw 'The blank-board reference image could not be built.' }
@('0x0 ai_maker_s3.ino.bootloader.bin', '0x8000 ai_maker_s3.ino.partitions.bin', '0x10000 ai_maker_s3.ino.bin') | Set-Content -LiteralPath (Join-Path $BuildDirectory 'flash_args') -Encoding ascii
New-Item -ItemType Directory -Path $BuildDirectory -Force | Out-Null
$wirelessModes = @('espnow', 'lan')
$manifest = [ordered]@{
    firmware_family = 'ai-maker-s3'
    firmware_version = switch ($Board) {
        'n16r8-cam' { '0.12.0-dev.8-cam' }
        'n16r8-unified' { '0.12.0-dev.21' }
        default { '0.12.0-dev.2' }
    }
    board = $Board
    protocol_version = 1
    fqbn = $fqbn
    core_version = '3.3.12'
    arduinojson_version = '7.4.3'
    irremote_version = $irremoteVersion
    display_dependencies = $displayDependencies
    transport = $Transport
    wireless_role = 'runtime'
    role_configuration = 'nvs'
    supported_roles = @('off', 'master', 'slave')
    default_role = 'off'
    wireless_modes = $wirelessModes
    wireless_peer_limit = 1
    builtin_rgb_pin = $BuiltinRgbPin
    partition_layout = 'class-16m-factory-dual-ota-v1'
    factory_offset = '0x10000'
    app_slot_bytes = 3145728
    merged_blank_board_only = $true
    ota_transfer_implemented = $false
    hardware_tested = $false
    sdmmc_dma_address_guard = $true
    artifacts = @(Get-ChildItem -LiteralPath $BuildDirectory -Filter 'ai_maker_s3.ino*.bin' | ForEach-Object {
        [ordered]@{name=$_.Name; bytes=$_.Length; sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}
    })
}
$manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $BuildDirectory 'build-manifest.json') -Encoding utf8
Write-Output "Build verified: $BuildDirectory. No upload or device connection was performed."
