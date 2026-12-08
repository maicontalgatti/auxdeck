// Capas de álbum: recepção em blocos (T_IMG_BEGIN/T_IMG_CHUNK), verificação CRC32,
// cache em LittleFS e desenho via decodificador JPEG do LovyanGFX (TJpgDec).
//
// Memória: um único buffer de IMG_MAX_SIZE (32 KB) alocado no boot. A decodificação
// é feita em blocos de 16x16 pelo TJpgDec (~3 KB de trabalho): não há framebuffer.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace artwork {

bool begin();

// Faixa atual pediu a capa `id` (0 = sem capa). Retorna true se o ESP32 precisa
// pedi-la ao PC (não está em RAM nem no cache da flash).
bool want(uint32_t id);
uint32_t wantedId();
uint32_t shownId();
bool ready();  // capa desejada disponível (RAM ou flash)
bool draw(int x, int y, int w, int h);

// Recepção. Retornam status IMG_* e preenchem nextOffset.
uint8_t onBegin(const uint8_t* p, size_t n, uint32_t* nextOffset, uint32_t* id);
uint8_t onChunk(const uint8_t* p, size_t n, uint32_t* nextOffset, uint32_t* id);

struct Stats {
  uint32_t received, crcErrors, decodeErrors, cacheHits, cacheFiles;
};
Stats stats();

}  // namespace artwork
