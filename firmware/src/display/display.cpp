#include "display.h"

#include "fonts_data.h"

namespace display {

static LGFX lcd_;
static LGFX_Sprite band_(&lcd_);
static uint16_t* bandBuf_ = nullptr;

// Fontes VLW mantidas carregadas: só as tabelas de métricas ficam na RAM
// (~1 KB por fonte); os bitmaps são lidos direto da flash.
static lgfx::PointerWrapper fontData_[6];
static lgfx::VLWfont fonts_[6];
static bool fontOk_[6] = {};

static const uint8_t* const kFontArr[6] = {kFontVlw1, kFontVlw2, kFontVlw3, kFontVlw4, kFontVlw5, kFontVlw6};
static const size_t kFontLen[6] = {kFontVlw1Len, kFontVlw2Len, kFontVlw3Len, kFontVlw4Len, kFontVlw5Len,
                                   kFontVlw6Len};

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
  for (int i = 0; i < 6; i++) {
    fontData_[i].set(kFontArr[i], kFontLen[i]);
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
  if (idx < 1 || idx > 6) idx = 2;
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
