# SDMMC probe and bounded test files v1

Unreleased source extension to USB protocol v1. `capabilities.sd_probe=true` advertises the probe API. Earlier probe-only firmware advertises `sd_files=false`; the current bounded filesystem extension additionally requires `sd_files=true`. Installing a new SDK cannot add either capability to old firmware. The probe itself still does not mount a filesystem, format a card, write card sectors/files or NVS, or enable other peripherals.

## Bounded test filesystem extension

`sd.mount` takes exactly the same seven GPIO fields and `frequency_khz` as `sd.probe`. It uses the same fixed four-bit wiring and default20MHz, mounts FAT without formatting on failure, and retains the SD/GPIO claim until successful release. It returns the status schema below; a successful mount has `filesystem_mounted:true` and `pins_claimed:true`. `cleanup_ok:true` means no reported cleanup fault and does not mean the GPIO claim has been released. Mounting alone does not create test assets.

Every file command requires the current controlling session and a mounted filesystem. Only `sd.status` is sessionless/read-only. The filesystem is confined to `/ai_maker_test/<run>/<filename>`: run is16..32 lowercase hexadecimal characters; filename is1..64 ASCII characters, begins with a letter or digit, contains only letters/digits/underscore/dot/hyphen, and cannot contain `..`. No extra path levels, arbitrary card paths, deletion or format operation are exposed. Reading/listing a previous test directory does not grant write permission. A mount permits at most eight newly created writable run directories.

All arguments are strict and reject unknown fields; integer fields reject booleans. File sizes and offsets are uint32 bounded by1MiB (1048576 bytes). Upload and read chunks are at most768 decoded bytes. Directory listing offset is0..256, limit1..8, and at most256 file entries are exposed.

| Operation | Arguments | Successful response data |
|---|---|---|
| `sd.directory.create` | `{name}` | `{path}`; exclusively creates the run directory and authorizes it for writes in the current mount/session; an existing directory is refused |
| `sd.file.begin` | `{path,bytes,crc32}` | `{path,size,bytes:0,next_offset:0}`; bytes0..1MiB, CRC32 uint32; one active upload; O_EXCL creation in a directory created by this mount/session, never overwrite |
| `sd.file.write` | `{offset,data}` | `{path,size,bytes,next_offset}`; data is base64 for1..768 bytes and offset must exactly match the next expected offset |
| `sd.file.commit` | `{}` | `{path,size,bytes,crc32}` after exact total length/CRC32 verification, file sync and close |
| `sd.file.abort` | `{}` | `{path,size,bytes}` after closing the active upload; partial file remains; idle returns empty path and zero lengths |
| `sd.file.read` | `{path,offset,bytes}` | `{path,size,offset,bytes,data,eof}`; request bytes1..768, response bytes equals decoded base64 length, eof is true exactly at the end; empty files return an empty payload with eof=true |
| `sd.files.list` | `{path,offset,limit}` | `{path,offset,next_offset,entries:[{name,size,directory}]}`; path is a run directory; next_offset is null at the end; only bounded regular-file entries are exposed, without recursive traversal |

An upload fault does not silently restart or replace the file. Abort closes it when possible and preserves any partial content; release/session cleanup also closes outstanding work before unmounting. Files and successful test directories remain on the card. CRC32 validates transport length/content at commit; the media example additionally reads all bytes back and compares SHA256. Neither proves power-loss durability or whole-card integrity. No request is automatically resent after timeout, since it may already have created or written data.

When a file operation or cleanup first observes active-low CD in the removed state, the current mount latches `NO_CARD`. Reinsertion does not revive that mount or its uploads: a successful `sd.release` followed by `sd.mount` establishes a new mount lifecycle. The invalidated mount is fenced from further card transactions, including implicit FAT writes during close, so cleanup cannot intentionally flush old-mount metadata onto a replacement card. Card context is consumed once; subsequent cleanup retries independently finish VFS, host and GPIO phases, retaining ownership until all phases succeed. The synchronous duration of `sd.release` receives the same lease compensation as other blocking SD operations.

This is not a lossless-hotplug or power-loss-recovery contract. Removal/reinsertion that is never observed by CD sampling cannot be guaranteed detected; with CD disabled that signal is unavailable. No-card/I/O faults may leave partial files, and no file is automatically deleted or replayed. Cached status is not continuous card-presence monitoring, and no physical hotplug experiment is part of the media display test.

Normal structured USB errors include `INVALID_ARGUMENT`, `SESSION_REQUIRED`, `RESOURCE_CONFLICT` and unsupported capability errors. File-stage errors include `SD_NOT_MOUNTED`, `NO_CARD`, `FILE_EXISTS`, `FILE_NOT_FOUND`, `SD_DIRECTORY_LIMIT`, `SD_UPLOAD_ACTIVE`, `SD_UPLOAD_REQUIRED`, `SD_OFFSET_MISMATCH`, `SD_SIZE_MISMATCH`, `SD_CRC_MISMATCH` and `SD_IO_ERROR`; a failed mount can report `SD_MOUNT_FAILED` in its status. Cleanup failure retains ownership and is visible through cached status; do not let another peripheral steal the pins.

The portable31/hardware06 example creates a color BMP, UTF-8 text and a short WAV in a unique test directory. It displays SD-read-back data through USB to a PC decoder and back over USB using the existing bitmap/text commands. WAV is stored/read/verified and its name, size and duration displayed; this extension does not perform Codec audio playback or autonomous SD media rendering. Current TFT10/11/7/21/14/6 and SD1/8/13/2/9/12/CD5 remain disjoint. No one-bit/SPI mode switch, pin remapping or pin-reuse experiment is introduced. Software, target-build, board receipts and human screen observation remain separate verification stages.

## Operations and ownership

- `sd.status {}` is sessionless and read-only. It returns the last cached report without sampling CD or touching GPIO.
- `sd.probe {clk,cmd,d0,d1,d2,d3,cd,frequency_khz}` requires the current controlling session. The SDK supplies defaults `1,8,13,2,9,12,5,20000` respectively, from the current reference PCB. GPIO values are integers (not booleans), valid/non-reserved and pairwise distinct; only CD may be `-1` when physically disconnected. Frequency is an integer from 400 to 20000 kHz. The bus width is fixed at 4.
- `sd.release {}` requires the controlling session and retries teardown of retained SDMMC/GPIO resources. Success returns the updated report; failure returns `HARDWARE_ERROR`, retains ownership, and exposes the failed cleanup through a subsequent status query. Unknown fields are rejected.

Before hardware access, the core rejects conflicting GPIO/peripheral owners without changing their configuration or outputs. A probe samples active-low input-pullup CD when enabled, initializes the card, obtains its physical geometry, reads sector0 into explicitly DMA-capable internal memory, calculates CRC32, and tears down the host and claimed pins. No persistent pin map is stored. Failed cleanup retains ownership until a successful release; session/output cleanup also attempts release. Current PCB TFT MOSI11 does not conflict with CD5; older PCB default TFT MOSI5 must not be mixed with this profile.

## Report

| Field | Type and meaning |
|---|---|
| `tested` | bool; whether a probe has been attempted |
| `present` | bool or null; sampled card presence, null when unknown |
| `initialized` | bool; whether card initialization succeeded in the last probe |
| `read_ok` | bool; whether the entire first sector was read successfully |
| `cleanup_ok` | bool; no reported cleanup fault; while mounted this may be true together with pins_claimed |
| `pins_claimed` | bool; ownership held by a mounted filesystem or retained after incomplete teardown |
| `card_type` | `none`, `sd`, `mmc` or `unknown` |
| `capacity_bytes` | uint64; physical card capacity, not filesystem/free space |
| `sector_size` | uint32; physical sector size |
| `sector0_crc32` | uint32; CRC32 of the sector read, zero before successful read |
| `error` | string; empty on success, otherwise probe-stage diagnostic |
| `pins` | object containing `clk/cmd/d0/d1/d2/d3/cd` |
| `frequency_khz` | integer configured frequency limit |
| `bus_width` | 4 |
| `filesystem_mounted` | bool; false for the read-only probe, true after a successful file mount, false after successful unmount |
| `physical_verified` | false; never rewritten from software readback |

A completed command can return `ok:true` with `read_ok:false` and a diagnostic `error`, including `NO_CARD`, `SD_HOST_FAILED`, `SD_SLOT_FAILED`, `SD_INIT_FAILED`, `DMA_ALLOCATION_FAILED`, `SD_READ_FAILED` or `SD_CLEANUP_FAILED`. A passing automatic probe requires both `read_ok` and `cleanup_ok`; a response alone is not a pass. First-sector CRC32 without a known reference does not prove whole-card integrity. Invalid arguments, session, maintenance or resource ownership violations use normal structured USB errors (`DeviceError` in the SDK); unsupported capability is explicit. Requests are not retried automatically.

This is a synchronous diagnostic operation and may take seconds. The example's 15-second timeout bounds only SDK waiting: the underlying IDF synchronous calls have no project-wide total deadline. A timeout does not cancel the command; a probe or file operation may still be running on the board. Status is a cache, and an old report cannot prove that the latest attempt completed or did not execute. Reconcile status after communication recovers; do not resend automatically. Status is not hotplug monitoring. The original probe-only API adds no files; bounded file operations require the separate extension above. FAT-space queries, format/delete operations and saved Program SD instructions remain absent. Software checks, ESP32-S3 compilation, physical board receipts and human observation are tracked separately in the verification document.
## CAM 板载卡槽

`sd_onboard=true` 时，可在本地控制会话发 `sd.onboard.probe {}`。使用 1 位 SDMMC、10 MHz，CLK39/CMD38/D0=40，D1～D3 和 CD 为 -1。探测不挂载、不写卡。回执结构与 `sd.probe` 相同，`bus_width=1`，`present=null` 可表示无独立 CD 且结果未知。四位探测和回执保持兼容。
