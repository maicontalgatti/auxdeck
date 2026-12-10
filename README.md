# AuxDeck

**A tela auxiliar do seu PC.**

Painel de mesa com **ESP32 + tela TFT 3,2" (320×240)** que mostra **a música do Spotify em tempo real** (capa,
título, artista, progresso), um **painel de corrida para jogos** (Assetto Corsa, ACC, Automobilista 2,
Le Mans Ultimate, iRacing, Euro Truck Simulator 2), o **aviso de volume** do Windows e telas de hardware do PC,
relógio e ambiente. As telas são editáveis num **editor visual** dentro do próprio programa.

Comunicação **local** por **cabo USB** ou **Bluetooth**: sem Wi-Fi, sem servidor, sem porta de rede aberta no PC,
sem conta/API do Spotify, sem Premium.

![Tela Spotify](docs/img/screens/spotify.png)

| Corrida (jogos) | Volume | Hardware do PC |
|---|---|---|
| ![](docs/img/screens/telemetry.png) | ![](docs/img/screens/volume.png) | ![](docs/img/screens/hardware.png) |

*(prévias geradas pelo simulador, com o mesmo layout e as mesmas fontes do firmware)*

**Sumário** — Como usar: [instalar](#1-instalar) · [ligar o painel](#2-ligar-o-painel-e-verificar-o-pc) ·
[Bluetooth](#3-sem-fio-bluetooth-opcional) · [usando](#4-usando) · [jogos](#5-jogos) ·
[problemas](#6-problemas-rápidos) — Especificação técnica: [hardware](#7-hardware) ·
[ligação dos fios](#8-ligação-dos-fios) · [como funciona](#9-como-funciona) ·
[jogos por dentro](#10-jogos-por-dentro) · [código-fonte e firmware](#11-código-fonte-firmware-e-instalador) ·
[validação](#12-estado-de-validação)

---

# Como usar

```mermaid
flowchart LR
    A["💾 Setup.exe"] --> B["🖱️ 2 cliques → Sim"]
    B --> C["🔎 Abre sozinho:<br/>Verificar este PC"]
    C --> D["🔌 Plugar o painel<br/>no USB"]
    D --> E{"Tudo com ✔?"}
    E -- "Sim" --> G["✅ Pronto"]
    E -- "Item com ✖ ou !" --> F["Clicar no botão do item<br/>(driver, firmware, plugin…)"] --> E
```

## 1. Instalar

1. Baixe **`AuxDeck-<versão>-Setup.exe`** em
   [**Releases**](https://github.com/maicontalgatti/auxdeck/releases/latest). Sem internet no PC? Baixe em outro
   e leve num pendrive.
2. **Dois cliques → Sim.** Instala só para o seu usuário, **sem administrador**, em ~10 s.

| Se aparecer… | Faça |
|---|---|
| “**O Windows protegeu o computador**” (SmartScreen) | **Mais informações → Executar assim mesmo** (o programa ainda não é assinado digitalmente) |
| Antivírus perguntando | Permitir |

O programa fica no ícone perto do relógio (verde = conectado), tem atalhos no Menu Iniciar e na Área de
Trabalho e inicia com o Windows (dá para desligar em *Conexão e modos*).

**Atualizar** = rodar o Setup da versão nova (configurações e telas são mantidas).
**Remover** = *Configurações → Aplicativos → Aplicativos instalados → AuxDeck → Desinstalar* (as configurações
ficam em `%APPDATA%\AuxDeck`; apague a pasta para zerar).

## 2. Ligar o painel e verificar o PC

Ligue o painel com um **cabo USB de dados** (muitos cabos são só de carga: se nada acontecer, troque o cabo),
**direto no PC**, sem hub.

A tela **Verificar este PC** abre sozinha depois da instalação (depois: aba *Painel* → **Verificar este PC**,
ou o menu do ícone perto do relógio). Ela se atualiza sozinha e cada item com problema tem o botão que resolve:

| Item | O que confere | Se não estiver ✔ |
|---|---|---|
| Windows | Windows 10 1809 ou mais novo | atualize o Windows |
| Leitura de música | a sessão de mídia do Windows está acessível | atualize o Windows e reabra o programa |
| Spotify | instalado (site ou Microsoft Store) | **Abrir Microsoft Store** (o resto funciona sem ele) |
| **Painel** | plugado, com driver, respondendo, conectado | **Instalar driver** ou **Gravar firmware…** |
| Firmware do painel | mesma versão do programa | **Atualizar** (mantém telas e pareamentos) |
| Bluetooth | adaptador presente (opcional) | use o USB |
| **Jogos** | jogos suportados instalados na Steam e o que falta em cada um | ver [Jogos](#5-jogos) |
| Iniciar com o Windows | ligado | **Ligar** |

Com tudo ✔ aparece **“Tudo pronto neste PC”**. Toque uma música no Spotify: capa, título e progresso aparecem
no painel.

### Driver USB

O painel usa um chip USB-serial (CP2102 ou CH340). Com internet, o Windows Update costuma instalar o driver
sozinho em 1–2 min. Se não, **Instalar driver** pede administrador uma vez, procura no Windows Update e, para o
CP210x, baixa o pacote **oficial da Silicon Labs** (só instala se a assinatura digital for válida).

| Mensagem | O que significa |
|---|---|
| “Cancelado (… administrador …)” | o PC não deu permissão de administrador: peça a quem administra o PC, ou use o Bluetooth |
| “política da empresa restringe…” | o TI bloqueou instalar dispositivos; o programa não contorna isso |
| “Nenhum driver encontrado no Windows Update” | abre a página oficial do fabricante para instalar à mão |

### Painel novo ou com outro firmware

Se o ESP32 nunca recebeu este firmware, a verificação mostra “o painel não respondeu” com **Gravar firmware…**
(o programa já traz o firmware; ~1 min pelo USB). Também em *Conexão e modos → Firmware do painel*.
⚠️ A instalação nova **apaga** o que estiver no ESP32.

| Mensagem | Faça |
|---|---|
| “o ESP32 não respondeu” | segure o botão **BOOT** do ESP32, clique em Gravar de novo e solte quando começar |
| “a porta está ocupada” | feche outros programas que usam a porta (Arduino IDE, monitor serial) |

## 3. Sem fio: Bluetooth (opcional)

O painel só aceita PCs pareados com confirmação física no botão **BOOT** (sem PIN fixo). Alimente o painel
num carregador USB qualquer.

1. Windows → *Configurações → Bluetooth → Adicionar dispositivo* → **AuxDeck-XXXX**.
2. Confira se o código de 6 dígitos é igual no PC e no painel → **Conectar** no Windows → aperte **BOOT** no painel.
3. No programa: *Conexão e modos → Transporte: Automático*.

| BOOT | Faz |
|---|---|
| toque curto | confirma o pareamento / troca de tela |
| segurar 3 s | abre o pareamento para um PC novo (2 min) |
| segurar 10 s | esquece **todos** os PCs pareados |

| | USB | Bluetooth |
|---|---|---|
| Capa do álbum | ~0,1 s | ~1–3 s |
| Grava firmware | sim | não |

## 4. Usando

| Aba | Para quê |
|---|---|
| **Painel** | status, música atual, **Verificar este PC**, testar display, demonstração sem Spotify |
| **Conexão e modos** | USB/Bluetooth, tela fixa ou automática, iniciar com o Windows, gravar/atualizar firmware |
| **Jogos e volume** | jogo detectado, **Simular corrida**, **Gravar diagnóstico do jogo**, aviso de volume |
| **Editor de telas** | 27 componentes (textos, números, barras, arcos, LEDs de troca, capa…), camadas, regras de cor e de visibilidade, 13 modelos prontos, envio direto ao painel — ver [docs/layout.md](docs/layout.md) |
| **Logs** | o que está acontecendo |

| Tela | Mostra |
|---|---|
| **Spotify** | capa, título, artista, progresso (app desktop ou da Microsoft Store) |
| **Corrida** | aparece sozinha quando um jogo suportado abre e volta para a música quando ele fecha |
| **Volume** | aviso de 2 s ao mudar o volume do Windows |
| **Hardware / Relógio / Ambiente** | CPU, RAM, GPU (opcional), hora |

![Modelos prontos](docs/img/presets.png)

## 5. Jogos

Abra o jogo e vá para a pista: o painel troca sozinho para o painel de corrida (marcha, giro, velocidade,
combustível, posição, tempos de volta, temperaturas…). Sem jogo? **Jogos e volume → Simular corrida**.

**Configure uma vez** (o *Verificar este PC* mostra o que falta em cada jogo instalado):

| Jogo | O que fazer |
|---|---|
| **Assetto Corsa** / **ACC** | nada |
| **Automobilista 2** | no jogo: *Opções → Sistema → Memória compartilhada* = **Project CARS 2** |
| **Le Mans Ultimate** | no jogo: *Configurações → Jogabilidade → Enable Plugins* = **ON** |
| **Euro Truck Simulator 2** / ATS | com o jogo **fechado**: *Verificar este PC* → **Instalar plugin**. Na próxima abertura o jogo avisa do “SDK”: clique **OK** |
| **iRacing** | nada |

Se o jogo estiver aberto mas sem mandar dados, a aba **Jogos e volume** mostra em laranja o que falta ajustar.

> F1 25 não é suportado por escolha: exigiria abrir uma porta de rede no PC.

### Algo errado no painel durante o jogo?

1. Com o jogo aberto e o carro **andando**, vá em **Jogos e volume → Gravar diagnóstico do jogo (15 s)** e
   continue pilotando (acelere, freie, troque de marcha).
2. Sai um arquivo **`AuxDeck-diagnostico-jogo-<data>.zip`** na Área de Trabalho (a pasta abre sozinha).
3. Abra uma [issue](https://github.com/maicontalgatti/auxdeck/issues) com o arquivo e o que viu de errado
   (ex.: “marcha mostra 3 quando estou em 2ª”). Um arquivo por jogo.

O arquivo **não leva** seu nome, nomes de outros pilotos, Steam ID, servidor nem a placa do caminhão.

## 6. Problemas rápidos

| Sintoma | Solução |
|---|---|
| Ícone laranja “Procurando ESP32…” | abra **Verificar este PC**: ela diz se é cabo, driver, firmware ou pareamento |
| Tela do painel branca | desligue e ligue o USB do painel |
| Música não aparece | o Spotify precisa estar **tocando** no PC |
| Painel de corrida não aparece com o jogo aberto | veja o aviso em **Jogos e volume** e a tabela de [Jogos](#5-jogos) |
| Áudio engasgando com o programa aberto | deixe desligada a opção “GPU NVIDIA” em *Conexão e modos* |
| Bluetooth/USB bloqueado pela empresa | o programa não contorna políticas; use o outro meio, se permitido |

---

# Especificação técnica

## 7. Hardware

| Item | Especificação | Observações |
|---|---|---|
| **Placa** | **ESP32 DevKit** com módulo **ESP-WROOM-32** (ESP32-D0WD), **4 MB de flash** | o DevKit comum de 30/38 pinos; PSRAM não é necessária |
| **Chip USB da placa** | CP2102 (Silicon Labs) ou CH340/CH9102 | o programa detecta e instala o driver se faltar |
| **Tela** | **TFT SPI 3,2" 240×320, controlador ILI9341** (módulo “3.2 TFT SPI 240X320 V1.0”) | touch e slot microSD do módulo **não são usados** |
| **Cabo** | USB **de dados** (micro-USB ou USB-C, conforme a placa) | cabo só de carga não funciona |
| **Fios** | 9 jumpers fêmea-fêmea (ou solda) | |
| **PC** | **Windows 10 (1809+) ou Windows 11, 64 bits** | Bluetooth opcional |

Sem Wi-Fi e sem bateria: o painel é alimentado pelo USB (no PC, ou num carregador se usar Bluetooth).

## 8. Ligação dos fios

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

* O **botão BOOT** do DevKit (GPIO 0) confirma o pareamento Bluetooth e troca de tela. Nenhum botão extra.
* SPI a 20 MHz. Pinos diferentes? Mude só [`firmware/include/board_pins.h`](firmware/include/board_pins.h) e
  recompile.
* Detalhes e registro de validação: [docs/hardware.md](docs/hardware.md).

## 9. Como funciona

```
Spotify ─► sessão de mídia do Windows (GSMTC) ─┐
Jogos   ─► memória compartilhada (só leitura) ─┼─► app (Python/PySide6) ─► USB ou Bluetooth SPP ─► ESP32 ─► TFT
Windows ─► volume / CPU / RAM ─────────────────┘        quadros COBS + CRC
```

* Metadados em JSON; a capa vai **uma vez** como JPEG em blocos com CRC32: o ESP32 pede pelo hash só quando
  não a tem (cache na flash). Pelo Bluetooth (SPP) os blocos são menores e confirmados um a um.
* O ESP32 calcula a barra de progresso localmente; o PC só sincroniza.
* As telas são **layouts JSON** gravados no ESP32 (LittleFS).
* Com **Transporte: Automático** o app tenta a última porta que funcionou, depois USB, depois Bluetooth.
* Bluetooth Classic SPP com pareamento por comparação numérica confirmado no BOOT.

Detalhes: [arquitetura](docs/arquitetura.md) · [protocolo](docs/protocolo.md) · [instalação](docs/instalacao.md).

## 10. Jogos por dentro

Todos por **memória compartilhada, só leitura** (`OpenFileMappingW` + `FILE_MAP_READ`: o app nunca cria o
mapeamento nem escreve nele, e não abre porta de rede). O mapeamento é aberto inteiro (tamanho real via
`VirtualQuery`); com o jogo pausado o último quadro é mantido enquanto o processo estiver aberto.

| Jogo | Memória | Fonte do layout | Adaptador |
|---|---|---|---|
| Assetto Corsa / ACC | `Local\acpmf_physics/graphics/static` | documentação da Kunos | `kunos.py` |
| Automobilista 2 | `$pcars2$` (formato Project CARS 2) | `SharedMemory.h` | `ams2.py` |
| Le Mans Ultimate | `LMU_Data` (nativa) | `SharedMemoryInterface.hpp` da Studio 397 | `lmu.py` |
| ETS2 / ATS | `Local\SCSTelemetry` | plugin [RenCloud/scs-sdk-plugin](https://github.com/RenCloud/scs-sdk-plugin) V.1.12.1 (MIT), incluído em `assets/plugins/` | `ets2.py` |
| iRacing | `Local\IRSDKMemMapFileName` | iRacing SDK | `iracing.py` |

Os jogos instalados são achados nas bibliotecas Steam (`desktop/games/installed.py`). O **diagnóstico**
(`desktop/games/diagnostics.py`) grava a memória crua anonimizada + valores lidos; para investigar:

```powershell
.venv\Scripts\python -m desktop.games.diagnostics AuxDeck-diagnostico-jogo-<data>.zip
```

Gravações em `desktop/tests/data/games/` viram testes de regressão. Fontes, unidades e roteiro de validação:
[docs/jogos.md](docs/jogos.md).

## 11. Código-fonte, firmware e instalador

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

Firmware — PlatformIO (espressif32 6.9.0 / Arduino core 2.0.17, LovyanGFX, ArduinoJson 7):

```powershell
scripts\firmware.ps1 build                       # compila (env companion)
scripts\firmware.ps1 backup  -Port COM3          # opcional: salva o firmware atual do ESP32 em backups\
scripts\firmware.ps1 flash   -Port COM3          # grava
scripts\firmware.ps1 monitor -Port COM3          # serial
```

Instalador (testes + firmware + app → `dist\AuxDeck-<versão>-Setup.exe`; opções do Setup: `/VERYSILENT`, `/MERGETASKS="!autostart"`; requer o Inno Setup 6):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1
```

## 12. Estado de validação

| Validado no hardware real | Validado só em software | Ainda não testado |
|---|---|---|
| tela (cores, orientação, 20 MHz); Spotify → capa/título/progresso por **USB e Bluetooth**; pareamento Bluetooth com confirmação no BOOT; painel de corrida e aviso de volume; layouts do editor (até 20 componentes, fonte de 140 px); gravação e atualização do firmware pelo app; instalador | protocolo C++ ≡ Python, layouts, editor, regras da verificação do PC; adaptadores de jogos com dados sintéticos (LMU com layout idêntico ao de referência); **ETS2, Assetto Corsa e Le Mans Ultimate com o jogo real** (gravações de diagnóstico e ao vivo pela rede) | jogos rodando de verdade (AMS2, iRacing); instalação de driver num PC limpo; outras telas e placas |

Registro completo: [docs/hardware.md](docs/hardware.md) · [docs/jogos.md](docs/jogos.md).

## Estrutura

```
firmware/        PlatformIO: companion (principal) e display_test
  include/       pinagem (board_pins.h), driver LovyanGFX, limites
  src/           bluetooth · protocol (COBS/CRC) · display (fontes, capas) · screens (layouts) · storage
desktop/         app Windows: app/ media/ communication/ monitoring/ games/ layout_editor/ tests/
simulator/       simulador do display
assets/          layouts padrão, modelos, fontes (Figtree, OFL), script de driver, plugin SCS
installer/       PyInstaller (app) + Inno Setup (Setup.exe)
scripts/ tools/  build, gravação, geradores
docs/            arquitetura, protocolo, layout, hardware, instalação, jogos
```

## Code signing

Free code signing provided by [SignPath.io](https://about.signpath.io),
certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [maicontalgatti](https://github.com/maicontalgatti)
- Approvers: [maicontalgatti](https://github.com/maicontalgatti)

Privacy: this program will not transfer any information to other networked systems unless specifically requested
by the user or the person installing or operating it. See [Privacidade](#privacidade).

## Privacidade

Nada sai do seu PC: sem telemetria, sem login, sem API externa. O app só **lê** o que o Windows já publica
(sessão de mídia, volume, sensores) e a memória compartilhada dos jogos. A única ida à internet é opcional e
parte de você: baixar o driver USB oficial na verificação do PC. O diagnóstico de jogos é gravado só quando
você aperta o botão, fica no seu PC e vai anonimizado.

## Licenças

Código do projeto: [MIT](LICENSE). Bibliotecas usadas (LovyanGFX, ArduinoJson, PySide6, esptool…) seguem suas
próprias licenças. Fonte Figtree: SIL Open Font License 1.1 (`assets/fonts/OFL-Figtree.txt`). Plugin de
telemetria SCS: MIT (`assets/plugins/scs-telemetry/LICENSE.txt`).
