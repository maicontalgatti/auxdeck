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

Campos comuns: `id` (≤15 bytes), `x, y, w, h` (dentro de 320×240), `visible` (padrão `true`), `bg`
(padrão = fundo da tela). Elementos são desenhados na ordem da lista.

| Campo | Regra |
|---|---|
| `font` | 1 pequena 13 px · 2 normal 16 px · 3 título 21 px negrito · 4 grande 30 px · 5 relógio 52 px · 6 gigante 88 px (só números, `:` `.` `%` `°` `N` `R`) |
| cores | `#RRGGBB` |
| `align` | `left`, `center`, `right` |
| `scroll` | texto maior que a caixa rola suavemente (pausa de 1,8 s, ~32 px/s); sem `scroll`, é cortado com `...` |
| `text` | até 63 bytes; `{chave}` ausente vira `--` (nada é inventado) |
| `bind` | até 23 bytes |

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
| `tel.*` | tudo o que vier em `{"type":"telemetry"}` (expansão futura) |

Novas fontes de dados não exigem firmware novo: basta o PC enviar novas chaves em `hw`/`telemetry` e o layout
referenciá-las.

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
