#include "datastore.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

size_t utf8Copy(char* dst, size_t cap, const char* src) {
  if (cap == 0) return 0;
  size_t n = strlen(src);
  if (n >= cap) {
    n = cap - 1;
    // recua até o início de um caractere
    while (n > 0 && ((uint8_t)src[n] & 0xC0) == 0x80) n--;
  }
  memcpy(dst, src, n);
  dst[n] = 0;
  return n;
}

DataStore::Var* DataStore::slot(const char* key, bool create) {
  Var* freeSlot = nullptr;
  for (auto& v : vars_) {
    if (v.used && strncmp(v.key, key, MAX_KEY_LEN) == 0) return &v;
    if (!v.used && !freeSlot) freeSlot = &v;
  }
  if (!create || !freeSlot || strlen(key) >= MAX_KEY_LEN) return nullptr;
  memset(freeSlot, 0, sizeof(Var));
  strncpy(freeSlot->key, key, MAX_KEY_LEN - 1);
  freeSlot->used = true;
  return freeSlot;
}

bool DataStore::setStr(const char* key, const char* val) {
  Var* v = slot(key, true);
  if (!v) return false;
  char tmp[MAX_VALUE_LEN];
  utf8Copy(tmp, sizeof(tmp), val ? val : "");
  if (strcmp(tmp, v->val) == 0 && !v->hasNum) return true;
  memcpy(v->val, tmp, sizeof(tmp));
  v->hasNum = false;
  // texto numérico também vira número (ex.: "42") para barras
  char* end = nullptr;
  float f = strtof(v->val, &end);
  if (end && end != v->val && *end == 0) {
    v->num = f;
    v->hasNum = true;
  }
  version_++;
  return true;
}

bool DataStore::setNum(const char* key, float f, uint8_t decimals) {
  Var* v = slot(key, true);
  if (!v) return false;
  char tmp[24];
  snprintf(tmp, sizeof(tmp), "%.*f", decimals, (double)f);
  if (v->hasNum && v->num == f && strcmp(tmp, v->val) == 0) return true;
  strcpy(v->val, tmp);
  v->num = f;
  v->hasNum = true;
  version_++;
  return true;
}

void DataStore::erase(const char* key) {
  Var* v = slot(key, false);
  if (v) {
    v->used = false;
    version_++;
  }
}

void DataStore::erasePrefix(const char* prefix) {
  size_t n = strlen(prefix);
  for (auto& v : vars_) {
    if (v.used && strncmp(v.key, prefix, n) == 0) {
      v.used = false;
      version_++;
    }
  }
}

const DataStore::Var* DataStore::find(const char* key) const {
  for (auto& v : vars_)
    if (v.used && strncmp(v.key, key, MAX_KEY_LEN) == 0) return &v;
  return nullptr;
}

const char* DataStore::get(const char* key) const {
  const Var* v = find(key);
  return v ? v->val : nullptr;
}

bool DataStore::getNum(const char* key, float* out) const {
  const Var* v = find(key);
  if (!v || !v->hasNum) return false;
  *out = v->num;
  return true;
}

size_t DataStore::count() const {
  size_t n = 0;
  for (auto& v : vars_) n += v.used;
  return n;
}
