// Air Blade 125 round gauge: 2.1" 360x360 GC9B72 display on ESP32-WROVER-E.
//
// Receives DashPacket over ESP-NOW from the K-Line reader. When no packet arrives
// for a few seconds it runs a demo ride so the screen can be checked on the bench.
//
// Serial commands (115200 baud):
//   d  toggle forced demo mode

#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include <Arduino_GC9B72.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include "dash_packet.h"
#include "ui.h"

#ifndef ESPNOW_CHANNEL
#define ESPNOW_CHANNEL 1
#endif

Arduino_DataBus *bus = new Arduino_ESP32SPI(TFT_DC, TFT_CS, TFT_SCLK, TFT_MOSI, GFX_NOT_DEFINED);
Arduino_GFX *gfx = new Arduino_GC9B72(bus, TFT_RST, 0 /*rotation*/, false /*IPS*/, 360, 360);

static void pushToDisplay(int x, int y, int w, int h, const uint16_t *pixels) {
  gfx->draw16bitRGBBitmap(x, y, (uint16_t *)pixels, w, h);
}

// ---------- ESP-NOW ----------
static portMUX_TYPE rxMux = portMUX_INITIALIZER_UNLOCKED;
static DashPacket rxPacket;
static volatile uint32_t rxMillis = 0;
static volatile uint32_t rxCount = 0;
static bool forceDemo = false;

static void onEspNowRecv(const uint8_t *, const uint8_t *data, int len) {
  if (len != sizeof(DashPacket)) return;
  const DashPacket *p = (const DashPacket *)data;
  if (p->magic != DASH_MAGIC || p->version != DASH_VERSION) return;
  portENTER_CRITICAL(&rxMux);
  rxPacket = *p;
  rxMillis = millis();
  rxCount++;
  portEXIT_CRITICAL(&rxMux);
}

static void initEspNow() {
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_promiscuous(true);
  esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE);
  esp_wifi_set_promiscuous(false);
  if (esp_now_init() != ESP_OK) {
    Serial.println("ESP-NOW init failed");
    return;
  }
  esp_now_register_recv_cb(onEspNowRecv);
  Serial.printf("ESP-NOW listening on channel %d, MAC %s\n", ESPNOW_CHANNEL, WiFi.macAddress().c_str());
}

// Demo ride: idle -> accelerate -> cruise -> brake -> idle, 20 s loop.
static UiState demoState(uint32_t ms) {
  float t = (ms % 20000) / 1000.0f;
  float rpm, kmh, tps;
  if (t < 3) {
    rpm = 1550 + 40 * sinf(t * 7); kmh = 0; tps = 0;
  } else if (t < 8) {
    float k = (t - 3) / 5;
    rpm = 1600 + 5800 * sqrtf(k); kmh = 62 * k; tps = 20 + 10 * k;
  } else if (t < 13) {
    rpm = 5300 + 120 * sinf(t * 3); kmh = 58 + 2 * sinf(t); tps = 12;
  } else if (t < 17) {
    float k = (t - 13) / 4;
    rpm = 5300 - 3700 * k; kmh = 58 * (1 - k); tps = 0;
  } else {
    rpm = 1550 + 40 * sinf(t * 7); kmh = 0; tps = 0;
  }
  UiState s = {};
  s.valid = true;
  s.rpm = (uint16_t)rpm;
  s.kmh = (uint8_t)(kmh + 0.5f);
  s.tps = (uint8_t)tps;
  s.ect = min<int>(88, 30 + ms / 1500);  // warms up over the first ~90 s
  s.batt = 14.4f + 0.1f * sinf(t);
  s.badge = BADGE_DEMO;
  return s;
}

static UiState liveState(const DashPacket &p, uint32_t ageMs) {
  UiState s = {};
  s.valid = p.status == DASH_OK && ageMs < 1500;
  s.rpm = p.rpm;
  s.kmh = p.kmh;
  s.tps = p.tps;
  s.ect = p.ect;
  s.batt = p.battMv / 1000.0f;
  s.badge = s.valid ? BADGE_LIVE : BADGE_ECU;
  switch (p.status) {
    case DASH_NO_ECHO: s.msg = "NO K-LINE"; break;
    case DASH_INIT_FAIL: s.msg = "ECU NO REPLY"; break;
    case DASH_LOST: s.msg = "RECONNECTING"; break;
    default: s.msg = "CONNECTING"; break;
  }
  return s;
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.printf("\n=== AB125 round gauge: SPI %d Hz ===\n", TFT_SPI_HZ);

  pinMode(TFT_BL, OUTPUT);
  digitalWrite(TFT_BL, HIGH);

  if (!gfx->begin(TFT_SPI_HZ)) Serial.println("gfx->begin() failed");
  if (!uiInit(pushToDisplay)) Serial.println("Not enough RAM for the drawing buffer");

  uint32_t t = millis();
  uiDrawStatic();
  Serial.printf("Static screen drawn in %lu ms\n", (unsigned long)(millis() - t));

  initEspNow();
}

void loop() {
  while (Serial.available()) {
    if (Serial.read() == 'd') {
      forceDemo = !forceDemo;
      Serial.printf("forceDemo=%d\n", forceDemo);
    }
  }

  uint32_t now = millis();
  DashPacket p;
  uint32_t rxAt, count;
  portENTER_CRITICAL(&rxMux);
  p = rxPacket;
  rxAt = rxMillis;
  count = rxCount;
  portEXIT_CRITICAL(&rxMux);

  bool haveLink = count > 0 && now - rxAt < 3000 && !forceDemo;
  UiState s = haveLink ? liveState(p, now - rxAt) : demoState(now);

  // Ease the gauge towards the target so it sweeps smoothly between packets.
  static float shownRpm = 0;
  shownRpm += ((s.valid ? s.rpm : 0) - shownRpm) * 0.35f;

  uiUpdate(s, shownRpm);

  static uint32_t frames = 0, lastReport = 0;
  frames++;
  if (now - lastReport >= 5000) {
    Serial.printf("%.1f fps, packets=%lu, %s, rpm=%u km/h=%u\n", frames * 1000.0f / (now - lastReport),
                  (unsigned long)count, haveLink ? "LIVE" : "DEMO", s.rpm, s.kmh);
    frames = 0;
    lastReport = now;
  }
  delay(16);
}
