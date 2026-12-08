# ESP32 Desktop Companion

Painel de mesa com ESP32 + TFT 3,2" (320×240) que mostra **a música do Spotify em tempo real** — capa,
título, artista, progresso —, **painel de corrida para jogos** (AC, ACC, AMS2, iRacing), **aviso de volume**
do Windows, além de telas de hardware, relógio e ambiente.

> 🚀 **Vai usar em outro PC?** Um arquivo só: baixe `ESP32DesktopCompanion-<versão>-Setup.exe` em *Releases* →
> dois cliques → plugar o painel no USB. Sem administrador, sem Python; o firmware do painel vai dentro do
> programa. [Passo a passo ilustrado](docs/PC-DO-AMIGO.md). Comunicação **local** por
**Bluetooth Classic (SPP)** ou **USB**: sem Wi-Fi, sem IP, sem portas de rede, sem API do Spotify, sem Premium.

![Tela Spotify](docs/img/screens/spotify.png)

| Corrida (jogos) | Volume | Hardware |
|---|---|---|
| ![](docs/img/screens/telemetry.png) | ![](docs/img/screens/volume.png) | ![](docs/img/screens/hardware.png) |

*(prévias geradas pelo simulador com a mesma especificação de layout e as mesmas fontes do firmware)*

**Editor de telas no estilo do Studio do ShiftLight** (27 componentes, camadas, regras de cor e visibilidade) **com 13 modelos prontos**: painéis de corrida no estilo de injeção programável (quadros de
sensor com alarme, LEDs de troca, arco de RPM), Spotify, PC e relógio, mais *Meus modelos*, desfazer/refazer,
copiar/colar, ímã e alinhamento — veja [docs/layout.md](docs/layout.md#editor-de-telas-e-modelos-prontos).

![Modelos prontos](docs/img/presets.png)

## Como funciona

```
Spotify → sessão multimídia do Windows (GSMTC) → app (PySide6) → Bluetooth SPP / USB → ESP32 → TFT
```

* O app lê o que o Spotify publica para o Windows (o mesmo do controle de volume): nada de login ou scraping.
* Metadados vão em JSON; a capa vai **uma única vez** em JPEG binário com CRC32 — o ESP32 pede pelo hash
  só quando não a tem (cache na flash).
* O ESP32 calcula a barra de progresso localmente; o PC só sincroniza.
* Telas são **layouts JSON** editáveis no app (editor visual) e gravados no ESP32 sem recompilar.

## Início rápido

1. **App**: rode o `...-Setup.exe` (sem administrador) — ou, pelo código,
   `python -m venv .venv && .venv\Scripts\pip install -r requirements-dev.txt && .venv\Scripts\python -m desktop.app`.
2. **Firmware**: no app, *Conexão e modos → Firmware do painel → Gravar* (painel no USB). Pela linha de comando:
   `scripts\firmware.ps1 backup -Port COMx` (preserva o firmware atual) e `scripts\firmware.ps1 flash -Port COMx`.
3. **Pareamento**: Windows → Bluetooth → Adicionar → *ESP32-Companion-XXXX* → confira o código no display e
   aperte **BOOT**.

Detalhes: [docs/instalacao.md](docs/instalacao.md).

## Estado de validação

| Validado | Pendente (depende do ESP32 físico) |
|---|---|
| **No ESP32 real (USB):** display (cores, orientação, 20 MHz), Spotify → capa/título/progresso, painel de corrida e aviso de volume, heap ≥ 38 KB com Bluetooth ligado, 0 erros de CRC. **Software:** 57 testes automatizados (inclui o C++ do firmware compilado no PC) | Pareamento Bluetooth com o Windows, desempenho por Bluetooth, jogos reais (adaptadores validados só com dados sintéticos/simulador) — ver [docs/hardware.md](docs/hardware.md) |

## Estrutura

```
firmware/        PlatformIO: companion (principal) e display_test (Fase 1)
  include/       pinagem, driver LovyanGFX, limites
  src/bluetooth  SPP seguro      src/protocol  COBS/CRC
  src/display    fontes, capas   src/screens   layouts, renderizador
  src/storage    LittleFS/NVS    test/native   ponte para testes no PC
desktop/         app Windows: app/ media/ communication/ monitoring/ games/ layout_editor/ tests/
simulator/       simulador do display (python -m simulator)
assets/          layouts padrão (JSON) e fonte Figtree (OFL)
tools/           geradores (fontes, layouts), testes ponta a ponta, prévias
installer/       PyInstaller, instalador por usuário, Inno Setup
scripts/         build do app, build/backup/gravação/restauração do firmware
docs/            arquitetura, protocolo, layout, hardware, instalação, checklist
```

## Documentação

* [Arquitetura e decisões técnicas](docs/arquitetura.md) (inclui segurança)
* [Protocolo serial](docs/protocolo.md)
* [Layouts e editor](docs/layout.md)
* [Hardware e validação](docs/hardware.md)
* [Instalação, pareamento e uso](docs/instalacao.md) · [Outro PC, passo a passo](docs/PC-DO-AMIGO.md)
* [Checklist](docs/checklist.md) · [CHANGELOG](CHANGELOG.md)

## Licenças

Código do projeto: uso pessoal do autor. Fonte Figtree: SIL Open Font License 1.1 (`assets/fonts/OFL-Figtree.txt`).
