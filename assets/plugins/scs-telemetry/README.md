# scs-telemetry.dll (plugin de telemetria para ETS2 / ATS)

Cópia sem modificações do plugin open source **RenCloud/scs-sdk-plugin**, licença MIT (ver `LICENSE.txt`).

* Origem: https://github.com/RenCloud/scs-sdk-plugin/releases/tag/V.1.12.1
  (`release_v_1_12_1.zip` → `Win64/scs-telemetry.dll`)
* SHA-256: `1d03dbc7a975e72203c60a7b9998021ceb8800b836bf28a131279979ad386cd4`
* Revisão do layout de memória: 12 (`PLUGIN_REVID`), memória `Local\SCSTelemetry`.

O AuxDeck copia esta DLL para `<jogo>\bin\win_x64\plugins\` quando o usuário clica em *Instalar plugin*
(Verificar este PC). O plugin só lê o SDK oficial da SCS e escreve na memória compartilhada; não usa rede.
