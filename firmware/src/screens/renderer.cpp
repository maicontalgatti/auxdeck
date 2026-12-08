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

static bool overlap(const Widget& a, const Widget& b) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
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

// --- condições e regras (painel de customização) ---------------------------------
bool Renderer::condTrue(const Cond& c, ValueSource& src) {
  if (c.op == OP_AVAIL) return src.str(c.key) != nullptr;
  if (c.op == OP_UNAVAIL) return src.str(c.key) == nullptr;
  float v;
  if (!src.num(c.key, &v)) return false;
  float thr = c.value;
  if (c.mode != VM_ABS) {
    float ref;
    if (!src.num(c.mode == VM_PCT_RPM_MAX ? "tel.rpm_max" : "tel.rpm_shift", &ref)) return false;
    thr = c.value * 0.01f * ref;
  }
  switch (c.op) {
    case OP_LT: return v < thr;
    case OP_LE: return v <= thr;
    case OP_GT: return v > thr;
    case OP_GE: return v >= thr;
    case OP_EQ: return fabsf(v - thr) < 0.0005f;
    case OP_NE: return fabsf(v - thr) >= 0.0005f;
  }
  return false;
}

void Renderer::resolve(const Widget& w, uint32_t now, ValueSource& src, Res& r) {
  const Layout& L = *layout_;
  r.visible = w.visible;
  r.fg = w.color;
  r.bg = w.bg;
  for (uint8_t k = 0; k < w.visCount && r.visible; k++)
    if (!condTrue(L.conds[w.visStart + k], src)) r.visible = false;
  for (uint8_t k = 0; k < w.ruleCount && r.visible; k++) {
    const Rule& ru = L.rules[w.ruleStart + k];
    if (!condTrue(L.conds[ru.cond], src)) continue;
    if (ru.flags & RF_COLOR) r.fg = ru.color;
    if (ru.flags & RF_BG) r.bg = ru.bg;
    if (!blinkOn(now, ru.hz)) r.visible = false;
    break;  // a primeira regra verdadeira vence
  }
}

// valor numérico do widget (com multiplicador) e fração min..máx; false se faltar dado
bool Renderer::fraction(const Widget& w, ValueSource& src, float* value, float* frac) {
  float v;
  if (!src.num(w.bind, &v)) return false;
  v *= w.mul;
  float mx = w.maxv;
  if (w.maxRef != NO_REF) {
    if (!src.num(layout_->conds[w.maxRef].key, &mx) || mx <= 0) return false;
  }
  *value = v;
  float f = mx == w.minv ? 0 : (v - w.minv) / (mx - w.minv);
  *frac = f < 0 ? 0 : (f > 1 ? 1 : f);
  return true;
}

void Renderer::tick(uint32_t now, ValueSource& src) {
  if (!layout_) return;
  uint32_t t0 = micros();
  const Layout& L = *layout_;
  auto& lcd = display::lcd();
  bool force = full_;
  if (full_) {
    lcd.fillScreen(c565(L.bg));
    full_ = false;
  }
  // 1) regras de cor / visibilidade: o que mudou é redesenhado; o que sumiu é apagado
  for (uint8_t i = 0; i < L.count; i++) {
    const Widget& w = L.widgets[i];
    Res r;
    resolve(w, now, src, r);
    uint32_t rs = mix(mix(mix(r.fg, r.bg), r.visible), 0x5A);
    State& st = states_[i];
    if (!force && rs != st.rsig) {
      if (st.shown && !r.visible) {
        lcd.fillRect(w.x, w.y, w.w, w.h, c565(L.bg));
        for (uint8_t j = 0; j < L.count; j++)
          if (j != i && overlap(w, L.widgets[j])) forceW_[j] = true;
        st.shown = false;
      }
      forceW_[i] = true;
    }
    st.rsig = rs;
    res_[i] = r;
  }
  // 2) desenho, na ordem da lista (de baixo para cima)
  for (uint8_t i = 0; i < L.count; i++) {
    const Widget& w = L.widgets[i];
    if (!res_[i].visible) continue;
    if (touchesMask(w)) {
      if (force || forceW_[i]) forceW_[i] = true;  // redesenha quando a região for liberada
      continue;
    }
    bool f = force || forceW_[i];
    forceW_[i] = false;
    Widget eff = w;
    eff.color = res_[i].fg;
    eff.bg = res_[i].bg;
    if (w.border) {  // conteúdo dentro da borda
      int b = w.border;
      eff.x += b;
      eff.y += b;
      eff.w = w.w - 2 * b > 1 ? w.w - 2 * b : 1;
      eff.h = w.h - 2 * b > 1 ? w.h - 2 * b : 1;
      eff.radius = w.radius > b ? w.radius - b : 0;
    }
    uint32_t w0 = micros();
    drawWidget(eff, states_[i], now, src, f);
    if (f) {
      states_[i].shown = true;
      for (int k = 0; k < w.border; k++) {
        int rr = w.radius > k ? w.radius - k : 0;
        lcd.drawRoundRect(w.x + k, w.y + k, w.w - 2 * k, w.h - 2 * k, rr, c565(w.borderColor));
      }
      // quem está por cima e encosta neste precisa ser redesenhado
      if (!force)
        for (uint8_t j = i + 1; j < L.count; j++)
          if (overlap(w, L.widgets[j])) forceW_[j] = true;
    }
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
    case W_VALUE:
      drawValue(w, st, now, src, force);
      break;
    case W_PROGRESS:
    case W_BAR:
      drawBarLike(w, st, src, force);
      break;
    case W_RECT:
      if (force) {
        auto& lcd = display::lcd();
        uint16_t c = c565(w.color);
        if (w.shape == SH_CIRCLE) {
          int r = (w.w < w.h ? w.w : w.h) / 2;
          lcd.fillCircle(w.x + w.w / 2, w.y + w.h / 2, r, c);
        } else if (w.shape == SH_RECT) {
          lcd.fillRect(w.x, w.y, w.w, w.h, c);
        } else {
          lcd.fillRoundRect(w.x, w.y, w.w, w.h, w.radius, c);
        }
      }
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
  drawTextStr(w, st, now, text, sizeof(text), force);
}

// prefixo + valor formatado + unidade (como o "texto dinâmico" do ShiftLight)
void Renderer::drawValue(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force) {
  char num[24];
  float v;
  if (src.num(w.bind, &v)) formatValue(num, sizeof(num), w.fmt, v * w.mul, w.dec);
  else unavailableText(num, sizeof(num), w.fmt, w.dec);
  char text[MAX_VALUE_LEN + MAX_TEXT_LEN];
  snprintf(text, sizeof(text), "%s%s%s", w.text, num, w.unit);
  drawTextStr(w, st, now, text, sizeof(text), force);
}

void Renderer::drawTextStr(const Widget& w, State& st, uint32_t now, char* text, size_t cap, bool force) {
  const int pad = w.radius ? 3 : 0;  // caixa arredondada: o texto não encosta na borda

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
  bool overflow = st.textW > w.w - 2 * pad;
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
      if (lcd.textWidth(text) + ell <= w.w - 2 * pad) break;
    }
    strlcat(text, "...", cap);
  }

  uint16_t fg = c565(w.color), bg = c565(w.bg);
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    if (w.radius) {
      s->fillScreen(c565(layout_->bg));
      s->fillRoundRect(0, -by, w.w, w.h, w.radius, bg);
    } else {
      s->fillScreen(bg);
    }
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
      s->drawString(text, w.w - 1 - pad, cy);
    } else {
      s->setTextDatum(middle_left);
      s->drawString(text, pad, cy);
    }
    s->pushSprite(&lcd, w.x, w.y + by);
  }
}

// --- barras -------------------------------------------------------------------
void Renderer::drawBarLike(const Widget& w, State& st, ValueSource& src, bool force) {
  float v = 0, frac = 0;
  bool has = fraction(w, src, &v, &frac);
  bool warn = has && w.warn >= 0 && v >= w.warn;
  bool vertical = w.type == W_BAR && (w.dir == D_BTT || w.dir == D_TTB);
  int len = vertical ? w.h : w.w;
  int q = !has ? -1 : (w.type == W_BAR && w.segs ? (int)lroundf(frac * w.segs) : (int)lroundf(frac * len));
  uint32_t sig = mix(mix((uint32_t)(q + 1), warn), w.color);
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
    } else if (w.segs) {
      int n = w.segs, g = w.gap;
      for (int i = 0; i < n; i++) {
        int a = i * (len + g) / n, e = (i + 1) * (len + g) / n - g;
        int idx = (w.dir == D_RTL || w.dir == D_BTT) ? n - 1 - i : i;
        uint16_t c = q > idx ? fg : track;
        if (vertical) s->fillRoundRect(0, a - by, w.w, e - a, w.radius, c);
        else s->fillRoundRect(a, -by, e - a, w.h, w.radius, c);
      }
    } else {
      s->fillRoundRect(0, -by, w.w, w.h, w.radius, track);
      if (q > 0) {
        switch (w.dir) {
          case D_RTL: s->fillRoundRect(w.w - q, -by, q, w.h, w.radius, fg); break;
          case D_BTT: s->fillRoundRect(0, w.h - q - by, w.w, q, w.radius, fg); break;
          case D_TTB: s->fillRoundRect(0, -by, w.w, q, w.radius, fg); break;
          case D_CENTER: {
            int mid = w.w / 2;
            if (q >= mid) s->fillRect(mid, -by, q - mid, w.h, fg);
            else s->fillRect(q, -by, mid - q, w.h, fg);
            s->fillRect(mid - 1, -by, 2, w.h, fg);
            break;
          }
          default: s->fillRoundRect(0, -by, q, w.h, w.radius, fg); break;
        }
      }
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

// Ponteiro em arco. Ângulos como no ShiftLight: 0° = para cima, sentido horário
// (LovyanGFX usa 0° = direita, por isso -90). Estilo "arco" redesenha só a parte que mudou,
// direto no display; "ponteiro" e "segmentos" redesenham por faixas (sem flicker).
static void gaugeTicks(lgfx::LovyanGFX* d, const Widget& w, int cx, int cy, int r0, uint16_t c) {
  if (w.ticks < 2) return;
  for (int i = 0; i < w.ticks; i++) {
    float a = (w.a0 + w.sweep * (float)i / (w.ticks - 1)) * (float)M_PI / 180.0f;
    float s = sinf(a), co = -cosf(a);
    float ra = r0 - 3, rb = r0 - 11;
    d->drawWideLine(cx + s * ra, cy + co * ra, cx + s * rb, cy + co * rb, 1.0f, c);
  }
}

void Renderer::gaugeCenter(const Widget& w, State& st, ValueSource& src, bool warn, int r0, bool force) {
  if (!w.text[0] && !w.label[0]) return;
  char text[MAX_VALUE_LEN + MAX_TEXT_LEN] = "";
  if (w.text[0]) widgetText(w, src, text, sizeof(text));
  uint32_t th2 = mix(fnv(text), warn) | 1;
  if (th2 == st.textHash && !force) return;
  st.textHash = th2;
  int iw = (int)(r0 * 1.3f), ih = (int)(r0 * 1.1f);
  if (iw > display::BAND_W) iw = display::BAND_W;
  if (iw < 8 || ih < 8) return;
  int cx = w.x + w.w / 2, cy = w.y + w.h / 2;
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
    s->pushSprite(&display::lcd(), cx - iw / 2, cy - ih / 2 + by);
  }
}

void Renderer::drawGauge(const Widget& w, State& st, ValueSource& src, bool force) {
  float v = 0, frac = 0;
  bool has = fraction(w, src, &v, &frac);
  bool warn = has && w.warn >= 0 && v >= w.warn;
  auto& lcd = display::lcd();
  int r1 = (w.w < w.h ? w.w : w.h) / 2 - 1;
  int th = w.thick ? w.thick : (w.radius ? w.radius : (r1 / 6 > 4 ? r1 / 6 : 4));
  if (th > r1) th = r1;
  int r0 = r1 - th;
  int cx = w.x + w.w / 2, cy = w.y + w.h / 2;
  float base = w.a0 - 90.0f;
  uint16_t fg = c565(warn ? kWarnColor : w.color), track = c565(w.color2);

  if (w.style == GS_ARC) {
    int ang = has ? (int)lroundf(frac * w.sweep) : 0;
    int last = st.lastOffset;  // ângulo desenhado + 1000*warn
    bool lastWarn = last >= 1000;
    int lastAng = last % 1000;
    bool full = force || warn != lastWarn;
    if (full) {
      lcd.fillRect(w.x, w.y, w.w, w.h, c565(w.bg));
      lcd.fillArc(cx, cy, r0, r1, base, base + w.sweep, track);
      if (ang > 0) lcd.fillArc(cx, cy, r0, r1, base, base + ang, fg);
      gaugeTicks(&lcd, w, cx, cy, r0, fg);
    } else if (ang > lastAng) {
      lcd.fillArc(cx, cy, r0, r1, base + lastAng, base + ang, fg);
    } else if (ang < lastAng) {
      lcd.fillArc(cx, cy, r0, r1, base + ang, base + lastAng, track);
    }
    st.lastOffset = ang + (warn ? 1000 : 0);
    gaugeCenter(w, st, src, warn, w.ticks >= 2 ? r0 - 12 : r0, full);
    return;
  }

  // ponteiro / segmentos: redesenho por faixas
  int q = !has ? -1 : (w.style == GS_SEGMENTS && w.segs ? (int)lroundf(frac * w.segs) : (int)lroundf(frac * w.sweep));
  char text[MAX_VALUE_LEN + MAX_TEXT_LEN] = "";
  if (w.text[0]) widgetText(w, src, text, sizeof(text));
  uint32_t sig = mix(mix(mix((uint32_t)(q + 2), warn), fnv(text)), w.color);
  if (!force && sig == st.sig) return;
  st.sig = sig;
  int lx = w.w / 2, ly = w.h / 2;
  uint16_t bg = c565(w.bg), needle = c565(w.needle);
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    s->fillScreen(bg);
    int y0 = ly - by;
    if (w.style == GS_SEGMENTS && w.segs) {
      int n = w.segs;
      float gap = 3.0f, seg = (w.sweep - gap * (n - 1)) / n;
      for (int i = 0; i < n; i++) {
        float a = base + i * (seg + gap);
        s->fillArc(lx, y0, r0, r1, a, a + seg, q > i ? fg : track);
      }
    } else {
      s->fillArc(lx, y0, r0, r1, base, base + w.sweep, track);
    }
    gaugeTicks(s, w, lx, y0, r0, fg);
    if (w.style == GS_NEEDLE && q >= 0) {
      float a = (w.a0 + q) * (float)M_PI / 180.0f;
      float sn = sinf(a), co = -cosf(a);
      float len = r1 - th * 0.5f;
      s->drawWideLine(lx, y0, lx + sn * len, y0 + co * len, 1.5f, needle);
      s->fillCircle(lx, y0, 6, needle);
    }
    if (text[0]) {
      s->setFont(display::font(w.font));
      s->setTextColor(warn ? c565(kWarnColor) : c565(0xFFFFFF));
      s->setTextDatum(middle_center);
      int ty = w.style == GS_NEEDLE ? y0 + r0 / 2 : y0 - (w.label[0] ? 6 : 0);
      s->drawString(text, lx, ty);
    }
    if (w.label[0]) {
      s->setFont(display::font(1));
      s->setTextColor(c565(kLabelColor));
      s->setTextDatum(bottom_center);
      s->drawString(w.label, lx, y0 + (int)(r0 * 0.55f) + (w.style == GS_NEEDLE ? 14 : 0));
    }
    s->pushSprite(&lcd, w.x, w.y + by);
  }
}

// Luz de troca (igual ao ShiftLight): modo automático (RPM de troca do jogo, ou % do RPM máximo,
// ou luzes de giro do jogo), manual (RPM inicial/de troca) ou legado (bind + low/warn).
// No ponto de troca todos piscam em `color`; apagados usam `color2`.
void Renderer::drawShift(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force) {
  int n = w.n ? w.n : 10;
  ShiftResult r{0, false, false};
  if (w.mode == SM_LEGACY) {
    float v = 0;
    r.available = src.num(w.bind, &v);
    float start = w.hasLow ? w.low : w.maxv * 0.6f;
    float end = w.warn >= 0 ? w.warn : w.maxv * 0.95f;
    r.atShift = r.available && v >= end;
    if (r.available && !r.atShift && v >= start) {
      float step = n > 1 ? (end - start) / n : (end - start);
      int lit = 1 + (int)((v - start) / (step > 0 ? step : 1));
      r.lit = lit > n ? n : lit;
    }
    if (r.atShift) r.lit = n;
  } else {
    ShiftInput in{};
    in.hasRpm = src.num("tel.rpm", &in.rpm);
    in.hasShift = src.num("tel.rpm_shift", &in.rpmShift);
    in.hasMax = src.num("tel.rpm_max", &in.rpmMax);
    in.hasRevPct = src.num("tel.rev_lights_pct", &in.revPct);
    r = shiftCompute(w, in);
  }
  int flash = r.atShift ? (blinkOn(now, w.hz) ? 1 : 2) : 0;
  uint32_t sig = mix(mix((uint32_t)r.lit, flash), w.color);
  if (!force && sig == st.sig) return;
  st.sig = sig;
  int g = w.gap;
  bool vertical = w.h > w.w;
  int len = vertical ? w.h : w.w;
  uint16_t off = c565(w.color2), bg = c565(w.bg);
  const Layout& L = *layout_;
  for (int by = 0; by < w.h; by += display::BAND_H) {
    int bh = w.h - by < display::BAND_H ? w.h - by : display::BAND_H;
    LGFX_Sprite* s = display::band(w.w, bh);
    if (!s) return;
    s->fillScreen(bg);
    for (int i = 0; i < n; i++) {
      int a = i * (len + g) / n, e = (i + 1) * (len + g) / n - g;
      uint16_t c;
      if (flash == 1) {
        c = c565(w.color);
      } else if (flash == 2) {
        c = off;
      } else if (shiftSegmentOn(i, n, r.lit, w.dir)) {
        if (w.colCount) c = c565(L.cols[w.colStart + (i < w.colCount ? i : w.colCount - 1)]);
        else c = i < n * 5 / 10 ? c565(0x22C55E) : (i < n * 8 / 10 ? c565(0xFACC15) : c565(kAlertColor));
      } else {
        c = off;
      }
      int sx = vertical ? 0 : a, sy = (vertical ? a : 0) - by;
      int sw = vertical ? w.w : e - a, sh = vertical ? e - a : w.h;
      int m = sw < sh ? sw : sh;
      if (w.shape == SH_CIRCLE) s->fillCircle(sx + sw / 2, sy + sh / 2, m / 2, c);
      else if (w.shape == SH_ROUND) s->fillRoundRect(sx, sy, sw, sh, m / 4, c);
      else if (w.shape == SH_RECT) s->fillRect(sx, sy, sw, sh, c);
      else s->fillRoundRect(sx, sy, sw, sh, w.radius, c);
    }
    s->pushSprite(&display::lcd(), w.x, w.y + by);
  }
}
