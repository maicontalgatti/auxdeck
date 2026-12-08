#include "display.h"

#include "fonts_data.h"

namespace display {

static LGFX lcd_;
static LGFX_Sprite band_(&lcd_);
static uint16_t* bandBuf_ = nullptr;

namespace {

inline uint32_t be32(const uint8_t* p) {
  return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

inline uint16_t blend565(uint16_t fg, uint16_t bg, uint32_t a) {
  uint32_t r = (((fg >> 11) & 31) * a + ((bg >> 11) & 31) * (255 - a)) / 255;
  uint32_t g = (((fg >> 5) & 63) * a + ((bg >> 5) & 63) * (255 - a)) / 255;
  uint32_t b = ((fg & 31) * a + (bg & 31) * (255 - a)) / 255;
  return (uint16_t)(r << 11 | g << 5 | b);
}

// O VLWfont do LovyanGFX copia o bitmap de cada glifo para a pilha (alloca(w*h)). Num glifo de
// 140 px isso passa de 8 KB e estoura a pilha da tarefa loop (reinício). Glifos grandes são
// desenhados aqui direto da flash, linha a linha, sem cópia; os pequenos seguem o caminho original.
struct SafeVLWfont : public lgfx::VLWfont {
  const uint8_t* raw = nullptr;
  static constexpr int32_t kMaxStackGlyph = 3072;  // w*h acima disso: desenho próprio

  size_t drawChar(lgfx::LGFXBase* gfx, int32_t x, int32_t y, uint16_t code, const lgfx::TextStyle* style,
                  lgfx::FontMetrics* metrics, int32_t& filled_x) const override {
    uint16_t gi = 0;
    if (!raw || code == 0x20 || style->size_x != 1 || style->size_y != 1 || !getUnicodeIndex(code, &gi))
      return VLWfont::drawChar(gfx, x, y, code, style, metrics, filled_x);
    const uint8_t* hd = raw + 28 + (uint32_t)gi * 28;  // altura, largura, avanço, dY, dX
    int32_t h = (int32_t)be32(hd), w = (int32_t)be32(hd + 4), adv = (int32_t)be32(hd + 8);
    int32_t dY = (int16_t)be32(hd + 12), dX = (int8_t)be32(hd + 16);
    if (w * h <= kMaxStackGlyph) return VLWfont::drawChar(gfx, x, y, code, style, metrics, filled_x);

    const uint8_t* bm = raw + gBitmap[gi];
    uint32_t f8 = style->fore_rgb888, b8 = style->back_rgb888;
    uint16_t fg = lgfx::color565((f8 >> 16) & 0xFF, (f8 >> 8) & 0xFF, f8 & 0xFF);
    uint16_t bg = lgfx::color565((b8 >> 16) & 0xFF, (b8 >> 8) & 0xFF, b8 & 0xFF);
    bool fillbg = f8 != b8;
    y += metrics->y_offset;
    if (fillbg) {
      int32_t left = std::max(filled_x, x + (dX < 0 ? dX : 0));
      int32_t right = x + std::max(w + dX, adv);
      if (right > left) gfx->fillRect(left, y, right - left, metrics->height, bg);
      filled_x = right;
    }
    int32_t cl, ct, cw, ch;
    gfx->getClipRect(&cl, &ct, &cw, &ch);
    int32_t gx = x + dX, gy = y + (maxAscent - dY);
    for (int32_t r = 0; r < h; r++) {
      int32_t yy = gy + r;
      if (yy < ct || yy >= ct + ch) continue;
      const uint8_t* row = bm + (uint32_t)r * w;
      int32_t c = 0;
      while (c < w) {
        uint32_t a = row[c];
        if (a == 0) {
          c++;
          continue;
        }
        if (a == 255) {
          int32_t s = c;
          while (c < w && row[c] == 255) c++;
          gfx->fillRect(gx + s, yy, c - s, 1, fg);
          continue;
        }
        int32_t xx = gx + c;
        if (xx >= cl && xx < cl + cw) {
          uint16_t base = fillbg ? bg : (uint16_t)gfx->readPixel(xx, yy);
          gfx->drawPixel(xx, yy, blend565(fg, base, a));
        }
        c++;
      }
    }
    return adv;
  }
};

}  // namespace

// Fontes VLW mantidas carregadas: só as tabelas de métricas ficam na RAM
// (~1 KB por fonte); os bitmaps são lidos direto da flash.
static lgfx::PointerWrapper fontData_[8];
static SafeVLWfont fonts_[8];
static bool fontOk_[8] = {};

static const uint8_t* const kFontArr[8] = {kFontVlw1, kFontVlw2, kFontVlw3, kFontVlw4, kFontVlw5, kFontVlw6,
                                            kFontVlw7, kFontVlw8};
static const size_t kFontLen[8] = {kFontVlw1Len, kFontVlw2Len, kFontVlw3Len, kFontVlw4Len, kFontVlw5Len,
                                   kFontVlw6Len, kFontVlw7Len, kFontVlw8Len};

static uint8_t rot_ = 1;

void setRotation(uint8_t r) {
  r &= 3;
  if (r == rot_) return;
  rot_ = r;
  lcd_.setRotation(r);
}

bool begin() {
  lcd_.init();
  lcd_.setBrightness(255);  // backlight GPIO4 no máximo
  lcd_.setRotation(1);  // paisagem 320x240 (rotação validada no projeto anterior)
  lcd_.fillScreen(TFT_BLACK);
  for (int i = 0; i < 8; i++) {
    fontData_[i].set(kFontArr[i], kFontLen[i]);
    fonts_[i].raw = kFontArr[i];
    fontOk_[i] = fonts_[i].loadFont(&fontData_[i]);
  }
  // Profundidade definida uma única vez, ANTES de haver buffer: no LovyanGFX,
  // setColorDepth() com buffer presente descarta-o e aloca um sprite novo no heap.
  band_.setColorDepth(16);
  bandBuf_ = (uint16_t*)heap_caps_malloc(BAND_W * BAND_H * 2, MALLOC_CAP_8BIT);
  return bandBuf_ != nullptr && lcd_.width() == 320;
}

LGFX& lcd() { return lcd_; }

LGFX_Sprite* band(int w, int h) {
  if (!bandBuf_ || w <= 0 || h <= 0 || w > BAND_W || h > BAND_H) return nullptr;
  band_.setBuffer(bandBuf_, w, h);  // só reaponta o buffer externo: sem alocação
  return &band_;
}

const lgfx::IFont* font(uint8_t idx) {
  if (idx < 1 || idx > 8) idx = 2;
  if (fontOk_[idx - 1]) return &fonts_[idx - 1];
  return &fonts::Font2;  // fallback ASCII
}


// Reafirma o estado do controlador sem apagar a tela (custa ~10 µs). Se o ILI9341
// foi resetado por ruído/queda de tensão (tela branca), volta a operar; o conteúdo
// é refeito pelo renderizador (redesenho completo na próxima troca de faixa/tela).
void keepAlive() {
  lcd_.startWrite();
  lcd_.writeCommand(0x11);  // SLPOUT (ignorado se já acordado)
  lcd_.writeCommand(0x3A);  // COLMOD
  lcd_.writeData(0x55);     // RGB565
  lcd_.writeCommand(0x29);  // DISPON
  lcd_.endWrite();
  lcd_.setRotation(rot_);   // reenvia MADCTL
}
}  // namespace display
