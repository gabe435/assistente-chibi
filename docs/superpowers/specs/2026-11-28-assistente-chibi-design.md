# Assistente chibi de voz — design

**Data:** 2026-11-28 · **Máquina:** notebook 83NS, Fedora 44, Hyprland 0.57 (config em Lua, rice Catppuccin Mocha em `~/.config/hypr`), Intel UHD integrada, 7,4 GB RAM, 12 threads.

## Intenção
Uma assistente virtual de voz morando no desktop do usuário, com a personalidade inspirada na Rukia (Bleach), desenhada como mascote chibi. Inspiração: um projeto visto na internet com uma assistente baseada numa personagem de Cyberpunk Edgerunners. O usuário quer **conversar por voz** com ela e que ela **controle o PC**, com uma personalidade marcante e consistente. É um projeto pessoal, de diversão e uso diário.

## Objetivos
1. **Falar com ela por push-to-talk:** segurar `Super + A` (ou clicar e segurar no mascote) → ela ouve; soltar → ela responde **em voz**, com espera de ~1 s até começar a falar.
2. **Mascote chibi fixo no canto** inferior direito, sempre visível, por cima das janelas, trocando de expressão conforme o estado e as emoções.
3. **Personalidade:** mandona e orgulhosa como no anime, **mas na medida** (ver Persona). Português do Brasil, informal, respostas curtas (1–3 frases).
4. **Controle do PC em dois níveis:**
   - **Nível 1, ações prontas** (executa direto): abrir apps, música, volume, wallpaper, janelas/workspaces, modo jogo, notificações, bloquear tela, hora/data/bateria.
   - **Nível 2, comando de terminal livre só com confirmação explícita** do usuário a cada comando.
5. **Memória entre conversas:** ela guarda o que o usuário pedir (apelidos que ele define conversando, preferências), num arquivo local legível e editável; "esquece isso" remove.
6. **Expressões ligadas a eventos**, configuráveis sem mexer em código.

## Não-objetivos (v1)
- Palavra de ativação / microfone sempre ligado.
- Clonar a voz da dubladora (ético/legal). Usa voz pronta do Gemini que combine.
- Visão de tela ou câmera; ler arquivos ou e-mails do usuário por conta própria.
- Reagir a notificações de outros apps, bateria baixa etc. (ideias para depois; a tabela de eventos já prevê o formato).
- Arrastar o mascote, múltiplos monitores, lip-sync por fonemas.
- Rodar a IA localmente (hardware não comporta bem).

## Anti-objetivos (falharia mesmo "funcionando")
- **Executar comando de terminal sem confirmação**, ou com `sudo`/`pkexec`/`su`.
- **Microfone gravando/enviando áudio fora do push-to-talk.**
- Persona **recusando** pedidos por "orgulho" — o orgulho é só no tom; ela sempre faz o que foi pedido (dentro das regras de segurança).
- Respostas longas, tipo palestra.
- Mascote por cima de **jogo ou vídeo em tela cheia**.
- **Conta surpresa** no Google por uso descontrolado.
- Chave de API, memória pessoal ou **arte da personagem** indo parar num repositório público.

## Restrições (verificadas)
- **Gemini:** a assinatura Gemini Pro do usuário **não** inclui a API diretamente; desde abr/2026 o Google AI Pro dá **créditos mensais do Google Cloud** usáveis na Gemini API (exige pré-pagamento de US$ 5). Alternativa: camada grátis da API (o Google pode usar os dados para treino). Chave via Google AI Studio.
- Instalados: `gtk4-layer-shell` 1.3 (typelib `Gtk4LayerShell-1.0`), PyGObject 3.56, PipeWire 1.6 + `wpctl`, `playerctl` (+ typelib), SwayNotificationCenter 0.12.6 (`swaync-client`), `notify-send`, `gtk-launch`, `gnome-keyring-daemon` (Secret Service ativo) + `secret-tool`.
- Hyprland 0.57 com config em Lua: binds via `hl.bind(...)` em `~/.config/hypr/conf/binds.lua`; autostart em `conf/autostart.lua`; scripts do rice em `~/.config/hypr/scripts/` (`gamemode-toggle.sh`, `wallpaper.sh`, `wallpick.sh`, `minimize.sh`…). Bloqueio: `loginctl lock-session`.
- `sudo` do usuário pede senha e não deve ser usado pela assistente.
- Arte: 14 PNGs 640×640 transparentes, mesma escala, pés na linha y=620, em `~/Downloads/rukia-chibi/normalizadas/`: `parada, ouvindo, pensando, falando, perguntando, brava, dormindo, bocejando, feliz, surpresa, envergonhada, triste, comemorando, confusa`. Script de normalização: `normaliza_chibi.py` (entra no projeto como ferramenta).

## Abordagens consideradas
- **A — Gemini Live (escolhida pelo usuário).** Áudio do push-to-talk vai em streaming para uma sessão Live; a resposta volta **já em áudio** (voz nativa), com chamadas de função para as ações. Espera ~1 s, conversa natural, tom de voz influenciado pela persona. Contra: o modo mais caro por minuto.
- **B — Pipeline local (Whisper → Gemini texto → Piper).** Mais barato e trocável, mas 3–5 s de espera nesse CPU e vozes locais pt-BR fracas. Descartada.
- **C — Turnos (áudio gravado → Gemini → Gemini TTS).** Mais simples e barata, permite dirigir a atuação da voz; 2–3 s de espera. **Fica como backend reserva** selecionável na config, caso o custo da A pese.

## O que foi decidido
### Arquitetura
Um **daemon** Python (serviço systemd de usuário, iniciado com a sessão) com 4 partes:
1. **Mascote** — janela GTK4 com `gtk4-layer-shell` (camada overlay, ancorada embaixo à direita), mostra a pose atual (~160 px de altura) e um balão com o texto do que ela está falando (transcrição da saída). Clique e segure = push-to-talk.
2. **Voz** — captura do microfone (PipeWire, 16 kHz mono) só enquanto o push-to-talk está ativo; reprodução do áudio de resposta. Enquanto toca: pose `falando`.
3. **Cérebro** — backend `live` (Gemini Live, detecção de fala **manual**: início/fim de atividade marcados pelo push-to-talk) ou `turnos` (abordagem C). Mesma persona, mesmas ferramentas, mesma memória nos dois.
4. **Ferramentas** — as ações de nível 1 e 2, expostas ao modelo como funções.

Controle externo: CLI `assistente ptt start|stop` (fala com o daemon por socket Unix em `$XDG_RUNTIME_DIR`). O Hyprland liga `Super + A` pressionado → `start`, solto → `stop`.

### Persona
Arquivo de texto `persona.md` (instrução de sistema), escrito com palavras próprias (sem copiar falas do anime):
- séria, confiante, um pouco convencida; trata o usuário com ar de superioridade brincalhona, dá "ordens" ("vai dormir"), provoca quando ele enrola, mas se importa;
- **sempre executa o pedido**; orgulho só no tom; quando admite erro, é meio a contragosto;
- em confirmação de comando, erro ou algo sério: **direta e sem graça**;
- 1–3 frases; pt-BR informal; usa os apelidos que estiverem na memória.

### Ferramentas
Nível 1 (executa direto):
| Função | Faz |
|---|---|
| `abrir_app(nome)` | procura nos `.desktop` e abre com `gtk-launch` |
| `musica(acao)` | `playerctl` play/pause/próxima/anterior/o que está tocando |
| `volume(nivel \| mudo)` | `wpctl` no sink padrão |
| `wallpaper(acao)` | scripts do rice (`wallpaper.sh`/`wallpick.sh`) |
| `janela(acao, alvo)` | `hyprctl dispatch` (workspace, fechar, tela cheia, mover) |
| `modo_jogo()` | `~/.config/hypr/scripts/gamemode-toggle.sh` |
| `notificacoes(acao)` | `swaync-client` (abrir painel, limpar, não perturbe) |
| `bloquear_tela()` | `loginctl lock-session` |
| `info(tipo)` | hora, data, bateria |
| `expressao(nome)` | troca a pose do mascote (o modelo escolhe a emoção) |
| `lembrar(fato)` / `esquecer(fato)` | memória |

Nível 2: `executar_comando(comando, motivo)`:
- **sempre** pede confirmação: pose `perguntando` + notificação com botões **Executar / Cancelar** (mostrando o comando exato); **executar só pelo botão** (decisão do usuário: voz pode entender errado ou captar outra fala); **cancelar** pelo botão, clicando no mascote **ou por voz** ("não", "cancela" num push-to-talk durante a espera); **30 s sem resposta = cancelado**;
- recusa sem perguntar se contiver `sudo`, `pkexec`, `su`, `doas`;
- roda como o usuário, em `~`, com limite de 30 s; devolve ao modelo a saída truncada (~2 000 caracteres) e o código de saída.

### Memória
`~/.local/share/assistente-chibi/memoria.md`, uma linha por fato, injetada na persona ao abrir cada sessão; `lembrar` acrescenta, `esquecer` remove a linha mais parecida. Editável à mão.

### Expressões
`expressoes.toml` liga evento → pose:
- estados: ocioso → `parada`; push-to-talk → `ouvindo`; esperando a resposta → `pensando`; tocando áudio → `falando`; confirmação → `perguntando`;
- tempo: 10 min sem interação → `dormindo`; ao ser chamada dormindo → `bocejando` por ~1,5 s e depois `ouvindo`;
- resultado: ferramenta falhou → `triste`; não entendeu → `confusa` (via `expressao`);
- emoções livres via `expressao(nome)`: `brava, feliz, surpresa, envergonhada, comemorando…`; a pose escolhida pelo modelo fica até ela terminar de falar.

### Tela cheia
Ouve o socket de eventos do Hyprland (`fullscreen>>1/0`); esconde o mascote quando há janela em tela cheia no workspace ativo. Push-to-talk continua funcionando (só voz).

### Configuração, segredos e custo
- `~/.config/assistente-chibi/config.toml`: backend (`live`/`turnos`), voz, tamanho/posição do mascote, limite diário.
- **Chave da API no chaveiro** (Secret Service via `secret-tool`); nunca em arquivo do repositório.
- **Limite diário de uso** (padrão 60 min de áudio somados), contado em `~/.local/share/assistente-chibi/uso.json`; ao estourar, ela avisa (no personagem) e para até o dia seguinte. Log simples de minutos por dia para o usuário acompanhar.

### Repositório
`~/assistente-chibi`, git com **commits pequenos por mudança lógica**. `.gitignore` desde o 1º commit: `arte/`, chaves, memória, uso. A arte da personagem fica em `arte/` (fora do Git); o repo traz só o placeholder original para quem clonar.

## Fica a critério de quem implementa
- Modelo Live exato (o atual com áudio nativo, pt-BR e chamada de função) e a voz pré-pronta feminina que melhor combine — oferecer 2–3 amostras ao usuário para escolher.
- Bibliotecas de áudio (ex.: `sounddevice`) e o SDK do Gemini; gerenciamento da sessão Live (abrir no 1º push-to-talk, manter alguns minutos para contexto, reconectar ao expirar).
- Como fazer o bind de soltar tecla na config Lua do Hyprland 0.57.
- Animação leve do mascote (respirar/piscar) e do balão.
- Estrutura interna de módulos e testes (ferramentas e confirmação testáveis sem microfone/API).
