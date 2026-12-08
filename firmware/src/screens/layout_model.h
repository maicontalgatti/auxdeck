// Layout declarativo de tela (JSON -> widgets). C++ puro + ArduinoJson.
// Especificação: docs/layout.md. Validação espelhada em desktop/layout_editor/model.py.
#pragma once
#include <stddef.h>
#include <stdint.h>

#include <ArduinoJson.h>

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
  W_VALUE,  // valor formatado: prefixo + número/tempo/delta/marcha/relógio + unidade
  W__COUNT
};

enum Align : uint8_t { A_LEFT = 0, A_CENTER, A_RIGHT };

// Painel de customização (igual ao Studio do ShiftLight): regras de cor, visibilidade e parâmetros.
enum CondOp : uint8_t { OP_LT = 0, OP_LE, OP_GT, OP_GE, OP_EQ, OP_NE, OP_AVAIL, OP_UNAVAIL };
enum ValueMode : uint8_t { VM_ABS = 0, VM_PCT_RPM_MAX, VM_PCT_RPM_SHIFT };
enum Shape : uint8_t { SH_RECT = 0, SH_ROUND, SH_CIRCLE, SH_DEFAULT = 0xFF };
enum ValueFmt : uint8_t { VF_NUMBER = 0, VF_LAPTIME, VF_DELTA, VF_GEAR, VF_CLOCK };
enum Direction : uint8_t { D_LTR = 0, D_RTL, D_BTT, D_TTB, D_CENTER };
enum GaugeStyle : uint8_t { GS_ARC = 0, GS_NEEDLE, GS_SEGMENTS };
enum ShiftMode : uint8_t { SM_LEGACY = 0, SM_AUTO, SM_MANUAL };  // legacy: bind + low/warn
enum RuleFlags : uint8_t { RF_COLOR = 1, RF_BG = 2 };

#define MAX_CONDS 40      // condições (regras + visibilidade) e chaves de "máximo vem de"
#define MAX_RULES 32
#define MAX_SEGCOLORS 64  // cores individuais dos segmentos (soma de todas as luzes de troca)
#define NO_REF 0xFF

struct Cond {
  char key[MAX_KEY_LEN];
  uint8_t op;
  uint8_t mode;
  float value;
};

struct Rule {
  uint8_t cond;   // índice em Layout::conds
  uint8_t flags;  // RF_*
  uint8_t hz;     // piscar (0 = não)
  uint32_t color;
  uint32_t bg;
};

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
  // aparência
  uint8_t border;     // px
  uint8_t shape;      // Shape (rect / luz de troca)
  uint32_t borderColor;
  // dados
  float minv;
  float mul;          // multiplicador (conversão de unidade)
  uint8_t maxRef;     // "máximo vem de": índice da chave em Layout::conds, NO_REF = usa maxv
  uint8_t fmt, dec;   // value
  char unit[12];
  // parâmetros
  uint8_t dir, segs, gap, style, thick, ticks;
  uint8_t mode, startPct, fbPct, hz;
  int16_t a0, sweep;  // graus; 0 = para cima, sentido horário (como no ShiftLight)
  uint16_t rpm0, rpm1;
  uint32_t needle;
  // regras
  uint8_t ruleStart, ruleCount, visStart, visCount, colStart, colCount;
};

struct Layout {
  char screen[16];
  uint32_t bg;
  uint8_t count;
  uint8_t rot;          // rotação do display (1 = paisagem)
  int16_t width, height;
  uint8_t nConds, nRules, nCols;
  Widget widgets[MAX_WIDGETS];
  Cond conds[MAX_CONDS];
  Rule rules[MAX_RULES];
  uint32_t cols[MAX_SEGCOLORS];
};

// Converte JSON em Layout validando tudo. Em erro, devolve false e preenche `err`.
bool parseLayout(const char* json, size_t len, Layout& out, char* err, size_t errCap);
// Mesmo que parseLayout, sobre um objeto já lido (evita um segundo documento JSON na RAM).
// `len` = tamanho do JSON serializado (limite MAX_LAYOUT_BYTES).
bool parseLayoutObj(JsonObjectConst root, size_t len, Layout& out, char* err, size_t errCap);

const char* widgetTypeName(uint8_t t);

// Formata como o ShiftLight: number (decimais), laptime ms -> m:ss.ddd, delta ms -> ±s.ddd,
// gear (R/N/1..), clock ms -> h:mm:ss. Ponto decimal '.'.
int formatValue(char* out, int cap, uint8_t fmt, float v, int dec);
int unavailableText(char* out, int cap, uint8_t fmt, int dec);

// Luz de troca: quantos segmentos acesos e se está no ponto de troca.
struct ShiftInput {
  bool hasRpm, hasShift, hasMax, hasRevPct;
  float rpm, rpmShift, rpmMax, revPct;
};
struct ShiftResult {
  uint8_t lit;
  bool atShift;
  bool available;
};
ShiftResult shiftCompute(const Widget& w, const ShiftInput& in);
bool shiftSegmentOn(uint8_t i, uint8_t n, uint8_t lit, uint8_t dir);
inline bool blinkOn(uint32_t nowMs, uint8_t hz) { return hz == 0 || ((nowMs * hz * 2 / 1000) & 1) == 0; }
bool parseColor(const char* s, uint32_t* out);

// Expande "{chave}" usando `resolve` (que devolve nullptr para ausente -> "--").
typedef const char* (*ResolveFn)(const char* key, void* ctx);
size_t expandTemplate(const char* tpl, ResolveFn resolve, void* ctx, char* out, size_t cap);

// Telas conhecidas (modos). A ordem define o ciclo pelo botão BOOT.
enum ScreenId : uint8_t { S_SPOTIFY = 0, S_HARDWARE, S_CLOCK, S_AMBIENT, S_TELEMETRY, S__COUNT };
const char* screenName(uint8_t s);
int screenFromName(const char* name);  // -1 se desconhecida
