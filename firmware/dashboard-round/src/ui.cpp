#include "ui.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// All drawing is anti-aliased: shapes are rasterised into a RAM buffer, then pushed as one
// block, so nothing flickers and only changed areas go over SPI.

static const int SIZE = 360, CX = 180, CY = 180;

// ---------- Colours ----------
static constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3);
}
static const uint16_t C_BG = rgb(6, 8, 12), C_TRACK = rgb(34, 40, 50), C_TEXT = rgb(240, 243, 247);
static const uint16_t C_MUTED = rgb(130, 140, 155), C_ACCENT = rgb(0, 200, 255);
static const uint16_t C_WARN = rgb(255, 176, 32), C_BAD = rgb(255, 77, 79), C_GOOD = rgb(61, 220, 132);

static uint16_t blend(uint16_t bg, uint16_t fg, float a) {
  if (a >= 1) return fg;
  int r0 = bg >> 11, g0 = (bg >> 5) & 63, b0 = bg & 31;
  int r = r0 + ((fg >> 11) - r0) * a, g = g0 + (((fg >> 5) & 63) - g0) * a, b = b0 + ((fg & 31) - b0) * a;
  return (r << 11) | (g << 5) | b;
}

static inline float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

// ---------- Drawing target ----------
static UiPush pushFn = nullptr;
static uint16_t *scratch = nullptr;
static const int SCRATCH_PIXELS = 200 * 100;

struct Region {
  int x, y, w, h;
};

static void regionClear(const Region &r, uint16_t c = C_BG) {
  for (int i = 0; i < r.w * r.h; i++) scratch[i] = c;
}
static void regionPush(const Region &r) { pushFn(r.x, r.y, r.w, r.h, scratch); }

// Round-capped line, coordinates are screen pixels.
static void capsule(const Region &r, float x0, float y0, float x1, float y1, float thick, uint16_t c) {
  float rad = thick / 2, pad = rad + 1;
  int xa = floorf(fminf(x0, x1) - pad), xb = ceilf(fmaxf(x0, x1) + pad);
  int ya = floorf(fminf(y0, y1) - pad), yb = ceilf(fmaxf(y0, y1) + pad);
  if (xa < r.x) xa = r.x;
  if (ya < r.y) ya = r.y;
  if (xb >= r.x + r.w) xb = r.x + r.w - 1;
  if (yb >= r.y + r.h) yb = r.y + r.h - 1;
  float dx = x1 - x0, dy = y1 - y0, len2 = dx * dx + dy * dy;
  for (int y = ya; y <= yb; y++) {
    uint16_t *row = scratch + (y - r.y) * r.w;
    for (int x = xa; x <= xb; x++) {
      float px = x - x0, py = y - y0;
      float t = len2 > 0 ? clamp01((px * dx + py * dy) / len2) : 0;
      float ex = px - t * dx, ey = py - t * dy;
      float a = clamp01(rad + 0.5f - sqrtf(ex * ex + ey * ey));
      if (a > 0) row[x - r.x] = blend(row[x - r.x], c, a);
    }
  }
}

// ---------- Stroke font on a 4x6 grid ----------
// Each glyph is a list of "xy" points joined by lines; '|' lifts the pen.
static const char *glyph(char c) {
  switch (c) {
    case '0': case 'O': return "00 40 46 06 00";
    case '1': case 'I': return "00 06";
    case '2': return "00 40 43 03 06 46";
    case '3': return "00 40 46 06|03 43";
    case '4': return "00 03 43|40 46";
    case '5': return "40 00 03 43 46 06";
    case '6': return "40 00 06 46 43 03";
    case '7': return "00 40 46";
    case '8': return "00 40 46 06 00|03 43";
    case '9': return "43 03 00 40 46 06";
    case 'A': return "06 00 40 46|03 43";
    case 'C': return "40 00 06 46";
    case 'D': return "00 30 41 45 36 06 00";
    case 'E': return "40 00 06 46|03 33";
    case 'G': return "40 00 06 46 43 23";
    case 'H': return "00 06|40 46|03 43";
    case 'K': return "00 06|40 03 46";
    case 'L': return "00 06 46";
    case 'M': return "06 00 23 40 46";
    case 'N': return "06 00 46 40";
    case 'P': return "06 00 40 43 03";
    case 'R': return "06 00 40 43 03|23 46";
    case 'T': return "00 40|20 26";
    case 'U': return "00 06 46 40";
    case 'V': return "00 26 40";
    case 'Y': return "00 23 40|23 26";
    case '-': return "13 33";
    case '/': return "06 40";
    case '.': return "06 06";
    case '^': return "00 20 22 02 00";  // degree sign
    default: return "";
  }
}

static float advance(char c, float s) {
  if (c == '.' || c == '1' || c == 'I') return 1.6f * s;
  if (c == '^') return 3.6f * s;
  return 5.6f * s;
}

static float textWidth(const char *t, float s) {
  float w = 0;
  for (const char *p = t; *p; p++) w += advance(*p, s);
  return w > 0 ? w - 1.6f * s : 0;  // no trailing gap
}

// (x, y) = top-left of the text; h = cap height in pixels.
static void text(const Region &r, const char *t, float x, float y, float h, float thick, uint16_t c) {
  float s = h / 6;
  for (; *t; t++) {
    float gs = *t == '^' ? s * 0.5f : s;  // degree sign is small
    float px = 0, py = 0;
    bool pen = false;
    for (const char *g = glyph(*t); *g;) {
      if (*g == '|') { pen = false; g++; continue; }
      if (*g == ' ') { g++; continue; }
      float nx = x + (g[0] - '0') * gs, ny = y + (g[1] - '0') * gs;
      if (pen) capsule(r, px, py, nx, ny, thick, c);
      else if (g[2] == 0 || g[2] == '|') capsule(r, nx, ny, nx, ny, thick, c);
      px = nx;
      py = ny;
      pen = true;
      g += 2;
    }
    x += advance(*t, s);
  }
}

static void textCentered(const Region &r, const char *t, float cx, float y, float h, float thick, uint16_t c) {
  text(r, t, cx - textWidth(t, h / 6) / 2, y, h, thick, c);
}

// ---------- Arcs ----------
// Angles in degrees, clockwise from +x (screen coordinates). The sweep leaves a gap at the bottom.
static const float SWEEP_START = 135, SWEEP = 270;
static const int RPM_MAX = 10000;

static const int RPM_SEGS = 54;
static const float RPM_RO = 176, RPM_RI = 150;
static const int TPS_SEGS = 45;
static const float TPS_RO = 113, TPS_RI = 109;
static const int TPS_FULL = 30;  // throttle value that fills the arc (largest seen on the stand: 26)

// One anti-aliased ring segment, pushed straight to the display.
static void drawArcSeg(float a0, float a1, float ri, float ro, uint16_t c) {
  float rm = (ri + ro) / 2, hw = (ro - ri) / 2;
  float xs[4], ys[4];
  float rad0 = a0 * M_PI / 180, rad1 = a1 * M_PI / 180;
  xs[0] = CX + ri * cosf(rad0); ys[0] = CY + ri * sinf(rad0);
  xs[1] = CX + ro * cosf(rad0); ys[1] = CY + ro * sinf(rad0);
  xs[2] = CX + ri * cosf(rad1); ys[2] = CY + ri * sinf(rad1);
  xs[3] = CX + ro * cosf(rad1); ys[3] = CY + ro * sinf(rad1);
  float xa = xs[0], xb = xs[0], ya = ys[0], yb = ys[0];
  for (int i = 1; i < 4; i++) {
    xa = fminf(xa, xs[i]); xb = fmaxf(xb, xs[i]);
    ya = fminf(ya, ys[i]); yb = fmaxf(yb, ys[i]);
  }
  // A segment that crosses an axis bulges past its corners.
  for (int k = -1; k <= 4; k++) {
    float q = k * 90 + 0.0f;
    if ((q >= a0 && q <= a1) || (q + 360 >= a0 && q + 360 <= a1)) {
      float ax = CX + ro * cosf(q * M_PI / 180), ay = CY + ro * sinf(q * M_PI / 180);
      xa = fminf(xa, ax); xb = fmaxf(xb, ax);
      ya = fminf(ya, ay); yb = fmaxf(yb, ay);
    }
  }
  Region r = {(int)floorf(xa) - 2, (int)floorf(ya) - 2, 0, 0};
  r.w = (int)ceilf(xb) + 2 - r.x + 1;
  r.h = (int)ceilf(yb) + 2 - r.y + 1;
  if (r.w * r.h > SCRATCH_PIXELS) return;

  // Push one row at a time and only the pixels this segment covers: its bounding box overlaps
  // the neighbouring segments and the labels, which a rectangle would erase.
  for (int y = 0; y < r.h; y++) {
    int first = -1, last = -1;
    for (int x = 0; x < r.w; x++) scratch[x] = C_BG;
    for (int x = 0; x < r.w; x++) {
      float dx = r.x + x - CX, dy = r.y + y - CY;
      float rr = sqrtf(dx * dx + dy * dy);
      float cr = clamp01(hw + 0.5f - fabsf(rr - rm));
      if (cr <= 0) continue;
      float ang = atan2f(dy, dx) * 180 / M_PI;
      while (ang < a0 - 180) ang += 360;
      while (ang > a0 + 180) ang -= 360;
      float edge = fminf(ang - a0, a1 - ang) * rr * M_PI / 180;
      float a = cr * clamp01(edge + 0.5f);
      if (a <= 0) continue;
      if (first < 0) first = x;
      last = x;
      scratch[x] = blend(C_BG, c, a);
    }
    if (first < 0) continue;
    pushFn(r.x + first, r.y + y, last - first + 1, 1, scratch + first);
  }
}

static uint16_t rpmColor(int i) {
  int rpm = (i + 1) * RPM_MAX / RPM_SEGS;
  if (rpm > 8000) return C_BAD;
  if (rpm > 6500) return C_WARN;
  float k = rpm / 6500.0f;
  return rgb(0, 130 + 100 * k, 255 - 65 * k);
}

static void drawRpmSeg(int i, bool lit) {
  float step = SWEEP / RPM_SEGS;
  float a0 = SWEEP_START + i * step;
  drawArcSeg(a0, a0 + step * 0.72f, RPM_RI, RPM_RO, lit ? rpmColor(i) : C_TRACK);
}

static void drawTpsSeg(int i, bool lit) {
  float step = SWEEP / TPS_SEGS;
  float a0 = SWEEP_START + i * step;
  drawArcSeg(a0, a0 + step * 0.8f, TPS_RI, TPS_RO, lit ? C_ACCENT : C_TRACK);
}

// ---------- Static background ----------
bool uiInit(UiPush push) {
  pushFn = push;
  scratch = (uint16_t *)malloc(SCRATCH_PIXELS * sizeof(uint16_t));
  return scratch != nullptr;
}

void uiDrawStatic() {
  Region row = {0, 0, SIZE, 1};
  regionClear(row);
  for (row.y = 0; row.y < SIZE; row.y++) regionPush(row);

  for (int i = 0; i < RPM_SEGS; i++) drawRpmSeg(i, false);
  for (int i = 0; i < TPS_SEGS; i++) drawTpsSeg(i, false);

  // 0..10 (x1000 rpm) just inside the ring.
  for (int k = 0; k <= 10; k += 2) {
    float a = (SWEEP_START + SWEEP * k / 10) * M_PI / 180;
    float x = CX + 131 * cosf(a), y = CY + 131 * sinf(a);
    Region r = {(int)x - 18, (int)y - 11, 36, 22};
    regionClear(r);
    char label[4];
    snprintf(label, sizeof(label), "%d", k);
    textCentered(r, label, x, y - 7, 14, 2.2f, k >= 8 ? C_BAD : C_MUTED);
    regionPush(r);
  }

  Region unit = {150, 206, 60, 18};
  regionClear(unit);
  textCentered(unit, "KM/H", CX, 208, 12, 2, C_MUTED);
  regionPush(unit);
}

// ---------- Dynamic parts ----------
static int litRpm = 0, litTps = 0;
static int lastKmh = -2, lastRpmText = -2, lastEct = -999, lastBatt10 = -1;
static uint16_t lastEctColor = 0, lastBattColor = 0;
static int lastBadge = -1;
static char lastMsg[24] = "\x01";

static void updateSpeed(const UiState &s) {
  int kmh = s.valid ? s.kmh : -1;
  const char *msg = s.valid || !s.msg ? "" : s.msg;
  if (kmh == lastKmh && strcmp(msg, lastMsg) == 0) return;
  lastKmh = kmh;
  snprintf(lastMsg, sizeof(lastMsg), "%s", msg);

  Region r = {94, 116, 172, 84};  // stays inside the throttle arc
  regionClear(r);
  if (kmh >= 0) {
    char t[6];
    snprintf(t, sizeof(t), "%d", kmh);
    textCentered(r, t, CX, 120, 72, 11, C_TEXT);
  } else {
    textCentered(r, "--", CX, 124, 30, 7, C_MUTED);
    if (*msg) textCentered(r, msg, CX, 168, 14, 2.4f, C_WARN);
  }
  regionPush(r);
}

static void updateRpmText(const UiState &s) {
  int shown = s.valid ? (s.rpm / 10) * 10 : -1;
  if (shown == lastRpmText) return;
  lastRpmText = shown;

  Region r = {105, 228, 150, 30};
  regionClear(r);
  char t[8];
  if (shown >= 0) snprintf(t, sizeof(t), "%d", shown);
  else snprintf(t, sizeof(t), "----");
  float s1 = 20.0f / 6, s2 = 11.0f / 6, gap = 8;
  float w = textWidth(t, s1) + gap + textWidth("RPM", s2);
  float x = CX - w / 2;
  uint16_t c = !s.valid ? C_MUTED : s.rpm > 8000 ? C_BAD : s.rpm > 6500 ? C_WARN : C_TEXT;
  text(r, t, x, 233, 20, 3.4f, c);
  text(r, "RPM", x + textWidth(t, s1) + gap, 242, 11, 1.9f, C_MUTED);
  regionPush(r);
}

static void updateBottom(const UiState &s) {
  int ect = s.valid ? s.ect : -999;
  uint16_t ectColor = !s.valid ? C_MUTED : s.ect > 105 ? C_BAD : s.ect > 98 ? C_WARN : C_TEXT;
  if (ect != lastEct || ectColor != lastEctColor) {
    lastEct = ect;
    lastEctColor = ectColor;
    Region r = {102, 266, 76, 26};
    regionClear(r);
    char t[8];
    if (s.valid) snprintf(t, sizeof(t), "%d^C", s.ect);
    else snprintf(t, sizeof(t), "--^C");
    textCentered(r, t, 140, 271, 15, 2.6f, ectColor);
    regionPush(r);
  }

  int batt10 = s.valid ? (int)(s.batt * 10 + 0.5f) : 0;
  bool lowCharge = s.rpm > 1000 && s.batt < 13.0f;
  uint16_t battColor = !s.valid ? C_MUTED : (s.batt > 15.0f || s.batt < 11.8f) ? C_BAD : lowCharge ? C_WARN : C_TEXT;
  if (batt10 != lastBatt10 || battColor != lastBattColor) {
    lastBatt10 = batt10;
    lastBattColor = battColor;
    Region r = {182, 266, 76, 26};
    regionClear(r);
    char t[10];
    if (s.valid) snprintf(t, sizeof(t), "%d.%dV", batt10 / 10, batt10 % 10);
    else snprintf(t, sizeof(t), "--V");
    textCentered(r, t, 220, 271, 15, 2.6f, battColor);
    regionPush(r);
  }
}

static void updateBadge(UiBadge b) {
  if ((int)b == lastBadge) return;
  lastBadge = b;
  const char *t = b == BADGE_LIVE ? "LIVE" : b == BADGE_ECU ? "ECU" : "DEMO";
  uint16_t c = b == BADGE_LIVE ? C_GOOD : b == BADGE_ECU ? C_BAD : C_WARN;
  Region r = {140, 80, 80, 20};
  regionClear(r);
  float tw = textWidth(t, 11.0f / 6), x = CX - (tw + 12) / 2;
  capsule(r, x + 3, 90, x + 3, 90, 7, c);
  text(r, t, x + 12, 85, 11, 1.9f, c);
  regionPush(r);
}

void uiUpdate(const UiState &s, float shownRpm) {
  int rpmTarget = (int)(shownRpm * RPM_SEGS / RPM_MAX + 0.5f);
  if (rpmTarget < 0) rpmTarget = 0;
  if (rpmTarget > RPM_SEGS) rpmTarget = RPM_SEGS;
  while (litRpm < rpmTarget) drawRpmSeg(litRpm++, true);
  while (litRpm > rpmTarget) drawRpmSeg(--litRpm, false);

  int tpsTarget = s.valid ? s.tps * TPS_SEGS / TPS_FULL : 0;
  if (tpsTarget > TPS_SEGS) tpsTarget = TPS_SEGS;
  while (litTps < tpsTarget) drawTpsSeg(litTps++, true);
  while (litTps > tpsTarget) drawTpsSeg(--litTps, false);

  updateBadge(s.badge);
  updateSpeed(s);
  updateRpmText(s);
  updateBottom(s);
}
