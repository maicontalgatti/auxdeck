# Layouts declarativos (v1)

Cada tela do ESP32 é descrita por um JSON pequeno. O firmware tem os 5 layouts padrão embutidos
(`assets/layouts/*.json`, gerados em `firmware/src/screens/default_layouts.h` por `tools/gen_layouts.py`) e
aceita layouts personalizados enviados pelo editor, gravados na flash (LittleFS). **Não é preciso recompilar
o firmware para mudar uma tela.**

A mesma especificação é usada pelo firmware (`layout_model.cpp`), pelo editor/simulador
(`desktop/layout_editor/model.py` + `render.py`) e é validada pelas duas implementações nos testes.

## Estrutura

```json
{
  "v": 1,
  "screen": "spotify",
  "bg": "#000000",
  "widgets": [
    {"id": "title", "type": "text", "x": 168, "y": 62, "w": 140, "h": 30, "font": 3,
     "color": "#FFFFFF", "bind": "media.title", "scroll": true, "placeholder": "Nada tocando"}
  ]
}
```

`screen`: `spotify`, `hardware`, `clock`, `ambient`, `telemetry`.

## Elementos

| `type` | Uso | Campos relevantes |
|---|---|---|
| `text` | texto de uma chave (`bind`) ou modelo (`text`, ex.: `"CPU {hw.cpu}%"`) | `font, color, bg, align, scroll, placeholder` |
| `artwork` | capa do álbum (JPEG recebido) | `radius` (placeholder) |
| `progress` | barra de progresso com marcador | `bind` (ex.: `media.progress`), `max` (1), `color`, `color2` (trilho) |
| `bar` | barra de valor | `bind`, `max`, `warn` (≥ fica laranja), `color`, `color2`, `radius` |
| `rect` | retângulo decorativo (cartões) | `color, radius` |
| `link` | ícone de conexão (Bluetooth/USB/desconectado) | `color` |
| `play` | ▶ tocando / ❚❚ pausado | `color, color2` |
| `eq` | equalizador animado (para quando pausado) | `color, color2` |
| `pulse` | ponto “respirando” (modo Ambiente) | `color` |
| `tile` | **quadro de sensor** estilo painel de injeção: rótulo pequeno em cima, valor grande; **fica vermelho** (borda + valor) quando `valor ≥ warn` ou `valor < low` | `bind` e/ou `text`, `label` (≤23 bytes), `font`, `align`, `color` (valor), `color2` (cor do alarme, padrão vermelho), `bg` (fundo do quadro), `warn`, `low`, `radius` |
| `gauge` | **arco de 270°** (RPM, CPU…) com texto no centro (ex.: marcha) e rótulo; acima de `warn` o arco fica laranja | `bind`, `max`, `warn`, `color`, `color2` (trilho), `radius` (espessura), `text`, `font`, `label` |
| `shift` | **luz de troca em LEDs**: acendem de `low` (padrão 60 % de `max`) até `warn` (padrão 95 %) em verde → amarelo → vermelho (50/30/20 %); a partir de `warn` todos **piscam** (~8 Hz) na cor `color` | `bind` (ex.: `tel.rpm_pct`), `max`, `low`, `warn`, `n` (1–24 segmentos), `color`, `color2` (LED apagado), `radius` |

Campos comuns: `id` (≤15 bytes), `name` (nome livre no editor, até 60), `lock` (travado no editor), `x, y, w, h`
(dentro de 320×240), `radius` (0–160), `visible` (padrão `true`), `bg`
(padrão = fundo da tela). Elementos são desenhados na ordem da lista.

| Campo | Regra |
|---|---|
| `font` | 1 pequena 13 px · 2 normal 16 px · 3 título 21 px negrito · 4 grande 30 px · 5 relógio 52 px · 6 gigante 88 px (só números, `:` `.` `%` `°` `N` `R`) · 7 números 64 px · 8 marcha 140 px (só `0-9 R N -`) |
| cores | `#RRGGBB` |
| `align` | `left`, `center`, `right` |
| `scroll` | texto maior que a caixa rola suavemente (pausa de 1,8 s, ~32 px/s); sem `scroll`, é cortado com `...` |
| `text` | até 63 bytes; `{chave}` ausente vira `--` (nada é inventado) |
| `bind` | até 23 bytes |
| `label` | até 23 bytes (só `tile`/`gauge`) |
| `warn` / `low` | números; `low` só em `tile` (alarme abaixo) e `shift` (início dos LEDs) |
| `n` | 1–24 (só `shift`, padrão 10) |

Limites: 24 elementos, 4096 bytes por layout.

## Chaves disponíveis

| Chave | Origem |
|---|---|
| `media.title/artist/album/source` | sessão multimídia do Windows |
| `media.pos`, `media.dur`, `media.remaining`, `media.progress` | **calculadas no ESP32** a partir da última sincronização |
| `media.state_label` (`TOCANDO`/`PAUSADO`), `media.oneline` (`título · artista`), `media.playing` | calculadas |
| `clock.hm`, `clock.hms`, `date.dm`, `date.full`, `date.weekday`, `date.wd_short`, `date.long` | relógio do ESP32 sincronizado pelo PC |
| `link.state` (`bt/usb/off`), `link.name`, `link.status`, `link.hint`, `bt.name` | estado da conexão |
| `hw.*` | tudo o que o PC enviar em `{"type":"hw"}` (`cpu, cpu_temp, ram, ram_used, ram_total, gpu, gpu_temp, disk, disk_free, net_down, net_up, battery, power`) |
| `audio.volume`, `audio.muted` | volume do Windows |
| `tel.*` | telemetria dos jogos: `rpm, rpm_pct, gear, speed, water_temp, oil_temp, oil_press_kpa, turbo_bar, throttle_pct, brake_pct, fuel, fuel_l, fuel_laps_left, fuel_per_lap_l, pos, lap_str, lap_time, last_lap, best_lap, delta, flag_label, tyre_temp_{fl,fr,rl,rr}_c, tyre_press_…_kpa, …` — lista completa com descrição no seletor **…** do editor |

Novas fontes de dados não exigem firmware novo: basta o PC enviar novas chaves em `hw`/`telemetry` e o layout
referenciá-las.

## Editor de telas e modelos prontos

Aba **Editor de telas** do app:

- **🎨 Modelos prontos…**: galeria com miniaturas. Os modelos de corrida seguem o estilo dos painéis de injeção
  programável (grade de sensores com alarme, LEDs de troca, marcha grande, arco de RPM):

  | Modelo | Para quê |
  |---|---|
  | Injeção — clássico | LEDs no topo, marcha grande no centro, RPM/velocidade/água/óleo/pressão de óleo/turbo/combustível |
  | Injeção — arco de RPM | arco com a marcha no centro, sensores nas laterais, tempos e LEDs embaixo |
  | Arrancada | velocidade gigante, marcha, turbo, pressão de óleo, água, acelerador |
  | Endurance | combustível, voltas de combustível, consumo/volta, volta atual, última, melhor, delta |
  | Pneus | temperatura (alarme frio/quente) e pressão dos 4 pneus em volta do carro |
  | Mínimo | só LEDs, marcha e velocidade |

  ![Modelos prontos](img/presets.png)

  Também há modelos para Spotify (capa grande, com uso do PC, só texto), PC (quadros com alarme, arcos) e
  Relógio (com música, com PC). Arquivos em `assets/presets/` — gerados por `tools/make_presets.py`.
- **Salvar como modelo…** guarda a tela atual em **Meus modelos** (`%APPDATA%\ESP32DesktopCompanion\presets`);
  a galeria também importa arquivos `.json` (layout ou modelo).
- **Desfazer/Refazer** (Ctrl+Z / Ctrl+Y, histórico por tela), **Copiar/Colar** (Ctrl+C / Ctrl+V, inclusive entre
  telas), **Duplicar** (Ctrl+D), **Remover** (Del), **Frente/Trás** (PgUp/PgDown), menu **Alinhar**.
- **Ímã**: ao arrastar, encaixa nas bordas e centros dos outros elementos e da tela (linha rosa); senão na
  **grade** (2/4/8/16 px). Segure **Alt** para mover livre.
- **Dado (bind)**: botão **…** abre a lista de todas as chaves por grupo, com descrição, busca e o valor atual;
  **+{…}** insere uma chave no texto.
- **Igual ao Studio do ShiftLight**: barra com Novo · Salvar · Salvar como · Importar · Exportar · ↶ ↷ ·
  Duplicar · Excluir · ⇤ ↔ ⇥ ⤒ ↕ ⤓ · Zoom (100–400 %) · Grade + tamanho (2–16 px) · Encaixar · Dados (valores de
  teste / ao vivo / corrida simulada / sem dados); à esquerda **Componentes** (arraste para a tela ou duplo
  clique) e **Camadas** (de cima para baixo, com ▲ ▼ ● ocultar 🔒 travar); 8 alças para redimensionar.
- **Componentes** (os mesmos do Studio): Texto estático/dinâmico · Retângulo · Círculo · Indicador de marcha ·
  Velocímetro digital/analógico · Conta-giros circular · Barra de RPM · Shift light segmentado / LEDs redondos /
  circular · Flash de tela na troca · Barra de combustível · Temperatura · Pressão · Acelerador e freio · ABS ·
  TC · DRS · Limitador de pit · Bandeira · Cronômetro · Última/melhor volta · Delta · Posição · Monitor de pneus.
  Em "Este projeto" ficam os elementos próprios (quadro de sensor, capa, ▶/❚❚, equalizador, conexão…).
- Nome, descrição e trava ficam só no PC: não são enviados ao ESP32 nem contam nos 4096 bytes.
- **Seleção múltipla**: Shift+clique, arrastar na área vazia (caixa de seleção), Ctrl+A ou Ctrl/Shift na lista
  de camadas. Mover, setas, copiar/colar, duplicar, remover e alinhar valem para todos; com vários selecionados
  o **Alinhar** usa a caixa da seleção (com um só, usa a tela).
- **Painel de customização** (o mesmo do Studio do ShiftLight):
  - nada selecionado → **Tela**: nome, descrição, fundo, **orientação** (paisagem/retrato/invertidas);
  - vários → **N componentes**: cor para todos;
  - um → Nome, X/Y/L/A e as seções **Aparência** (cor/preenchimento, formato, fundo/transparente, raio, borda e
    cor da borda, fonte, alinhamento, texto/prefixo) · **Dados** (fonte agrupada, formato, casas, unidade,
    multiplicador, mínimo, “máximo vem de”) · **Shift light / Parâmetros** · **Outros** ·
    **Regras de cor / alertas** · **Condições de visibilidade**.
- **Prévia**: dados reais do PC, dados de exemplo ou **corrida simulada** (padrão na tela Telemetria sem jogo).

Os tipos `tile`, `gauge` e `shift` exigem firmware **0.3.0** ou mais novo; um firmware antigo recusa o layout
(mensagem em vermelho no editor) e mantém o anterior.

## Customização avançada (firmware 0.4.0+)

Campos portados do ShiftLight — mesma semântica no firmware e na prévia (testado por paridade):

| Campo | Onde | Regra |
|---|---|---|
| `orient` (tela) | layout | `landscape` (padrão, 320×240), `portrait` (240×320), `landscape_flipped`, `portrait_flipped` |
| `bw`, `bc` | todos | borda (0–20 px) e cor da borda |
| `shape` | `rect`, `shift` | `rect`, `round`, `circle` |
| `value` (tipo) | — | texto dinâmico: `text` = prefixo + valor formatado + `unit`; `fmt` `number`/`laptime`/`delta`/`gear`/`clock`, `dec` 0–6 |
| `mul`, `min`, `maxk` | `value`, `bar`, `gauge` | multiplicador (kPa→psi 0,145038), mínimo, chave de onde vem o máximo (ex.: `tel.rpm_max`) |
| `dir`, `segs`, `gap` | `bar` | `ltr`/`rtl`/`btt`/`ttb`/`center`, segmentos (0 = contínua), espaço |
| `style`, `a0`, `sweep`, `thick`, `segs`, `ticks`, `nc` | `gauge` | `arc`/`needle`/`segments`, ângulo inicial (0° = topo, horário; padrão 225), abertura (padrão 270), espessura, segmentos, marcas, cor do ponteiro |
| `mode` | `shift` | `legacy` (por `bind`, `low`/`warn`), `auto` (`start_pct` % do RPM de troca do jogo; sem ele, `fb_pct` % do RPM máximo), `manual` (`rpm0` → `rpm1`) |
| `hz`, `colors`, `dir`, `gap` | `shift` | piscar na troca (0 = fixo), cor de cada segmento, `ltr`/`rtl`/`center` |
| `rules` | todos | `[{f, op, v, m, c, b, hz}]` — a **primeira** verdadeira define cor (`c`), fundo (`b`) e piscar (`hz`, alterna a visibilidade) |
| `vis` | todos | `[{f, op, v, m}]` — o elemento só aparece se **todas** forem verdadeiras |

Condição: `op` `<` `<=` `>` `>=` `==` `!=` `available` `unavailable`; `m` `abs` (padrão), `pct_rpm_max`,
`pct_rpm_shift` (o valor vira % do RPM máximo / de troca). Exemplo — RPM fica vermelho e pisca perto da troca,
e o elemento some sem jogo:

```json
{"id":"rpm","type":"value","x":8,"y":34,"w":110,"h":34,"font":4,"bind":"tel.rpm","unit":" rpm",
 "rules":[{"f":"tel.rpm","op":">=","v":96,"m":"pct_rpm_shift","c":"#FF2222","hz":4}],
 "vis":[{"f":"tel.rpm","op":"available"}]}
```

Limites por layout: 40 condições, 32 regras, 64 cores de segmento. Um firmware antigo recusa campos novos e
mantém o layout anterior.

## Desempenho e memória

O renderizador não usa framebuffer de tela inteira (153 KB). Cada elemento é desenhado num sprite de faixa
(até 320×48, 30 KB, alocado uma vez) e enviado ao display de uma só vez — sem flicker. Só é redesenhado o
elemento cujo conteúdo mudou (assinatura por hash do texto/valor/estado); textos com rolagem e animações são
atualizados a ~14–30 fps.

## Acentos

As fontes são geradas a partir da **Figtree** (SIL Open Font License 1.1) por `tools/gen_fonts.py` em formato
VLW suavizado (antialiasing), com ASCII + Latin-1 + `… • – — ‘ ’ “ ” €`. O app normaliza textos antes de
enviar (`desktop/media/text.py`): caracteres fora disso são decompostos (ex.: `Ⅳ` → `IV`) ou viram `?`;
emojis são omitidos.
