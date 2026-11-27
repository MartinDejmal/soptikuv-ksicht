#pragma once
#include "esphome.h"
#include <esp_heap_caps.h>

namespace soptik {
inline int resolve(int stage, bool wifi, bool voice, bool privacy,
                   bool mic_test, bool playing, uint32_t now) {
  if (privacy) return 6;
  if (mic_test) return 2;
  if (!wifi || !voice) return now < 15000 ? 0 : 5;
  if (stage == 2) return 2;  // Recording indication wins during full-duplex diagnostics.
  if (playing) return 4;
  if (stage == 4) return 3;
  return stage;
}

inline const char *label(int state) {
  static const char *labels[] = {"Startuji", "Jsem tu", "Poslouchám", "Přemýšlím",
                               "Mluvím", "Bez spojení", "Mikrofon vypnut", "Chyba hlasu"};
  return labels[state >= 0 && state < 8 ? state : 7];
}

// Stage 0 boot, 1 idle, 2 microphone streaming, 3 waiting, 4 playback,
// 5 disconnected, 6 privacy, 7 pipeline error. No recording in idle.
inline void draw(esphome::display::Display &it, esphome::font::Font *font,
                 int state, uint32_t now, bool animations = true, bool show_status = true,
                 uint32_t blink_period = 4700) {
  using esphome::Color;
  const Color bg(5, 12, 18), green(68, 201, 118), dark(15, 67, 49);
  const Color cream(255, 221, 148), white(237, 251, 247), black(4, 14, 19);
  const Color accent = state == 2 ? Color(255, 70, 60) :
                       state == 3 ? Color(255, 190, 50) :
                       state == 4 ? Color(50, 197, 255) :
                       state >= 5 ? Color(225, 127, 70) : green;
  it.fill(bg);
  it.circle(120, 120, 115, accent);
  it.filled_triangle(56, 76, 64, 31, 91, 69, cream);
  it.filled_triangle(149, 69, 176, 31, 184, 76, cream);
  it.filled_circle(120, 116, 78, green);
  it.filled_circle(120, 153, 52, dark);
  it.filled_circle(120, 146, 48, green);
  const bool blink = state == 6 || (animations && state == 1 && now % blink_period > blink_period - 210);
  for (int x : {86, 154}) {
    if (blink) {
      it.filled_rectangle(x - 17, 98, 34, 5, dark);
    } else {
      it.filled_circle(x, 99, 23, white);
      const int dx = animations && state == 3 ? int((now / 400) % 3) * 4 - 4 : 0;
      it.filled_circle(x + dx, 102, 11, black);
      it.filled_circle(x + dx - 3, 98, 3, white);
    }
  }
  it.filled_circle(105, 142, 4, dark);
  it.filled_circle(135, 142, 4, dark);
  if (state == 4) {
    const int open = animations ? 4 + ((now / 120) % 4) * 3 : 8;
    it.filled_circle(120, 167, open, black);
    it.filled_circle(120, 171, open / 2, Color(243, 122, 132));
  } else if (state == 5 || state == 7) {
    it.line(103, 173, 120, 167, dark);
    it.line(120, 167, 137, 173, dark);
  } else {
    it.line(100, 163, 110, 170, dark);
    it.line(110, 170, 130, 170, dark);
    it.line(130, 170, 140, 163, dark);
  }
  if (show_status) it.printf(120, 205, font, accent, esphome::display::TextAlign::CENTER,
                            "%s", label(state));
  if (state == 2) {
    // Unambiguous recording symbol; not an idle decorative animation.
    it.filled_circle(120, 25, 6, Color(255, 50, 40));
  } else if (state == 3) {
    it.filled_circle(108 + ((now / 200) % 3) * 12, 25, 4, accent);
  }
}
}  // namespace soptik
