// Pinagem da placa — ÚNICO lugar onde os GPIOs são definidos.
//
// Montagem do projeto anterior (dash-jogos / ShiftLight), confirmada pelo usuário
// como a ligação em uso:
//   TFT CS -> GPIO5 | DC -> GPIO21 | RESET -> GPIO22 | LED (backlight) -> GPIO4 (PWM)
//   MOSI -> GPIO23  | SCK -> GPIO18 | MISO -> GPIO19  | VCC -> 3V3
#pragma once

#define PIN_TFT_SCLK 18
#define PIN_TFT_MOSI 23
#define PIN_TFT_MISO 19
#define PIN_TFT_CS 5
#define PIN_TFT_DC 21
#define PIN_TFT_RST 22
#define PIN_TFT_BL 4  // backlight via transistor Q1 do módulo: permite PWM

// Botão BOOT do DevKit (GPIO0, já tem pull-up e vai a GND ao pressionar).
// Usado para confirmar pareamento Bluetooth e trocar de tela. Não exige ligação extra.
#define PIN_BUTTON 0

// 40 MHz funcionou no display_test, mas com o Bluetooth ativo o display ficou branco
// (controlador resetado/corrompido com o ESP32 rodando normalmente). 20 MHz dá margem
// de sinal aos fios jumper; o renderizador por faixas tem folga de sobra.
#ifndef TFT_SPI_WRITE_HZ
#define TFT_SPI_WRITE_HZ 20000000
#endif
#define TFT_SPI_READ_HZ 16000000

#define PANEL_NATIVE_W 240
#define PANEL_NATIVE_H 320
