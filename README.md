# AuxDeck

**A tela auxiliar do seu PC.**

Painel de mesa com **ESP32 + tela TFT 3,2" (320×240)** que mostra **a música do Spotify em tempo real** (capa,
título, artista, progresso), um **painel de corrida para jogos** (Assetto Corsa, ACC, Automobilista 2, Le Mans Ultimate, iRacing e
Euro Truck Simulator 2),
o **aviso de volume** do Windows e telas de hardware do PC, relógio e ambiente. As telas são editáveis num
**editor visual** dentro do próprio programa.

Comunicação **local** por **cabo USB** ou **Bluetooth Classic**: sem Wi-Fi, sem servidor, sem porta de rede
aberta no PC, sem conta/API do Spotify, sem Premium.

![Tela Spotify](docs/img/screens/spotify.png)

| Corrida (jogos) | Volume | Hardware do PC |
|---|---|---|
| ![](docs/img/screens/telemetry.png) | ![](docs/img/screens/volume.png) | ![](docs/img/screens/hardware.png) |

*(prévias geradas pelo simulador, com o mesmo layout e as mesmas fontes do firmware)*

---

## 1. O que você precisa

| Item | Especificação | Observações |
|---|---|---|
| **Placa** | **ESP32 DevKit** com módulo **ESP-WROOM-32** (ESP32-D0WD), **4 MB de flash** | o DevKit comum de 30/38 pinos; PSRAM não é necessária |
| **Chip USB da placa** | CP2102 (Silicon Labs) ou CH340/CH9102 | o programa detecta e instala o driver se faltar |
| **Tela** | **TFT SPI 3,2" 240×320, controlador ILI9341** (módulo “3.2 TFT SPI 240X320 V1.0”) | touch e slot microSD do módulo **não são usados** |
| **Cabo** | USB **de dados** (micro-USB ou USB-C, conforme a placa) | cabo só de carga não funciona |
| **Fios** | 9 jumpers fêmea-fêmea (ou solda) | |
| **PC** | **Windows 10 (1809+) ou Windows 11, 64 bits** | Bluetooth opcional (para usar sem fio) |

Sem Wi-Fi e sem bateria: o painel é alimentado pelo USB (no PC, ou num carregador se usar Bluetooth).

## 2. Ligação dos fios

```
   Tela TFT ILI9341 (SPI)                 ESP32 DevKit
  ┌──────────────────────┐
  │ VCC  ────────────────┼──────────────► 3V3
  │ GND  ────────────────┼──────────────► GND
  │ CS   ────────────────┼──────────────► GPIO 5
  │ RESET────────────────┼──────────────► GPIO 22
  │ DC   ────────────────┼──────────────► GPIO 21
  │ MOSI (SDI) ──────────┼──────────────► GPIO 23
  │ SCK  ────────────────┼──────────────► GPIO 18
  │ LED  ────────────────┼──────────────► GPIO 4   (luz de fundo, PWM)
  │ MISO (SDO) ──────────┼──────────────► GPIO 19
  │ T_* / SD_*  (não ligar)
  └──────────────────────┘
```

| Tela | ESP32 | Função |
|---|---|---|
| VCC | **3V3** | alimentação |
| GND | GND | terra |
| CS | GPIO 5 | seleção do chip |
| RESET | GPIO 22 | reset da tela |
| DC (ou RS) | GPIO 21 | dado/comando |
| MOSI / SDI | GPIO 23 | dados (SPI nativo VSPI) |
| SCK | GPIO 18 | clock SPI |
| LED | GPIO 4 | luz de fundo (PWM) |
| MISO / SDO | GPIO 19 | leitura (opcional) |

* O **botão BOOT** que já vem no DevKit (GPIO 0) **confirma o pareamento Bluetooth** e **troca de tela**.
  Nenhum botão extra.
* SPI a 20 MHz. Pinos diferentes? Mude só [`firmware/include/board_pins.h`](firmware/include/board_pins.h) e
  recompile (seção 6).
* Mais detalhes e registro de validação: [docs/hardware.md](docs/hardware.md).

## 3. Instalar e usar (sem Python, sem ferramentas)

1. Baixe **`AuxDeck-<versão>-Setup.exe`** em
   [**Releases**](https://github.com/maicontalgatti/auxdeck/releases/latest).
2. **Dois cliques → Sim.** Instala só para o seu usuário, **sem administrador**.
   *SmartScreen avisou?* **Mais informações → Executar assim mesmo** (o executável não é assinado).
3. Abre sozinha a tela **Verificar este PC**. **Plugue o painel no USB** e acompanhe:
   * **ESP32 novo ou com outro firmware?** O item *Painel* oferece **Gravar firmware…**: o programa já traz o
     firmware e grava pelo USB em ~1 min (⚠️ apaga o que estiver no ESP32).
   * **Falta driver USB?** **Instalar driver** (pede administrador uma vez: Windows Update ou pacote oficial
     assinado da Silicon Labs).
   * **Firmware antigo?** **Atualizar** (mantém telas e pareamentos).
4. Com tudo ✔, toque uma música no Spotify: capa, título e progresso aparecem no painel.

O programa fica no ícone perto do relógio (verde = conectado) e inicia com o Windows (dá para desligar).
Desinstalar: **Configurações → Aplicativos → Aplicativos instalados**. Guia ilustrado:
[docs/PC-DO-AMIGO.md](docs/PC-DO-AMIGO.md).

### Conexão: USB ou Bluetooth

| | USB | Bluetooth Classic (SPP) |
|---|---|---|
| Como | cabo de dados direto no PC | Windows → Bluetooth → Adicionar → **AuxDeck-XXXX** → códigos iguais → apertar **BOOT** |
| Driver | CP210x/CH340 (normalmente automático) | nenhum |
| Capa do álbum | ~0,1 s | ~1–3 s |
| Grava firmware | sim | não |

Com **Transporte: Automático** o programa tenta a última porta que funcionou, depois USB, depois Bluetooth.
Segurança do Bluetooth: só aceita PCs pareados com **confirmação física no BOOT** (sem PIN fixo). Segurar BOOT
3 s abre o pareamento para um PC novo; 10 s esquece todos.

### O que ele mostra

| Tela | De onde vêm os dados |
|---|---|
| **Spotify** | sessão de mídia do Windows (a mesma do controle de volume): app desktop ou da Microsoft Store |
| **Corrida** | memória compartilhada (só leitura) de **Assetto Corsa, ACC, Automobilista 2, Le Mans Ultimate, iRacing, Euro Truck Simulator 2 / ATS**; troca sozinha quando o jogo abre. Sem jogo: *Jogos e volume → Simular corrida* |
| **Volume** | aviso de 2 s ao mudar o volume do Windows |
| **Hardware / Relógio / Ambiente** | CPU, RAM, GPU (opcional), hora |

#### Jogos: o que configurar (uma vez)

| Jogo | No jogo | Observação |
|---|---|---|
| Assetto Corsa / ACC | nada | |
| Automobilista 2 | *Opções → Sistema → Memória compartilhada* = **Project CARS 2** | |
| Le Mans Ultimate | *Configurações → Jogabilidade → Enable Plugins* = **ON** | memória nativa do jogo, sem plugin |
| Euro Truck Simulator 2 / ATS | nada | precisa do plugin de telemetria: **Verificar este PC → Instalar plugin** (aceite o aviso do SDK na 1ª abertura) |

O *Verificar este PC* lista os jogos encontrados na Steam com o que falta em cada um, e a aba *Jogos e volume*
avisa quando um jogo está aberto mas não manda dados. Detalhes e fontes: [docs/jogos.md](docs/jogos.md).

**Editor de telas** (aba *Editor de telas*): 27 componentes (textos, números, barras, arcos, LEDs de troca,
capa…), camadas, regras de cor e de visibilidade, 13 modelos prontos, desfazer/refazer e envio direto ao painel
sem recompilar. Ver [docs/layout.md](docs/layout.md).

![Modelos prontos](docs/img/presets.png)

## 4. Como funciona

```
Spotify ─► sessão de mídia do Windows (GSMTC) ─┐
Jogos   ─► memória compartilhada (só leitura) ─┼─► app (Python/PySide6) ─► USB ou Bluetooth SPP ─► ESP32 ─► TFT
Windows ─► volume / CPU / RAM ─────────────────┘        quadros COBS + CRC
```

* Metadados em JSON; a capa vai **uma vez** como JPEG em blocos com CRC32 — o ESP32 pede pelo hash só quando
  não a tem (cache na flash). Pelo Bluetooth os blocos são menores e confirmados um a um.
* O ESP32 calcula a barra de progresso localmente; o PC só sincroniza.
* As telas são **layouts JSON** gravados no ESP32 (LittleFS).

Detalhes: [arquitetura](docs/arquitetura.md) · [protocolo](docs/protocolo.md).

## 5. Rodar pelo código-fonte

Requisitos: **Windows 10/11**, **Python 3.12**, Git (o PlatformIO vem pelo `pip`).

```powershell
git clone https://github.com/maicontalgatti/auxdeck.git
cd auxdeck
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt

.venv\Scripts\python -m desktop.app          # o programa (opções: --debug, --minimized, --check)
.venv\Scripts\python -m simulator            # simulador do display, sem hardware
.venv\Scripts\python -m pytest               # testes (inclui o C++ do firmware compilado no PC)
```

## 6. Compilar e gravar o firmware

PlatformIO (espressif32 6.9.0 / Arduino core 2.0.17, LovyanGFX, ArduinoJson 7):

```powershell
scripts\firmware.ps1 build                       # compila (env companion)
scripts\firmware.ps1 backup  -Port COM3          # opcional: salva o firmware atual do ESP32 em backups\
scripts\firmware.ps1 flash   -Port COM3          # grava
scripts\firmware.ps1 monitor -Port COM3          # serial
```

Sem linha de comando: o app grava o firmware embutido em *Conexão e modos → Firmware do painel*.

**Gerar o instalador** (testes + firmware + app → `dist\AuxDeck-<versão>-Setup.exe`):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1
```

## 7. Estado de validação

| Validado no hardware real | Validado só em software | Ainda não testado |
|---|---|---|
| tela (cores, orientação, 20 MHz); Spotify → capa/título/progresso por **USB e Bluetooth**; pareamento Bluetooth com confirmação no BOOT; painel de corrida e aviso de volume; layouts do editor (até 20 componentes, fonte de 140 px); gravação e atualização do firmware pelo app; instalador | protocolo C++ ≡ Python, layouts, editor, regras da verificação do PC | jogos reais (adaptadores testados com dados sintéticos e simulador); instalação de driver num PC limpo; outras telas e placas |

Registro completo: [docs/hardware.md](docs/hardware.md).

## Estrutura

```
firmware/        PlatformIO: companion (principal) e display_test
  include/       pinagem (board_pins.h), driver LovyanGFX, limites
  src/           bluetooth · protocol (COBS/CRC) · display (fontes, capas) · screens (layouts) · storage
desktop/         app Windows: app/ media/ communication/ monitoring/ games/ layout_editor/ tests/
simulator/       simulador do display
assets/          layouts padrão, modelos, fontes (Figtree, OFL), script de driver
installer/       PyInstaller (app + Setup.exe de arquivo único)
scripts/ tools/  build, gravação, geradores
docs/            arquitetura, protocolo, layout, hardware, instalação, passo a passo
```

## Privacidade

Nada sai do seu PC: sem telemetria, sem login, sem API externa. O app só **lê** o que o Windows já publica
(sessão de mídia, volume, sensores) e a memória compartilhada dos jogos. A única ida à internet é opcional e
parte de você: baixar o driver USB oficial na verificação do PC.

## Licenças

Código do projeto: [MIT](LICENSE) — pode usar, modificar e redistribuir, mantendo o aviso de copyright.
Bibliotecas usadas (LovyanGFX, ArduinoJson, PySide6, esptool…) seguem suas próprias licenças.
Fonte Figtree: SIL Open Font License 1.1 (`assets/fonts/OFL-Figtree.txt`).
