#pragma once
#include "esphome.h"

namespace soptik {
// ESPHome 2026.6.5 request_stop() sends VoiceAssistantRequest(start=false),
// which HA 2026.10 cancels. A PTT boundary must instead close only the native
// API audio stream. HA treats an empty audio payload as EOF (also for data2).
// Advance the device's public event handler through the normal end-of-speech
// transition, stopping the microphones while preserving the pending response.
inline void finish_capture(esphome::voice_assistant::VoiceAssistant *assistant) {
  auto *client = assistant->get_api_connection();
  if (client == nullptr) {
    assistant->request_stop();
    return;
  }
  esphome::api::VoiceAssistantAudio eof;
  eof.end = true;
  client->send_message(eof);
  esphome::api::VoiceAssistantEventResponse boundary;
  boundary.event_type = esphome::api::enums::VOICE_ASSISTANT_STT_VAD_END;
  assistant->on_event(boundary);
}
}  // namespace soptik
