#include "storage.h"

#include <LittleFS.h>
#include <Preferences.h>

namespace storage {

static bool fsOk_ = false;
static Preferences prefs_;

bool begin() {
  // partição "spiffs" (rótulo padrão do LittleFS no Arduino-ESP32)
  fsOk_ = LittleFS.begin(true);
  if (fsOk_) {
    if (!LittleFS.exists("/layouts")) LittleFS.mkdir("/layouts");
    if (!LittleFS.exists("/art")) LittleFS.mkdir("/art");
  }
  prefs_.begin("companion", false);
  return fsOk_;
}

bool fsReady() { return fsOk_; }

static void layoutPath(const char* screen, char* out, size_t cap) {
  snprintf(out, cap, "/layouts/%s.json", screen);
}

size_t loadLayout(const char* screen, char* buf, size_t cap) {
  if (!fsOk_) return 0;
  char p[48];
  layoutPath(screen, p, sizeof(p));
  File f = LittleFS.open(p, "r");
  if (!f) return 0;
  size_t sz = f.size();
  if (sz == 0 || sz >= cap) {
    f.close();
    return 0;
  }
  size_t n = f.read((uint8_t*)buf, sz);
  f.close();
  buf[n] = 0;
  return n == sz ? n : 0;
}

bool saveLayout(const char* screen, const char* json, size_t len) {
  if (!fsOk_) return false;
  char p[48], tmp[52];
  layoutPath(screen, p, sizeof(p));
  snprintf(tmp, sizeof(tmp), "%s.tmp", p);
  File f = LittleFS.open(tmp, "w");
  if (!f) return false;
  size_t n = f.write((const uint8_t*)json, len);
  f.close();
  if (n != len) {
    LittleFS.remove(tmp);
    return false;
  }
  LittleFS.remove(p);
  return LittleFS.rename(tmp, p);
}

bool deleteLayout(const char* screen) {
  if (!fsOk_) return false;
  char p[48];
  layoutPath(screen, p, sizeof(p));
  return !LittleFS.exists(p) || LittleFS.remove(p);
}

uint8_t loadMode(uint8_t def) { return prefs_.getUChar("mode", def); }
void saveMode(uint8_t mode) {
  if (prefs_.getUChar("mode", 255) != mode) prefs_.putUChar("mode", mode);
}
bool loadAutoMode(bool def) { return prefs_.getBool("auto", def); }
void saveAutoMode(bool v) {
  if (prefs_.getBool("auto", !v) != v) prefs_.putBool("auto", v);
}

void fsInfo(uint32_t* used, uint32_t* total) {
  *used = fsOk_ ? LittleFS.usedBytes() : 0;
  *total = fsOk_ ? LittleFS.totalBytes() : 0;
}

}  // namespace storage
