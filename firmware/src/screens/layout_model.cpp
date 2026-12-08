#include "layout_model.h"

#include <ArduinoJson.h>
#include <stdio.h>
#include <string.h>

#include "datastore.h"

static const char* const kTypeNames[W__COUNT] = {"text", "artwork", "progress", "bar",
                                                  "rect", "link",    "play",     "eq",
                                                  "pulse", "tile",    "gauge",    "shift"};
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

bool parseLayout(const char* json, size_t len, Layout& out, char* err, size_t errCap) {
  if (len > MAX_LAYOUT_BYTES) FAIL("layout com %u B excede %u B", (unsigned)len, MAX_LAYOUT_BYTES);
  JsonDocument doc;
  DeserializationError e = deserializeJson(doc, json, len);
  if (e) FAIL("JSON inválido: %s", e.c_str());
  JsonObjectConst root = doc.as<JsonObjectConst>();
  if (root.isNull()) FAIL("layout deve ser um objeto");
  if (!(root["v"] | 0) || root["v"].as<int>() != 1) FAIL("versão de layout não suportada");
  memset(&out, 0, sizeof(out));
  if (!getStr(root, "screen", out.screen, sizeof(out.screen), err, errCap, "layout")) return false;
  if (screenFromName(out.screen) < 0) FAIL("tela desconhecida: '%s'", out.screen);
  if (!getColor(root, "bg", 0x000000, &out.bg, nullptr, err, errCap, "layout")) return false;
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
    if (!getInt(o, "x", 0, SCREEN_W - 1, 0, &x, err, errCap, wid)) return false;
    if (!getInt(o, "y", 0, SCREEN_H - 1, 0, &y, err, errCap, wid)) return false;
    if (!getInt(o, "w", 1, SCREEN_W, 10, &ww, err, errCap, wid)) return false;
    if (!getInt(o, "h", 1, SCREEN_H, 10, &hh, err, errCap, wid)) return false;
    if (x + ww > SCREEN_W || y + hh > SCREEN_H) FAIL("%s: sai da tela (%d,%d %dx%d)", wid, x, y, ww, hh);
    if (!getInt(o, "font", 1, 6, 2, &font, err, errCap, wid)) return false;
    if (!getInt(o, "radius", 0, 60, 0, &radius, err, errCap, wid)) return false;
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

    if ((w.type == W_TEXT) && !w.bind[0] && !w.text[0]) FAIL("%s: texto precisa de 'bind' ou 'text'", wid);
    if ((w.type == W_PROGRESS || w.type == W_BAR || w.type == W_GAUGE || w.type == W_SHIFT) && !w.bind[0])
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
