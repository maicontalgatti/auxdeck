// Armazém de variáveis exibíveis ("media.title", "hw.cpu", "tel.rpm"...).
// Mensagens JSON do PC preenchem o armazém; widgets leem por chave.
// Tamanho fixo (MAX_VARS x MAX_VALUE_LEN): sem alocação dinâmica.
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "config.h"

class DataStore {
 public:
  struct Var {
    char key[MAX_KEY_LEN];
    char val[MAX_VALUE_LEN];
    float num;
    bool hasNum;
    bool used;
  };

  // Define texto (copiado e truncado em fronteira UTF-8). Retorna false se o armazém encheu.
  bool setStr(const char* key, const char* val);
  bool setNum(const char* key, float v, uint8_t decimals = 0);
  void erase(const char* key);
  void erasePrefix(const char* prefix);
  const Var* find(const char* key) const;
  const char* get(const char* key) const;  // nullptr se ausente
  bool getNum(const char* key, float* out) const;
  uint32_t version() const { return version_; }
  size_t count() const;

 private:
  Var* slot(const char* key, bool create);
  Var vars_[MAX_VARS] = {};
  uint32_t version_ = 1;
};

// Copia até cap-1 bytes sem partir um caractere UTF-8 ao meio.
size_t utf8Copy(char* dst, size_t cap, const char* src);
