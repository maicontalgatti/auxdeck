// LovyanGFX para o módulo "3.2 TFT SPI 240X320 V1.0" (ILI9341), adaptado do
// projeto anterior (dash-jogos), onde cores/orientação foram validadas.
#pragma once
#define LGFX_USE_V1
#include <LovyanGFX.hpp>

#include "board_pins.h"

class LGFX : public lgfx::LGFX_Device {
  lgfx::Panel_ILI9341 _panel;
  lgfx::Bus_SPI _bus;
  lgfx::Light_PWM _light;

 public:
  explicit LGFX(uint32_t write_hz = TFT_SPI_WRITE_HZ) {
    {
      auto cfg = _bus.config();
      cfg.spi_host = SPI3_HOST;  // VSPI (SCK 18, MOSI 23, MISO 19 = pinos nativos)
      cfg.spi_mode = 0;
      cfg.freq_write = write_hz;
      cfg.freq_read = TFT_SPI_READ_HZ;
      cfg.spi_3wire = false;
      cfg.use_lock = true;
      cfg.dma_channel = SPI_DMA_CH_AUTO;
      cfg.pin_sclk = PIN_TFT_SCLK;
      cfg.pin_mosi = PIN_TFT_MOSI;
      cfg.pin_miso = PIN_TFT_MISO;
      cfg.pin_dc = PIN_TFT_DC;
      _bus.config(cfg);
      _panel.setBus(&_bus);
    }
    {
      auto cfg = _panel.config();
      cfg.pin_cs = PIN_TFT_CS;
      cfg.pin_rst = PIN_TFT_RST;
      cfg.pin_busy = -1;
      cfg.panel_width = PANEL_NATIVE_W;
      cfg.panel_height = PANEL_NATIVE_H;
      cfg.offset_x = 0;
      cfg.offset_y = 0;
      cfg.offset_rotation = 0;
      cfg.dummy_read_pixel = 8;
      cfg.dummy_read_bits = 1;
      cfg.readable = true;
      cfg.invert = false;    // validado: cores corretas
      cfg.rgb_order = false; // validado: vermelho/azul corretos
      cfg.dlen_16bit = false;
      cfg.bus_shared = true;  // microSD no mesmo VSPI (não usado nesta versão)
      _panel.config(cfg);
    }
    {  // backlight no GPIO4 (mesma configuração do projeto anterior)
      auto cfg = _light.config();
      cfg.pin_bl = PIN_TFT_BL;
      cfg.invert = false;
      cfg.freq = 12000;
      cfg.pwm_channel = 7;
      _light.config(cfg);
      _panel.setLight(&_light);
    }
    setPanel(&_panel);
  }
};
