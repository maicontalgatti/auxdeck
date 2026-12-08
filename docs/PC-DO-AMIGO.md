# Levar o painel para outro PC (passo a passo)

> **O que você leva:** o painel (ESP32 + tela, já gravado — não precisa gravar nada de novo), um **cabo USB
> de dados** e o arquivo **`ESP32DesktopCompanion-0.3.0-win64.zip`** (aba *Releases* do repositório, ou num
> pendrive). Nada de Python, nada de programação, nada de administrador.

```mermaid
flowchart LR
    A["📦 ZIP no PC do amigo"] --> B["🖱️ 2 cliques em<br/>INSTALAR.bat"]
    B --> C{"Como ligar<br/>o painel?"}
    C -- "🔌 Cabo USB<br/>(recomendado)" --> D["Plugar direto no PC"]
    D --> E{"Apareceu porta<br/>COM?"}
    E -- "Sim" --> G["✅ Funcionando"]
    E -- "Não: CP2102 com<br/>triângulo amarelo" --> F["Instalar driver<br/>CP210x (passo 3)"] --> G
    C -- "📶 Bluetooth" --> H["Parear no Windows<br/>+ botão BOOT"] --> G
```

---

## ✅ Checklist

- [ ] 1. Baixar e extrair o ZIP
- [ ] 2. Dois cliques em **INSTALAR.bat**
- [ ] 3. Ligar o painel por **USB** (ou 3B. **Bluetooth**)
- [ ] 4. Ver o ícone verde perto do relógio e a música no painel

---

## 1. Baixar e extrair

1. No GitHub do projeto → **Releases** → `ESP32DesktopCompanion-0.3.0-win64.zip` → *Download*.
   (Repositório privado: baixe logado na sua conta e leve num pendrive, ou adicione o amigo como colaborador.)
2. Clique com o botão direito no ZIP → **Extrair tudo…** → **Extrair**.

```
📁 ESP32DesktopCompanion-0.3.0-win64
 ├── 📁 ESP32DesktopCompanion      ← o programa (não precisa abrir)
 ├── 📄 INSTALAR.bat               ← ① clique aqui
 ├── 📄 DESINSTALAR.bat
 ├── 📄 LEIA-ME.txt
 ├── 📄 install.ps1 / uninstall.ps1
```

## 2. Instalar (sem administrador)

Dê **dois cliques em `INSTALAR.bat`**. Uma janela preta aparece por alguns segundos e o programa abre sozinho.

| Se aparecer… | Faça |
|---|---|
| “**O Windows protegeu o computador**” (SmartScreen) | **Mais informações** → **Executar assim mesmo** (o programa não é assinado digitalmente) |
| Antivírus perguntando | Permitir — é o mesmo executável gerado deste repositório |

Instala em `%LOCALAPPDATA%\Programs\ESP32DesktopCompanion`, cria atalho no Menu Iniciar e já deixa
**iniciar com o Windows** (minimizado perto do relógio).

## 3. Ligar o painel — USB (recomendado)

```
   PC do amigo                         Painel
 ┌─────────────┐   cabo USB de DADOS  ┌──────────────┐
 │   [USB] ◄───┼──────────────────────┼──► ESP32     │
 └─────────────┘  direto, sem hub     │   + tela     │
                                      └──────────────┘
```

* Use **cabo de dados** (muitos cabos USB-C são só de carga — se nada acontecer ao plugar, troque o cabo).
* Ligue **direto no PC** (não em hub/dock).
* O programa procura sozinho: em ~2 s o ícone fica **verde** e o painel mostra a música.

**Não conectou?** Abra o **Gerenciador de Dispositivos** (botão direito no menu Iniciar):

| Você vê | Significa | Faça |
|---|---|---|
| *Portas (COM e LPT) → Silicon Labs CP210x … (COMx)* | tudo certo | aguarde / veja a aba *Logs* do programa |
| *CP2102 USB to UART Bridge Controller* com ⚠️ | falta o driver | passo abaixo |
| nada muda ao plugar | cabo só de carga / porta ruim | troque o cabo ou a porta |

**Driver CP210x (só se precisar, requer administrador do PC do amigo):**
1. https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers → aba **Downloads** →
   **CP210x Universal Windows Driver**.
2. Extraia → clique com o botão direito em **`silabser.inf`** → **Instalar** → aceitar.
3. Desplugue e plugue o cabo.

> Sem administrador? Use o Bluetooth (3B) — não precisa de driver.

## 3B. Ligar o painel — Bluetooth (sem fio)

O painel só aceita PCs pareados com confirmação física no botão **BOOT** (sem PIN fixo).

```mermaid
sequenceDiagram
    participant W as Windows do amigo
    participant P as Painel (ESP32)
    Note over P: Já pareado com outro PC?<br/>Segure BOOT 3 s (janela de 2 min)
    W->>P: Configurações → Bluetooth → Adicionar → "ESP32-Companion-XXXX"
    P-->>W: código de 6 dígitos (aparece nos dois)
    Note over W,P: Os códigos são iguais?
    W->>P: clicar "Conectar" no Windows
    P->>P: apertar BOOT (curto) = aceitar
    P-->>W: pareado ✔
```

Botão **BOOT** do ESP32 (ao lado do conector USB):

| Toque | Faz |
|---|---|
| curto | confirma o pareamento / troca de tela |
| 3 s | abre janela de pareamento (2 min) para um PC novo |
| 10 s | esquece **todos** os PCs pareados |

No programa deixe **Conexão e modos → Transporte: Automático** e **Porta: Automático**.

## 4. Usando

![Tela Spotify](img/screens/spotify.png)

| Aba | Para quê |
|---|---|
| **Painel** | status, música atual, *Testar display*, *Demonstração sem Spotify* |
| **Conexão e modos** | USB/Bluetooth, tela fixa ou automática, iniciar com o Windows |
| **Jogos e volume** | detecção de jogos, **Simular corrida**, aviso de volume |
| **Editor de telas** | mudar o visual de qualquer tela e enviar ao painel |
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

Dois cliques em **DESINSTALAR.bat** (do ZIP) ou rode `uninstall.ps1` da pasta instalada.
Configurações ficam em `%APPDATA%\ESP32DesktopCompanion` (apague a pasta para zerar).

## Problemas rápidos

| Sintoma | Solução |
|---|---|
| Ícone laranja “Procurando ESP32…” | cabo/driver (passo 3) ou parear (3B) |
| Tela do painel branca | desligue e ligue o USB do painel |
| Música não aparece | o Spotify precisa estar **tocando** no PC (app desktop ou da Microsoft Store) |
| Áudio engasgando com o programa aberto | deixe desligada a opção “GPU NVIDIA” em *Conexão e modos* |
