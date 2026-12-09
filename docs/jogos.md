# Jogos: como cada um entrega a telemetria

Todos são lidos por **memória compartilhada, só leitura** (`OpenFileMappingW` + `FILE_MAP_READ`: o AuxDeck
nunca cria o mapeamento nem escreve nele, e não abre porta de rede). O mapeamento é aberto inteiro e o
tamanho real vem de `VirtualQuery`, então uma estrutura de versão diferente da nossa não quebra a leitura.
Com o jogo pausado ou no menu o último quadro é mantido enquanto o processo estiver aberto.

| Jogo | Processo | Memória | Configuração | Adaptador |
|---|---|---|---|---|
| Assetto Corsa | `acs.exe` | `Local\acpmf_physics/graphics/static` | nenhuma | `desktop/games/adapters/kunos.py` |
| Automobilista 2 | `AMS2AVX.exe` | `$pcars2$` | *Opções → Sistema → Memória compartilhada* = Project CARS 2 | `ams2.py` |
| Le Mans Ultimate | `Le Mans Ultimate.exe` | `LMU_Data` (nativa) | *Configurações → Jogabilidade → Enable Plugins* = ON | `lmu.py` |
| Euro Truck Simulator 2 / ATS | `eurotrucks2.exe` / `amtrucks.exe` | `Local\SCSTelemetry` | plugin `scs-telemetry.dll` em `bin\win_x64\plugins` | `ets2.py` |

Os jogos instalados são achados nas bibliotecas Steam (`libraryfolders.vdf` + `appmanifest_<appid>.acf`;
appids 244210, 1066890, 2399420, 227300, 270880) por `desktop/games/installed.py`.

## Fontes dos layouts

* **Assetto Corsa** — documentação de memória compartilhada da Kunos, conferida com o leitor C#
  [mdjarv/assettocorsasharedmemory](https://github.com/mdjarv/assettocorsasharedmemory) (ordem dos campos e
  enums `AC_STATUS`, `AC_SESSION_TYPE`, `AC_FLAG_TYPE`). `#pragma pack(4)`, textos em `wchar_t`.
* **Automobilista 2** — `SharedMemory.h` (formato Project CARS 2) como transcrito em
  [CrewChiefV4 `PCars2Struct.cs` e `enums.cs`](https://github.com/mrbelowski/CrewChiefV4/tree/master/CrewChiefV4/PCars2).
  `mFuelLevel` é fração (0–1) da `mFuelCapacity` (litros); `mAirPressure` em psi; `mTyreTemp` em °C. A cópia só
  vale se `mSequenceNumber` for par e não mudar durante a leitura.
* **Le Mans Ultimate** — cabeçalho oficial `Support\SharedMemoryInterface\SharedMemoryInterface.hpp` (structs
  do `InternalsPlugin.hpp`, pack 4) via [pyLMUSharedMemory](https://github.com/TinyPedal/pyLMUSharedMemory)
  (MIT). Os 11 structs têm tamanho e offset de cada campo idênticos à referência (ObjectOut = 324 820 bytes).
  Unidades como no leitor do TinyPedal: temperaturas de pneu **e de freio em Kelvin** (o comentário "Celsius" de
  `mBrakeTemp` está errado), `mPressure` em kPa, `mWear` = fração restante (1 = novo). O carro do jogador vem da
  classificação (`mIsPlayer`) e a telemetria correspondente pelo mesmo `mID`.
* **ETS2 / ATS** — `scs-telemetry-common.hpp` (`scsTelemetryMap_t`, revisão 12) de
  [RenCloud/scs-sdk-plugin](https://github.com/RenCloud/scs-sdk-plugin) (MIT). O início de cada zona é conferido
  contra os comentários do cabeçalho; só lemos até a zona de textos. A DLL que acompanha o AuxDeck está em
  `assets/plugins/scs-telemetry/` (origem e SHA-256 no README de lá); o app só usa a memória se a revisão
  gravada pelo plugin for 12.

## Validação

| Jogo | Buffers sintéticos | Jogo real |
|---|---|---|
| Assetto Corsa | ✅ | ⏳ pendente |
| Automobilista 2 | ✅ | ⏳ pendente |
| Le Mans Ultimate | ✅ (layout = referência) | ⏳ pendente |
| Euro Truck Simulator 2 | ✅ | ⏳ pendente |

### Diagnóstico (teste num PC sem acesso remoto)

Na aba *Jogos e volume*, **Gravar diagnóstico do jogo (15 s)** com o carro na pista grava
`AuxDeck-diagnostico-jogo-<data>.zip` na Área de Trabalho: memória crua de cada amostra (anonimizada), o que
o programa entendeu, versões, jogos instalados, processos com cara de jogo e o log de jogos/erros. Para
investigar aqui:

```powershell
.venv\Scripts\python -m desktop.games.diagnostics AuxDeck-diagnostico-jogo-....zip
```

mostra o estado de cada adaptador e, amostra por amostra, o que o código **atual** lê (marca as que mudaram
desde a gravação). Depois de corrigir, copie o zip para `desktop/tests/data/games/`: o teste
`test_recorded_game_sessions_still_parse` passa a reprocessá-lo sempre.

Roteiro para validar com o jogo: abrir com `python -m desktop.app --debug`, entrar na pista, conferir na aba
*Jogos e volume* o nome do jogo em verde e no painel: marcha (inclusive ré e neutro), giro e barra de giro,
velocidade, combustível, posição/volta, tempos de volta; pausar (o painel deve continuar) e fechar o jogo
(o painel volta à tela anterior em ~3 s). Em cada jogo, gravar um diagnóstico com o carro andando.
Registrar aqui data e versão do jogo.
