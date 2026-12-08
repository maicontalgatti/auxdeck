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
