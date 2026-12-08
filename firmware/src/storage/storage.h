// Persistência: LittleFS (layouts, capas) e NVS (preferências).
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace storage {

bool begin();          // monta LittleFS (formata na primeira vez)
bool fsReady();

// Layout customizado de uma tela. Retorna bytes lidos (0 se não existe).
size_t loadLayout(const char* screen, char* buf, size_t cap);
bool saveLayout(const char* screen, const char* json, size_t len);  // gravação atômica
bool deleteLayout(const char* screen);

uint8_t loadMode(uint8_t def);
void saveMode(uint8_t mode);
bool loadAutoMode(bool def);
void saveAutoMode(bool v);

void fsInfo(uint32_t* used, uint32_t* total);

}  // namespace storage
