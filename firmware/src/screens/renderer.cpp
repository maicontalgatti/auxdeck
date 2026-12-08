#include "renderer.h"

#include <Arduino.h>
#include <math.h>
#include <string.h>

#include "display/artwork.h"
#include "display/display.h"

using display::c565;

static const uint32_t kWarnColor = 0xF59B23;
static const uint32_t kOffColor = 0x535353;
static const int kScrollGap = 48;          // px entre o fim e o reinício do texto
static const uint32_t kScrollPauseMs = 1800;
static const float kScrollPxPerMs = 0.032f; // ~32 px/s: legível e discreto

static uint32_t fnv(const char* s, uint32_t h = 2166136261u) {
  while (*s) {
    h ^= (uint8_t)*s++;
    h *= 16777619u;
  }
  return h;
}
static uint32_t mix(uint32_t h, uint32_t v) {
  h ^= v + 0x9E3779B9u + (h << 6) + (h >> 2);
  return h;
}

struct ResolveCtx {
  ValueSource* src;
};
static const char* resolveThunk(const char* key, void* ctx) {
  return static_cast<ResolveCtx*>(ctx)->src->str(key);
}

void Renderer::setLayout(const Layout* layout) {
  layout_ = layout;
  memset(states_, 0, sizeof(states_));
  memset(forceW_, 0, sizeof(forceW_));
  full_ = true;
}

void Renderer::setMask(int16_t x, int16_t y, int16_t w, int16_t h) {
  maskX_ = x;
  maskY_ = y;
  maskW_ = w;
  maskH_ = h;
}

bool Renderer::touchesMask(const Widget& w) const {
  return maskW_ > 0 && w.x < maskX_ + maskW_ && maskX_ < w.x + w.w && w.y < maskY_ + maskH_ && maskY_ < w.y + w.h;
}

void Renderer::clearMask() {
  if (maskW_ <= 0) return;
  if (layout_) {
    display::lcd().fillRect(maskX_, maskY_, maskW_, maskH_, c565(layout_->bg));
    for (uint8_t i = 0; i < layout_->count; i++)
      if (touchesMask(layout_->widgets[i])) forceW_[i] = true;
  }
  maskW_ = maskH_ = 0;
}

void Renderer::tick(uint32_t now, ValueSource& src) {
  if (!layout_) return;
  uint32_t t0 = micros();
  bool force = full_;
  if (full_) {
    display::lcd().fillScreen(c565(layout_->bg));
    full_ = false;
  }
  for (uint8_t i = 0; i < layout_->count; i++) {
    const Widget& w = layout_->widgets[i];
    if (!w.visible) continue;
    if (touchesMask(w)) {
      if (force) forceW_[i] = true;  // redesenha quando a região for liberada
      continue;
    }
    bool f = force || forceW_[i];
    forceW_[i] = false;
    uint32_t w0 = micros();
    drawWidget(w, states_[i], now, src, f);
    uint32_t wu = micros() - w0;
    if (!f && wu > maxWidgetUs_) {  // redesenho completo não conta
      maxWidgetUs_ = wu;
      strlcpy(slowestWidget_, w.id, sizeof(slowestWidget_));
    }
  }
  lastFrameUs_ = micros() - t0;
  if (lastFrameUs_ > maxFrameUs_) maxFrameUs_ = lastFrameUs_;
  frames_++;
  if (lastFrameUs_ > 20000) slow20_++;
  if (lastFrameUs_ > 40000) slow40_++;
}

void Renderer::drawWidget(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force) {
  switch (w.type) {
    case W_TEXT:
      drawText(w, st, now, src, force);
      break;
    case W_PROGRESS:
    case W_BAR:
      drawBarLike(w, st, src, force);
      break;
    case W_RECT:
      if (force) display::lcd().fillRoundRect(w.x, w.y, w.w, w.h, w.radius, c565(w.color));
      break;
    case W_ARTWORK:
      drawArtwork(w, st, src, force);
      break;
    case W_TILE:
      drawTile(w, st, src, force);
      break;
    case W_GAUGE:
      drawGauge(w, st, src, force);
      break;
    case W_SHIFT:
      drawShift(w, st, now, src, force);
      break;
    default:
      drawIcon(w, st, now, src, force);
      break;
  }
}

// --- texto ------------------------------------------------------------------
void Renderer::drawText(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force) {
  char text[MAX_VALUE_LEN + MAX_TEXT_LEN];
  if (w.text[0]) {
    ResolveCtx ctx{&src};
    expandTemplate(w.text, resolveThunk, &ctx, text, sizeof(text));
  } else {
    const char* v = src.str(w.bind);
    strlcpy(text, v ? v : "", sizeof(text));
  }
  if (!text[0] && w.placeholder[0]) strlcpy(text, w.placeholder, sizeof(text));

  auto& lcd = display::lcd();
  const lgfx::IFont* f = display::font(w.font);
  uint32_t th = mix(fnv(text), w.font);
  if (th != st.textHash || force) {
    lcd.setFont(f);
    st.textW = lcd.textWidth(text);
    if (th != st.textHash) st.scrollT0 = now;
    st.textHash = th;
    st.lastOffset = -1;
    force = true;
  }
  bool overflow = st.textW > w.w;
  int32_t offset = 0;
  if (overflow && w.scroll) {
    uint32_t el = now - st.scrollT0;
    int32_t cycle = st.textW + kScrollGap;
    uint32_t cycleMs = kScrollPauseMs + (uint32_t)(cycle / kScrollPxPerMs);
    uint32_t inCycle = el % cycleMs;
    offset = inCycle < kScrollPauseMs ? 0 : (int32_t)((inCycle - kScrollPauseMs) * kScrollPxPerMs);
    if (offset >= cycle) offset = 0;
  }
  if (!force && offset == st.lastOffset) return;
  st.lastOffset = offset;

  // Texto sem rolagem que não cabe: corta com reticências.
  if (overflow && !w.scroll) {
    lcd.setFont(f);
    size_t n = strlen(text);
    int ell = lcd.textWidth("...");
    while (n > 0) {
      n--;
      while (n > 0 && ((uint8_t)text[n] & 0xC0) == 0x80) n--;
      text[n] = 0;
      if (lcd.textWidth(text) + ell <= w.w) break;
    }
    strlcat(text, "...", sizeof(text));
  }

  uint16_t fg = c565(w.color), bg = c565(w.bg);
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    s->fillScreen(bg);
    s->setFont(f);
    s->setTextColor(fg, bg);
    int cy = w.h / 2 - by;
    if (overflow && w.scroll) {
      s->setTextDatum(middle_left);
      s->drawString(text, -offset, cy);
      if (offset > 0) s->drawString(text, -offset + st.textW + kScrollGap, cy);
    } else if (w.align == A_CENTER) {
      s->setTextDatum(middle_center);
      s->drawString(text, w.w / 2, cy);
    } else if (w.align == A_RIGHT) {
      s->setTextDatum(middle_right);
      s->drawString(text, w.w - 1, cy);
    } else {
      s->setTextDatum(middle_left);
      s->drawString(text, 0, cy);
    }
    s->pushSprite(&lcd, w.x, w.y + by);
  }
}

// --- barras -------------------------------------------------------------------
void Renderer::drawBarLike(const Widget& w, State& st, ValueSource& src, bool force) {
  float v = 0;
  bool has = src.num(w.bind, &v);
  float frac = 0;
  if (has) {
    frac = v / w.maxv;
    if (frac < 0) frac = 0;
    if (frac > 1) frac = 1;
  }
  bool warn = has && w.warn >= 0 && v >= w.warn;
  int fill = (int)lroundf(frac * w.w);
  uint32_t sig = mix(mix((uint32_t)fill, warn), has);
  if (!force && sig == st.sig) return;
  st.sig = sig;

  uint16_t bg = c565(w.bg), track = c565(w.color2), fg = c565(warn ? kWarnColor : w.color);
  if (!has) fg = track;
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    s->fillScreen(bg);
    if (w.type == W_PROGRESS) {
      // trilho fino centralizado + marcador circular quando há altura para ele
      int t = w.h >= 8 ? 4 : w.h;
      int ty = (w.h - t) / 2 - by;
      int r = w.h >= 8 ? w.h / 2 : 0;
      int x0 = r, x1 = w.w - r;  // marcador não sai do widget
      int fx = x0 + (int)lroundf(frac * (x1 - x0));
      s->fillRoundRect(x0, ty, x1 - x0, t, t / 2, track);
      if (has && fx > x0) s->fillRoundRect(x0, ty, fx - x0, t, t / 2, fg);
      if (r && has) s->fillCircle(fx, w.h / 2 - by, r - 1, c565(0xFFFFFF));
    } else {
      s->fillRoundRect(0, -by, w.w, w.h, w.radius, track);
      if (fill > 0) s->fillRoundRect(0, -by, fill, w.h, w.radius, fg);
    }
    s->pushSprite(&display::lcd(), w.x, w.y + by);
  }
}

// --- ícones e animações --------------------------------------------------------
static void drawBtRune(LGFX_Sprite* s, int cx, int cy, int h, uint16_t c) {
  int hh = h / 2, q = h / 4;
  s->drawLine(cx, cy - hh, cx, cy + hh, c);
  s->drawLine(cx, cy - hh, cx + q, cy - q, c);
  s->drawLine(cx + q, cy - q, cx - q, cy + q, c);
  s->drawLine(cx, cy + hh, cx + q, cy + q, c);
  s->drawLine(cx + q, cy + q, cx - q, cy - q, c);
  s->drawLine(cx + 1, cy - hh, cx + 1, cy + hh, c);  // traço duplo = mais legível
}

void Renderer::drawIcon(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force) {
  const char* link = src.str("link.state");
  const char* pl = src.str("media.playing");
  bool playing = pl && pl[0] == '1';
  uint32_t sig = 0;
  int frame = 0;
  if (w.type == W_LINK) {
    sig = fnv(link ? link : "off");
  } else if (w.type == W_PLAY) {
    sig = mix(playing, src.str("media.title") != nullptr);
  } else if (w.type == W_EQ) {
    frame = playing ? (int)(now / 70) : -1;  // ~14 fps
    sig = (uint32_t)frame;
  } else if (w.type == W_PULSE) {
    frame = (int)(now / 50) % 80;            // ciclo de 4 s
    sig = (uint32_t)frame;
  }
  if (!force && sig == st.sig) return;
  st.sig = sig;

  if (w.h > display::BAND_H) return;  // ícones são pequenos por definição
  LGFX_Sprite* s = display::band(w.w, w.h);
  if (!s) return;
  uint16_t bg = c565(w.bg), fg = c565(w.color), dim = c565(w.color2);
  s->fillScreen(bg);
  int cx = w.w / 2, cy = w.h / 2;

  if (w.type == W_LINK) {
    bool bt = link && strcmp(link, "bt") == 0;
    bool usb = link && strcmp(link, "usb") == 0;
    uint16_t c = (bt || usb) ? fg : c565(kOffColor);
    if (usb) {
      s->setFont(display::font(1));
      s->setTextColor(c, bg);
      s->setTextDatum(middle_center);
      s->drawString("USB", cx, cy);
    } else {
      drawBtRune(s, cx, cy, w.h - 2, c);
      if (!bt) s->drawLine(cx - w.h / 2, cy + w.h / 2 - 1, cx + w.h / 2, cy - w.h / 2 + 1, c565(0xE22134));
    }
  } else if (w.type == W_PLAY) {
    int r = (w.h < w.w ? w.h : w.w) / 2 - 1;
    if (playing) {
      s->fillTriangle(cx - r / 2, cy - r, cx - r / 2, cy + r, cx + r, cy, fg);
    } else {
      int bw = r / 2 > 1 ? r / 2 : 2;
      s->fillRect(cx - r / 2 - bw / 2, cy - r, bw, 2 * r, dim);
      s->fillRect(cx + r / 2 - bw / 2, cy - r, bw, 2 * r, dim);
    }
  } else if (w.type == W_EQ) {
    const int bars = 4;
    int gap = w.w / (bars * 3);
    int bw = (w.w - gap * (bars - 1)) / bars;
    for (int i = 0; i < bars; i++) {
      float hgt;
      if (frame < 0) {
        hgt = 0.18f;
      } else {
        float t = frame * 0.38f;
        hgt = 0.35f + 0.3f * sinf(t + i * 1.7f) + 0.25f * sinf(t * 1.9f + i * 0.9f);
        if (hgt < 0.15f) hgt = 0.15f;
        if (hgt > 1) hgt = 1;
      }
      int bh = (int)(hgt * w.h);
      s->fillRect(i * (bw + gap), w.h - bh, bw, bh, frame < 0 ? dim : fg);
    }
  } else if (w.type == W_PULSE) {
    float ph = (1 - cosf(frame * 2 * (float)M_PI / 80)) / 2;  // 0..1..0
    int rmax = (w.h < w.w ? w.h : w.w) / 2 - 1;
    int r = (int)(rmax * (0.35f + 0.65f * ph));
    uint32_t c = w.color;
    // brilho também respira
    uint8_t rr = ((c >> 16) & 0xFF) * (0.4f + 0.6f * ph), gg = ((c >> 8) & 0xFF) * (0.4f + 0.6f * ph),
            bb = (c & 0xFF) * (0.4f + 0.6f * ph);
    s->fillCircle(cx, cy, r, lgfx::color565(rr, gg, bb));
  }
  s->pushSprite(&display::lcd(), w.x, w.y);
}

// --- capa ----------------------------------------------------------------------
void Renderer::drawArtwork(const Widget& w, State& st, ValueSource& src, bool force) {
  uint32_t id = artwork::shownId();
  bool ready = artwork::ready();
  uint32_t sig = mix(id, ready) ^ 0xA5;
  if (!force && sig == st.sig) return;
  st.sig = sig;
  if (ready && artwork::draw(w.x, w.y, w.w, w.h)) return;
  // Placeholder: quadrado escuro com nota musical estilizada.
  auto& lcd = display::lcd();
  lcd.fillRoundRect(w.x, w.y, w.w, w.h, w.radius ? w.radius : 6, c565(0x282828));
  int cx = w.x + w.w / 2, cy = w.y + w.h / 2, u = (w.w < w.h ? w.w : w.h) / 10;
  uint16_t c = c565(0x535353);
  lcd.fillCircle(cx - u, cy + 2 * u, u + u / 2, c);
  lcd.fillRect(cx + u / 2, cy - 3 * u, u / 2 + 1, 5 * u, c);
  lcd.fillTriangle(cx + u, cy - 3 * u, cx + u, cy - u, cx + 3 * u, cy - 2 * u, c);
}

// --- elementos de painel de injeção -----------------------------------------------
static const uint32_t kAlertColor = 0xE22134;
static const uint32_t kLabelColor = 0x9A9A9A;

// Texto do widget: modelo `text` ("{tel.oil_temp}°") ou valor de `bind`; vazio -> placeholder/"--".
void Renderer::widgetText(const Widget& w, ValueSource& src, char* out, size_t cap) {
  if (w.text[0]) {
    ResolveCtx ctx{&src};
    expandTemplate(w.text, resolveThunk, &ctx, out, cap);
  } else {
    const char* v = w.bind[0] ? src.str(w.bind) : nullptr;
    strlcpy(out, v && *v ? v : (w.placeholder[0] ? w.placeholder : "--"), cap);
  }
}

static bool inAlarm(const Widget& w, ValueSource& src) {
  float v;
  if (!w.bind[0] || !src.num(w.bind, &v)) return false;
  return (w.warn >= 0 && v >= w.warn) || (w.hasLow && v < w.low);
}

void Renderer::drawTile(const Widget& w, State& st, ValueSource& src, bool force) {
  char text[MAX_VALUE_LEN + MAX_TEXT_LEN];
  widgetText(w, src, text, sizeof(text));
  bool alarm = inAlarm(w, src);
  uint32_t sig = mix(fnv(text), alarm);
  if (!force && sig == st.sig) return;
  st.sig = sig;
  uint16_t pageBg = c565(layout_->bg), box = c565(w.bg);
  uint16_t alert = c565(w.hasColor2 ? w.color2 : kAlertColor);
  uint16_t fg = alarm ? alert : c565(w.color);
  const lgfx::IFont* f = display::font(w.font);
  const lgfx::IFont* lf = display::font(1);
  bool hasLabel = w.label[0] != 0;
  int valCy = hasLabel ? (w.h + 14) / 2 : w.h / 2;  // valor abaixo do rótulo
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    s->fillScreen(pageBg);
    s->fillRoundRect(0, -by, w.w, w.h, w.radius, alarm ? alert : box);
    if (alarm) s->fillRoundRect(2, 2 - by, w.w - 4, w.h - 4, w.radius > 2 ? w.radius - 2 : 0, box);
    if (hasLabel) {
      s->setFont(lf);
      s->setTextColor(alarm ? alert : c565(kLabelColor), box);
      s->setTextDatum(top_left);
      s->drawString(w.label, 8, 5 - by);
    }
    s->setFont(f);
    s->setTextColor(fg, box);
    if (w.align == A_LEFT) {
      s->setTextDatum(middle_left);
      s->drawString(text, 8, valCy - by);
    } else if (w.align == A_RIGHT) {
      s->setTextDatum(middle_right);
      s->drawString(text, w.w - 8, valCy - by);
    } else {
      s->setTextDatum(middle_center);
      s->drawString(text, w.w / 2, valCy - by);
    }
    s->pushSprite(&display::lcd(), w.x, w.y + by);
  }
}

// Arco de 270° (de 135° a 405°, sentido horário). Só a parte que mudou é redesenhada,
// direto no display (sem sprite do tamanho do arco): sem flicker e sem RAM extra.
void Renderer::drawGauge(const Widget& w, State& st, ValueSource& src, bool force) {
  float v = 0;
  bool has = src.num(w.bind, &v);
  float frac = has ? v / w.maxv : 0;
  if (frac < 0) frac = 0;
  if (frac > 1) frac = 1;
  bool warn = has && w.warn >= 0 && v >= w.warn;
  int ang = (int)lroundf(frac * 270);  // graus preenchidos
  auto& lcd = display::lcd();
  int r1 = (w.w < w.h ? w.w : w.h) / 2 - 1;
  int th = w.radius ? w.radius : (r1 / 6 > 4 ? r1 / 6 : 4);
  int r0 = r1 - th;
  int cx = w.x + w.w / 2, cy = w.y + w.h / 2;
  uint16_t fg = c565(warn ? kWarnColor : w.color), track = c565(w.color2);
  int last = st.lastOffset;  // ângulo desenhado + 1000*warn
  bool lastWarn = last >= 1000;
  int lastAng = last % 1000;
  if (force || warn != lastWarn) {
    lcd.fillRect(w.x, w.y, w.w, w.h, c565(w.bg));
    lcd.fillArc(cx, cy, r0, r1, 135, 405, track);
    if (ang > 0) lcd.fillArc(cx, cy, r0, r1, 135, 135 + ang, fg);
    st.textHash = 0;  // força o texto do centro
  } else if (ang > lastAng) {
    lcd.fillArc(cx, cy, r0, r1, 135 + lastAng, 135 + ang, fg);
  } else if (ang < lastAng) {
    lcd.fillArc(cx, cy, r0, r1, 135 + ang, 135 + lastAng, track);
  }
  st.lastOffset = ang + (warn ? 1000 : 0);

  // texto do centro (ex.: marcha / RPM) + rótulo pequeno
  if (!w.text[0] && !w.label[0]) return;
  char text[MAX_VALUE_LEN + MAX_TEXT_LEN] = "";
  if (w.text[0]) widgetText(w, src, text, sizeof(text));
  uint32_t th2 = mix(fnv(text), warn) | 1;
  if (th2 == st.textHash) return;
  st.textHash = th2;
  int iw = (int)(r0 * 1.3f), ih = (int)(r0 * 1.1f);
  if (iw > display::BAND_W) iw = display::BAND_W;
  uint16_t bg = c565(w.bg);
  for (int by = 0; by < ih; by += display::BAND_H) {
    int bh = ih - by < display::BAND_H ? ih - by : display::BAND_H;
    LGFX_Sprite* s = display::band(iw, bh);
    if (!s) return;
    s->fillScreen(bg);
    if (text[0]) {
      s->setFont(display::font(w.font));
      s->setTextColor(warn ? c565(kWarnColor) : c565(0xFFFFFF), bg);
      s->setTextDatum(middle_center);
      s->drawString(text, iw / 2, ih / 2 - by - (w.label[0] ? 6 : 0));
    }
    if (w.label[0]) {
      s->setFont(display::font(1));
      s->setTextColor(c565(kLabelColor), bg);
      s->setTextDatum(bottom_center);
      s->drawString(w.label, iw / 2, ih - 2 - by);
    }
    s->pushSprite(&lcd, cx - iw / 2, cy - ih / 2 + by);
  }
}

// LEDs: acendem de `low` (padrão 60% de max) até `warn` (padrão 95%); a partir de `warn`
// todos piscam na cor `color` (~8 Hz). Zonas: 50% verde, 30% amarelo, 20% vermelho.
void Renderer::drawShift(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force) {
  float v = 0;
  bool has = src.num(w.bind, &v);
  float start = w.hasLow ? w.low : w.maxv * 0.6f;
  float end = w.warn >= 0 ? w.warn : w.maxv * 0.95f;
  int n = w.n ? w.n : 10;
  int lit = 0;
  bool flash = has && v >= end;
  if (has && !flash && v >= start) {
    float step = n > 1 ? (end - start) / n : (end - start);
    lit = 1 + (int)((v - start) / (step > 0 ? step : 1));
    if (lit > n) lit = n;
  }
  bool on = flash && ((now / 60) % 2 == 0);
  uint32_t sig = flash ? (on ? 0xF1 : 0xF0) : (uint32_t)lit;
  if (!force && sig == st.sig) return;
  st.sig = sig;
  const int gap = 3;
  int sw = (w.w - gap * (n - 1)) / n;
  if (sw < 2) sw = 2;
  uint16_t off = c565(w.color2), bg = c565(w.bg);
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    s->fillScreen(bg);
    for (int i = 0; i < n; i++) {
      uint16_t c = off;
      if (flash) {
        c = on ? c565(w.color) : off;
      } else if (i < lit) {
        c = i < n * 5 / 10 ? c565(0x22C55E) : (i < n * 8 / 10 ? c565(0xFACC15) : c565(kAlertColor));
      }
      s->fillRoundRect(i * (sw + gap), -by, sw, w.h, w.radius, c);
    }
    s->pushSprite(&display::lcd(), w.x, w.y + by);
  }
}
