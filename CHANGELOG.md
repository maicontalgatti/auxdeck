# Changelog

## Não lançado

### Alterado
- **Instalador novo (Inno Setup)**, para o Windows e os antivírus desconfiarem menos: sem PowerShell escondido
  e sem programa que se extrai sozinho numa pasta temporária. Cria atalhos, registro e desinstalação sozinho.
  Continua por usuário e sem administrador, na mesma pasta. Rodar por cima de uma instalação antiga atualiza e
  remove a entrada antiga de *Aplicativos instalados*. Ficou com 38 MB (antes 64 MB). Opções de linha de
  comando: `/VERYSILENT` e `/MERGETASKS="!autostart"` (antes `/S` e `/NOAUTOSTART`).
- `AuxDeck.exe` e o Setup agora têm informações de versão e fabricante (Propriedades → Detalhes).
- Release: o bootloader do PyInstaller é compilado no próprio CI.

## 0.9.4 — 2026-12-09

### Corrigido
- **Shift light não acionava no Assetto Corsa** (nem no ACC, AMS2, LMU e ETS2): as regras "% do RPM de troca"
  (marcha vermelha, flash de tela, conta-giros e barra de RPM mudando de cor, shift light circular) dependiam do
  RPM ideal de troca, que só o iRacing informa. Quando o jogo dá só o RPM máximo, o ponto de troca passa a ser
  95% dele (o mesmo critério da luz de troca segmentada). Jogos com luzes de giro próprias seguem usando as do
  jogo. Sem mudança no firmware.

## 0.9.3 — 2026-12-09

Primeira sessão de testes ao vivo pela rede (LMU e Assetto Corsa com o jogo rodando em outro PC).

### Corrigido
- **Assetto Corsa**: no menu inicial e carregando, a memória do jogo fica toda zerada e o painel mostrava marcha
  "R", 0 km/h e 0 L; agora é tratado como sem dados.
- **Le Mans Ultimate**: delta "+0.000" sem volta válida (agora fica `--`); água e óleo a 0 °C com o motor ainda não
  simulado (indisponível); o nome do carro vinha com o sufixo da especificação (`#007:LM` → `#007`).

### Novo
- Telemetria pela rede: o PC do jogo manda também os nomes e textos que ELE entendeu (carro e pista do AC vêm
  da pasta do jogo de lá); o cliente avisa quando diferem dos daqui.
- **Le Mans Ultimate validado com o jogo** (Aston Martin THOR em Monza: 253 km/h, freios até 446 °C, pneus,
  combustível, pit limiter, TC/ABS). Confirmado no AC que carros originais também podem não simular a
  temperatura do freio (BMW M3 E92: 21 °C = ar); o campo fica indisponível. Trechos das gravações viraram testes.

## 0.9.2 — 2026-12-09

### Novo
- **Assetto Corsa validado com o jogo** (gravação real de um Supra de mod na Shuto Revival, que virou teste de
  regressão). Carro e pista aparecem com o nome de exibição (`ui_car.json`/`ui_track.json` da pasta do jogo)
  em vez do nome da pasta, como `tgn_x_prvvy_toyota_supra_gr`.
- **Euro Truck Simulator 2 validado com o jogo** (gravação de diagnóstico real: velocidade, marcha, giro,
  pedais, temperaturas, pressão do óleo e textos conferidos). A gravação virou teste de regressão.
- Caminhões (ETS2/ATS): limite de velocidade da via, piloto automático (ligado e velocidade), autonomia e
  carga, para usar nas telas (`tel.speed_limit`, `tel.cruise_control`, `tel.cruise_speed`, `tel.fuel_range_km`,
  `tel.cargo`; grupo *Caminhão (jogo)* no editor).
- **Telemetria ao vivo pela rede local** (aba *Jogos e volume* → *Compartilhar telemetria na rede local*):
  outro PC da mesma rede lê o jogo ao vivo com `python -m desktop.games.remote <IP> --code <código>` e grava
  um zip no formato do diagnóstico. Desligado por padrão, só leitura, protegido por código de 6 dígitos.
- Jogo pausado ou no menu e jogo retomado agora aparecem no log (o painel continua igual: mantém o último
  quadro).

### Corrigido
- Assetto Corsa: carros sem freio simulado (comum em mods) mostravam a temperatura do ar como temperatura dos
  freios (21 °C fixos mesmo freando). Agora o campo fica indisponível (`--`).
- ETS2 abrindo com o plugin já instalado: o aviso dizia para instalar o plugin enquanto o jogo carregava;
  agora diz "aguardando o jogo carregar".
- Diagnóstico de jogo: o nome do usuário do Windows nos caminhos do `log.txt` (C:\Users\<nome>\…) agora é
  apagado. Os rótulos de versão do ETS2 no `manifest.json` passaram a dizer o que são (`scs_sdk_version` e
  `game_telemetry_version`, nenhuma é a versão do jogo).

## 0.9.1 — 2026-12-09

### Corrigido
- **Editor de telas → "Ao vivo"**: a prévia não recebia a telemetria do jogo (só hardware e música), então
  água, óleo e os demais campos de corrida não apareciam. Agora a prévia recebe todos os campos do jogo, mesmo
  os que o layout salvo ainda não usa, e limpa tudo quando o jogo fecha.
- **Automobilista 2**: pressão dos pneus aparecia ~7× maior (~1230 kPa). O jogo já envia em kPa; não é mais
  convertida como se fosse psi.

### Novo
- **Assetto Corsa**: embreagem, força G longitudinal e balanço de freio (conferidos com captura real).
  Temperatura de água/óleo e pressão de óleo continuam indisponíveis: o AC não publica esses dados.
- Diagnóstico do AC/ACC grava a página inteira da memória compartilhada (antes, só a parte que o programa lê).

## 0.9.0 — 2026-12-09

### Novo
- **Le Mans Ultimate**: lê a memória compartilhada nativa do jogo (`LMU_Data`), sem plugin. Basta
  *Configurações → Jogabilidade → Enable Plugins = ON*. Estruturas conferidas campo a campo com
  pyLMUSharedMemory (cabeçalho oficial da Studio 397).
- **Euro Truck Simulator 2** (e American Truck Simulator): pelo plugin open source RenCloud/scs-sdk-plugin
  (MIT, V.1.12.1), que acompanha o programa. *Verificar este PC* acha o jogo na Steam e instala o plugin com um
  clique (pede administrador só se a pasta do jogo exigir). Velocidade, marcha (ré incluída), giro, combustível,
  temperaturas, pressão do óleo, freio de mão, caminhão e cidade de destino.
- *Verificar este PC* lista os jogos suportados instalados (todas as bibliotecas Steam) e o que falta em cada um.
- **Gravar diagnóstico do jogo** (aba *Jogos e volume*): com o jogo aberto, grava 15 s da telemetria crua e do
  que o programa entendeu num `.zip` na Área de Trabalho, para mandar a quem dá suporte. Nomes de pilotos,
  Steam IDs, servidor e placa são apagados; do log vão só linhas de jogos e erros. O arquivo é reproduzido
  offline (`python -m desktop.games.diagnostics <zip>`) e pode virar teste de regressão.
- Aba *Jogos e volume*: aviso quando o jogo está aberto mas sem dados (ex.: AMS2 sem a memória compartilhada
  ligada, LMU com plugins desligados, plugin do ETS2 ausente ou de outra versão).

### Corrigido
- Pausar o jogo (AC, ACC, AMS2, LMU, ETS2) não derruba mais o painel de corrida: enquanto o processo do jogo
  segue aberto, o último quadro é mantido.
- Automobilista 2: bandeira preta com círculo laranja (falha mecânica) agora aparece como *laranja*; a leitura
  descarta cópias feitas enquanto o jogo escrevia (número de sequência).
- A memória compartilhada é aberta inteira (tamanho real via `VirtualQuery`): uma estrutura de versão diferente
  do jogo não impede mais a leitura, e nada é lido além do mapeamento.

### Validação
- Firmware sem mudanças (só o número da versão).
- AC, AMS2, LMU e ETS2 testados com buffers sintéticos e o leitor do Windows com um mapeamento real;
  **ainda sem teste com os jogos rodando** (ver docs/jogos.md).

## 0.8.0 — 2026-12-08

### Mudou
- **Novo nome: AuxDeck** (antes “ESP32 Desktop Companion”). Programa, instalador, pastas, atalhos e o nome
  Bluetooth do painel (`AuxDeck-XXXX`). O repositório passou a se chamar `auxdeck` (o endereço antigo redireciona).
- Atualizar é rodar o Setup novo: ele remove a instalação com o nome antigo e o app traz configurações, telas e
  modelos de `%APPDATA%\ESP32DesktopCompanion` (a pasta antiga é mantida). Painéis com firmware antigo
  (`ESP32-Companion-XXXX`) continuam sendo reconhecidos; pareamentos Bluetooth existentes seguem valendo.

## 0.7.1 — 2026-12-08

### Corrigido
- **Capa do álbum não aparecia pelo Bluetooth** (pelo USB funcionava). A fila de recepção do Bluetooth do ESP32
  tem só 512 bytes e descarta o excesso; o app mandava a capa em rajadas de 4 KB. Agora, pelo Bluetooth, a capa
  vai em blocos de 256 B confirmados um a um e escritas grandes (layouts) saem fatiadas. Validado no ESP32 real:
  capas de ~19 KB em ~3 s, 0 erros. O firmware não mudou (só o número da versão).

## 0.7.0 — 2026-12-08

### Novo
- **Verificar este PC**: abre sozinha depois do Setup (e no primeiro uso; depois em *Painel* ou no menu da
  bandeja). Confere Windows, leitura de música, Spotify, painel (plugado / driver / respondendo / conectado),
  versão do firmware, Bluetooth e iniciar com o Windows — atualiza a cada 4 s e cada item com problema tem o
  botão que resolve.
- **Instalar driver** pelo app (um UAC): Windows Update; para CP210x, pacote oficial da Silicon Labs só com
  assinatura válida. Política de empresa que bloqueia dispositivos é detectada e respeitada.
- “Gravar firmware” só é sugerido depois de ~20 s sem resposta do painel (não oferece apagar um painel que
  só estava conectando).

## 0.6.0 — 2026-12-08

### Novo
- **Instalador de arquivo único** `ESP32DesktopCompanion-0.6.0-Setup.exe`: por usuário, sem administrador,
  atalhos no Menu Iniciar e na Área de Trabalho, iniciar com o Windows, desinstalar em *Aplicativos instalados*;
  também atualiza mantendo configurações. Substitui o ZIP + `INSTALAR.bat`.
- **Gravar/atualizar o firmware pelo app** (*Conexão e modos → Firmware do painel*): firmware e esptool embutidos,
  sem Python/PlatformIO. Atualização mantém layouts e pareamentos; instalação nova apaga tudo antes.
  Aviso “Atualizar agora…” quando o painel está numa versão mais antiga.
- Aviso quando o chip USB do painel está plugado sem driver, com link oficial.
- Manuais reescritos para o fluxo “1 arquivo + plugar o painel”.

## 0.5.0 — 2026-12-08

### Novo
- Editor no formato do **Studio do ShiftLight**: biblioteca de **27 componentes** (arrastar ou duplo clique;
  compostos geram vários elementos), camadas com ▲ ▼ ocultar/travar, barra Novo/Salvar como/Importar/Exportar,
  6 botões de alinhamento, zoom 100–400 %, grade 2–16 px + Encaixar, prévia “Sem dados”, 8 alças de
  redimensionar, nome livre por componente.
- Seletor de dados com todos os 68 campos de telemetria do modelo (agrupados como no Studio).
- Firmware: fontes **Números 64 px** e **Marcha 140 px**; raio até 160.

### Corrigido
- Fonte de 140 px reiniciava o ESP32: o LovyanGFX copia cada glifo para a pilha (`alloca`); glifos grandes agora
  são desenhados direto da flash.
- Layout grande com muitas regras era recusado (“NoMemory”): o firmware não lê mais o JSON do layout duas vezes.

## 0.4.0 — 2026-12-08

### Novo
- **Painel de customização do ShiftLight** no editor de telas: Tela (nome, descrição, fundo, orientação) ·
  N componentes · Aparência · Dados · Shift light/Parâmetros · Regras de cor/alertas · Condições de visibilidade.
- **Seleção múltipla** (Shift+clique, caixa de seleção, Ctrl+A, lista de camadas) com mover/copiar/colar/
  duplicar/remover/alinhar em grupo; alinhar entre si usa a caixa da seleção.
- **Firmware**: regras de cor com piscar, condições de visibilidade, borda, formatos (círculo/LED), tipo
  `value` (número, tempo de volta, delta, marcha, relógio), multiplicador/mínimo/máximo vindo de outro dado,
  barra com direção e segmentos, arco com ponteiro/segmentos/marcas/ângulos, luz de troca automática/manual com
  cores por segmento, orientação retrato e invertida.
- Prévia do PC usa a mesma lógica do firmware (testes de paridade de formatação e de luz de troca).

## 0.3.0 — 2026-12-08

### Novo
- **Editor de telas** reforçado: galeria de **modelos prontos** com miniaturas, **Meus modelos** (salvar,
  importar, apagar), desfazer/refazer por tela, copiar/colar entre telas, duplicar, frente/trás, menu de
  alinhamento, ímã nas bordas/centros com guias + grade, seletor de dados com descrição e busca, propriedades
  por tipo, prévia com dados reais / de exemplo / corrida simulada, aviso de “não salvo”.
- **Elementos de painel de injeção** (firmware + editor): `tile` (quadro de sensor com alarme alto/baixo),
  `gauge` (arco de 270° com texto central), `shift` (LEDs de troca verde→amarelo→vermelho que piscam no corte).
- **13 modelos**: 6 de corrida no estilo dos painéis de injeção programável (clássico, arco de RPM, arrancada,
  endurance, pneus, mínimo) + Spotify, PC e Relógio. Nomes genéricos, sem marcas.
- Catálogo de chaves com ~100 dados descritos (motor, carro, corrida, pneus/freios, PC, música, relógio).

### Validado no ESP32 real (USB)
- Os 4 modelos de corrida mais pesados rodando com telemetria simulada a 15 Hz, alarmes e corte: heap mínimo
  32 KB, 0 erros de CRC. Redesenho completo do arco leva até ~40 ms (só ao trocar de tela/entrar em alerta).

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
