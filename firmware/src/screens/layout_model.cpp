#include "layout_model.h"

#include <ArduinoJson.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

#include "datastore.h"

static const char* const kTypeNames[W__COUNT] = {"text", "artwork", "progress", "bar",
                                                  "rect", "link",    "play",     "eq",
                                                  "pulse", "tile",    "gauge",    "shift",
                                                  "value"};
static const char* const kScreenNames[S__COUNT] = {"spotify", "hardware", "clock", "ambient",
                                                   "telemetry"};

const char* widgetTypeName(uint8_t t) { return t < W__COUNT ? kTypeNames[t] : "?"; }
const char* screenName(uint8_t s) { return s < S__COUNT ? kScreenNames[s] : "?"; }

int screenFromName(const char* name) {
  if (!name) return -1;
  for (int i = 0; i < S__COUNT; i++)
    if (strcmp(name, kScreenNames[i]) == 0) return i;
  return -1;
}

static int hexv(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

bool parseColor(const char* s, uint32_t* out) {
  if (!s || s[0] != '#' || strlen(s) != 7) return false;
  uint32_t v = 0;
  for (int i = 1; i < 7; i++) {
    int h = hexv(s[i]);
    if (h < 0) return false;
    v = (v << 4) | (uint32_t)h;
  }
  *out = v;
  return true;
}

#define FAIL(...)                          \
  do {                                     \
    snprintf(err, errCap, __VA_ARGS__);    \
    return false;                          \
  } while (0)

static bool getStr(JsonObjectConst o, const char* k, char* dst, size_t cap, char* err, size_t errCap,
                   const char* wid) {
  JsonVariantConst v = o[k];
  if (v.isNull()) {
    dst[0] = 0;
    return true;
  }
  if (!v.is<const char*>()) FAIL("%s: '%s' deve ser texto", wid, k);
  const char* s = v.as<const char*>();
  if (strlen(s) >= cap) FAIL("%s: '%s' excede %u bytes", wid, k, (unsigned)(cap - 1));
  strcpy(dst, s);
  return true;
}

static bool getInt(JsonObjectConst o, const char* k, int lo, int hi, int def, int* dst, char* err,
                   size_t errCap, const char* wid) {
  JsonVariantConst v = o[k];
  if (v.isNull()) {
    *dst = def;
    return true;
  }
  if (!v.is<int>()) FAIL("%s: '%s' deve ser inteiro", wid, k);
  int n = v.as<int>();
  if (n < lo || n > hi) FAIL("%s: '%s'=%d fora de [%d,%d]", wid, k, n, lo, hi);
  *dst = n;
  return true;
}

static bool getColor(JsonObjectConst o, const char* k, uint32_t def, uint32_t* dst, bool* present,
                     char* err, size_t errCap, const char* wid) {
  JsonVariantConst v = o[k];
  if (present) *present = !v.isNull();
  if (v.isNull()) {
    *dst = def;
    return true;
  }
  if (!v.is<const char*>() || !parseColor(v.as<const char*>(), dst))
    FAIL("%s: cor '%s' inválida (use #RRGGBB)", wid, k);
  return true;
}

static bool getBool(JsonObjectConst o, const char* k, bool def, bool* dst, char* err, size_t errCap,
                    const char* wid) {
  JsonVariantConst v = o[k];
  if (v.isNull()) {
    *dst = def;
    return true;
  }
  if (!v.is<bool>()) FAIL("%s: '%s' deve ser true/false", wid, k);
  *dst = v.as<bool>();
  return true;
}

// índice de `s` em `names` (n itens); `def` se ausente; -1 se inválido
static int enumIdx(JsonObjectConst o, const char* k, const char* const* names, int n, int def) {
  JsonVariantConst v = o[k];
  if (v.isNull()) return def;
  if (!v.is<const char*>()) return -1;
  for (int i = 0; i < n; i++)
    if (strcmp(v.as<const char*>(), names[i]) == 0) return i;
  return -1;
}

static const char* const kOps[] = {"<", "<=", ">", ">=", "==", "!=", "available", "unavailable"};
static const char* const kModes[] = {"abs", "pct_rpm_max", "pct_rpm_shift"};
static const char* const kShapes[] = {"rect", "round", "circle"};
static const char* const kFmts[] = {"number", "laptime", "delta", "gear", "clock"};
static const char* const kDirs[] = {"ltr", "rtl", "btt", "ttb", "center"};
static const char* const kStyles[] = {"arc", "needle", "segments"};
static const char* const kShiftModes[] = {"legacy", "auto", "manual"};
static const char* const kOrients[] = {"landscape", "portrait", "landscape_flipped", "portrait_flipped"};
static const uint8_t kOrientRot[] = {1, 0, 3, 2};

static bool getNum(JsonObjectConst o, const char* k, float def, float* dst, char* err, size_t errCap,
                   const char* wid) {
  JsonVariantConst v = o[k];
  if (v.isNull()) {
    *dst = def;
    return true;
  }
  if (v.is<bool>() || !v.is<float>()) FAIL("%s: '%s' deve ser número", wid, k);
  *dst = v.as<float>();
  return true;
}

// Condição {"f": chave, "op": ..., "v": número, "m": modo} -> Layout::conds
static bool addCond(JsonObjectConst c, Layout& L, char* err, size_t errCap, const char* wid) {
  if (c.isNull()) FAIL("%s: condição deve ser objeto", wid);
  if (L.nConds >= MAX_CONDS) FAIL("muitas condições/regras (máximo %d)", MAX_CONDS);
  Cond& d = L.conds[L.nConds];
  if (!getStr(c, "f", d.key, sizeof(d.key), err, errCap, wid)) return false;
  if (!d.key[0]) FAIL("%s: condição sem dado ('f')", wid);
  int op = enumIdx(c, "op", kOps, 8, OP_GE), m = enumIdx(c, "m", kModes, 3, VM_ABS);
  if (op < 0) FAIL("%s: operador inválido", wid);
  if (m < 0) FAIL("%s: modo de valor inválido", wid);
  d.op = op;
  d.mode = m;
  if (!getNum(c, "v", 0, &d.value, err, errCap, wid)) return false;
  L.nConds++;
  return true;
}

bool parseLayout(const char* json, size_t len, Layout& out, char* err, size_t errCap) {
  if (len > MAX_LAYOUT_BYTES) FAIL("layout com %u B excede %u B", (unsigned)len, MAX_LAYOUT_BYTES);
  JsonDocument doc;
  DeserializationError e = deserializeJson(doc, json, len);
  if (e) FAIL("JSON inválido: %s", e.c_str());
  return parseLayoutObj(doc.as<JsonObjectConst>(), len, out, err, errCap);
}

bool parseLayoutObj(JsonObjectConst root, size_t len, Layout& out, char* err, size_t errCap) {
  if (len > MAX_LAYOUT_BYTES) FAIL("layout com %u B excede %u B", (unsigned)len, MAX_LAYOUT_BYTES);
  if (root.isNull()) FAIL("layout deve ser um objeto");
  if (!(root["v"] | 0) || root["v"].as<int>() != 1) FAIL("versão de layout não suportada");
  memset(&out, 0, sizeof(out));
  if (!getStr(root, "screen", out.screen, sizeof(out.screen), err, errCap, "layout")) return false;
  if (screenFromName(out.screen) < 0) FAIL("tela desconhecida: '%s'", out.screen);
  if (!getColor(root, "bg", 0x000000, &out.bg, nullptr, err, errCap, "layout")) return false;
  int orient = enumIdx(root, "orient", kOrients, 4, 0);
  if (orient < 0) FAIL("layout: orientação inválida");
  out.rot = kOrientRot[orient];
  bool portrait = orient == 1 || orient == 3;
  out.width = portrait ? SCREEN_H : SCREEN_W;
  out.height = portrait ? SCREEN_W : SCREEN_H;
  const int SW = out.width, SH = out.height;
  JsonArrayConst ws = root["widgets"].as<JsonArrayConst>();
  if (ws.isNull()) FAIL("'widgets' deve ser uma lista");
  if (ws.size() > MAX_WIDGETS) FAIL("%u widgets (máximo %d)", (unsigned)ws.size(), MAX_WIDGETS);

  for (JsonObjectConst o : ws) {
    if (o.isNull()) FAIL("widget %u não é objeto", out.count);
    Widget& w = out.widgets[out.count];
    char wid[24];
    snprintf(wid, sizeof(wid), "widget %u", out.count);
    if (!getStr(o, "id", w.id, sizeof(w.id), err, errCap, wid)) return false;
    if (w.id[0]) snprintf(wid, sizeof(wid), "'%s'", w.id);

    const char* t = o["type"] | "";
    w.type = W__COUNT;
    for (uint8_t i = 0; i < W__COUNT; i++)
      if (strcmp(t, kTypeNames[i]) == 0) w.type = i;
    if (w.type == W__COUNT) FAIL("%s: tipo '%s' desconhecido", wid, t);

    int x, y, ww, hh, font, radius;
    if (!getInt(o, "x", 0, SW - 1, 0, &x, err, errCap, wid)) return false;
    if (!getInt(o, "y", 0, SH - 1, 0, &y, err, errCap, wid)) return false;
    if (!getInt(o, "w", 1, SW, 10, &ww, err, errCap, wid)) return false;
    if (!getInt(o, "h", 1, SH, 10, &hh, err, errCap, wid)) return false;
    if (x + ww > SW || y + hh > SH) FAIL("%s: sai da tela (%d,%d %dx%d)", wid, x, y, ww, hh);
    if (!getInt(o, "font", 1, 8, 2, &font, err, errCap, wid)) return false;
    if (!getInt(o, "radius", 0, 160, 0, &radius, err, errCap, wid)) return false;
    w.x = x; w.y = y; w.w = ww; w.h = hh;
    w.font = font;
    w.radius = radius;

    if (!getColor(o, "color", 0xFFFFFF, &w.color, nullptr, err, errCap, wid)) return false;
    if (!getColor(o, "color2", 0x1DB954, &w.color2, &w.hasColor2, err, errCap, wid)) return false;
    if (!getColor(o, "bg", out.bg, &w.bg, &w.hasBg, err, errCap, wid)) return false;
    if (!getStr(o, "bind", w.bind, sizeof(w.bind), err, errCap, wid)) return false;
    if (!getStr(o, "text", w.text, sizeof(w.text), err, errCap, wid)) return false;
    if (!getStr(o, "placeholder", w.placeholder, sizeof(w.placeholder), err, errCap, wid)) return false;
    if (!getStr(o, "label", w.label, sizeof(w.label), err, errCap, wid)) return false;
    int segs;
    if (!getInt(o, "n", 1, 24, 10, &segs, err, errCap, wid)) return false;
    w.n = segs;
    if (!getBool(o, "scroll", false, &w.scroll, err, errCap, wid)) return false;
    if (!getBool(o, "visible", true, &w.visible, err, errCap, wid)) return false;

    const char* al = o["align"] | "left";
    if (strcmp(al, "left") == 0) w.align = A_LEFT;
    else if (strcmp(al, "center") == 0) w.align = A_CENTER;
    else if (strcmp(al, "right") == 0) w.align = A_RIGHT;
    else FAIL("%s: align '%s' inválido", wid, al);

    w.maxv = o["max"] | 100.0f;
    w.warn = o["warn"] | -1.0f;
    if (!o["low"].isNull() && !o["low"].is<float>()) FAIL("%s: 'low' deve ser número", wid);
    w.hasLow = o["low"].is<float>();
    w.low = w.hasLow ? o["low"].as<float>() : 0;
    if (w.maxv <= 0) FAIL("%s: 'max' deve ser > 0", wid);

    // --- painel de customização ---
    int v;
    if (!getInt(o, "bw", 0, 20, 0, &v, err, errCap, wid)) return false;
    w.border = v;
    if (!getColor(o, "bc", 0xFFFFFF, &w.borderColor, nullptr, err, errCap, wid)) return false;
    v = enumIdx(o, "shape", kShapes, 3, SH_DEFAULT);
    if (v < 0) FAIL("%s: 'shape' inválido", wid);
    w.shape = v;
    if (!getNum(o, "min", 0, &w.minv, err, errCap, wid)) return false;
    if (!getNum(o, "mul", 1, &w.mul, err, errCap, wid)) return false;
    w.maxRef = NO_REF;
    if (!o["maxk"].isNull()) {
      if (out.nConds >= MAX_CONDS) FAIL("muitas condições/regras (máximo %d)", MAX_CONDS);
      Cond& c = out.conds[out.nConds];
      if (!getStr(o, "maxk", c.key, sizeof(c.key), err, errCap, wid)) return false;
      if (c.key[0]) w.maxRef = out.nConds++;
    }
    v = enumIdx(o, "fmt", kFmts, 5, VF_NUMBER);
    if (v < 0) FAIL("%s: 'fmt' inválido", wid);
    w.fmt = v;
    if (!getInt(o, "dec", 0, 6, 0, &v, err, errCap, wid)) return false;
    w.dec = v;
    if (!getStr(o, "unit", w.unit, sizeof(w.unit), err, errCap, wid)) return false;
    v = enumIdx(o, "dir", kDirs, 5, D_LTR);
    if (v < 0) FAIL("%s: 'dir' inválido", wid);
    w.dir = v;
    if (!getInt(o, "segs", 0, 60, 0, &v, err, errCap, wid)) return false;
    w.segs = v;
    if (!getInt(o, "gap", 0, 40, w.type == W_SHIFT ? 3 : 2, &v, err, errCap, wid)) return false;
    w.gap = v;
    v = enumIdx(o, "style", kStyles, 3, GS_ARC);
    if (v < 0) FAIL("%s: 'style' inválido", wid);
    w.style = v;
    if (!getInt(o, "thick", 0, 120, 0, &v, err, errCap, wid)) return false;
    w.thick = v;
    if (!getInt(o, "ticks", 0, 30, 0, &v, err, errCap, wid)) return false;
    w.ticks = v;
    v = enumIdx(o, "mode", kShiftModes, 3, SM_LEGACY);
    if (v < 0) FAIL("%s: 'mode' inválido", wid);
    w.mode = v;
    if (!getInt(o, "start_pct", 0, 99, 75, &v, err, errCap, wid)) return false;
    w.startPct = v;
    if (!getInt(o, "fb_pct", 50, 100, 95, &v, err, errCap, wid)) return false;
    w.fbPct = v;
    if (!getInt(o, "hz", 0, 30, 8, &v, err, errCap, wid)) return false;
    w.hz = v;
    if (!getInt(o, "a0", -360, 360, 225, &v, err, errCap, wid)) return false;
    w.a0 = v;
    if (!getInt(o, "sweep", 1, 360, 270, &v, err, errCap, wid)) return false;
    w.sweep = v;
    if (!getInt(o, "rpm0", 0, 65535, 5000, &v, err, errCap, wid)) return false;
    w.rpm0 = v;
    if (!getInt(o, "rpm1", 0, 65535, 7500, &v, err, errCap, wid)) return false;
    w.rpm1 = v;
    if (!getColor(o, "nc", 0xFF3030, &w.needle, nullptr, err, errCap, wid)) return false;

    JsonVariantConst cl = o["colors"];
    w.colStart = out.nCols;
    if (!cl.isNull()) {
      if (!cl.is<JsonArrayConst>()) FAIL("%s: 'colors' deve ser lista", wid);
      for (JsonVariantConst c : cl.as<JsonArrayConst>()) {
        if (out.nCols >= MAX_SEGCOLORS) FAIL("muitas cores de segmento (máximo %d)", MAX_SEGCOLORS);
        if (!c.is<const char*>() || !parseColor(c.as<const char*>(), &out.cols[out.nCols]))
          FAIL("%s: cor de segmento inválida", wid);
        out.nCols++;
        if (out.nCols - w.colStart > 24) FAIL("%s: no máximo 24 cores", wid);
      }
    }
    w.colCount = out.nCols - w.colStart;

    JsonVariantConst vis = o["vis"];
    w.visStart = out.nConds;
    if (!vis.isNull()) {
      if (!vis.is<JsonArrayConst>()) FAIL("%s: 'vis' deve ser lista", wid);
      for (JsonVariantConst c : vis.as<JsonArrayConst>())
        if (!addCond(c.as<JsonObjectConst>(), out, err, errCap, wid)) return false;
    }
    w.visCount = out.nConds - w.visStart;

    JsonVariantConst rl = o["rules"];
    w.ruleStart = out.nRules;
    if (!rl.isNull()) {
      if (!rl.is<JsonArrayConst>()) FAIL("%s: 'rules' deve ser lista", wid);
      for (JsonVariantConst rv : rl.as<JsonArrayConst>()) {
        JsonObjectConst r = rv.as<JsonObjectConst>();
        if (r.isNull()) FAIL("%s: regra deve ser objeto", wid);
        if (out.nRules >= MAX_RULES) FAIL("muitas regras de cor (máximo %d)", MAX_RULES);
        Rule& ru = out.rules[out.nRules];
        ru.cond = out.nConds;
        if (!addCond(r, out, err, errCap, wid)) return false;
        bool has;
        if (!getColor(r, "c", 0, &ru.color, &has, err, errCap, wid)) return false;
        if (has) ru.flags |= RF_COLOR;
        if (!getColor(r, "b", 0, &ru.bg, &has, err, errCap, wid)) return false;
        if (has) ru.flags |= RF_BG;
        if (!getInt(r, "hz", 0, 30, 0, &v, err, errCap, wid)) return false;
        ru.hz = v;
        out.nRules++;
      }
    }
    w.ruleCount = out.nRules - w.ruleStart;

    if ((w.type == W_TEXT) && !w.bind[0] && !w.text[0]) FAIL("%s: texto precisa de 'bind' ou 'text'", wid);
    if ((w.type == W_PROGRESS || w.type == W_BAR || w.type == W_GAUGE || w.type == W_VALUE ||
         (w.type == W_SHIFT && w.mode == SM_LEGACY)) && !w.bind[0])
      FAIL("%s: '%s' precisa de 'bind'", wid, t);
    if (w.type == W_TILE && !w.bind[0] && !w.text[0]) FAIL("%s: quadro precisa de 'bind' ou 'text'", wid);
    out.count++;
  }
  return true;
}

size_t expandTemplate(const char* tpl, ResolveFn resolve, void* ctx, char* out, size_t cap) {
  size_t o = 0;
  if (cap == 0) return 0;
  for (const char* p = tpl; *p && o + 1 < cap;) {
    if (*p == '{') {
      const char* end = strchr(p, '}');
      if (end && end - p - 1 < MAX_KEY_LEN) {
        char key[MAX_KEY_LEN];
        memcpy(key, p + 1, end - p - 1);
        key[end - p - 1] = 0;
        const char* v = resolve(key, ctx);
        if (!v || !*v) v = "--";
        size_t n = utf8Copy(out + o, cap - o, v);
        o += n;
        p = end + 1;
        continue;
      }
    }
    out[o++] = *p++;
  }
  // não termina no meio de um caractere UTF-8
  while (o > 0 && ((uint8_t)out[o - 1] & 0xC0) == 0x80) {
    size_t s = o - 1;
    while (s > 0 && ((uint8_t)out[s] & 0xC0) == 0x80) s--;
    uint8_t lead = (uint8_t)out[s];
    size_t need = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
    if (o - s >= need) break;
    o = s;
  }
  out[o] = 0;
  return o;
}

// --- formatação de valores (igual ao ShiftLight) ---------------------------------------
static int putc_(char* out, int cap, int pos, char c) {
  if (pos < cap - 1) out[pos] = c;
  return pos + 1;
}
static int putUint(char* out, int cap, int pos, uint32_t v, int minDigits) {
  char tmp[12];
  int n = 0;
  do {
    tmp[n++] = (char)('0' + v % 10);
    v /= 10;
  } while (v && n < 11);
  while (n < minDigits && n < 11) tmp[n++] = '0';
  while (n) pos = putc_(out, cap, pos, tmp[--n]);
  return pos;
}
static int finish(char* out, int cap, int pos) {
  int e = pos < cap ? pos : cap - 1;
  out[e] = 0;
  return e;
}
static int fmtNumber(char* out, int cap, float v, int dec) {
  if (dec < 0) dec = 0;
  if (dec > 6) dec = 6;
  uint32_t p10 = 1;
  for (int i = 0; i < dec; i++) p10 *= 10;
  bool neg = v < 0;
  float av = neg ? -v : v;
  if (av > 2.0e9f / (float)p10) av = 2.0e9f / (float)p10;
  uint32_t scaled = (uint32_t)(av * (float)p10 + 0.5f);
  int pos = 0;
  if (neg && scaled != 0) pos = putc_(out, cap, pos, '-');
  pos = putUint(out, cap, pos, scaled / p10, 1);
  if (dec) {
    pos = putc_(out, cap, pos, '.');
    pos = putUint(out, cap, pos, scaled % p10, dec);
  }
  return finish(out, cap, pos);
}
static int fmtLaptime(char* out, int cap, float msf, int dec, bool sign) {
  if (dec > 3) dec = 3;
  bool neg = msf < 0;
  uint32_t ms = (uint32_t)((neg ? -msf : msf) + 0.5f);
  uint32_t div = dec == 0 ? 1000 : dec == 1 ? 100 : dec == 2 ? 10 : 1;
  uint32_t units = (ms + div / 2) / div;
  uint32_t perS = 1000 / div;
  uint32_t totalS = units / perS, frac = units % perS;
  int pos = 0;
  if (neg) pos = putc_(out, cap, pos, '-');
  else if (sign) pos = putc_(out, cap, pos, '+');
  uint32_t m = totalS / 60, s = totalS % 60;
  if (m > 0 || !sign) {
    pos = putUint(out, cap, pos, m, 1);
    pos = putc_(out, cap, pos, ':');
    pos = putUint(out, cap, pos, s, 2);
  } else {
    pos = putUint(out, cap, pos, s, 1);
  }
  if (dec) {
    pos = putc_(out, cap, pos, '.');
    pos = putUint(out, cap, pos, frac, dec);
  }
  return finish(out, cap, pos);
}

int formatValue(char* out, int cap, uint8_t fmt, float v, int dec) {
  switch (fmt) {
    case VF_LAPTIME: return fmtLaptime(out, cap, v, dec, false);
    case VF_DELTA: return fmtLaptime(out, cap, v, dec, true);
    case VF_GEAR: {
      int g = (int)lroundf(v);
      int pos = 0;
      if (g < 0) pos = putc_(out, cap, pos, 'R');
      else if (g == 0) pos = putc_(out, cap, pos, 'N');
      else pos = putUint(out, cap, pos, (uint32_t)g, 1);
      return finish(out, cap, pos);
    }
    case VF_CLOCK: {
      uint32_t s = (uint32_t)((v < 0 ? 0 : v) / 1000.0f);
      uint32_t h = s / 3600, m = (s / 60) % 60;
      int pos = 0;
      if (h) {
        pos = putUint(out, cap, pos, h, 1);
        pos = putc_(out, cap, pos, ':');
        pos = putUint(out, cap, pos, m, 2);
      } else {
        pos = putUint(out, cap, pos, m, 1);
      }
      pos = putc_(out, cap, pos, ':');
      pos = putUint(out, cap, pos, s % 60, 2);
      return finish(out, cap, pos);
    }
    default: return fmtNumber(out, cap, v, dec);
  }
}

int unavailableText(char* out, int cap, uint8_t fmt, int dec) {
  const char* s = "--";
  if (fmt == VF_LAPTIME) s = dec ? "-:--.---" : "-:--";
  if (fmt == VF_GEAR) s = "-";
  int i = 0;
  for (; s[i] && i < cap - 1; i++) out[i] = s[i];
  if (fmt == VF_LAPTIME && dec && dec < 3) i -= (3 - dec);
  out[i] = 0;
  return i;
}

// --- luz de troca -------------------------------------------------------------------
static float clampf_(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

ShiftResult shiftCompute(const Widget& w, const ShiftInput& in) {
  ShiftResult r{0, false, false};
  uint8_t n = w.n ? w.n : 10;
  if (!in.hasRpm) return r;
  float rpm = in.rpm, shift = 0, start = 0;
  if (w.mode == SM_MANUAL) {
    shift = w.rpm1;
    start = w.rpm0;
  } else {
    if (in.hasRevPct && !in.hasShift) {  // o jogo fornece as luzes de giro
      float f = clampf_(in.revPct / 100.0f, 0, 1);
      r.available = true;
      int lit = (int)lroundf(f * n);
      r.lit = (uint8_t)(lit < 0 ? 0 : (lit > n ? n : lit));
      r.atShift = f >= 0.995f;
      return r;
    }
    if (in.hasShift && in.rpmShift > 0) shift = in.rpmShift;
    else if (in.hasMax && in.rpmMax > 0) shift = in.rpmMax * (float)w.fbPct / 100.0f;
    else return r;
    start = shift * (float)w.startPct / 100.0f;
  }
  if (shift <= start) return r;
  r.available = true;
  float f = clampf_((rpm - start) / (shift - start), 0, 1);
  int lit = rpm <= start ? 0 : (int)(f * n + 0.999f);
  r.lit = (uint8_t)(lit < 0 ? 0 : (lit > n ? n : lit));
  r.atShift = rpm >= shift;
  if (r.atShift) r.lit = n;
  return r;
}

bool shiftSegmentOn(uint8_t i, uint8_t n, uint8_t lit, uint8_t dir) {
  if (dir == D_RTL) return (uint8_t)(n - 1 - i) < lit;
  if (dir == D_CENTER) {  // das bordas para o centro, em pares
    uint8_t rank = i < n - 1 - i ? i : (uint8_t)(n - 1 - i);
    uint8_t steps = (uint8_t)((n + 1) / 2);
    uint8_t litSteps = (uint8_t)((lit * steps + n - 1) / n);
    return rank < litSteps;
  }
  return i < lit;
}
