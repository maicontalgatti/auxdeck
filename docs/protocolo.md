# Protocolo serial — versão 1

Fonte de verdade: `desktop/communication/protocol.py` (PC) e `firmware/src/protocol/codec.*` (ESP32).
A equivalência das duas implementações é testada automaticamente (`desktop/tests/test_native_firmware.py`,
que compila o C++ do firmware no PC com `zig c++`).

O mesmo protocolo roda sobre **Bluetooth Classic SPP** (porta COM virtual do Windows) e sobre **USB serial**
(115200 baud). O transporte é transparente: só muda a porta.

## Enquadramento

```
quadro no fio = COBS( tipo:u8 | payload | crc16:u16le ) 0x00
```

| Item | Valor |
|---|---|
| Delimitador | `0x00` (COBS garante que não aparece dentro do quadro) |
| Integridade por quadro | CRC-16/CCITT-FALSE (poli 0x1021, inicial 0xFFFF) sobre `tipo + payload` |
| Payload máximo | 4096 bytes (quadros maiores são descartados e contados como `overflow`) |
| Endianness | little-endian em todos os campos binários |
| Ressincronização | imediata no próximo `0x00` (lixo, mensagens de boot da ROM e quadros truncados são descartados) |

Herdado do projeto anterior (`dash-jogos`), onde esse enquadramento já foi validado neste ESP32.

## Tipos de quadro

| Tipo | Nome | Direção | Payload |
|---|---|---|---|
| `0x10` | JSON | PC → ESP32 | objeto JSON UTF-8 com campo `type` |
| `0x20` | IMG_BEGIN | PC → ESP32 | `u32 id, u32 tamanho, u32 crc32, u16 largura, u16 altura, u8 formato(1=JPEG)` |
| `0x21` | IMG_CHUNK | PC → ESP32 | `u32 id, u32 offset, bytes (≤ 1024)` |
| `0x90` | JSON | ESP32 → PC | objeto JSON UTF-8 com campo `type` |
| `0xA0` | IMG_ACK | ESP32 → PC | `u32 id, u8 status, u32 próximo_offset` |

## Sessão

1. O PC abre a porta (USB: com DTR/RTS desligados para não reiniciar o ESP32).
2. PC envia `{"type":"hello","proto":1,"nonce":N,"app":"desktop-companion"}` a cada 0,7 s por até 4 s.
3. ESP32 responde `hello_ack` com `app:"esp32-companion"`, `proto`, o mesmo `nonce`, firmware, placa,
   resolução, transporte (`link`), heap livre, nome Bluetooth e limites (`max_payload`, `img_max`).
   * `app` diferente → o PC conclui que a porta é de outro aparelho e tenta a próxima.
   * `proto` diferente → erro claro de versão; o ESP32 não abre a sessão.
4. Sem `hello` válido, o ESP32 ignora qualquer outra mensagem daquele canal.

## Heartbeat e desconexão

| Lado | Regra |
|---|---|
| PC | `ping {n}` a cada 1 s → `pong {n, up}` (mede a latência) |
| PC | nenhum quadro do ESP32 por 4,5 s → fecha a porta e reconecta (espera 1 s, 2 s, 4 s… até 20 s) |
| ESP32 | nenhum quadro do PC por 5 s → canal desconectado; ícone de conexão fica cinza/riscado |
| ESP32 | desconectado há 60 s → mostra a tela Relógio com o status da conexão |

Ao reconectar, o PC reenvia imediatamente o **estado atual** (mídia, hardware, tela e hora): não há fila de
mensagens antigas.

## Mensagens JSON (PC → ESP32)

| `type` | Campos | Efeito |
|---|---|---|
| `hello` | `proto, nonce, app` | handshake |
| `ping` | `n` | heartbeat |
| `time` | `epoch` (UTC, s), `tz_min` | sincroniza o relógio (o ESP32 não usa Wi-Fi/NTP) |
| `media` | `title, artist, album, source, position_ms, duration_ms, playing, artwork_id` | faixa atual. **Campos ausentes = desconhecidos** (o display mostra vazio ou `--`) |
| `media_clear` | — | nada tocando |
| `hw` | qualquer chave → `hw.<chave>` (ex.: `cpu, ram, gpu, gpu_temp, disk, net_down, battery`) | modo Hardware |
| `telemetry` | qualquer chave → `tel.<chave>` (ex.: `rpm, rpm_pct, gear, speed`) | modo Telemetria (expansão futura) |
| `mode` | `mode`: `spotify, hardware, clock, ambient, telemetry` | troca a tela (persistida na NVS) |
| `layout` | `screen, layout{…}` | valida, grava na flash (arquivo temporário + renomear) e aplica |
| `layout_reset` | `screen` | apaga o layout customizado e volta ao embutido |
| `test` | `pattern` | padrão de cores/acentos por 5 s |
| `status_req` | — | ESP32 responde `status` |
| `bt_pair` | — | abre a janela de pareamento por 2 min |
| `bt_forget` | — | esquece todos os computadores pareados |
| `reboot` | — | reinicia o ESP32 |

Exemplo (o mesmo formato pedido na especificação):

```json
{"type":"media","title":"In The End","artist":"Linkin Park","album":"Hybrid Theory",
 "position_ms":132000,"duration_ms":216000,"playing":true,"artwork_id":"a1b2c3d4","source":"Spotify"}
```

A barra de progresso **é calculada localmente** pelo ESP32 (`posição + tempo desde a sincronização`, só
enquanto `playing` e conectado). O PC reenvia a posição a cada 5 s e em toda pausa, retomada, troca de faixa
ou salto (> 1,5 s de diferença).

## Mensagens JSON (ESP32 → PC)

| `type` | Campos |
|---|---|
| `hello_ack` | ver Sessão |
| `pong` | `n, up` |
| `art_req` | `id` (8 dígitos hex) — o ESP32 não tem esta capa |
| `ack` | `ref:"layout", screen, ok, err` |
| `status` | `fw, uptime_s, heap, heap_min, heap_block, screen, frame_us, frame_us_max, crc_err_usb, crc_err_bt, bt_name, bt_bonded, fs_used, fs_total, art_rx, art_cache_hits, art_crc_err, vars` |
| `event` | `event:"mode", mode` — usuário trocou a tela no botão BOOT |
| `error` | `code, msg` |

## Capas de álbum

**Sem Base64**: a imagem vai em binário (Base64 aumentaria o tráfego em 33% e exigiria decodificação extra
no ESP32, sem nenhum benefício num canal que já é binário e protegido por CRC).

1. O PC converte a capa da sessão multimídia (PNG/JPEG de qualquer tamanho) em **JPEG baseline** 4:2:0 do
   tamanho exato do widget (padrão 144×144, ~5–8 KB), reduzindo a qualidade até caber em 16 KB.
2. `artwork_id` = primeiros 32 bits do SHA-1 do JPEG gerado.
3. A mensagem `media` leva só o `artwork_id`. **O ESP32 decide**: se a capa está na RAM ou no cache da flash
   (LittleFS, até 24 capas), desenha; senão envia `art_req`. Assim uma capa nunca é retransmitida à toa,
   inclusive após reconectar ou reiniciar.
4. Transferência com janela deslizante (até 4 blocos de 1 KB sem confirmação):

```
PC  IMG_BEGIN(id, tamanho, crc32, w, h, JPEG) ─────────►
    ◄──────────────────────────────── IMG_ACK(id, OK, próximo_offset)    (0, ou o já recebido = retomada)
PC  IMG_CHUNK(id, off, ≤1024 B) × janela ──────────────►
    ◄──────────────────────────────── IMG_ACK(id, OK, off+n)             por bloco
    ◄──────────────────────────────── IMG_ACK(id, GAP, esperado)         bloco fora de ordem → PC retrocede
    ◄──────────────────────────────── IMG_ACK(id, DONE, tamanho)         CRC32 conferido, salvo no cache
```

| Status | Significado |
|---|---|
| 0 `OK` | continue a partir de `próximo_offset` |
| 1 `DONE` | imagem completa e íntegra (ou já existente) |
| 2 `ERR_CRC` | CRC32 final não confere: descartada (o PC recomeça, até 4 vezes) |
| 3 `ERR_SIZE` | tamanho/dimensões/formato fora dos limites (20 KB, 320×320, JPEG) |
| 4 `ERR_NO_XFER` | bloco sem `IMG_BEGIN` correspondente |
| 5 `ERR_DECODE` | não é JPEG |
| 6 `GAP` | bloco fora de ordem/duplicado: reenvie a partir de `próximo_offset` |

**Recuperação**: sem ACK por 2,5 s, o PC reenvia `IMG_BEGIN`; se o ESP32 ainda tem a transferência parcial
(mesmo id, tamanho e CRC), responde com o offset já recebido e o envio continua de onde parou. Testado com
25% de quadros perdidos (`test_artwork_survives_lost_frames`).

## Limites e validação no ESP32

* Quadro: 4096 B de payload; CRC16 obrigatório.
* JSON: inválido → `error`; campos de tipo errado são ignorados.
* Textos: até 120 bytes UTF-8 (cortados sem partir caracteres); 64 variáveis no máximo.
* Layout: 4096 B, 24 elementos, validação completa antes de gravar; um layout inválido nunca substitui o anterior.
* Imagem: 20 KB, 320×320, apenas JPEG; buffer único alocado no boot.
