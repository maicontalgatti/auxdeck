# Hardware e validação

## Componentes

| Item | Detalhe |
|---|---|
| Microcontrolador | ESP32-D0WD-V3 rev 3.1 (ESP-WROOM-32), 4 MB flash, sem PSRAM — lido por esptool |
| USB | CP2102 (10C4:EA60). Exige o driver Silicon Labs CP210x (`silabser.inf`, instalado como admin via pnputil em 08/12/2026) — aparece como COM3 |
| Display | “3.2 TFT SPI 240X320 V1.0”, ILI9341 (provável — ver A1), touch não montado (sem U2), slot microSD não usado |
| Barramento | VSPI (SPI3): SCK 18, MOSI 23, MISO 19 — pinos nativos, 40 MHz |

## Ligações (não alterar) — mesma montagem do projeto anterior `dash-jogos`

| Display | ESP32 |
|---|---|
| VCC | 3V3 |
| GND | GND |
| CS | GPIO 5 |
| RESET | GPIO 22 |
| DC | GPIO 21 |
| MOSI | GPIO 23 |
| SCK | GPIO 18 |
| MISO | GPIO 19 |
| LED | GPIO 4 (backlight por PWM, ligado em 100%) |

O botão **BOOT** (GPIO0) já existente no DevKit é usado para confirmar pareamento e trocar de tela. Nenhuma
mudança física é necessária.

> A especificação inicial citava CS 27 / DC 25 / RST 33 com LED na alimentação; o usuário confirmou que a
> placa segue a ligação do `dash-jogos` acima. Qualquer mudança futura é feita só em `firmware/include/board_pins.h`.

## Herdado do projeto anterior (registro em `dash-jogos/docs/validacao-hardware.md`)

| Item | Resultado registrado lá |
|---|---|
| Cores (ordem RGB, sem inversão) | ✅ corretas |
| Rotações, sem espelhamento | ✅ |
| ID do controlador (0xD3) | ❌ sem leitura pelo MISO — controlador não confirmado por ID |
| fill 320×240 a 40 MHz | 30,8 ms |
| heap livre (sem Bluetooth) | 327 792 B, maior bloco 110 580 B |
| Gravação | esptool a 115200 baud funcionou; velocidades maiores falharam |

## Fase 1 — roteiro de validação com o firmware `display_test`

```powershell
scripts\firmware.ps1 backup -Port COMx          # OBRIGATÓRIO antes de gravar (preserva o firmware atual)
scripts\firmware.ps1 flash  -Port COMx -Env display_test
scripts\firmware.ps1 monitor -Port COMx         # tecla qualquer avança, 'f' troca 40/27/20 MHz
```

## Registro de validação deste projeto

Legenda: ✅ validado · 🖥️ validado só em software (PC) · ⏳ depende do hardware (ainda não testado)

| # | Verificação | Status | Evidência |
|---|---|---|---|
| F1 | Firmware `companion` compila | ✅ | RAM estática 77,8 KB (23,7%), flash 1,73 MB (56,0%) |
| F2 | Firmware `display_test` compila | ✅ | flash 358 KB |
| F3 | Protocolo C++ ≡ Python (COBS, CRC16/32, decodificador, layouts, templates, UTF-8) | 🖥️ | `test_native_firmware.py` (C++ do firmware compilado com zig) |
| H1 | Display acende com a pinagem 5/21/22 + backlight GPIO4 | ✅ | `display_test` gravado em 08/12/2026; confirmado visualmente pelo usuário |
| H2 | ID do controlador (0xD3) | ❌ | `000000` — sem leitura pelo MISO, igual ao projeto anterior; não impede o uso |
| H3 | Cores, bordas de 1 px, orientação 320×240 | ✅ | faixas vermelho/verde/azul/branco/preto e borda nos 4 lados confirmadas pelo usuário |
| H4 | Benchmark SPI 40 MHz | ✅ | fill 320×240 = 30,8 ms; pushImage 320×24 = 3,4 ms; heap livre 328 076 B (sem BT), maior bloco 110 580 B |
| H5 | Heap livre **com** Bluetooth ativo | ✅ | 44 KB livres, mínimo 38,9 KB, maior bloco 24,5 KB (BT só Clássico, capa 20 KB). Boot: display −42 KB, capa −20 KB, BT −83 KB |
| H6 | Pareamento SSP com Windows (código no display + BOOT) | ⏳ | |
| H7 | Servidor SPP seguro aceito pelo Windows | ⏳ | se falhar: compilar com `-DBT_SECURE_SERVER=0` e registrar |
| H8 | Porta COM de saída abre e faz handshake | ⏳ | |
| H9 | Capa: tempo de transferência por Bluetooth e por USB | ◐ | USB: 2,6–7,5 KB em 0,4–0,8 s; Bluetooth pendente |
| H10 | Acentos e rolagem suave no display real, sem flicker perceptível | ✅ | ~385 quadros/s, 4 quadros > 20 ms em 60 s (capa ao trocar de faixa) |
| H11 | Reconexão: desligar Bluetooth do PC / tirar USB / reiniciar ESP32 | ⏳ | |
| H12 | Uso contínuo por horas (heap mínimo estável) | ⏳ | |

### Observações da gravação (08/12/2026)

* Gravação só a **115200 baud** (`upload_speed` no `platformio.ini`); a 460800 o projeto anterior falhava.
* O backup por `read_flash` falhou com *Corrupt data* mesmo a 115200 e o usuário dispensou o backup:
  **o firmware do `dash-jogos` foi substituído** (pode ser regravado a partir do repositório dele).
* Bytes espúrios (0xFF) apareceram na serial durante o `display_test`: a linha USB desta placa é
  marginal. O `write_flash` confere MD5 por bloco, então o firmware gravado está íntegro. O protocolo do
  companion descarta quadros corrompidos (CRC16) e ressincroniza.

### Ajustes após o uso real (0.2.0)

* **Tela branca** com Bluetooth ativo a 40 MHz: SPI reduzido para 20 MHz + reafirmação do estado do painel a
  cada 2 s + redesenho completo a cada troca de faixa.
* **Engasgos de áudio no PC**: causados pelo `nvidia-smi` (GPU híbrida MX230); com o painel por USB e o
  `nvidia-smi` desligado, o usuário confirmou que os problemas sumiram.
