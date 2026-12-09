# Checklist de implementação

Legenda: ✅ feito e validado · 🖥️ feito, validado só em software · ⏳ feito, depende do hardware · ⬜ não feito

## Antes de implementar
- ✅ Ambiente inspecionado (Python 3.12.10, Git, Node; sem PlatformIO/Arduino → instalados no `.venv`)
- ✅ Portas COM: só COM1 (ACPI) — ESP32 não estava conectado; Bluetooth Intel ativo, sem ESP32 pareado
- ✅ Projeto anterior localizado (`maicontalgatti/dash-jogos`), lido só em cópia temporária; nada alterado
- ✅ Bibliotecas avaliadas: API real da `BluetoothSerial` 2.0.17 e das fontes/sprites do LovyanGFX lidas no código-fonte
- ✅ Decisões registradas (`arquitetura.md`)

## Fase 1 — Hardware
- ✅ Configuração do driver reaproveitada (LovyanGFX, ILI9341, VSPI 40 MHz, rotação/cores validadas antes)
- ✅ Firmware `display_test` (ID, cores, bordas, orientação, benchmark, memória) compila
- ✅ Executado no ESP32 real (H1–H4 ok; ID do controlador sem leitura, como antes)

## Fase 2 — Bluetooth
- ✅ SPP com pareamento seguro (SSP + BOOT, sem PIN fixo, servidor autenticado, lista de pareados) — compila
- 🖥️ Protocolo, handshake, heartbeat, reconexão, fallback de porta — testados contra o emulador
- ⏳ Parear com o Windows e medir (H6–H9, H11)

## Fase 3 — Spotify
- ✅ Captura GSMTC validada **com o Spotify real** nesta máquina (título, artista, álbum com acentos, posição, duração, status, capa PNG)
- 🖥️ Ponta a ponta: Spotify real → app → protocolo → ESP32 emulado (capa de 5,4 KB entregue com CRC ok) — `tools/e2e_spotify_emulator.py`
- 🖥️ Capas: JPEG baseline, id por hash, pedido sob demanda, cache, retomada; transferência com 25% de perda de quadros
- 🖥️ Barra de progresso local + sincronização periódica; detecção de salto/pausa
- ✅ Spotify → ESP32 real por USB: capa, título, progresso, trocas de faixa

## Fase 4 — Aplicativo desktop
- ✅ Interface (painel, conexão e modos, editor, logs), bandeja, autostart (HKCU), logs rotativos
- ✅ Monitoramento: CPU, RAM, disco, rede, bateria, GPU NVIDIA (nvidia-smi); temperatura de CPU indisponível sem driver/admin (mostra `--`)
- ✅ Consumo medido do executável minimizado: ~1,1% de um núcleo, 82 MB RAM

## Fase 5 — Personalização
- ✅ Layouts declarativos (5 telas), validação idêntica PC/ESP32
- ✅ Editor visual (selecionar, arrastar, redimensionar, cores, fonte, visibilidade, importar/exportar, enviar, restaurar)
- ✅ Simulador (músicas, capas, progresso, desconexão, títulos longos, hardware, layouts, Spotify real)
- ✅ Modos Spotify, Hardware, Relógio, Ambiente; Telemetria preparada (chaves `tel.*` + layout)
- ⏳ Conferir no display real que a prévia corresponde (fontes iguais; antialiasing pode diferir levemente)

## Fase 6 — Distribuição
- ✅ Executável PyInstaller (onedir) testado
- ✅ Instalador por usuário (PowerShell, sem admin) + pacote `.zip`; script Inno Setup (`PrivilegesRequired=lowest`) incluído, ⬜ não compilado (Inno Setup não instalado)
- ✅ Scripts de firmware: build, **backup obrigatório**, flash, restore, monitor
- ✅ Documentação: instalação, pareamento, uso, protocolo, layout, arquitetura, hardware

## Fase 7 — Jogos e volume (0.2.0)
- ✅ Adaptadores AC/ACC/AMS2/iRacing portados do dash-jogos (memória compartilhada, só leitura); F1 desativado (UDP)
- ✅ Le Mans Ultimate (memória nativa) e ETS2/ATS (plugin SCS instalado pelo Verificar este PC); validação com os jogos reais pendente (docs/jogos.md)
- ✅ Painel de corrida e aviso de volume validados no ESP32 real com o simulador de corrida
- ⏳ Validar com cada jogo real (adaptadores testados só com dados sintéticos)

## Pendências conhecidas
- ⏳ Validação física restante: Bluetooth (H6–H9), reconexão (H11), uso por horas (H12)
- ⬜ BLE (avaliado; não necessário salvo se o SPP falhar no notebook)
- ⬜ Integração real com jogos (fora do escopo desta etapa; arquitetura pronta)
- ⬜ Assinatura digital do executável (SmartScreen pode alertar no primeiro uso)
