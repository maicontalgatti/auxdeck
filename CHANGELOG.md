# Changelog

## 0.2.0 — 2026-12-08

Validado no ESP32 real por USB (display, Spotify, painel de corrida, volume). Bluetooth ainda sem pareamento real.

### Novo
- **Jogos**: adaptadores do projeto dash-jogos (Assetto Corsa, ACC, Automobilista 2, iRacing — memória
  compartilhada, somente leitura) e simulador físico de corrida; troca automática para o painel de corrida
  enquanto o jogo roda. F1 25 desativado (exigiria abrir porta UDP no PC).
- **Painel de corrida** novo: luz de troca, marcha, RPM, velocidade, posição, combustível, volta, melhor volta, delta.
- **Volume do Windows**: aviso no display por 2 s ao mudar volume/mudo (Core Audio via ctypes, só leitura);
  chaves `audio.volume`/`audio.muted` para layouts.
- Simulador: corrida simulada ou jogo real, volume simulado ou real.
- App: aba *Jogos e volume*; dados do PC (`hw.*`) em qualquer tela.
- Pacote com `INSTALAR.bat` (dois cliques) e guia `docs/PC-DO-AMIGO.md`.

### Corrigido (encontrado no hardware)
- Heap livre de 19 KB → 44 KB: Bluetooth só Clássico (memória do BLE liberada) e buffer de capa de 20 KB;
  `hello_ack` saía vazio por falta de memória.
- Tela branca: SPI 40 → 20 MHz e reafirmação periódica do estado do ILI9341.
- Posição da música pulava a cada sincronização (ruído ±1 s do Windows): correções < 1,5 s são ignoradas.
- Áudio do PC engasgando: `nvidia-smi` a cada 5 s acordava a GPU dedicada; agora opcional e só quando a tela
  usa dados de hardware.
- Gravação a 115200 baud (velocidades maiores falham nesta placa).

## 0.1.0 — 2026-12-08

Primeira versão funcional (validada em software; validação física pendente — ver `docs/hardware.md`).

### Firmware
- Bluetooth Classic SPP com Secure Simple Pairing (comparação numérica + botão BOOT), recusa de PIN legado,
  servidor SPP autenticado/criptografado, janela de pareamento e lista de dispositivos autorizados.
- USB serial como canal alternativo simultâneo; sessão por canal com handshake e timeout.
- Protocolo COBS + CRC16; JSON para metadados; capas JPEG binárias com CRC32, janela, retomada e cache LittleFS.
- Renderizador de layouts declarativos (texto com rolagem, capa, progresso, barras, ícones, animações) sem
  framebuffer de tela inteira e sem flicker; fontes VLW suavizadas com acentos (Figtree).
- Telas Spotify, Hardware, Relógio, Ambiente e Telemetria (preparada); relógio sincronizado pelo PC.
- Watchdog, limites de tamanho, gravação atômica, firmware de teste do display.

### Desktop
- Captura GSMTC com prioridade de sessão (Spotify Desktop e Store), sem inventar metadados ausentes.
- Enlace com descoberta de portas (USB e Bluetooth de saída), reconexão com espera crescente, estado
  sempre atual após reconectar.
- Monitor de hardware (psutil + nvidia-smi), modo automático Spotify/Ambiente, demonstração sem Spotify.
- Interface PySide6 com bandeja, logs, iniciar com o Windows (HKCU), editor visual de layouts.
- Simulador do display e emulador do ESP32 no nível de protocolo.
- Executável PyInstaller e instalador por usuário sem administrador.
