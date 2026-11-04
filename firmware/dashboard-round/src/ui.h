#pragma once
#include <stdint.h>

// Round 360x360 gauge. Free of Arduino dependencies so tools/preview.cpp can render it on a PC.

enum UiBadge { BADGE_DEMO, BADGE_LIVE, BADGE_ECU };

struct UiState {
  bool valid;       // false: show dashes and msg instead of numbers
  uint16_t rpm;
  uint8_t kmh;
  uint8_t tps;
  int16_t ect;      // C
  float batt;       // V
  UiBadge badge;
  const char *msg;  // shown in the centre when !valid
};

// Copies a block of RGB565 pixels to the display.
typedef void (*UiPush)(int x, int y, int w, int h, const uint16_t *pixels);

bool uiInit(UiPush push);  // false if the drawing buffer cannot be allocated
void uiDrawStatic();       // full background; call once
void uiUpdate(const UiState &s, float shownRpm);  // redraws only what changed
