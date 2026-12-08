# Arquitetura e decisões técnicas

## Fluxo principal

```
 Windows                                                    ESP32 (sem Wi-Fi)
┌───────────────────────────────────────────────┐          ┌──────────────────────────────────────┐
│ Spotify ──► GSMTC (WinRT)                      │          │ BluetoothSerial (SPP seguro) ─┐      │
│              │ media/gsmtc.py (1 Hz, só muda)  │          │ USB Serial (fallback) ────────┤      │
│              ▼                                 │  SPP ou  │                               ▼      │
│ MediaBridge: texto normalizado, capa → JPEG    │   USB    │ FrameDecoder (COBS+CRC16) ×2 canais  │
│              ▼                                 │ ───────► │   ├─ JSON → DataStore (chaves)       │
│ DeviceLink: handshake, ping, estado atual,     │ ◄─────── │   └─ IMG  → artwork (CRC32, LittleFS)│
│   capas sob demanda, reconexão                 │          │ Renderer: layout JSON → widgets      │
│ HardwareMonitor (psutil, nvidia-smi)           │          │   sprite de faixa 320×48, só o que    │
│ UI PySide6 + bandeja + editor + logs           │          │   mudou → TFT ILI9341 (LovyanGFX)    │
└───────────────────────────────────────────────┘          └──────────────────────────────────────┘
```

## Decisões

| # | Decisão | Motivo |
|---|---|---|
| D1 | **Pinagem do projeto anterior `dash-jogos`** (CS 5, DC 21, RST 22, LED/backlight 4 por PWM) | Confirmada pelo usuário como a montagem em uso (substituiu a tabela inicial CS 27/DC 25/RST 33). Tudo em `firmware/include/board_pins.h`. |
| D2 | **LovyanGFX 1.2.7 + espressif32@6.9.0** (Arduino-ESP32 2.0.17) em vez de TFT_eSPI | Driver, rotação e cores já validados neste módulo no projeto anterior; tem decodificador JPEG embutido, sprites com buffer externo e fontes VLW suavizadas. |
| D3 | **Bluetooth Classic SPP** com `BluetoothSerial`, USB como fallback | Pedido do projeto; a porta COM virtual do Windows não exige IP, Wi-Fi, portas de rede nem firewall. BLE não foi necessário (ver “BLE” abaixo). |
| D4 | **Enquadramento COBS + CRC16** (reaproveitado do `dash-jogos`) | Ressincroniza sozinho após ruído/reset; validado no hardware antes. |
| D5 | **JSON para controle, binário para imagens** | JSON é legível e extensível para metadados; imagens em binário evitam os +33% do Base64. |
| D6 | **O ESP32 pede a capa** (`art_req`) pelo `artwork_id` | O PC não precisa adivinhar o que o ESP32 tem; com cache na flash, capas não são retransmitidas nem após reiniciar. |
| D7 | **JPEG baseline do tamanho exato do widget** (144×144, ~5–8 KB) | Decodificado em blocos de 16×16 pelo TJpgDec (~3 KB de RAM), sem framebuffer; JPEG progressivo não é suportado pelo TJpgDec. |
| D8 | **Layout declarativo + renderizador por diferença** | Telas mudam sem recompilar; sem framebuffer de 153 KB; sem flicker (cada elemento é composto num sprite e enviado de uma vez). |
| D9 | **Fontes VLW geradas (Figtree, OFL)** | As fontes do LovyanGFX com acentos são japonesas e pesadas; as latinas não têm acentos. VLW tem antialiasing; o simulador usa o mesmo TTF e tamanhos. 428 KB de flash. |
| D10 | **Partição sem OTA**: app 3 MB, LittleFS 1 MB | Bluedroid + fontes ocupam ~1,7 MB; OTA não é necessária (gravação por USB). |
| D11 | **Progresso calculado no ESP32**, sincronizado a cada 5 s | Barra suave sem tráfego constante; para de avançar se a conexão cair (não inventa). |
| D12 | **Python 3.12 + PySide6 + pywinrt 4.x** | Versões instaladas e testadas aqui: PySide6 6.12.1, winrt-runtime 4.2.1, pyserial 3.5, Pillow 13, psutil 7.2.2, PyInstaller 6.22.3. |
| D13 | **Sessão escolhida por prioridade de AUMID** | `spotify` casa com `Spotify.exe` e com a versão da Store (`SpotifyAB.SpotifyMusic…!Spotify`, confirmada nesta máquina). Outros players entram na lista `source_priority` / opção “outros players”. |
| D14 | **Relógio sincronizado pelo PC** (`time`) | O ESP32 não usa Wi-Fi/NTP; antes da primeira conexão mostra `--:--`. |

## Segurança

| Requisito | Implementação |
|---|---|
| Sem rede corporativa | O Wi-Fi do ESP32 nunca é inicializado; não há credenciais, IPs, portas abertas ou servidores. |
| Sem API do Spotify / Premium / credenciais | Só a sessão multimídia local do Windows (o que aparece no controle de volume). |
| Pareamento seguro, sem PIN fixo | A `BluetoothSerial` 2.0.17 responderia sozinha **PIN "1234"** no pareamento legado e inicia o servidor SPP **sem autenticação**. O firmware substitui o callback GAP: recusa PIN legado e passkey, usa **Secure Simple Pairing com comparação numérica** (código de 6 dígitos no display e no Windows) e só aceita com **o botão BOOT físico**. O servidor SPP é reiniciado com `AUTHENTICATE + ENCRYPT`. |
| Só dispositivos autorizados | Novos pareamentos só na janela de pareamento (primeiro uso, BOOT 3 s ou pedido do app conectado); fora dela o ESP32 não fica visível. Conexões de endereços fora da lista de pareados são derrubadas e seus dados descartados. |
| Validação de mensagens | CRC16 por quadro, CRC32 por imagem, limites de tamanho em tudo (ver `protocolo.md`), JSON e layouts validados antes de usar/gravar. |
| Estabilidade | Watchdog de tarefa (15 s); buffers fixos alocados no boot; gravação atômica na flash; nenhum `malloc` por quadro. |
| Políticas corporativas | Nada tenta contornar bloqueios: se Bluetooth ou USB estiverem bloqueados por política, o app apenas mostra “Desconectado”. O app não exige administrador (configurações em `%APPDATA%`, logs em `%LOCALAPPDATA%`, autostart em `HKCU`). |

## BLE

Avaliado e não implementado nesta versão: SPP funciona com a pilha Bluetooth padrão do Windows e o
`BluetoothSerial` já existe no framework. BLE exigiria um app com WinRT GATT (sem porta COM) e reescrever o
transporte. A arquitetura permite adicioná-lo como mais um `Transport` (o protocolo é independente do meio)
caso o SPP se mostre instável no notebook — isso só pode ser confirmado com o hardware.

## Extensões previstas

* **Outros players**: `desktop/media/base.py` (`KNOWN_SOURCES`, `choose_session`); já funciona com qualquer
  app que publique sessão no Windows (opção “outros players”).
* **Telemetria de jogos**: mensagem `telemetry` → chaves `tel.*` → tela `telemetry` (layout de exemplo já
  existe). Basta um módulo no PC que leia a memória compartilhada do jogo (ex.: Assetto Corsa) e chame
  `link.send({"type":"telemetry", ...})`. O `dash-jogos` já tem adaptadores que podem ser reaproveitados.
* **Novos elementos visuais**: um tipo novo em `layout_model.cpp` + `renderer.cpp` e o espelho em
  `model.py` + `render.py` (os testes de equivalência pegam divergências de validação).
