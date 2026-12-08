// ESP32 Desktop Companion — firmware principal.
//
// Fluxo: PC (Bluetooth SPP ou USB) -> quadros COBS/CRC -> mensagens JSON/binárias
//        -> DataStore -> Renderer (layout declarativo) -> TFT.
// Sem Wi-Fi: o rádio Wi-Fi nunca é ligado.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <esp_task_wdt.h>
#include <time.h>

#include "bluetooth/bt_link.h"
#include "config.h"
#include "display/artwork.h"
#include "display/display.h"
#include "protocol/codec.h"
#include "screens/datastore.h"
#include "screens/default_layouts.h"
#include "screens/layout_model.h"
#include "screens/renderer.h"
#include "storage/storage.h"

// ---------------------------------------------------------------------------
// Estado global
// ---------------------------------------------------------------------------
static DataStore store;
static Renderer renderer;
static Layout layout;          // layout da tela ativa
static Layout scratchLayout;   // validação de layouts recebidos
static char layoutJson[MAX_LAYOUT_BYTES + 1];

static uint8_t screen = S_SPOTIFY;        // tela escolhida (PC ou botão)
static uint8_t shownScreen = 255;         // tela efetivamente exibida
static bool offlineFallback = false;

// Mídia: posição extrapolada localmente entre sincronizações do PC
static struct {
  bool has;
  bool playing;
  int32_t posMs;
  int32_t durMs;
  uint32_t syncAt;
  uint32_t lastArtReq;
  uint32_t artReqId;
} media = {};

// Relógio sincronizado pelo PC (sem Wi-Fi/NTP)
static struct {
  bool valid;
  int64_t epochAtSync;
  int32_t tzMin;
  uint32_t syncAt;
} clk = {};

// Canais de comunicação
struct Channel {
  const char* name;
  const char* state;  // valor de link.state
  uint8_t* rxBuf;
  proto::FrameDecoder* dec;
  bool session;
  uint32_t lastRx;
};
static uint8_t usbRxBuf[proto::frameCapacity(MAX_PAYLOAD)];
static uint8_t btRxBuf[proto::frameCapacity(MAX_PAYLOAD)];
static proto::FrameDecoder usbDec(usbRxBuf, sizeof(usbRxBuf));
static proto::FrameDecoder btDec(btRxBuf, sizeof(btRxBuf));
static Channel chUsb = {"usb", "usb", usbRxBuf, &usbDec, false, 0};
static Channel chBt = {"bt", "bt", btRxBuf, &btDec, false, 0};
static Channel* active = nullptr;
static uint32_t lastConnectedAt = 0;
static uint8_t txBuf[2 * proto::frameCapacity(1024) + 16];

// Sobreposições (pareamento, testes)
enum Overlay : uint8_t { OV_NONE, OV_PAIR_WAIT, OV_PAIR_CONFIRM, OV_PAIR_RESULT, OV_TEST, OV_FORGET };
static Overlay overlay = OV_NONE;
static uint32_t overlayUntil = 0;
static uint32_t overlaySig = 0;
static uint8_t pairResult = 0;

// ---------------------------------------------------------------------------
// Envio
// ---------------------------------------------------------------------------
static void sendRaw(Channel* ch, uint8_t type, const uint8_t* p, size_t n) {
  if (!ch) return;
  size_t len = proto::encodeFrame(type, p, n, txBuf, sizeof(txBuf));
  if (!len) return;
  if (ch == &chUsb) {
    Serial.write(txBuf, len);
  } else {
    bt::write(txBuf, len);
  }
}

static uint32_t bootHeap[5];

static void sendJson(Channel* ch, JsonDocument& doc) {
  char out[1024];
  size_t n = serializeJson(doc, out, sizeof(out));
  if (n == 0 || n >= sizeof(out)) return;
  sendRaw(ch, proto::T_JSON_DEV, (const uint8_t*)out, n);
}

static void sendImgAck(Channel* ch, uint32_t id, uint8_t status, uint32_t next) {
  uint8_t p[9];
  proto::wr32(p, id);
  p[4] = status;
  proto::wr32(p + 5, next);
  sendRaw(ch, proto::T_IMG_ACK, p, sizeof(p));
}

static void sendError(Channel* ch, const char* code, const char* msg) {
  JsonDocument d;
  d["type"] = "error";
  d["code"] = code;
  d["msg"] = msg;
  sendJson(ch, d);
}

// ---------------------------------------------------------------------------
// Valores calculados (o que não vem pronto do PC)
// ---------------------------------------------------------------------------
static int32_t mediaPosNow(uint32_t now) {
  if (!media.has) return -1;
  int32_t pos = media.posMs;
  bool linkOk = active != nullptr;
  if (media.playing && linkOk) pos += (int32_t)(now - media.syncAt);
  if (media.durMs > 0 && pos > media.durMs) pos = media.durMs;
  return pos < 0 ? 0 : pos;
}

static void fmtTime(int32_t ms, char* out, size_t cap, bool neg = false) {
  int32_t s = ms / 1000;
  if (s >= 3600)
    snprintf(out, cap, "%s%ld:%02ld:%02ld", neg ? "-" : "", (long)(s / 3600), (long)(s / 60 % 60), (long)(s % 60));
  else
    snprintf(out, cap, "%s%ld:%02ld", neg ? "-" : "", (long)(s / 60), (long)(s % 60));
}

static bool localTime(uint32_t now, struct tm* out) {
  if (!clk.valid) return false;
  time_t t = (time_t)(clk.epochAtSync + (int64_t)(now - clk.syncAt) / 1000 + (int64_t)clk.tzMin * 60);
  gmtime_r(&t, out);
  return true;
}

static const char* const kWeekday[] = {"domingo", "segunda-feira", "terça-feira", "quarta-feira",
                                       "quinta-feira", "sexta-feira", "sábado"};
static const char* const kWdShort[] = {"DOM", "SEG", "TER", "QUA", "QUI", "SEX", "SÁB"};
static const char* const kMonth[] = {"janeiro", "fevereiro", "março",    "abril",   "maio",     "junho",
                                     "julho",   "agosto",    "setembro", "outubro", "novembro", "dezembro"};

class AppValues : public ValueSource {
 public:
  uint32_t now = 0;
  char buf[160];

  const char* str(const char* key) override {
    if (strncmp(key, "clock.", 6) == 0 || strncmp(key, "date.", 5) == 0) return timeKey(key);
    if (strncmp(key, "media.", 6) == 0) {
      const char* r = mediaKey(key);
      if (r != (const char*)-1) return r;
    }
    if (strncmp(key, "link.", 5) == 0) return linkKey(key);
    if (strcmp(key, "bt.name") == 0) return bt::name();
    return store.get(key);
  }

  bool num(const char* key, float* out) override {
    if (strcmp(key, "media.progress") == 0) {
      int32_t p = mediaPosNow(now);
      if (p < 0 || media.durMs <= 0) return false;
      *out = (float)p / (float)media.durMs;
      return true;
    }
    return store.getNum(key, out);
  }

 private:
  const char* timeKey(const char* key) {
    struct tm t;
    if (!localTime(now, &t)) return nullptr;
    if (!strcmp(key, "clock.hm")) snprintf(buf, sizeof(buf), "%02d:%02d", t.tm_hour, t.tm_min);
    else if (!strcmp(key, "clock.hms")) snprintf(buf, sizeof(buf), "%02d:%02d:%02d", t.tm_hour, t.tm_min, t.tm_sec);
    else if (!strcmp(key, "date.dm")) snprintf(buf, sizeof(buf), "%02d/%02d", t.tm_mday, t.tm_mon + 1);
    else if (!strcmp(key, "date.full")) snprintf(buf, sizeof(buf), "%02d/%02d/%04d", t.tm_mday, t.tm_mon + 1, t.tm_year + 1900);
    else if (!strcmp(key, "date.weekday")) snprintf(buf, sizeof(buf), "%s", kWeekday[t.tm_wday]);
    else if (!strcmp(key, "date.wd_short")) snprintf(buf, sizeof(buf), "%s", kWdShort[t.tm_wday]);
    else if (!strcmp(key, "date.long")) snprintf(buf, sizeof(buf), "%d de %s", t.tm_mday, kMonth[t.tm_mon]);
    else return nullptr;
    return buf;
  }

  // Retorna (const char*)-1 quando a chave não é calculada (cai no DataStore).
  const char* mediaKey(const char* key) {
    if (!strcmp(key, "media.pos")) {
      int32_t p = mediaPosNow(now);
      if (p < 0) return nullptr;
      fmtTime(p, buf, sizeof(buf));
      return buf;
    }
    if (!strcmp(key, "media.dur")) {
      if (!media.has || media.durMs <= 0) return nullptr;
      fmtTime(media.durMs, buf, sizeof(buf));
      return buf;
    }
    if (!strcmp(key, "media.remaining")) {
      int32_t p = mediaPosNow(now);
      if (p < 0 || media.durMs <= 0) return nullptr;
      fmtTime(media.durMs - p, buf, sizeof(buf), true);
      return buf;
    }
    if (!strcmp(key, "media.state_label")) {
      if (!media.has) return nullptr;
      return media.playing ? "TOCANDO" : "PAUSADO";
    }
    if (!strcmp(key, "media.oneline")) {
      const char* t = store.get("media.title");
      const char* a = store.get("media.artist");
      if (!t || !*t) return nullptr;
      if (a && *a) snprintf(buf, sizeof(buf), "%s · %s", t, a);
      else snprintf(buf, sizeof(buf), "%s", t);
      return buf;
    }
    return (const char*)-1;
  }

  const char* linkKey(const char* key) {
    bool on = active != nullptr;
    if (!strcmp(key, "link.state")) return on ? active->state : "off";
    if (!strcmp(key, "link.name")) return on ? (active == &chBt ? "Bluetooth" : "USB") : "Desconectado";
    if (!strcmp(key, "link.status")) {
      if (on) snprintf(buf, sizeof(buf), "Conectado via %s", active == &chBt ? "Bluetooth" : "USB");
      else if (bt::bondedCount() == 0) snprintf(buf, sizeof(buf), "Pareie no Windows: %s", bt::name());
      else snprintf(buf, sizeof(buf), "Desconectado — aguardando o computador");
      return buf;
    }
    if (!strcmp(key, "link.hint")) {
      if (on) return nullptr;
      if (bt::bondedCount() == 0) snprintf(buf, sizeof(buf), "Pareie: %s", bt::name());
      else snprintf(buf, sizeof(buf), "Aguardando o computador");
      return buf;
    }
    return nullptr;
  }
};
static AppValues values;

// ---------------------------------------------------------------------------
// Telas
// ---------------------------------------------------------------------------
static bool loadScreen(uint8_t s) {
  char err[96];
  size_t n = storage::loadLayout(screenName(s), layoutJson, sizeof(layoutJson));
  if (n && parseLayout(layoutJson, n, layout, err, sizeof(err))) return true;
  const char* def = kDefaultLayouts[s];
  return parseLayout(def, strlen(def), layout, err, sizeof(err));
}

static void showScreen(uint8_t s) {
  if (s >= S__COUNT) s = S_CLOCK;
  if (s == shownScreen) return;
  if (!loadScreen(s)) {
    s = S_CLOCK;
    loadScreen(s);
  }
  shownScreen = s;
  display::setRotation(layout.rot);
  renderer.setLayout(&layout);
}

static void setScreen(uint8_t s, bool persist) {
  if (s >= S__COUNT) return;
  screen = s;
  if (persist) storage::saveMode(s);
}

// ---------------------------------------------------------------------------
// Mensagens JSON
// ---------------------------------------------------------------------------
static void storeObject(const char* prefix, JsonObjectConst obj) {
  char key[MAX_KEY_LEN];
  for (JsonPairConst kv : obj) {
    const char* k = kv.key().c_str();
    if (!strcmp(k, "type")) continue;
    if (snprintf(key, sizeof(key), "%s%s", prefix, k) >= (int)sizeof(key)) continue;
    JsonVariantConst v = kv.value();
    if (v.isNull()) store.erase(key);
    else if (v.is<bool>()) store.setStr(key, v.as<bool>() ? "1" : "0");
    else if (v.is<long>()) store.setNum(key, (float)v.as<long>(), 0);
    else if (v.is<float>()) {
      float f = v.as<float>();
      store.setNum(key, f, fabsf(f) < 10 ? 1 : 0);
    } else if (v.is<const char*>()) store.setStr(key, v.as<const char*>());
  }
}

static void setMediaStr(const char* key, JsonVariantConst v) {
  if (v.is<const char*>() && *v.as<const char*>()) store.setStr(key, v.as<const char*>());
  else store.erase(key);
}

static void requestArt(uint32_t now, bool force) {
  if (!active || !media.artReqId) return;
  if (!force && now - media.lastArtReq < ART_REQ_RETRY_MS) return;
  media.lastArtReq = now;
  JsonDocument d;
  d["type"] = "art_req";
  char id[9];
  snprintf(id, sizeof(id), "%08lx", (unsigned long)media.artReqId);
  d["id"] = id;
  sendJson(active, d);
}

static void handleMedia(JsonObjectConst m, uint32_t now) {
  // Mesma faixa, mesmo estado e tocando: correções pequenas de posição são ruído
  // da estimativa do Windows (±1 s). Aplicá-las faria tempo e barra pularem a cada
  // sincronização; o relógio local do ESP32 é mais estável. Saltos reais (seek,
  // > SEEK_THRESHOLD_MS), pausa, retomada e troca de faixa são aplicados na hora.
  const char* oldTitle = store.get("media.title");
  const char* newTitle = m["title"] | "";
  bool newPlaying = m["playing"] | false;
  int32_t newDur = m["duration_ms"].is<long>() ? (int32_t)m["duration_ms"].as<long>() : 0;
  int32_t newPos = m["position_ms"].is<long>() ? (int32_t)m["position_ms"].as<long>() : 0;
  if (newPos < 0) newPos = 0;
  bool sameTrack = media.has && oldTitle && strcmp(oldTitle, newTitle) == 0 && newDur == media.durMs;
  bool keepLocal = false;
  if (sameTrack && newPlaying && media.playing) {
    int32_t diff = newPos - mediaPosNow(now);
    keepLocal = diff > -SEEK_THRESHOLD_MS && diff < SEEK_THRESHOLD_MS;
  }

  if (!sameTrack && strcmp(oldTitle ? oldTitle : "", newTitle) != 0) renderer.invalidate();  // faixa nova: tela inteira

  setMediaStr("media.title", m["title"]);
  setMediaStr("media.artist", m["artist"]);
  setMediaStr("media.album", m["album"]);
  setMediaStr("media.source", m["source"]);
  media.has = true;
  media.playing = newPlaying;
  store.setStr("media.playing", media.playing ? "1" : "0");
  media.durMs = newDur;
  if (!keepLocal) {
    media.posMs = newPos;
    media.syncAt = now;
  }

  uint32_t artId = 0;
  const char* a = m["artwork_id"] | "";
  if (strlen(a) == 8) artId = strtoul(a, nullptr, 16);
  bool need = artwork::want(artId);
  if (need && artId != media.artReqId) {
    media.artReqId = artId;
    requestArt(now, true);
  } else if (!need) {
    media.artReqId = 0;
  }
}

// --- volume do Windows: aviso discreto por ~2 s ------------------------------
static struct {
  int pct = -1;
  bool muted = false;
  uint32_t until = 0;
  uint32_t sig = 0;
} vol;
static const int16_t VOL_W = 200, VOL_H = 44;  // centralizado embaixo (vale para retrato também)

static void handleAudio(JsonObjectConst m, uint32_t now) {
  if (!m["volume"].is<int>()) return;
  vol.pct = constrain(m["volume"].as<int>(), 0, 100);
  vol.muted = m["muted"] | false;
  store.setNum("audio.volume", vol.pct);
  store.setStr("audio.muted", vol.muted ? "1" : "0");
  if (m["show"] | false) vol.until = now + VOLUME_TOAST_MS;
}

static void drawVolumeToast(uint32_t now) {
  bool show = vol.pct >= 0 && (int32_t)(vol.until - now) > 0 && overlay == OV_NONE;
  if (!show) {
    if (renderer.masked()) renderer.clearMask();
    vol.sig = 0;
    return;
  }
  if (!renderer.masked()) renderer.setMask((display::lcd().width() - VOL_W) / 2, display::lcd().height() - 54, VOL_W, VOL_H);
  uint32_t sig = 1 + vol.pct * 2 + vol.muted;
  if (sig == vol.sig) return;
  vol.sig = sig;
  LGFX_Sprite* s = display::band(VOL_W, VOL_H);
  if (!s) return;
  const uint16_t bg = display::c565(0x000000), card = display::c565(0x282828);
  const uint16_t green = display::c565(0x1DB954), grey = display::c565(0x7A7A7A), track = display::c565(0x4D4D4D);
  s->fillScreen(bg);
  s->fillRoundRect(0, 0, VOL_W, VOL_H, 10, card);
  // alto-falante
  uint16_t ic = vol.muted ? grey : display::c565(0xFFFFFF);
  s->fillRect(14, 17, 6, 10, ic);
  s->fillTriangle(18, 22, 28, 12, 28, 32, ic);
  if (vol.muted) {
    s->drawLine(31, 16, 39, 28, display::c565(0xE5484D));
    s->drawLine(31, 28, 39, 16, display::c565(0xE5484D));
  } else if (vol.pct > 0) {
    s->drawArc(28, 22, 7, 6, 300, 60, ic);
    if (vol.pct > 50) s->drawArc(28, 22, 12, 11, 300, 60, ic);
  }
  // barra
  int bx = 48, bw = 100, by = 20;
  s->fillRoundRect(bx, by, bw, 5, 2, track);
  int fill = vol.muted ? 0 : vol.pct * bw / 100;
  if (fill > 0) s->fillRoundRect(bx, by, fill, 5, 2, green);
  // porcentagem
  char t[8];
  if (vol.muted) strcpy(t, "Mudo");
  else snprintf(t, sizeof(t), "%d%%", vol.pct);
  s->setFont(display::font(2));
  s->setTextColor(vol.muted ? grey : display::c565(0xFFFFFF), card);
  s->setTextDatum(middle_right);
  s->drawString(t, VOL_W - 12, VOL_H / 2);
  s->pushSprite(&display::lcd(), (display::lcd().width() - VOL_W) / 2, display::lcd().height() - 54);
}

static void handleLayout(Channel* ch, JsonObjectConst m) {
  const char* scr = m["screen"] | "";
  int s = screenFromName(scr);
  JsonDocument ack;
  ack["type"] = "ack";
  ack["ref"] = "layout";
  ack["screen"] = scr;
  if (s < 0 || !m["layout"].is<JsonObjectConst>()) {
    ack["ok"] = false;
    ack["err"] = "tela ou layout ausente";
    sendJson(ch, ack);
    return;
  }
  size_t n = serializeJson(m["layout"], layoutJson, sizeof(layoutJson));
  char err[96] = "";
  bool ok = n > 0 && n < sizeof(layoutJson) &&
            parseLayoutObj(m["layout"].as<JsonObjectConst>(), n, scratchLayout, err, sizeof(err));
  if (ok && strcmp(scratchLayout.screen, scr) != 0) {
    ok = false;
    snprintf(err, sizeof(err), "layout é da tela '%s'", scratchLayout.screen);
  }
  if (ok && !storage::saveLayout(scr, layoutJson, n)) {
    ok = false;
    snprintf(err, sizeof(err), "falha ao gravar na flash");
  }
  ack["ok"] = ok;
  if (!ok) ack["err"] = err;
  sendJson(ch, ack);
  if (ok && shownScreen == s) {
    shownScreen = 255;  // força recarga
    showScreen(s);
  }
}

static void drawTestPattern();

static void sendStatus(Channel* ch) {
  JsonDocument d;
  d["type"] = "status";
  d["fw"] = FW_VERSION;
  d["uptime_s"] = millis() / 1000;
  d["heap"] = ESP.getFreeHeap();
  d["heap_min"] = ESP.getMinFreeHeap();
  d["heap_block"] = ESP.getMaxAllocHeap();
  d["frames"] = renderer.frames();
  d["slow20"] = renderer.slow20();
  d["slow40"] = renderer.slow40();
  d["widget_us_max"] = renderer.maxWidgetUs();
  d["widget_slowest"] = renderer.slowestWidget();
  JsonArray bh = d["boot_heap"].to<JsonArray>();  // inicio, display, fs, capa, bt
  for (uint32_t v : bootHeap) bh.add(v);
  d["screen"] = screenName(shownScreen < S__COUNT ? shownScreen : screen);
  d["frame_us"] = renderer.lastFrameUs();
  d["frame_us_max"] = renderer.maxFrameUs();
  d["crc_err_usb"] = usbDec.crcErrors;
  d["crc_err_bt"] = btDec.crcErrors;
  d["bt_name"] = bt::name();
  d["bt_bonded"] = bt::bondedCount();
  uint32_t used, total;
  storage::fsInfo(&used, &total);
  d["fs_used"] = used;
  d["fs_total"] = total;
  auto st = artwork::stats();
  d["art_rx"] = st.received;
  d["art_cache_hits"] = st.cacheHits;
  d["art_crc_err"] = st.crcErrors;
  d["vars"] = store.count();
  sendJson(ch, d);
}

static void handleJson(Channel* ch, const uint8_t* p, size_t n, uint32_t now) {
  JsonDocument doc;
  if (deserializeJson(doc, (const char*)p, n)) {
    sendError(ch, "json", "JSON inválido");
    return;
  }
  JsonObjectConst m = doc.as<JsonObjectConst>();
  const char* type = m["type"] | "";

  if (!strcmp(type, "hello")) {
    JsonDocument r;
    r["type"] = "hello_ack";
    r["app"] = DEVICE_APP_ID;
    r["proto"] = PROTO_VERSION;
    r["nonce"] = m["nonce"];
    r["fw"] = FW_VERSION;
    r["board"] = BOARD_ID;
    r["w"] = SCREEN_W;
    r["h"] = SCREEN_H;
    r["link"] = ch->name;
    r["heap"] = ESP.getFreeHeap();
    r["bt_name"] = bt::name();
    r["max_payload"] = MAX_PAYLOAD;
    r["img_max"] = IMG_MAX_SIZE;
    sendJson(ch, r);
    if ((m["proto"] | 0) != PROTO_VERSION) return;  // PC decide; não abre sessão
    ch->session = true;
    active = ch;
    media.artReqId = 0;
    return;
  }
  if (!ch->session) return;  // tudo o mais exige handshake

  if (!strcmp(type, "ping")) {
    JsonDocument r;
    r["type"] = "pong";
    r["n"] = m["n"];
    r["up"] = now;
    sendJson(ch, r);
  } else if (!strcmp(type, "time")) {
    if (m["epoch"].is<long long>()) {
      clk.epochAtSync = m["epoch"].as<long long>();
      clk.tzMin = m["tz_min"] | 0;
      clk.syncAt = now;
      clk.valid = clk.epochAtSync > 1600000000LL;
    }
  } else if (!strcmp(type, "media")) {
    handleMedia(m, now);
  } else if (!strcmp(type, "media_clear")) {
    store.erasePrefix("media.");
    media = {};
    artwork::want(0);
  } else if (!strcmp(type, "hw")) {
    storeObject("hw.", m);
  } else if (!strcmp(type, "telemetry")) {
    storeObject("tel.", m);
  } else if (!strcmp(type, "telemetry_clear")) {
    store.erasePrefix("tel.");
  } else if (!strcmp(type, "audio")) {
    handleAudio(m, now);
  } else if (!strcmp(type, "mode")) {
    int s = screenFromName(m["mode"] | "");
    if (s >= 0) setScreen(s, true);
  } else if (!strcmp(type, "layout")) {
    handleLayout(ch, m);
  } else if (!strcmp(type, "layout_reset")) {
    int s = screenFromName(m["screen"] | "");
    if (s >= 0) {
      storage::deleteLayout(screenName(s));
      if (shownScreen == s) {
        shownScreen = 255;
        showScreen(s);
      }
    }
  } else if (!strcmp(type, "test")) {
    overlay = OV_TEST;
    overlayUntil = now + 5000;
    overlaySig = 0;
  } else if (!strcmp(type, "status_req")) {
    sendStatus(ch);
    if (m["reset"] | false) renderer.resetStats();
  } else if (!strcmp(type, "bt_pair")) {
    bt::openPairing(PAIRING_WINDOW_MS);
    overlay = OV_PAIR_WAIT;
    overlaySig = 0;
  } else if (!strcmp(type, "bt_forget")) {
    bt::forgetAll();
    overlay = OV_FORGET;
    overlayUntil = now + 3000;
    overlaySig = 0;
  } else if (!strcmp(type, "reboot")) {
    delay(50);
    ESP.restart();
  }
}

static void handleFrame(Channel* ch, uint32_t now) {
  proto::FrameDecoder* d = ch->dec;
  ch->lastRx = now;
  switch (d->type()) {
    case proto::T_JSON:
      handleJson(ch, d->payload(), d->payloadLen(), now);
      break;
    case proto::T_IMG_BEGIN:
    case proto::T_IMG_CHUNK: {
      if (!ch->session) break;
      uint32_t next = 0, id = 0;
      uint8_t st = d->type() == proto::T_IMG_BEGIN ? artwork::onBegin(d->payload(), d->payloadLen(), &next, &id)
                                                   : artwork::onChunk(d->payload(), d->payloadLen(), &next, &id);
      sendImgAck(ch, id, st, next);
      if (st == proto::IMG_DONE && id == media.artReqId) media.artReqId = 0;
      break;
    }
    default:
      break;
  }
}

static void pumpUsb(uint32_t now) {
  uint8_t buf[128];
  int budget = 8;  // limita o tempo gasto por volta do loop
  while (Serial.available() && budget--) {
    int n = Serial.read(buf, sizeof(buf));
    for (int i = 0; i < n; i++)
      if (usbDec.push(buf[i])) handleFrame(&chUsb, now);
  }
}

static void pumpBt(uint32_t now) {
  uint8_t buf[128];
  int budget = 8;
  while (bt::available() && budget--) {
    int n = bt::read(buf, sizeof(buf));
    for (int i = 0; i < n; i++)
      if (btDec.push(buf[i])) handleFrame(&chBt, now);
  }
}

static void updateSessions(uint32_t now) {
  if (!bt::connected()) chBt.session = false;
  for (Channel* ch : {&chUsb, &chBt}) {
    if (ch->session && now - ch->lastRx > LINK_TIMEOUT_MS) ch->session = false;
  }
  if (active && !active->session) active = nullptr;
  if (!active) {
    if (chBt.session) active = &chBt;
    else if (chUsb.session) active = &chUsb;
  }
  if (active) {
    lastConnectedAt = now;
    if (media.artReqId) requestArt(now, false);  // repete pedido de capa pendente
  }
}

// ---------------------------------------------------------------------------
// Sobreposições
// ---------------------------------------------------------------------------
static void drawCentered(const char* s, int y, uint8_t font, uint32_t color) {
  auto& lcd = display::lcd();
  lcd.setFont(display::font(font));
  lcd.setTextColor(display::c565(color), TFT_BLACK);
  lcd.setTextDatum(middle_center);
  lcd.drawString(s, SCREEN_W / 2, y);
}

static void drawTestPattern() {
  auto& lcd = display::lcd();
  const uint32_t cols[] = {0xE22134, 0x1DB954, 0x2D46B9, 0xFFFFFF, 0x000000};
  int w = SCREEN_W / 5;
  for (int i = 0; i < 5; i++) lcd.fillRect(i * w, 0, w, 150, display::c565(cols[i]));
  lcd.fillRect(0, 150, SCREEN_W, 90, TFT_BLACK);
  lcd.drawRect(0, 0, SCREEN_W, SCREEN_H, TFT_WHITE);
  drawCentered("Teste de display 320x240", 175, 3, 0xFFFFFF);
  drawCentered("Ação · Coração · Pão · Ñandú · Über · Ça va", 205, 2, 0xB3B3B3);
}

static void drawOverlay(uint32_t now) {
  uint32_t code = 0;
  uint32_t sig = overlay * 1000003u;
  if (overlay == OV_PAIR_CONFIRM) {
    bt::confirmPending(&code);
    sig ^= code;
  }
  if (overlay == OV_PAIR_WAIT) sig ^= bt::pairingRemainingMs(now) / 1000;
  if (sig == overlaySig) return;
  bool first = overlaySig == 0 || (overlaySig / 1000003u) != overlay;
  overlaySig = sig;
  auto& lcd = display::lcd();
  if (first || overlay != OV_PAIR_WAIT) lcd.fillScreen(TFT_BLACK);
  char line[64];
  switch (overlay) {
    case OV_TEST:
      drawTestPattern();
      break;
    case OV_PAIR_WAIT:
      if (first) {
        drawCentered("Pareamento Bluetooth", 40, 3, 0x1DB954);
        drawCentered("No Windows: Configurações > Bluetooth", 90, 1, 0xB3B3B3);
        drawCentered("> Adicionar dispositivo e escolha:", 110, 1, 0xB3B3B3);
        drawCentered(bt::name(), 140, 3, 0xFFFFFF);
      }
      snprintf(line, sizeof(line), "  Janela aberta por %lu s  ", (unsigned long)(bt::pairingRemainingMs(now) / 1000));
      drawCentered(line, 200, 1, 0x7A7A7A);
      break;
    case OV_PAIR_CONFIRM:
      drawCentered("Confirme o pareamento", 40, 3, 0x1DB954);
      snprintf(line, sizeof(line), "%03lu %03lu", (unsigned long)(code / 1000), (unsigned long)(code % 1000));
      drawCentered(line, 105, 5, 0xFFFFFF);
      drawCentered("O código é igual ao do Windows?", 160, 2, 0xB3B3B3);
      drawCentered("Sim: aperte BOOT  ·  Não: segure BOOT", 190, 1, 0x7A7A7A);
      break;
    case OV_PAIR_RESULT:
      drawCentered(pairResult == 1 ? "Pareado com sucesso" : "Pareamento recusado", 110, 3,
                   pairResult == 1 ? 0x1DB954 : 0xE22134);
      break;
    case OV_FORGET:
      drawCentered("Dispositivos esquecidos", 100, 3, 0xF59B23);
      drawCentered("Pareie novamente pelo Windows", 140, 2, 0xB3B3B3);
      break;
    default:
      break;
  }
}

static void updateOverlay(uint32_t now) {
  uint32_t code;
  uint8_t r = bt::takePairingResult();
  if (r) {
    pairResult = r;
    overlay = OV_PAIR_RESULT;
    overlayUntil = now + 2500;
    overlaySig = 0;
  } else if (bt::confirmPending(&code)) {
    if (overlay != OV_PAIR_CONFIRM) overlaySig = 0;
    overlay = OV_PAIR_CONFIRM;
  } else if (overlay == OV_PAIR_CONFIRM) {
    overlay = OV_NONE;  // expirou ou respondido
  } else if (overlay == OV_PAIR_WAIT && (!bt::pairingOpen() || bt::bondedCount() == 0)) {
    overlay = OV_NONE;  // sem pareados, a dica já aparece nas telas
  }
  if ((overlay == OV_TEST || overlay == OV_PAIR_RESULT || overlay == OV_FORGET) &&
      (int32_t)(now - overlayUntil) > 0) {
    overlay = OV_NONE;
  }
}

// ---------------------------------------------------------------------------
// Botão BOOT: curto = confirmar pareamento / próxima tela; 3 s = janela de
// pareamento; 10 s = esquecer pareados.
// ---------------------------------------------------------------------------
static void handleButton(uint32_t now) {
  static bool down = false;
  static uint32_t downAt = 0, lastChange = 0;
  bool pressed = digitalRead(PIN_BUTTON) == LOW;
  if (pressed != down && now - lastChange > 30) {
    lastChange = now;
    down = pressed;
    if (pressed) {
      downAt = now;
      return;
    }
    uint32_t held = now - downAt;
    if (bt::confirmPending(nullptr)) {
      bt::confirm(held < 1000);
      return;
    }
    if (held >= BTN_FORGET_MS) {
      bt::forgetAll();
      overlay = OV_FORGET;
      overlayUntil = now + 3000;
      overlaySig = 0;
    } else if (held >= BTN_LONG_MS) {
      bt::openPairing(PAIRING_WINDOW_MS);
      overlay = OV_PAIR_WAIT;
      overlaySig = 0;
    } else if (held < 1000) {
      if (overlay == OV_PAIR_WAIT) {
        overlay = OV_NONE;
        return;
      }
      uint8_t next = (screen + 1) % S_TELEMETRY;  // telemetria só por comando do PC
      setScreen(next, true);
      if (active) {
        JsonDocument d;
        d["type"] = "event";
        d["event"] = "mode";
        d["mode"] = screenName(next);
        sendJson(active, d);
      }
    }
  }
}

// ---------------------------------------------------------------------------
void setup() {
  Serial.setRxBufferSize(8192);  // capas chegam em rajadas pela USB
  Serial.begin(115200);
  pinMode(PIN_BUTTON, INPUT_PULLUP);

  bootHeap[0] = ESP.getFreeHeap();
  display::begin();
  bootHeap[1] = ESP.getFreeHeap();
  drawCentered("ESP32 Desktop Companion", 110, 3, 0x1DB954);
  drawCentered("iniciando...", 140, 1, 0x7A7A7A);

  storage::begin();
  bootHeap[2] = ESP.getFreeHeap();
  artwork::begin();
  bootHeap[3] = ESP.getFreeHeap();
  bt::begin();
  bootHeap[4] = ESP.getFreeHeap();

  esp_task_wdt_init(WDT_TIMEOUT_S, true);
  esp_task_wdt_add(nullptr);

  screen = storage::loadMode(S_SPOTIFY);
  if (screen >= S__COUNT) screen = S_SPOTIFY;
  showScreen(S_CLOCK);  // até o PC conectar
}

void loop() {
  uint32_t now = millis();
  esp_task_wdt_reset();

  pumpUsb(now);
  pumpBt(now);
  bt::loop(now);
  updateSessions(now);
  handleButton(now);
  updateOverlay(now);

  static uint32_t lastKeepAlive = 0;
  if (now - lastKeepAlive >= 2000) {
    lastKeepAlive = now;
    display::keepAlive();
  }

  if (overlay != OV_NONE) {
    drawOverlay(now);
    shownScreen = 255;  // ao sair da sobreposição, redesenha a tela
  } else {
    overlaySig = 0;
    // Sem conexão há muito tempo: mostra o relógio (com o status da conexão).
    offlineFallback = !active && (lastConnectedAt == 0 || now - lastConnectedAt > OFFLINE_TO_CLOCK_MS);
    showScreen(offlineFallback ? S_CLOCK : screen);
    values.now = now;
    bool full = renderer.pendingFull();
    renderer.tick(now, values);
    if (full) vol.sig = 0;  // tela redesenhada por inteiro: refaz o aviso por cima
    drawVolumeToast(now);
  }
  delay(2);
}
