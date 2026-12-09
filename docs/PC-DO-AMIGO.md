# Usar o painel em outro PC (passo a passo)

> **O que você leva:** o painel (ESP32 + tela), um **cabo USB de dados** e **um único arquivo**:
> **`AuxDeck-<versão>-Setup.exe`** (aba *Releases* do repositório, ou num pendrive).
> Nada de Python, PlatformIO, ZIP para extrair ou administrador. O firmware do painel vai **dentro** do programa.

```mermaid
flowchart LR
    A["💾 Setup.exe no PC"] --> B["🖱️ 2 cliques<br/>→ Sim"]
    B --> C["🔎 Abre sozinho:<br/>Verificar este PC"]
    C --> D["🔌 Plugar o painel<br/>no USB"]
    D --> E{"Todos os itens<br/>com ✔?"}
    E -- "Sim" --> G["✅ Pronto"]
    E -- "Item com ✖ ou !" --> F["Clicar no botão do item<br/>(driver, gravar firmware, atualizar…)"] --> E
```

---

## ✅ Checklist

- [ ] 1. Dois cliques no **Setup.exe** → **Sim**
- [ ] 2. Na tela **Verificar este PC** (abre sozinha), plugar o painel no **USB** (cabo de dados, direto no PC)
- [ ] 3. Esperar todos os itens ficarem com **✔** (ou clicar no botão do item que pedir)

É isso. O resto deste guia é para quando algo não sai como esperado.

---

## 1. Instalar (um arquivo, sem administrador)

1. No GitHub do projeto → **Releases** → `AuxDeck-<versão>-Setup.exe` → *Download*.
   (Sem internet no PC? Baixe em outro computador e leve num pendrive.)
2. **Dois cliques** no arquivo → confirme com **Sim**. Em ~10 s aparece “Instalado!” e o programa abre na tela
   **Verificar este PC** (passo 2).

| Se aparecer… | Faça |
|---|---|
| “**O Windows protegeu o computador**” (SmartScreen) | **Mais informações** → **Executar assim mesmo** (o programa não é assinado digitalmente) |
| Antivírus perguntando | Permitir — é o executável gerado deste repositório |

O instalador:

* coloca o programa em `%LOCALAPPDATA%\Programs\AuxDeck` (só para este usuário);
* cria atalhos no **Menu Iniciar** e na **Área de Trabalho**;
* deixa **iniciar com o Windows** (minimizado perto do relógio) — dá para desligar em *Conexão e modos*;
* aparece em **Configurações → Aplicativos → Aplicativos instalados** (para desinstalar).

> **Atualizar** o programa = rodar o Setup.exe da versão nova. Configurações e telas editadas são mantidas.

## 2. Ligar o painel e conferir o PC

```
   PC                                  Painel
 ┌─────────────┐   cabo USB de DADOS  ┌──────────────┐
 │   [USB] ◄───┼──────────────────────┼──► ESP32     │
 └─────────────┘  direto, sem hub     │   + tela     │
                                      └──────────────┘
```

* Use **cabo de dados** (muitos cabos USB-C/micro-USB são só de carga — se nada acontecer, troque o cabo).
* Ligue **direto no PC** (não em hub/dock).

A tela **Verificar este PC** abre sozinha depois da instalação (depois: aba *Painel* → **Verificar este PC…**,
ou o menu do ícone perto do relógio). Ela se atualiza a cada poucos segundos:

| Item | O que confere | Se não estiver ✔ |
|---|---|---|
| Windows | Windows 10 1809 ou mais novo | atualize o Windows |
| Leitura de música | a sessão de mídia do Windows está acessível | atualize o Windows e reabra o programa |
| Spotify | instalado (site ou Microsoft Store) | **Abrir Microsoft Store** (o resto funciona sem ele) |
| **Painel** | plugado, com driver, respondendo, conectado | botão do problema: **Instalar driver** ou **Gravar firmware…** |
| Firmware do painel | mesma versão do programa | **Atualizar** (mantém telas e pareamentos) |
| Bluetooth | adaptador presente (opcional) | use o USB |
| Iniciar com o Windows | ligado | **Ligar** |

Quando tudo está ✔ aparece **“Tudo pronto neste PC”**.

### Driver USB (“Painel — driver USB” com ✖)

O painel usa um chip USB-serial (CP2102 ou CH340). Num Windows 10/11 **com internet**, o Windows Update
normalmente instala o driver sozinho em 1–2 minutos depois de plugar — o item fica ✔ sem fazer nada. Se não:

1. Clique em **Instalar driver** → o Windows pede **permissão de administrador** (uma vez) → **Sim**.
2. O programa procura o driver no **Windows Update**; para o CP210x, se não houver lá, baixa o pacote **oficial da
   Silicon Labs** e só instala se a **assinatura digital** for válida.
3. Em ~1 min o item fica ✔. Se pedir, desplugue e plugue o cabo (ou reinicie o PC).

| Mensagem | O que significa |
|---|---|
| “Cancelado (… administrador …)” | o PC não deu permissão de administrador: peça a quem administra o PC, ou use o Bluetooth |
| “política da empresa restringe…” | o TI bloqueou instalar dispositivos — o programa **não contorna** isso; use o Bluetooth ou peça ao TI |
| “Nenhum driver encontrado no Windows Update” | abre a página oficial do fabricante para instalar à mão |

> O log da instalação do driver fica em `%TEMP%\auxdeck-driver.log`.

## 3. Painel novo ou com outro firmware

Se o painel nunca recebeu este firmware (ESP32 novo, ou com outro projeto gravado), a verificação mostra
“Porta COMx encontrada, mas o painel não respondeu” com o botão **Gravar firmware…** (só depois de ~20 s tentando,
para não oferecer apagar um painel que só estava demorando). Pelo botão ou pelo caminho manual:

1. **Conexão e modos → Firmware do painel**.
2. **Porta USB**: escolha a do ESP32 (marcada com ★).
3. Deixe marcada **Instalação nova: apagar tudo antes** → **Gravar firmware no ESP32…** → **Sim**.
4. ~1 minuto com a barra de progresso. Não desconecte. No fim o painel reinicia e o ícone fica verde.

| Mensagem | Faça |
|---|---|
| “o ESP32 não respondeu” | Segure o botão **BOOT** do ESP32, clique em Gravar de novo e solte o BOOT quando começar |
| “a porta está ocupada” | Feche outros programas que usam a porta (Arduino IDE, monitor serial) |

> ⚠️ A instalação nova **apaga** o que estiver no ESP32 (o firmware anterior não volta). Quem precisa guardar o
> firmware antigo deve fazer backup antes pelo modo de desenvolvimento (`scripts\firmware.ps1 backup`).

### Atualização de firmware

Quando o programa é mais novo que o firmware do painel, a aba **Painel** mostra
“Há um firmware mais novo…” → **Atualizar agora…** (pelo cabo USB; mantém telas e pareamentos).

## 4. Sem fio — Bluetooth (opcional)

O painel só aceita PCs pareados com confirmação física no botão **BOOT** (sem PIN fixo).

```mermaid
sequenceDiagram
    participant W as Windows
    participant P as Painel (ESP32)
    Note over P: Já pareado com outro PC?<br/>Segure BOOT 3 s (janela de 2 min)
    W->>P: Configurações → Bluetooth → Adicionar → "AuxDeck-XXXX"
    P-->>W: código de 6 dígitos (aparece nos dois)
    Note over W,P: Os códigos são iguais?
    W->>P: clicar "Conectar" no Windows
    P->>P: apertar BOOT (curto) = aceitar
    P-->>W: pareado ✔
```

| Toque no BOOT | Faz |
|---|---|
| curto | confirma o pareamento / troca de tela |
| 3 s | abre janela de pareamento (2 min) para um PC novo |
| 10 s | esquece **todos** os PCs pareados |

No programa deixe **Conexão e modos → Transporte: Automático** e **Porta: Automático**.

## 5. Usando

![Tela Spotify](img/screens/spotify.png)

| Aba | Para quê |
|---|---|
| **Painel** | status, música atual, **Verificar este PC**, *Testar display*, *Demonstração sem Spotify*, avisos |
| **Conexão e modos** | USB/Bluetooth, tela fixa ou automática, iniciar com o Windows, **gravar/atualizar firmware** |
| **Jogos e volume** | detecção de jogos, **Simular corrida**, aviso de volume |
| **Editor de telas** | editor no estilo do Studio do ShiftLight: componentes, camadas, regras de cor — ver [layout.md](layout.md) |
| **Logs** | o que está acontecendo (útil se algo falhar) |

### Jogos

![Painel de corrida](img/screens/telemetry.png)

Abra **Assetto Corsa, ACC, Automobilista 2, Le Mans Ultimate, iRacing ou Euro Truck Simulator 2**: o painel troca sozinho para o painel de corrida e volta
para a música quando o jogo fecha. Sem jogo? **Jogos e volume → Simular corrida**.

Antes da primeira vez, em **Painel → Verificar este PC** aparecem os jogos instalados e o que falta em cada um:

| Jogo | Fazer uma vez |
|---|---|
| Assetto Corsa / ACC | nada |
| Automobilista 2 | no jogo: *Opções → Sistema → Memória compartilhada* = **Project CARS 2** |
| Le Mans Ultimate | no jogo: *Configurações → Jogabilidade → Enable Plugins* = **ON** |
| Euro Truck Simulator 2 | com o jogo **fechado**, clique em **Instalar plugin**. Na próxima abertura o jogo avisa do “SDK”: clique **OK** |

**Não funcionou em algum jogo?** Com o jogo aberto e o carro andando, vá em **Jogos e volume → Gravar
diagnóstico do jogo (15 s)** e continue pilotando (acelere, freie, troque marcha). Sai um arquivo
`AuxDeck-diagnostico-jogo-….zip` na Área de Trabalho: mande para quem te passou o painel, junto com o que viu
de errado (ex.: “marcha mostra 3 em 2ª”). Um arquivo por jogo. O arquivo não leva seu nome, Steam ID nem
placa do caminhão.

> F1 25 não é suportado por escolha: exigiria abrir uma porta de rede no PC.

### Volume

![Aviso de volume](img/screens/volume.png)

Ao mudar o volume do Windows (teclas, ícone de som), o painel mostra um aviso por 2 s.

## Remover

**Configurações → Aplicativos → Aplicativos instalados → AuxDeck → Desinstalar.**
Configurações e telas ficam em `%APPDATA%\AuxDeck` (apague a pasta para zerar).

## Problemas rápidos

| Sintoma | Solução |
|---|---|
| Ícone laranja “Procurando ESP32…” | abra **Verificar este PC** — ela diz se é cabo, driver, firmware ou pareamento |
| Tela do painel branca | desligue e ligue o USB do painel |
| Música não aparece | o Spotify precisa estar **tocando** no PC (app desktop ou da Microsoft Store) |
| Áudio engasgando com o programa aberto | deixe desligada a opção “GPU NVIDIA” em *Conexão e modos* |
| Bluetooth/USB bloqueado pela empresa | o programa não contorna políticas; use o outro meio, se permitido |
