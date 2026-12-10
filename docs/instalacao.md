# Instalação, gravação, pareamento e uso

## 1. Aplicativo no Windows (um arquivo, sem administrador)

**Uso normal:** rode `AuxDeck-<versão>-Setup.exe` (Releases) → **Sim**. Instala por usuário em
`%LOCALAPPDATA%\Programs\AuxDeck`, cria atalhos (Menu Iniciar e Área de Trabalho), liga “iniciar com
o Windows” e registra em *Aplicativos instalados*. Rodar o Setup de uma versão nova atualiza mantendo
configurações. Opções de linha de comando: `/VERYSILENT /SUPPRESSMSGBOXES` (silencioso) e
`/MERGETASKS="!autostart"` (não iniciar com o Windows). Ao terminar, abre o app com
`--check` (tela *Verificar este PC*, que também abre sozinha no primeiro uso). Passo a passo para o usuário:
[README → Como usar](../README.md#como-usar).

**Pelo código-fonte (desenvolvimento):**

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m desktop.app            # app
.venv\Scripts\python -m simulator              # simulador do display
.venv\Scripts\python -m pytest                 # testes
scripts\build_app.ps1                          # testes + firmware + programa + dist\...-Setup.exe
```

O `build_app.ps1` compila o firmware, junta bootloader/partições/aplicativo numa imagem única
(`tools/merge_firmware.py` → `assets/firmware/companion.bin`), empacota o programa (PyInstaller) e gera o
instalador com o Inno Setup 6 (`installer/auxdeck.iss`; instale com `winget install JRSoftware.InnoSetup`).
O Inno Setup cria atalhos, registro e desinstalação sozinho, sem PowerShell, e os antivírus o conhecem bem.

| Arquivo | Local |
|---|---|
| Configurações e layouts | `%APPDATA%\AuxDeck\` |
| Logs (rotativos, 3 × 1 MB) | `%LOCALAPPDATA%\AuxDeck\logs\app.log` |
| Iniciar com o Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (opção na aba “Conexão e modos”) |

## 2. Firmware

**Pelo programa (recomendado, sem ferramentas):** *Conexão e modos → Firmware do painel* → porta USB →
**Gravar firmware no ESP32…**. O programa leva o firmware da mesma versão e usa o esptool embutido (460 800 baud,
~30 s).

* **Atualização** (o painel já roda o companion): grava só a imagem; layouts e pareamentos ficam.
  Quando o painel está numa versão mais antiga, a aba *Painel* mostra **Atualizar agora…**.
* **Instalação nova** (ESP32 vazio ou com outro firmware): apaga a flash inteira antes.
  ⚠️ O firmware anterior se perde — faça backup antes se precisar dele (abaixo).

**Pela linha de comando (desenvolvimento):**

```powershell
scripts\firmware.ps1 build                         # compila
scripts\firmware.ps1 backup  -Port COM5            # ~6 min a 115200 baud -> backups\esp32_<MAC>_<data>.bin
scripts\firmware.ps1 flash   -Port COM5            # grava o companion
scripts\firmware.ps1 restore -Port COM5 -File backups\esp32_....bin   # se quiser voltar
```

**Driver USB:** o painel usa CP2102 (Silicon Labs) ou CH340/CH9102. Com internet, o Windows Update instala o
driver sozinho ao plugar. Se o chip aparecer sem driver, *Verificar este PC* mostra **Instalar driver**: com um
UAC, roda `assets/scripts/install_driver.ps1`, que busca o driver no Windows Update (API do Windows Update
Agent, filtrando pelo VID/PID) e, só para o CP210x, cai para o pacote oficial da Silicon Labs, instalado com
`pnputil` apenas se o catálogo `silabser.cat` tiver assinatura Authenticode válida. Política de restrição de
dispositivos (GPO `DeviceInstall\Restrictions`) é detectada e respeitada: o app avisa e não tenta contornar.
Sem administrador, use o Bluetooth — não precisa de driver. Feche o app antes de gravar pela linha de comando
(ele usa a porta).

## 3. Pareamento Bluetooth (uma vez)

1. Ligue o ESP32. Sem nenhum pareamento, ele fica visível como **AuxDeck-XXXX** e a tela mostra
   “Pareie no Windows: AuxDeck-XXXX”.
2. Windows: **Configurações → Bluetooth e dispositivos → Adicionar dispositivo → Bluetooth** → escolha
   AuxDeck-XXXX.
3. O display mostra um **código de 6 dígitos**. Se for igual ao do Windows: clique em *Conectar* no Windows e
   **aperte BOOT** no ESP32 (segurar BOOT recusa). Sem resposta em 30 s, o pedido é recusado.
4. O Windows cria duas portas COM (“entrada” e “saída”). O app identifica a de saída e o ESP32 pelo handshake —
   deixe “Porta COM: Automático”.

Parear outro computador: segure **BOOT por 3 s** (ou use “Abrir janela de pareamento” no app já conectado) — a
janela fica aberta 2 min. Esquecer todos: segure **BOOT por 10 s** (ou botão no app) e remova o dispositivo
também no Windows.

## 4. Uso diário

* O app fica na bandeja (ícone verde = conectado, laranja = procurando, vermelho = desconectado).
* **Painel**: status, porta, latência, música atual, hardware; botões *Testar display* (padrão de cores e
  acentos), *Demonstração sem Spotify* (música e capa fictícias por 30 s), *Status do ESP32* (memória, erros).
* **Conexão e modos**: transporte (Automático/Bluetooth/USB), porta, tela, modo automático (Spotify tocando ↔
  Ambiente após N minutos parado), outros players, iniciar com o Windows.
* **Editor de telas**: ver `layout.md`. “Salvar e enviar ao ESP32” grava o layout na flash do ESP32.
* Botão BOOT curto troca a tela (Spotify → Hardware → Relógio → Ambiente) e o app acompanha.

## 5. Problemas comuns

| Sintoma | Causa provável / ação |
|---|---|
| App: “Procurando ESP32…” sem fim | ESP32 não pareado ou fora de alcance; teste com USB (Transporte: Somente USB). Veja `Logs`. |
| Porta Bluetooth abre mas sem handshake | Porta de “entrada” selecionada manualmente — volte para Automático. |
| Pareamento falha imediatamente | Janela de pareamento fechada (já existe PC pareado): segure BOOT 3 s. Remova o dispositivo antigo no Windows. |
| Tela branca após gravar | Pinagem diferente da esperada — ver `hardware.md`. |
| “Captura indisponível” | Pacotes `winrt-*` ausentes (só no modo código-fonte). |
| Gravar firmware: “o ESP32 não respondeu” | Segure BOOT, clique em Gravar e solte BOOT quando começar. |
| Sem capa | O player não publicou miniatura (acontece alguns segundos após trocar de faixa); o display mostra o placeholder. |
| Bluetooth/USB bloqueado por política da empresa | O app não contorna políticas; use o outro transporte, se permitido. |
