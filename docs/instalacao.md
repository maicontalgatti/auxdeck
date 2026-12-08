# Instalação, gravação, pareamento e uso

## 1. Aplicativo no Windows (sem administrador)

**Pelo pacote:** extraia `ESP32DesktopCompanion-0.4.0-win64.zip` e rode

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1            # adicione -Autostart para iniciar com o Windows
```

Instala em `%LOCALAPPDATA%\Programs\ESP32DesktopCompanion` e cria o atalho no Menu Iniciar.
Desinstalar: `uninstall.ps1` (use `-Purge` para apagar também configurações e logs).

**Pelo código-fonte (desenvolvimento):**

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m desktop.app            # app
.venv\Scripts\python -m simulator              # simulador do display
.venv\Scripts\python -m pytest                 # testes
scripts\build_app.ps1                          # executável + pacote .zip
```

| Arquivo | Local |
|---|---|
| Configurações e layouts | `%APPDATA%\ESP32DesktopCompanion\` |
| Logs (rotativos, 3 × 1 MB) | `%LOCALAPPDATA%\ESP32DesktopCompanion\logs\app.log` |
| Iniciar com o Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (opção na aba “Conexão e modos”) |

## 2. Firmware (substitui o firmware atual do ESP32)

> A gravação **apaga o firmware do projeto anterior** que está no ESP32. Por isso o script exige um backup
> completo da flash (4 MB) antes, e oferece `restore` para voltar exatamente ao estado anterior.

```powershell
scripts\firmware.ps1 build                         # compila
scripts\firmware.ps1 backup  -Port COM5            # ~6 min a 115200 baud -> backups\esp32_<MAC>_<data>.bin
scripts\firmware.ps1 flash   -Port COM5            # grava o companion
scripts\firmware.ps1 restore -Port COM5 -File backups\esp32_....bin   # se quiser voltar
```

Se o Windows mostrar “CP2102 USB to UART Bridge Controller” com erro de driver, instale o *CP210x Universal Windows Driver* da Silicon Labs (requer administrador; só é necessário para gravar por USB — o uso diário por Bluetooth não precisa dele). A porta USB aparece como “Silicon Labs CP210x” / “USB-SERIAL CH340/CH9102” no Gerenciador de Dispositivos.
Feche o app desktop antes de gravar (ele pode estar usando a porta).

## 3. Pareamento Bluetooth (uma vez)

1. Ligue o ESP32. Sem nenhum pareamento, ele fica visível como **ESP32-Companion-XXXX** e a tela mostra
   “Pareie no Windows: ESP32-Companion-XXXX”.
2. Windows: **Configurações → Bluetooth e dispositivos → Adicionar dispositivo → Bluetooth** → escolha
   ESP32-Companion-XXXX.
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
| Sem capa | O player não publicou miniatura (acontece alguns segundos após trocar de faixa); o display mostra o placeholder. |
| Bluetooth/USB bloqueado por política da empresa | O app não contorna políticas; use o outro transporte, se permitido. |
