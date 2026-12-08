#include "codec.h"

#include <string.h>

namespace proto {

uint16_t crc16(const uint8_t* data, size_t len, uint16_t crc) {
  for (size_t i = 0; i < len; i++) {
    crc ^= (uint16_t)data[i] << 8;
    for (int b = 0; b < 8; b++) crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
  }
  return crc;
}

uint32_t crc32_update(uint32_t crc, const uint8_t* data, size_t len) {
  crc = ~crc;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (int b = 0; b < 8; b++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
  }
  return ~crc;
}

size_t cobsEncode(const uint8_t* in, size_t len, uint8_t* out) {
  size_t o = 1, codeIdx = 0;
  uint8_t code = 1;
  for (size_t i = 0; i < len; i++) {
    if (in[i] == 0) {
      out[codeIdx] = code;
      codeIdx = o++;
      code = 1;
    } else {
      out[o++] = in[i];
      if (++code == 0xFF) {
        out[codeIdx] = code;
        codeIdx = o++;
        code = 1;
        // Espelha o codificador Python: bloco de 254 no fim dos dados não gera bloco vazio.
        if (i + 1 == len) {
          return o - 1;
        }
      }
    }
  }
  out[codeIdx] = code;
  return o;
}

int cobsDecodeInPlace(uint8_t* buf, size_t len) {
  size_t r = 0, w = 0;
  while (r < len) {
    uint8_t code = buf[r];
    if (code == 0) return -1;
    if (r + code > len) return -1;
    r++;
    for (uint8_t i = 1; i < code; i++) buf[w++] = buf[r++];
    if (code < 0xFF && r < len) buf[w++] = 0;
  }
  return (int)w;
}

size_t encodeFrame(uint8_t type, const uint8_t* payload, size_t len, uint8_t* out, size_t outCap) {
  // corpo = tipo | payload | crc16 ; montado no fim de `out` e codificado para o início
  size_t body = len + 3;
  size_t need = frameCapacity(len);
  if (outCap < need + body) return 0;
  uint8_t* tmp = out + need;
  tmp[0] = type;
  if (len) memcpy(tmp + 1, payload, len);
  uint16_t c = crc16(tmp, len + 1);
  tmp[len + 1] = c & 0xFF;
  tmp[len + 2] = c >> 8;
  size_t n = cobsEncode(tmp, body, out);
  out[n++] = 0;
  return n;
}

bool FrameDecoder::push(uint8_t b) {
  if (b != 0) {
    if (overflow_) return false;
    if (len_ >= cap_) {
      overflow_ = true;
      overflowErrors++;
      len_ = 0;
      return false;
    }
    buf_[len_++] = b;
    return false;
  }
  // delimitador
  if (overflow_) {
    overflow_ = false;
    len_ = 0;
    return false;
  }
  if (len_ == 0) return false;
  int n = cobsDecodeInPlace(buf_, len_);
  len_ = 0;
  if (n < 3) {
    formatErrors++;
    return false;
  }
  uint16_t got = (uint16_t)(buf_[n - 2] | (buf_[n - 1] << 8));
  if (crc16(buf_, n - 2) != got) {
    crcErrors++;
    return false;
  }
  type_ = buf_[0];
  payloadLen_ = (size_t)n - 3;
  frames++;
  return true;
}

}  // namespace proto
