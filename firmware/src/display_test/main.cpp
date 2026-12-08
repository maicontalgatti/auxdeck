// Firmware de validação do display (Fase 1) — não usa Bluetooth.
// Grave com: pio run -e display_test -t upload && pio device monitor
// Mostra: ID do controlador, barras de cor, bordas de 1 px (resolução), texto
// nos 4 cantos (orientação), benchmark SPI e memória livre. Tecla 'n' no monitor
// avança; 'f' alterna 40/27/20 MHz.
#include <Arduino.h>

#include "lgfx_config.h"

static LGFX* lcd = nullptr;
static const uint32_t kFreqs[] = {40000000, 27000000, 20000000};
static int freqIdx = 0;

static void waitKey(uint32_t ms) {
  uint32_t t0 = millis();
  while (millis() - t0 < ms) {
    if (Serial.available()) {
      int c = Serial.read();
      if (c == 'f') {
        freqIdx = (freqIdx + 1) % 3;
        delete lcd;
        lcd = new LGFX(kFreqs[freqIdx]);
        lcd->init();
        lcd->setBrightness(255);
        lcd->setRotation(1);
        Serial.printf("[spi] escrita = %lu Hz\n", (unsigned long)kFreqs[freqIdx]);
      }
      return;
    }
    delay(10);
  }
}

static void testId() {
  lcd->startWrite();
  uint32_t id4 = lcd->getPanel()->readCommand(0xD3, 1, 3);
  lcd->endWrite();
  uint8_t b1 = (id4 >> 8) & 0xFF, b2 = (id4 >> 16) & 0xFF;
  Serial.printf("[id] RDID4(0xD3) = %06lX -> %s\n", (unsigned long)id4,
                (b1 == 0x93 && b2 == 0x41) ? "ILI9341 confirmado"
                : (id4 == 0 || id4 == 0xFFFFFF) ? "sem leitura pelo MISO (nao impede o uso)"
                                                : "ID inesperado");
}

static void testColors() {
  const uint16_t cols[] = {TFT_RED, TFT_GREEN, TFT_BLUE, TFT_WHITE, TFT_BLACK};
  const char* names[] = {"VERM", "VERDE", "AZUL", "BRANCO", "PRETO"};
  int w = lcd->width() / 5;
  for (int i = 0; i < 5; i++) lcd->fillRect(i * w, 0, w, lcd->height(), cols[i]);
  lcd->setFont(&fonts::Font2);
  lcd->setTextDatum(middle_center);
  for (int i = 0; i < 5; i++) {
    lcd->setTextColor(i == 3 ? TFT_BLACK : TFT_WHITE);
    lcd->drawString(names[i], i * w + w / 2, lcd->height() / 2);
  }
  Serial.println("[cores] esquerda->direita: VERMELHO, VERDE, AZUL, BRANCO, PRETO");
}

static void testGeometry() {
  lcd->fillScreen(TFT_BLACK);
  int W = lcd->width(), H = lcd->height();
  lcd->drawRect(0, 0, W, H, TFT_WHITE);
  lcd->drawRect(2, 2, W - 4, H - 4, TFT_DARKGREY);
  lcd->setFont(&fonts::Font2);
  lcd->setTextColor(TFT_YELLOW);
  lcd->setTextDatum(top_left);
  lcd->drawString("TOPO-ESQ", 6, 6);
  lcd->setTextDatum(top_right);
  lcd->drawString("TOPO-DIR", W - 6, 6);
  lcd->setTextDatum(bottom_left);
  lcd->drawString("BAIXO-ESQ", 6, H - 6);
  lcd->setTextDatum(bottom_right);
  lcd->drawString("BAIXO-DIR", W - 6, H - 6);
  lcd->setTextDatum(middle_center);
  lcd->setTextColor(TFT_GREEN);
  lcd->setFont(&fonts::Font4);
  char s[32];
  snprintf(s, sizeof(s), "%d x %d", W, H);
  lcd->drawString(s, W / 2, H / 2);
  Serial.printf("[geom] %dx%d; borda de 1px deve aparecer nos 4 lados\n", W, H);
}

static void benchmark() {
  uint32_t t0 = micros();
  lcd->fillScreen(TFT_NAVY);
  uint32_t tFill = micros() - t0;
  static uint16_t line[320 * 24];
  for (int i = 0; i < 320 * 24; i++) line[i] = (uint16_t)(i * 37);
  t0 = micros();
  lcd->pushImage(0, 0, 320, 24, line);
  uint32_t tPush = micros() - t0;
  Serial.printf("[bench] fill 320x240 = %.1f ms ; pushImage 320x24 = %.1f ms\n", tFill / 1000.0, tPush / 1000.0);
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== display_test (ESP32 Desktop Companion) ===");
  Serial.printf("[pinos] CS=%d DC=%d RST=%d BL=%d MOSI=%d SCK=%d MISO=%d\n", PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST, PIN_TFT_BL,
                PIN_TFT_MOSI, PIN_TFT_SCLK, PIN_TFT_MISO);
  lcd = new LGFX();
  lcd->init();
  lcd->setBrightness(255);
  lcd->setRotation(1);
  Serial.printf("[mem] heap livre %u B, maior bloco %u B, PSRAM %u B\n", ESP.getFreeHeap(), ESP.getMaxAllocHeap(),
                ESP.getPsramSize());
}

void loop() {
  testId();
  testColors();
  waitKey(4000);
  testGeometry();
  waitKey(4000);
  benchmark();
  waitKey(2000);
}
