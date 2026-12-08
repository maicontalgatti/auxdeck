#include "artwork.h"

#include <Arduino.h>
#include <LittleFS.h>

#include "config.h"
#include "display.h"
#include "protocol/codec.h"
#include "storage/storage.h"

namespace artwork {

static uint8_t* buf_ = nullptr;
static uint32_t ramId_ = 0, ramSize_ = 0;
static uint32_t wanted_ = 0;
static bool wantedInFlash_ = false;

static struct {
  bool active;
  uint32_t id, size, crc, received;
  uint16_t w, h;
} rx_ = {};

static Stats stats_ = {};

static void pathFor(uint32_t id, char* out, size_t cap) { snprintf(out, cap, "/art/%08lx.jpg", (unsigned long)id); }

bool begin() {
  buf_ = (uint8_t*)malloc(IMG_MAX_SIZE);
  return buf_ != nullptr;
}

static bool inFlash(uint32_t id) {
  if (!storage::fsReady()) return false;
  char p[24];
  pathFor(id, p, sizeof(p));
  return LittleFS.exists(p);
}

bool want(uint32_t id) {
  if (id == wanted_) return id != 0 && ramId_ != id && !wantedInFlash_;
  wanted_ = id;
  wantedInFlash_ = false;
  if (id == 0 || ramId_ == id) return false;
  wantedInFlash_ = inFlash(id);
  if (wantedInFlash_) stats_.cacheHits++;
  return !wantedInFlash_;
}

uint32_t wantedId() { return wanted_; }
uint32_t shownId() { return wanted_; }
bool ready() { return wanted_ != 0 && (ramId_ == wanted_ || wantedInFlash_); }

bool draw(int x, int y, int w, int h) {
  auto& lcd = display::lcd();
  if (wanted_ != 0 && ramId_ == wanted_) {
    return lcd.drawJpg(buf_, ramSize_, x, y, w, h);
  }
  if (wantedInFlash_) {
    char p[24];
    pathFor(wanted_, p, sizeof(p));
    if (lcd.drawJpgFile(LittleFS, p, x, y, w, h)) return true;
    // arquivo corrompido: remove para que seja pedido de novo
    LittleFS.remove(p);
    wantedInFlash_ = false;
    stats_.decodeErrors++;
  }
  return false;
}

static void saveToCache(uint32_t id) {
  if (!storage::fsReady()) return;
  // limite simples de arquivos: remove o primeiro listado quando cheio
  File dir = LittleFS.open("/art");
  if (!dir) {
    LittleFS.mkdir("/art");
    dir = LittleFS.open("/art");
  }
  uint32_t count = 0;
  String victim;
  if (dir) {
    File f = dir.openNextFile();
    while (f) {
      if (!victim.length()) victim = String("/art/") + f.name();
      count++;
      f = dir.openNextFile();
    }
  }
  if (count >= ART_CACHE_MAX_FILES && victim.length()) {
    LittleFS.remove(victim);
    count--;
  }
  // margem de espaço: mantém pelo menos 64 KB livres para layouts
  if (LittleFS.totalBytes() - LittleFS.usedBytes() < 64 * 1024 + ramSize_) return;
  char p[24], tmp[28];
  pathFor(id, p, sizeof(p));
  snprintf(tmp, sizeof(tmp), "%s.tmp", p);
  File f = LittleFS.open(tmp, "w");
  if (!f) return;
  size_t n = f.write(buf_, ramSize_);
  f.close();
  if (n == ramSize_) {
    LittleFS.rename(tmp, p);
    stats_.cacheFiles = count + 1;
  } else {
    LittleFS.remove(tmp);
  }
}

uint8_t onBegin(const uint8_t* p, size_t n, uint32_t* next, uint32_t* idOut) {
  *next = 0;
  if (n < 17) return proto::IMG_ERR_SIZE;
  uint32_t id = proto::rd32(p), size = proto::rd32(p + 4), crc = proto::rd32(p + 8);
  uint16_t w = proto::rd16(p + 12), h = proto::rd16(p + 14);
  uint8_t fmt = p[16];
  *idOut = id;
  if (!buf_ || fmt != 1 || size == 0 || size > IMG_MAX_SIZE || w == 0 || h == 0 || w > IMG_MAX_DIM ||
      h > IMG_MAX_DIM)
    return proto::IMG_ERR_SIZE;
  if (ramId_ == id && ramSize_ == size) {  // já temos esta capa
    *next = size;
    return proto::IMG_DONE;
  }
  if (rx_.active && rx_.id == id && rx_.size == size && rx_.crc == crc) {
    *next = rx_.received;  // retomada
    return proto::IMG_OK;
  }
  rx_ = {true, id, size, crc, 0, w, h};
  ramId_ = 0;  // buffer será sobrescrito
  return proto::IMG_OK;
}

uint8_t onChunk(const uint8_t* p, size_t n, uint32_t* next, uint32_t* idOut) {
  *next = 0;
  if (n < 8) return proto::IMG_ERR_SIZE;
  uint32_t id = proto::rd32(p), off = proto::rd32(p + 4);
  const uint8_t* data = p + 8;
  size_t len = n - 8;
  *idOut = id;
  if (!rx_.active || rx_.id != id) return proto::IMG_ERR_NO_XFER;
  if (off != rx_.received) {
    *next = rx_.received;
    return proto::IMG_GAP;
  }
  if (len > rx_.size - rx_.received) {
    rx_.active = false;
    return proto::IMG_ERR_SIZE;
  }
  memcpy(buf_ + rx_.received, data, len);
  rx_.received += len;
  *next = rx_.received;
  if (rx_.received < rx_.size) return proto::IMG_OK;

  rx_.active = false;
  if (proto::crc32(buf_, rx_.size) != rx_.crc) {
    stats_.crcErrors++;
    return proto::IMG_ERR_CRC;
  }
  if (rx_.size < 4 || buf_[0] != 0xFF || buf_[1] != 0xD8) {
    stats_.decodeErrors++;
    return proto::IMG_ERR_DECODE;
  }
  ramId_ = id;
  ramSize_ = rx_.size;
  stats_.received++;
  saveToCache(id);
  if (wanted_ == id) wantedInFlash_ = true;
  return proto::IMG_DONE;
}

Stats stats() { return stats_; }

}  // namespace artwork
