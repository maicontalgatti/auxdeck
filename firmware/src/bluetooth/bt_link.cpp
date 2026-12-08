#include "bt_link.h"

#include <Arduino.h>
#include <BluetoothSerial.h>
#include <esp_bt.h>
#include <esp_bt_device.h>
#include <esp_gap_bt_api.h>
#include <esp_mac.h>
#include <esp_spp_api.h>
#include <string.h>

#include "config.h"

// Permite voltar ao servidor SPP padrão da biblioteca caso algum Windows não
// negocie o servidor seguro (diagnóstico). Padrão: seguro.
#ifndef BT_SECURE_SERVER
#define BT_SECURE_SERVER 1
#endif

namespace bt {

static BluetoothSerial serialBt_;
static char name_[32];

static volatile bool secureServer_ = false;
static volatile bool restartPending_ = false;
static volatile uint32_t clientHandle_ = 0;
static volatile bool authorized_ = false;

static volatile bool cfmPending_ = false;
static esp_bd_addr_t cfmAddr_;
static volatile uint32_t cfmCode_ = 0;
static volatile uint32_t cfmSince_ = 0;
static volatile uint32_t pairingUntil_ = 0;
static volatile int bondCache_ = 0;
static volatile uint8_t pairResult_ = 0;
static volatile bool scanDirty_ = true;
static bool discoverable_ = true;
static uint32_t lastBondRefresh_ = 0;

static bool pairingOpenNow() { return bondCache_ == 0 || (int32_t)(pairingUntil_ - millis()) > 0; }

static bool isBonded(const uint8_t* bda) {
  int n = esp_bt_gap_get_bond_device_num();
  if (n <= 0) return false;
  if (n > 16) n = 16;
  esp_bd_addr_t list[16];
  if (esp_bt_gap_get_bond_device_list(&n, list) != ESP_OK) return false;
  for (int i = 0; i < n; i++)
    if (memcmp(list[i], bda, ESP_BD_ADDR_LEN) == 0) return true;
  return false;
}

// Substitui o callback GAP da biblioteca (que aceitaria PIN fixo "1234").
static void gapCb(esp_bt_gap_cb_event_t ev, esp_bt_gap_cb_param_t* p) {
  switch (ev) {
    case ESP_BT_GAP_AUTH_CMPL_EVT:
      pairResult_ = (p->auth_cmpl.stat == ESP_BT_STATUS_SUCCESS) ? 1 : 2;
      cfmPending_ = false;
      if (p->auth_cmpl.stat == ESP_BT_STATUS_SUCCESS) {
        bondCache_ = esp_bt_gap_get_bond_device_num();
        pairingUntil_ = millis();  // fecha a janela: um dispositivo por vez
        scanDirty_ = true;
      }
      break;
    case ESP_BT_GAP_PIN_REQ_EVT: {  // pareamento legado: recusado
      esp_bt_pin_code_t pin;
      memset(pin, 0, sizeof(pin));
      esp_bt_gap_pin_reply(p->pin_req.bda, false, 0, pin);
      break;
    }
    case ESP_BT_GAP_CFM_REQ_EVT:
      if (pairingOpenNow() && !cfmPending_) {
        memcpy(cfmAddr_, p->cfm_req.bda, sizeof(esp_bd_addr_t));
        cfmCode_ = p->cfm_req.num_val;
        cfmSince_ = millis();
        cfmPending_ = true;
      } else {
        esp_bt_gap_ssp_confirm_reply(p->cfm_req.bda, false);
      }
      break;
    case ESP_BT_GAP_KEY_REQ_EVT:  // ESP32 não tem teclado: recusa entrada de passkey
      esp_bt_gap_ssp_passkey_reply(p->key_req.bda, false, 0);
      break;
    default:
      break;
  }
}

static void sppCb(esp_spp_cb_event_t ev, esp_spp_cb_param_t* p) {
  switch (ev) {
    case ESP_SPP_START_EVT:
#if BT_SECURE_SERVER
      if (!secureServer_ && !restartPending_) {
        restartPending_ = true;
        esp_spp_stop_srv();
      }
#endif
      break;
    case ESP_SPP_SRV_STOP_EVT:
      if (restartPending_) {
        restartPending_ = false;
        secureServer_ = true;
        esp_spp_start_srv(ESP_SPP_SEC_AUTHENTICATE | ESP_SPP_SEC_ENCRYPT, ESP_SPP_ROLE_SLAVE, 0, "ESP32SPP");
      }
      break;
    case ESP_SPP_SRV_OPEN_EVT:
      if (p->srv_open.status != ESP_SPP_SUCCESS) break;
      if (clientHandle_ != 0) break;  // a biblioteca já recusa a 2ª conexão
      if (isBonded(p->srv_open.rem_bda)) {
        clientHandle_ = p->srv_open.handle;
        authorized_ = true;
      } else {
        esp_spp_disconnect(p->srv_open.handle);  // não pareado: derruba
      }
      break;
    case ESP_SPP_CLOSE_EVT:
      if (p->close.handle == clientHandle_) {
        clientHandle_ = 0;
        authorized_ = false;
      }
      break;
    default:
      break;
  }
}

bool begin() {
  uint8_t mac[6];
  esp_read_mac(mac, ESP_MAC_BT);
  snprintf(name_, sizeof(name_), "%s-%02X%02X", BT_NAME_PREFIX, mac[4], mac[5]);
  // Só Bluetooth Clássico: o btStart() do Arduino 2.0.17 liga o controlador em modo
  // duplo (BTDM) e reserva a RAM do BLE, que não usamos. Iniciamos o controlador aqui
  // em modo clássico, depois de devolver a memória do BLE ao heap; o btStart()
  // chamado por BluetoothSerial::begin() vê o controlador já ativo e não refaz.
  if (esp_bt_controller_get_status() == ESP_BT_CONTROLLER_STATUS_IDLE) {
    esp_bt_controller_mem_release(ESP_BT_MODE_BLE);
    esp_bt_controller_config_t cfg = BT_CONTROLLER_INIT_CONFIG_DEFAULT();
    cfg.mode = ESP_BT_MODE_CLASSIC_BT;
    if (esp_bt_controller_init(&cfg) != ESP_OK) return false;
    if (esp_bt_controller_enable(ESP_BT_MODE_CLASSIC_BT) != ESP_OK) return false;
  }
  serialBt_.enableSSP();
  serialBt_.register_callback(sppCb);
  if (!serialBt_.begin(name_)) return false;
  esp_bt_gap_register_callback(gapCb);
  bondCache_ = esp_bt_gap_get_bond_device_num();
  scanDirty_ = true;
  return true;
}

void loop(uint32_t now) {
  if (now - lastBondRefresh_ > 2000) {
    lastBondRefresh_ = now;
    bondCache_ = esp_bt_gap_get_bond_device_num();
    // a biblioteca liga a descoberta no SPP_INIT (assíncrono): reaplica nossa política
    bool want = pairingOpenNow();
    if (want != discoverable_ || scanDirty_) {
      discoverable_ = want;
      scanDirty_ = false;
      esp_bt_gap_set_scan_mode(ESP_BT_CONNECTABLE, want ? ESP_BT_GENERAL_DISCOVERABLE : ESP_BT_NON_DISCOVERABLE);
    }
  }
  if (cfmPending_ && now - cfmSince_ > PAIRING_CONFIRM_TIMEOUT_MS) confirm(false);
  if (!authorized_ && serialBt_.available()) {
    while (serialBt_.available()) serialBt_.read();  // descarta dados de conexão não autorizada
  }
}

bool connected() { return authorized_; }
int available() { return authorized_ ? serialBt_.available() : 0; }

int read(uint8_t* buf, size_t n) {
  if (!authorized_) return 0;
  size_t i = 0;
  while (i < n && serialBt_.available()) {
    int c = serialBt_.read();
    if (c < 0) break;
    buf[i++] = (uint8_t)c;
  }
  return (int)i;
}

size_t write(const uint8_t* buf, size_t n) {
  if (!authorized_) return 0;
  return serialBt_.write(buf, n);
}

const char* name() { return name_; }
int bondedCount() { return bondCache_; }

void forgetAll() {
  int n = esp_bt_gap_get_bond_device_num();
  if (n > 16) n = 16;
  if (n > 0) {
    esp_bd_addr_t list[16];
    if (esp_bt_gap_get_bond_device_list(&n, list) == ESP_OK)
      for (int i = 0; i < n; i++) esp_bt_gap_remove_bond_device(list[i]);
  }
  if (clientHandle_) esp_spp_disconnect(clientHandle_);
  bondCache_ = 0;
  scanDirty_ = true;
}

void openPairing(uint32_t ms) {
  pairingUntil_ = millis() + ms;
  scanDirty_ = true;
  lastBondRefresh_ = 0;
}

bool pairingOpen() { return pairingOpenNow(); }

uint32_t pairingRemainingMs(uint32_t now) {
  int32_t r = (int32_t)(pairingUntil_ - now);
  return r > 0 ? (uint32_t)r : 0;
}

bool confirmPending(uint32_t* code) {
  if (cfmPending_ && code) *code = cfmCode_;
  return cfmPending_;
}

void confirm(bool accept) {
  if (!cfmPending_) return;
  cfmPending_ = false;
  esp_bt_gap_ssp_confirm_reply(cfmAddr_, accept);
}

uint8_t takePairingResult() {
  uint8_t r = pairResult_;
  pairResult_ = 0;
  return r;
}

}  // namespace bt
