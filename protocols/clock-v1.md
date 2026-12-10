# Board network clock v1

Firmware0.10.0 / SDK0.11.0, capability `network_clock`. `clock.status {}` is read-only, no session required. `clock.configure {enabled:bool,timezone_minutes:int(-720..840),server:ASCII hostname 1..128}` and `clock.sync {}` require the current USB owner, never block waiting for network time. Configuration is stored in independent teaching NVS key `clock`, schema_version1; boot loads it separately from Wi-Fi and Program.

All replies include enabled/timezone_minutes/server/saved, valid/source/epoch/local, uptime_ms/connected/sync_pending/error. Epoch is UTC, local is offset `YYYY-MM-DDTHH:MM:SS`, uptime_ms is64-bit boot elapsed. Only an actual SNTP synchronization establishes valid/source=ntp. Unsynchronized replies have valid=false/source=none/epoch0/local empty. No PC wall-clock input. A sync request acknowledges scheduling, not successful synchronization.

Strict argument/type checking; invalid input, unsupported capability, disabled clock, storage and hardware failures return errors. Configuration failures preserve/restore the prior configuration when possible; unconfirmed rollback is exposed. Default teaching reset clears clock settings; keep_wifi preserves only Wi-Fi. Runtime system time is not periodically written to NVS. Page clock fields persist the layout, not a stale date string. This does not implement AI or audio at autonomous boot.
