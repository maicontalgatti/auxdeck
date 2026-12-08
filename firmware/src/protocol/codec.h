// Enquadramento do protocolo: COBS + CRC16 + decodificador incremental.
// C++ puro (sem Arduino): compilado também nos testes nativos (firmware/test).
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace proto {

// Tipos de quadro (espelham desktop/communication/protocol.py)
enum : uint8_t {
  T_JSON = 0x10,
  T_IMG_BEGIN = 0x20,
  T_IMG_CHUNK = 0x21,
  T_JSON_DEV = 0x90,
  T_IMG_ACK = 0xA0,
};

enum : uint8_t {
  IMG_OK = 0,
  IMG_DONE = 1,
  IMG_ERR_CRC = 2,
  IMG_ERR_SIZE = 3,
  IMG_ERR_NO_XFER = 4,
  IMG_ERR_DECODE = 5,
  IMG_GAP = 6,
};

uint16_t crc16(const uint8_t* data, size_t len, uint16_t crc = 0xFFFF);
uint32_t crc32_update(uint32_t crc, const uint8_t* data, size_t len);  // crc inicial 0
inline uint32_t crc32(const uint8_t* d, size_t n) { return crc32_update(0, d, n); }

// Codifica COBS. `out` precisa de len + len/254 + 1 bytes. Retorna o tamanho.
size_t cobsEncode(const uint8_t* in, size_t len, uint8_t* out);
// Decodifica COBS no próprio buffer. Retorna o tamanho, ou -1 se inválido.
int cobsDecodeInPlace(uint8_t* buf, size_t len);

// Monta um quadro completo (com 0x00 final). Retorna o tamanho ou 0 se não couber.
size_t encodeFrame(uint8_t type, const uint8_t* payload, size_t len, uint8_t* out, size_t outCap);
constexpr size_t frameCapacity(size_t payloadLen) {
  return (payloadLen + 3) + (payloadLen + 3) / 254 + 2;
}

class FrameDecoder {
 public:
  // buffer externo de pelo menos frameCapacity(maxPayload) bytes
  FrameDecoder(uint8_t* buf, size_t cap) : buf_(buf), cap_(cap) {}
  // Consome um byte. Retorna true quando um quadro válido ficou pronto
  // (type()/payload()/payloadLen() válidos até o próximo push()).
  bool push(uint8_t b);
  void reset() { len_ = 0; overflow_ = false; }

  uint8_t type() const { return type_; }
  const uint8_t* payload() const { return buf_ + 1; }
  size_t payloadLen() const { return payloadLen_; }

  uint32_t crcErrors = 0;
  uint32_t formatErrors = 0;
  uint32_t overflowErrors = 0;
  uint32_t frames = 0;

 private:
  uint8_t* buf_;
  size_t cap_;
  size_t len_ = 0;
  bool overflow_ = false;
  uint8_t type_ = 0;
  size_t payloadLen_ = 0;
};

inline uint32_t rd32(const uint8_t* p) {
  return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
inline uint16_t rd16(const uint8_t* p) { return (uint16_t)(p[0] | (p[1] << 8)); }
inline void wr32(uint8_t* p, uint32_t v) {
  p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
}

}  // namespace proto
