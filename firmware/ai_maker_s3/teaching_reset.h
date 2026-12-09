#pragma once

class Preferences;

namespace ai_maker {
// data must already be open read/write on ai-maker-v1. These functions touch
// only that namespace and the private pending task in ai-maker-sys. The caller
// must stop outputs, block concurrent writes, and reboot after a reset.
bool recoverTeachingReset(Preferences& data);
bool resetTeachingData(Preferences& data, bool keep_wifi);
}  // namespace ai_maker
