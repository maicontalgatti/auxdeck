"""Registro dos adaptadores e matriz de compatibilidade.

Status:
  implementado = código existe e foi testado com dados sintéticos; SEM validação com o jogo real
  testado      = validado com o jogo real (registrar data/versão em docs/validacao-jogos.md)
  simulado     = funciona apenas com o simulador interno
  pendente     = não implementado; método oficial identificado, falta implementar/validar
"""
from __future__ import annotations

from .ams2 import AMS2Adapter
from .base import Adapter
from .f1 import F1Adapter
from .iracing import IRacingAdapter
from .kunos import ACCAdapter, AssettoCorsaAdapter


def all_adapters() -> list[Adapter]:
    """Adaptadores ativos neste projeto: só memória compartilhada (somente leitura, sem rede).

    O F1 25 (F1Adapter) usa telemetria UDP e exigiria abrir uma porta no PC, o que a
    especificação do ESP32 Desktop Companion proíbe; fica só em `disabled_adapters()`.
    """
    return [AssettoCorsaAdapter(), ACCAdapter(), AMS2Adapter(), IRacingAdapter()]


def disabled_adapters() -> list[Adapter]:
    return [F1Adapter()]


# Jogos de expansão: método oficial conhecido, ainda não implementados. Informações a
# confirmar na documentação oficial de cada jogo antes de implementar (não inventamos campos).
EXPANSION = [
    dict(id="ac_evo", name="Assetto Corsa EVO", method="shared_memory", platforms=["windows"], status="pendente",
         notes="Usa mapeamentos no estilo Kunos com estruturas próprias (Graphic/Static 'Evo'). Aguardar documentação estável do early access."),
    dict(id="lmu", name="Le Mans Ultimate", method="shared_memory", platforms=["windows"], status="pendente",
         notes="Memória compartilhada nativa adicionada pela Studio 397 (baseada no rFactor 2). Validar estrutura atual."),
    dict(id="rf2", name="rFactor 2", method="shared_memory (plugin)", platforms=["windows"], status="pendente",
         notes="Requer o plugin rFactor2SharedMemoryMapPlugin (open source) instalado pelo usuário."),
    dict(id="r3e", name="RaceRoom Racing Experience", method="shared_memory", platforms=["windows"], status="pendente",
         notes="API oficial sector3studios/r3e-api ($R3E). Bom candidato para a próxima integração."),
    dict(id="pcars2", name="Project CARS 2", method="shared_memory", platforms=["windows"], status="pendente",
         notes="Mesmo formato do AMS2 ($pcars2$); reutiliza o adaptador AMS2 após validação."),
    dict(id="forza_m", name="Forza Motorsport (2023)", method="udp (Data Out)", platforms=["windows"], status="pendente",
         notes="'Data Out' nas configurações HUD; formato Dash documentado pela Turn 10."),
    dict(id="fh5", name="Forza Horizon 5", method="udp (Data Out)", platforms=["windows"], status="pendente",
         notes="Formato Dash semelhante ao do Forza Motorsport, com bytes extras; validar offsets."),
    dict(id="beamng", name="BeamNG.drive", method="udp (OutGauge / MotionSim)", platforms=["windows", "linux"],
         status="pendente", notes="OutGauge (formato LFS) habilitado nas opções de protocolos."),
    dict(id="eawrc", name="EA SPORTS WRC", method="udp (configurável por JSON)", platforms=["windows"],
         status="pendente", notes="Pacotes definidos em arquivos JSON na pasta de documentos do jogo."),
    dict(id="dr2", name="DiRT Rally 2.0", method="udp (extradata=3)", platforms=["windows"], status="pendente",
         notes="Habilitar em hardware_settings_config.xml (udp enabled, extradata=3)."),
    dict(id="ets2", name="Euro Truck Simulator 2", method="sdk (plugin DLL oficial)", platforms=["windows", "linux"],
         status="pendente", notes="SCS Telemetry SDK: requer plugin nativo na pasta plugins do jogo."),
    dict(id="ats", name="American Truck Simulator", method="sdk (plugin DLL oficial)", platforms=["windows", "linux"],
         status="pendente", notes="Mesmo SDK do ETS2."),
    dict(id="acr", name="Assetto Corsa Rally", method="shared_memory (provável)", platforms=["windows"],
         status="pendente", notes="Lançamento recente da Kunos/Supernova; avaliar quando houver documentação."),
]


def compatibility_matrix() -> list[dict]:
    rows = []
    for a in all_adapters():
        i = a.info
        rows.append(dict(id=i.id, name=i.name, method=i.method, platforms=list(i.platforms), status=i.status,
                         rate_hz=i.rate_hz, setup=i.setup, notes=i.notes, implemented=True))
    for a in disabled_adapters():
        i = a.info
        rows.append(dict(id=i.id, name=i.name, method=i.method, platforms=list(i.platforms), status="desativado",
                         rate_hz=i.rate_hz, setup=i.setup, implemented=True,
                         notes="Desativado: a telemetria UDP exigiria abrir uma porta de rede no PC."))
    rows += [dict(r, implemented=False, rate_hz="", setup="") for r in EXPANSION]
    return rows
