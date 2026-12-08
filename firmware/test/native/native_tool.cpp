// Ferramenta de teste nativo: expõe o código C++ do firmware (protocolo, layout,
// templates) por linha de comando, para testes de equivalência com o Python
// (desktop/tests/test_native_firmware.py). Compilada com `zig c++` no PC.
//
//   native_tool encode <tipo_hex> <payload_hex>   -> quadro em hex
//   native_tool decode <fluxo_hex>                -> "tipo payload_hex" por quadro + "crc=N fmt=N ovf=N"
//   native_tool crc32 <hex>                       -> crc32 em hex
//   native_tool layout <arquivo>                  -> "OK n" ou "ERR mensagem"
//   native_tool template <tpl> k=v ...            -> texto expandido
//   native_tool utf8copy <cap> <texto_hex>        -> hex truncado
//   native_tool fmt <fmt> <dec> <valor>...        -> valores formatados (um por linha); "nan" = indisponível
//   native_tool shift <arquivo_layout> <idx> rpm shift max rev   -> "lit at avail" ("-" = ausente)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <string>
#include <vector>

#include "protocol/codec.h"
#include "screens/datastore.h"
#include "screens/layout_model.h"

static std::vector<uint8_t> unhex(const char* s) {
  std::vector<uint8_t> v;
  size_t n = strlen(s);
  for (size_t i = 0; i + 1 < n; i += 2) {
    char b[3] = {s[i], s[i + 1], 0};
    v.push_back((uint8_t)strtoul(b, nullptr, 16));
  }
  return v;
}

static void puthex(const uint8_t* p, size_t n) {
  for (size_t i = 0; i < n; i++) printf("%02x", p[i]);
}

static DataStore g_store;
static const char* resolve(const char* key, void*) { return g_store.get(key); }

int main(int argc, char** argv) {
  if (argc < 2) return 2;
  std::string cmd = argv[1];
  if (cmd == "encode" && argc >= 3) {
    uint8_t type = (uint8_t)strtoul(argv[2], nullptr, 16);
    auto p = unhex(argc >= 4 ? argv[3] : "");
    std::vector<uint8_t> out(2 * proto::frameCapacity(p.size()) + 8);
    size_t n = proto::encodeFrame(type, p.data(), p.size(), out.data(), out.size());
    puthex(out.data(), n);
    printf("\n");
    return n ? 0 : 1;
  }
  if (cmd == "decode" && argc >= 3) {
    auto s = unhex(argv[2]);
    static uint8_t buf[proto::frameCapacity(4096)];
    proto::FrameDecoder d(buf, sizeof(buf));
    for (uint8_t b : s) {
      if (d.push(b)) {
        printf("%02x ", d.type());
        puthex(d.payload(), d.payloadLen());
        printf("\n");
      }
    }
    printf("crc=%u fmt=%u ovf=%u\n", d.crcErrors, d.formatErrors, d.overflowErrors);
    return 0;
  }
  if (cmd == "crc32" && argc >= 3) {
    auto s = unhex(argv[2]);
    printf("%08x\n", proto::crc32(s.data(), s.size()));
    return 0;
  }
  if (cmd == "layout" && argc >= 3) {
    FILE* f = fopen(argv[2], "rb");
    if (!f) return 2;
    std::string js;
    char tmp[1024];
    size_t n;
    while ((n = fread(tmp, 1, sizeof(tmp), f)) > 0) js.append(tmp, n);
    fclose(f);
    static Layout lay;
    char err[128];
    if (parseLayout(js.data(), js.size(), lay, err, sizeof(err))) printf("OK %u\n", lay.count);
    else printf("ERR %s\n", err);
    return 0;
  }
  if (cmd == "template" && argc >= 3) {
    for (int i = 3; i < argc; i++) {
      std::string kv = argv[i];
      size_t eq = kv.find('=');
      if (eq != std::string::npos) g_store.setStr(kv.substr(0, eq).c_str(), kv.substr(eq + 1).c_str());
    }
    char out[256];
    expandTemplate(argv[2], resolve, nullptr, out, sizeof(out));
    printf("%s\n", out);
    return 0;
  }
  if (cmd == "fmt" && argc >= 4) {
    int fmt = atoi(argv[2]), dec = atoi(argv[3]);
    char out[32];
    for (int i = 4; i < argc; i++) {
      if (strcmp(argv[i], "nan") == 0) unavailableText(out, sizeof(out), fmt, dec);
      else formatValue(out, sizeof(out), fmt, strtof(argv[i], nullptr), dec);
      printf("%s\n", out);
    }
    return 0;
  }
  if (cmd == "shift" && argc >= 8) {
    FILE* f = fopen(argv[2], "rb");
    if (!f) return 2;
    std::string js;
    char tmp[1024];
    size_t n;
    while ((n = fread(tmp, 1, sizeof(tmp), f)) > 0) js.append(tmp, n);
    fclose(f);
    static Layout lay;
    char err[128];
    if (!parseLayout(js.data(), js.size(), lay, err, sizeof(err))) {
      printf("ERR %s\n", err);
      return 0;
    }
    const Widget& w = lay.widgets[atoi(argv[3])];
    ShiftInput in{};
    float* vals[4] = {&in.rpm, &in.rpmShift, &in.rpmMax, &in.revPct};
    bool* has[4] = {&in.hasRpm, &in.hasShift, &in.hasMax, &in.hasRevPct};
    for (int k = 0; k < 4; k++) {
      *has[k] = strcmp(argv[4 + k], "-") != 0;
      *vals[k] = *has[k] ? strtof(argv[4 + k], nullptr) : 0;
    }
    ShiftResult r = shiftCompute(w, in);
    printf("%u %d %d\n", r.lit, r.atShift ? 1 : 0, r.available ? 1 : 0);
    return 0;
  }
  if (cmd == "utf8copy" && argc >= 4) {
    size_t cap = strtoul(argv[2], nullptr, 10);
    auto s = unhex(argv[3]);
    std::string src(s.begin(), s.end());
    std::vector<char> out(cap + 1);
    utf8Copy(out.data(), cap, src.c_str());
    puthex((const uint8_t*)out.data(), strlen(out.data()));
    printf("\n");
    return 0;
  }
  return 2;
}
