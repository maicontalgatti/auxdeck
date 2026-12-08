// Parâmetros globais do firmware. Limites espelham desktop/communication/protocol.py
// e desktop/layout_editor/model.py.
#pragma once

#define FW_VERSION "0.7.0"
#define PROTO_VERSION 1
#define DEVICE_APP_ID "esp32-companion"
#define BOARD_ID "esp32dev-ili9341-3.2"

#define SCREEN_W 320
#define SCREEN_H 240

// Protocolo
#define MAX_PAYLOAD 4096
#define VOLUME_TOAST_MS 2000  // tempo do aviso de volume na tela
#define SEEK_THRESHOLD_MS 1500  // abaixo disso, mesma faixa tocando: mantém a contagem local
#define IMG_MAX_SIZE (20 * 1024)  // o app gera JPEG ≤ 16 KB; RAM é escassa com Bluetooth
#define IMG_MAX_DIM 320

// Sessão
#define LINK_TIMEOUT_MS 5000           // sem quadros do PC -> desconectado
#define OFFLINE_TO_CLOCK_MS 60000      // desconectado há 60 s -> tela de relógio
#define ART_REQ_RETRY_MS 4000

// Layout
#define MAX_WIDGETS 24
#define MAX_KEY_LEN 24
#define MAX_VALUE_LEN 121
#define MAX_TEXT_LEN 64
#define MAX_VARS 64
#define MAX_LAYOUT_BYTES 4096

// Bluetooth
#define BT_NAME_PREFIX "ESP32-Companion"
#define PAIRING_WINDOW_MS 120000       // janela para novos pareamentos
#define PAIRING_CONFIRM_TIMEOUT_MS 30000

// Botão BOOT
#define BTN_LONG_MS 3000               // abre janela de pareamento
#define BTN_FORGET_MS 10000            // esquece dispositivos pareados

#define WDT_TIMEOUT_S 15
#define ART_CACHE_MAX_FILES 24
