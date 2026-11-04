// Renders the gauge on a PC so the layout can be checked without the display.
//   clang++ -std=c++17 -O2 tools/preview.cpp src/ui.cpp -o /tmp/preview && /tmp/preview <outdir>
// Writes one binary PPM per state (P6, 360x360). Each state starts from a clean screen.

#include <stdio.h>
#include <string>

#include "../src/ui.h"

static uint16_t screen[360][360];

static void push(int x, int y, int w, int h, const uint16_t *p) {
  for (int j = 0; j < h; j++)
    for (int i = 0; i < w; i++)
      if (x + i >= 0 && x + i < 360 && y + j >= 0 && y + j < 360) screen[y + j][x + i] = p[j * w + i];
}

static void save(const std::string &path) {
  FILE *f = fopen(path.c_str(), "wb");
  fprintf(f, "P6\n360 360\n255\n");
  for (int y = 0; y < 360; y++)
    for (int x = 0; x < 360; x++) {
      // Black outside the round glass, as on the real panel.
      int dx = x - 180, dy = y - 180;
      uint16_t c = dx * dx + dy * dy > 180 * 180 ? 0 : screen[y][x];
      unsigned char rgb[3] = {(unsigned char)((c >> 11) << 3), (unsigned char)(((c >> 5) & 63) << 2), (unsigned char)((c & 31) << 3)};
      fwrite(rgb, 1, 3, f);
    }
  fclose(f);
}

int main(int argc, char **argv) {
  std::string dir = argc > 1 ? argv[1] : ".";
  uiInit(push);
  uiDrawStatic();

  struct { const char *name; UiState s; } states[] = {
      {"idle", {true, 1620, 0, 0, 63, 14.5f, BADGE_LIVE, nullptr}},
      {"ride", {true, 5300, 58, 12, 88, 14.4f, BADGE_LIVE, nullptr}},
      {"redline", {true, 8700, 112, 28, 101, 12.4f, BADGE_DEMO, nullptr}},
      {"noecu", {false, 0, 0, 0, 0, 0, BADGE_ECU, "ECU NO REPLY"}},
  };
  for (auto &st : states) {
    uiUpdate(st.s, st.s.rpm);
    save(dir + "/" + st.name + ".ppm");
  }
  return 0;
}
