// Layout declarativo de tela (JSON -> widgets). C++ puro + ArduinoJson.
// Especificação: docs/layout.md. Validação espelhada em desktop/layout_editor/model.py.
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "config.h"

enum WidgetType : uint8_t {
  W_TEXT = 0,
  W_ARTWORK,
  W_PROGRESS,
  W_BAR,
  W_RECT,
  W_LINK,
  W_PLAY,
  W_EQ,
  W_PULSE,
  W_TILE,   // quadro de sensor: rótulo + valor + alarme (estilo painel de injeção)
  W_GAUGE,  // arco de 270° com texto no centro
  W_SHIFT,  // luz de troca em LEDs (verde/amarelo/vermelho, pisca no corte)
  W__COUNT
};

enum Align : uint8_t { A_LEFT = 0, A_CENTER, A_RIGHT };

struct Widget {
  char id[16];
  uint8_t type;
  int16_t x, y, w, h;
  uint8_t font;       // 1..6
  uint8_t align;
  uint8_t radius;
  bool scroll;
  bool visible;
  bool hasBg;
  bool hasColor2;
  bool hasLow;
  uint8_t n;          // nº de segmentos (shift)
  uint32_t color;     // RGB888
  uint32_t color2;
  uint32_t bg;
  float maxv;
  float warn;
  float low;          // alarme abaixo deste valor (tile)
  char bind[MAX_KEY_LEN];
  char text[MAX_TEXT_LEN];
  char placeholder[MAX_TEXT_LEN];
  char label[MAX_KEY_LEN];  // rótulo (tile/gauge)
};

struct Layout {
  char screen[16];
  uint32_t bg;
  uint8_t count;
  Widget widgets[MAX_WIDGETS];
};

// Converte JSON em Layout validando tudo. Em erro, devolve false e preenche `err`.
bool parseLayout(const char* json, size_t len, Layout& out, char* err, size_t errCap);

const char* widgetTypeName(uint8_t t);
bool parseColor(const char* s, uint32_t* out);

// Expande "{chave}" usando `resolve` (que devolve nullptr para ausente -> "--").
typedef const char* (*ResolveFn)(const char* key, void* ctx);
size_t expandTemplate(const char* tpl, ResolveFn resolve, void* ctx, char* out, size_t cap);

// Telas conhecidas (modos). A ordem define o ciclo pelo botão BOOT.
enum ScreenId : uint8_t { S_SPOTIFY = 0, S_HARDWARE, S_CLOCK, S_AMBIENT, S_TELEMETRY, S__COUNT };
const char* screenName(uint8_t s);
int screenFromName(const char* name);  // -1 se desconhecida
