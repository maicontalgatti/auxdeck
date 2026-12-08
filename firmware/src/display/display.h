// Acesso ao painel e a um sprite de faixa reutilizável (sem framebuffer de tela inteira).
#pragma once
#include "lgfx_config.h"

namespace display {

// Faixa de renderização: widgets são desenhados num sprite de até BAND_W x BAND_H
// e enviados ao painel de uma vez (sem flicker). Widgets maiores são desenhados
// em várias faixas. 320 x 48 x 16 bit = 30 KB, alocados uma única vez.
constexpr int BAND_W = 320;
constexpr int BAND_H = 48;

void setRotation(uint8_t r);  // 1 = paisagem (padrão), 0/2 = retrato, 3 = paisagem invertida
void keepAlive();  // reafirma SLPOUT/COLMOD/DISPON/MADCTL (recuperação de reset do painel)
bool begin();
LGFX& lcd();
// Prepara o sprite de faixa com w x h (h <= BAND_H). Retorna nullptr se faltar memória.
LGFX_Sprite* band(int w, int h);

// Fontes do layout: índice 1..6 (pequena ... gigante). Todas cobrem ASCII + Latin-1.
const lgfx::IFont* font(uint8_t idx);

inline uint16_t c565(uint32_t rgb) {
  return lgfx::color565((rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF);
}

}  // namespace display
