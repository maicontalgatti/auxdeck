# Usar o painel em outro PC (passo a passo)

> **O que você leva:** o painel (ESP32 + tela), um **cabo USB de dados** e **um único arquivo**:
> **`ESP32DesktopCompanion-0.6.0-Setup.exe`** (aba *Releases* do repositório, ou num pendrive).
> Nada de Python, PlatformIO, ZIP para extrair ou administrador. O firmware do painel vai **dentro** do programa.

```mermaid
flowchart LR
    A["💾 Setup.exe no PC"] --> B["🖱️ 2 cliques<br/>→ Sim"]
    B --> C["🔌 Plugar o painel<br/>no USB"]
    C --> D{"Ícone verde<br/>perto do relógio?"}
    D -- "Sim" --> G["✅ Pronto"]
    D -- "Aviso de driver<br/>no programa" --> F["Esperar o Windows Update<br/>ou clicar em Baixar driver"] --> G
    D -- "Painel novo /<br/>outro firmware" --> H["Conexão e modos →<br/>Gravar firmware"] --> G
```

---

## ✅ Checklist

- [ ] 1. Dois cliques no **Setup.exe** → **Sim**
- [ ] 2. Plugar o painel no **USB** (cabo de dados, direto no PC)
- [ ] 3. Ver o ícone **verde** perto do relógio e a música no painel

É isso. O resto deste guia é para quando algo não sai como esperado.

---

## 1. Instalar (um arquivo, sem administrador)

1. No GitHub do projeto → **Releases** → `ESP32DesktopCompanion-0.6.0-Setup.exe` → *Download*.
   (Repositório privado: baixe logado na sua conta e leve num pendrive.)
2. **Dois cliques** no arquivo → confirme com **Sim**. Em ~10 s aparece “Instalado!” e o programa abre.

| Se aparecer… | Faça |
|---|---|
| “**O Windows protegeu o computador**” (SmartScreen) | **Mais informações** → **Executar assim mesmo** (o programa não é assinado digitalmente) |
| Antivírus perguntando | Permitir — é o executável gerado deste repositório |

O instalador:

* coloca o programa em `%LOCALAPPDATA%\Programs\ESP32DesktopCompanion` (só para este usuário);
* cria atalhos no **Menu Iniciar** e na **Área de Trabalho**;
* deixa **iniciar com o Windows** (minimizado perto do relógio) — dá para desligar em *Conexão e modos*;
* aparece em **Configurações → Aplicativos → Aplicativos instalados** (para desinstalar).

> **Atualizar** o programa = rodar o Setup.exe da versão nova. Configurações e telas editadas são mantidas.

## 2. Ligar o painel (USB)

```
   PC                                  Painel
 ┌─────────────┐   cabo USB de DADOS  ┌──────────────┐
 │   [USB] ◄───┼──────────────────────┼──► ESP32     │
 └─────────────┘  direto, sem hub     │   + tela     │
                                      └──────────────┘
```

* Use **cabo de dados** (muitos cabos USB-C/micro-USB são só de carga — se nada acontecer, troque o cabo).
* Ligue **direto no PC** (não em hub/dock).
* O programa acha o painel sozinho: em ~2 s o ícone fica **verde** e o painel mostra a música.

### O programa avisa “falta o driver USB”

O painel usa um chip USB-serial (CP2102 ou CH340). Num Windows 10/11 **com internet**, o próprio Windows Update
instala o driver em 1–2 minutos depois de plugar — o aviso some sozinho. Se não sumir:

1. Clique em **Baixar driver** no aviso (abre a página oficial do fabricante do chip).
2. CP210x: aba **Downloads** → *CP210x Universal Windows Driver* → extraia → botão direito em **`silabser.inf`** →
   **Instalar**. CH340: rode o instalador baixado.
3. Desplugue e plugue o cabo.

> Isso precisa de administrador do PC. Sem administrador? Use o **Bluetooth** (passo 4) — não precisa de driver.

## 3. Painel novo ou com outro firmware

Se o painel nunca recebeu este firmware (ESP32 novo, ou com outro projeto gravado), o programa fica em
“Procurando ESP32…”. Grave pelo próprio programa:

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
    W->>P: Configurações → Bluetooth → Adicionar → "ESP32-Companion-XXXX"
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
| **Painel** | status, música atual, *Testar display*, *Demonstração sem Spotify*, avisos (driver, atualização) |
| **Conexão e modos** | USB/Bluetooth, tela fixa ou automática, iniciar com o Windows, **gravar/atualizar firmware** |
| **Jogos e volume** | detecção de jogos, **Simular corrida**, aviso de volume |
| **Editor de telas** | editor no estilo do Studio do ShiftLight: componentes, camadas, regras de cor — ver [layout.md](layout.md) |
| **Logs** | o que está acontecendo (útil se algo falhar) |

### Jogos

![Painel de corrida](img/screens/telemetry.png)

Abra **Assetto Corsa, ACC, Automobilista 2 ou iRacing**: o painel troca sozinho para o painel de corrida e volta
para a música quando o jogo fecha. Sem jogo? **Jogos e volume → Simular corrida**.

> F1 25 não é suportado por escolha: exigiria abrir uma porta de rede no PC.

### Volume

![Aviso de volume](img/screens/volume.png)

Ao mudar o volume do Windows (teclas, ícone de som), o painel mostra um aviso por 2 s.

## Remover

**Configurações → Aplicativos → Aplicativos instalados → ESP32 Desktop Companion → Desinstalar.**
Configurações e telas ficam em `%APPDATA%\ESP32DesktopCompanion` (apague a pasta para zerar).

## Problemas rápidos

| Sintoma | Solução |
|---|---|
| Ícone laranja “Procurando ESP32…” | cabo de dados / outra porta USB; aviso de driver (passo 2); painel novo (passo 3); ou parear (passo 4) |
| Tela do painel branca | desligue e ligue o USB do painel |
| Música não aparece | o Spotify precisa estar **tocando** no PC (app desktop ou da Microsoft Store) |
| Áudio engasgando com o programa aberto | deixe desligada a opção “GPU NVIDIA” em *Conexão e modos* |
| Bluetooth/USB bloqueado pela empresa | o programa não contorna políticas; use o outro meio, se permitido |
