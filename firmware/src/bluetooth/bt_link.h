// Bluetooth Classic SPP com pareamento seguro.
//
// Segurança (a BluetoothSerial 2.0.x, sozinha, não faz isto):
// * Secure Simple Pairing com comparação numérica: o código de 6 dígitos aparece no
//   display e no Windows; o pareamento só é aceito apertando o botão BOOT do ESP32.
// * Pareamento legado por PIN é recusado (a biblioteca respondia "1234" sozinha).
// * Novos pareamentos só numa janela de tempo (primeiro uso, ou BOOT segurado 3 s);
//   fora dela o ESP32 não fica visível para descoberta.
// * O servidor SPP é reiniciado exigindo autenticação + criptografia, e conexões de
//   dispositivos que não estão na lista de pareados são derrubadas.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace bt {

bool begin();
void loop(uint32_t now);

bool connected();  // cliente autorizado conectado
int available();
int read(uint8_t* buf, size_t n);
size_t write(const uint8_t* buf, size_t n);

const char* name();
int bondedCount();
void forgetAll();

void openPairing(uint32_t ms);
bool pairingOpen();
uint32_t pairingRemainingMs(uint32_t now);
bool confirmPending(uint32_t* code);
void confirm(bool accept);
// Último evento de pareamento (para o display): 0 nenhum, 1 sucesso, 2 falha
uint8_t takePairingResult();

}  // namespace bt
