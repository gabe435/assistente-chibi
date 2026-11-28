# Assistente chibi de voz — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** daemon Python com mascote chibi (GTK4 layer-shell) que conversa por voz via Gemini Live em push-to-talk e controla o PC (nível 1 direto, nível 2 com confirmação por botão).

**Architecture:** um daemon (systemd de usuário) orquestra 4 partes com interfaces pequenas — `Mascote` (GTK), `Voz` (PipeWire via sounddevice), `Cerebro` (`live` ou `turnos`) e `Ferramentas`. Toda a lógica (memória, uso, expressões, ferramentas, confirmação, roteamento de eventos) é testável sem GTK, microfone ou rede, via fakes injetados. O CLI `assistente` fala com o daemon por socket Unix.

**Tech Stack:** Python 3.14, PyGObject + GTK 4.22 + Gtk4LayerShell 1.0 (do sistema), `google-genai` 3.6, `sounddevice` + `numpy` (portaudio do sistema), `pytest`, `tomllib`, `cairo` (placeholder).

**Spec:** `~/assistente-chibi/docs/superpowers/specs/2026-11-28-assistente-chibi-design.md`

## Global Constraints
- Projeto em `~/assistente-chibi`; pacote `src/assistente_chibi/`; venv `.venv` criado com `--system-site-packages` (para o `gi`).
- `.gitignore` desde o 1º commit: `arte/`, `.venv/`, `__pycache__/`, `*.key`, `memoria.md`, `uso.json`, `.superpowers/`.
- Arte real em `arte/` (fora do Git), 14 PNGs 640×640, pés em y=620: `parada ouvindo pensando falando perguntando brava dormindo bocejando feliz surpresa envergonhada triste comemorando confusa`. Repo traz `arte-placeholder/` com personagem **original** (gerada por código), mesmos nomes.
- Dados: `~/.config/assistente-chibi/config.toml`, `~/.local/share/assistente-chibi/{memoria.md,uso.json}`, socket `$XDG_RUNTIME_DIR/assistente-chibi.sock`.
- Chave da API só no Secret Service: `secret-tool store/lookup service assistente-chibi conta gemini`.
- Persona: pt-BR informal, 1–3 frases, mandona/orgulhosa **na medida**, sempre executa o pedido; texto próprio (sem falas do anime).
- Nível 2: executar **só pelo botão**; cancelar por botão, clique no mascote ou voz (`não|nao|cancela|cancelar|para|deixa`); 30 s = cancelado; recusa `sudo|pkexec|su|doas`; timeout 30 s; saída truncada em 2000 caracteres.
- Limite diário padrão 60 min de áudio; zera à meia-noite local.
- Mascote ~160 px de altura, canto inferior direito, escondido com tela cheia.
- Commits pequenos, um por mudança lógica, terminando com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Nenhum push sem o usuário pedir.

## Review Focus
1. **Push-to-talk muito curto (<0,3 s) ou start/stop repetidos** → nenhum turno vazio enviado, mascote não fica preso em `ouvindo`. (Task 11)
2. **Sem internet / sem chave / chave inválida** → notificação clara + pose `triste`, daemon segue vivo, microfone fechado. (Task 11)
3. **Comando com `sudo` escondido** (`ls; sudo rm`, `$(sudo x)`, `` `su` ``, `echo|doas`) → bloqueado sem perguntar. (Task 6)
4. **Push-to-talk durante confirmação com fala que não é cancelamento** (inclusive "sim") → não executa; só o botão executa. (Task 11)
5. **Limite diário estoura no meio de uma resposta** → termina a resposta atual, bloqueia a próxima, volta no dia seguinte. (Task 3 + 11)

---

### Task 1: Esqueleto e configuração

**Files:** Create `pyproject.toml`, `.gitignore`, `src/assistente_chibi/__init__.py`, `src/assistente_chibi/config.py`, `config.exemplo.toml`, `tests/test_config.py`

**Interfaces:**
- Produces: `Config` (dataclass) com `backend: str="live"`, `voz: str=""`, `altura_mascote: int=160`, `margem: int=16`, `limite_diario_min: int=60`, `minutos_para_dormir: int=10`, `dir_arte: Path`, `dir_dados: Path`; `carregar_config(caminho: Path | None = None) -> Config`; `caminhos() -> Caminhos` (`config`, `memoria`, `uso`, `socket`, `persona`, `expressoes`). `dir_arte` = `arte/` se tiver os 14 PNGs, senão `arte-placeholder/`.

- [ ] `git init -b main`; `.gitignore` (Global Constraints); `python3 -m venv --system-site-packages .venv`; `pyproject.toml` com deps `google-genai>=3.6`, `sounddevice`, `numpy`, extra `dev = ["pytest"]`, script `assistente = "assistente_chibi.cli:main"`; `.venv/bin/pip install -e .[dev]`.
- [ ] Testes: `test_padroes_sem_arquivo` (sem config → valores padrão acima), `test_arquivo_sobrescreve_parcial` (`limite_diario_min = 30` só muda isso), `test_backend_invalido_erro` (`backend="x"` → `ValueError`), `test_arte_cai_no_placeholder` (pasta `arte/` com 13 PNGs → usa placeholder).
- [ ] Rodar → FAIL; implementar; rodar → PASS.
- [ ] Commit `chore: esqueleto do projeto e configuração`.

### Task 2: Memória e persona

**Files:** Create `src/assistente_chibi/memoria.py`, `src/assistente_chibi/persona.py`, `persona.md`, `tests/test_memoria.py`, `tests/test_persona.py`

**Interfaces:**
- Produces: `Memoria(caminho: Path)` com `fatos() -> list[str]`, `lembrar(fato: str) -> None` (ignora duplicata exata e vazio), `esquecer(trecho: str) -> str | None` (remove e devolve o fato com maior semelhança `difflib`, ≥0,5; senão `None`); `montar_instrucao(persona: str, memoria: Memoria) -> str` (persona + seção "O que você lembra sobre ele:" com os fatos, omitida se vazia).

- [ ] Testes: lembrar persiste entre instâncias; `esquecer("apelido")` remove `"me chamar de Capitão"` e devolve o texto; `esquecer("xyz")` → `None` sem alterar; instrução sem fatos não tem a seção; com fatos lista todos.
- [ ] FAIL → implementar → PASS.
- [ ] Escrever `persona.md` (texto próprio): traços da spec, regra "sempre faça o que ele pediu", 1–3 frases, pt-BR, usar apelidos da memória, sério em confirmações/erros, chamar `expressao()` quando a emoção mudar, `lembrar()` quando ele pedir para lembrar ou definir apelido.
- [ ] Commit `feat: memória local e montagem da persona`.

### Task 3: Uso e limite diário

**Files:** Create `src/assistente_chibi/uso.py`, `tests/test_uso.py`

**Interfaces:**
- Produces: `Uso(caminho: Path, limite_min: int, hoje: Callable[[], date] = date.today)` com `registrar(segundos: float)`, `minutos_hoje() -> float`, `estourou() -> bool`, `historico() -> dict[str, float]`.

- [ ] Testes: `registrar(90)` → `minutos_hoje()==1.5`; persiste; dia novo (fake `hoje`) → 0 e histórico mantém o dia anterior; `estourou()` False em 59,9 e True em 60; **Review Focus 5:** registrar após estourar continua contando (a resposta corrente termina) e `estourou()` segue True.
- [ ] FAIL → implementar → PASS → commit `feat: contador de uso com limite diário`.

### Task 4: Expressões e estado do mascote

**Files:** Create `src/assistente_chibi/expressoes.py`, `expressoes.toml`, `tests/test_expressoes.py`

**Interfaces:**
- Produces: `Estado` enum `OCIOSO, OUVINDO, PENSANDO, FALANDO, PERGUNTANDO`; `MaquinaExpressoes(tabela: dict, minutos_dormir: int, agora: Callable[[], float])` com `ao_estado(e: Estado)`, `ao_emocao(nome: str)` (nome inválido → ignora), `ao_falha()`, `tick() -> None`, `pose() -> str`, e callback `ao_mudar: Callable[[str], None] | None`.
- Regras (spec): estados → `parada/ouvindo/pensando/falando/perguntando`; emoção vale até sair de `FALANDO`; `ao_falha` → `triste` até o próximo estado; ocioso ≥10 min → `dormindo`; `ao_estado(OUVINDO)` dormindo → `bocejando` por 1,5 s e depois `ouvindo`.

- [ ] Testes cobrindo cada regra com relógio fake; `expressoes.toml` carregado mapeia todos os 5 estados.
- [ ] FAIL → implementar → PASS → commit `feat: máquina de expressões do mascote`.

### Task 5: Ferramentas de nível 1

**Files:** Create `src/assistente_chibi/ferramentas/__init__.py`, `ferramentas/executor.py`, `ferramentas/nivel1.py`, `tests/test_nivel1.py`

**Interfaces:**
- Produces: `Executor` protocol `rodar(argv: list[str], timeout: float = 10) -> Resultado(codigo:int, saida:str)`; `ExecutorReal`. Funções `abrir_app(nome)`, `musica(acao)`, `volume(nivel: int|None=None, mudo: bool|None=None)`, `wallpaper(acao)`, `janela(acao, alvo="")`, `modo_jogo()`, `notificacoes(acao)`, `bloquear_tela()`, `info(tipo)` — cada uma `(..., ex: Executor) -> dict` com `{"ok": bool, ...}`.
- Comandos exatos: `gtk-launch <id.desktop>` (busca por nome/Name= em `/usr/share/applications` e `~/.local/share/applications`, case-insensitive); `playerctl play-pause|next|previous` / `metadata --format '{{artist}} - {{title}}'`; `wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.40` (limitado 0–100) / `set-mute ... 1|0`; `~/.config/hypr/scripts/wallpaper.sh` e `wallpick.sh`; `hyprctl dispatch` (`workspace N`, `killactive`, `fullscreen`, `movetoworkspace N`); `~/.config/hypr/scripts/gamemode-toggle.sh`; `swaync-client -t|-C|-d`; `loginctl lock-session`; `info` lê `/sys/class/power_supply/BAT*/capacity` e relógio.

- [ ] Testes com `ExecutorFake` gravando argv: cada ação gera o argv exato; `volume(150)` → `1.00`; app inexistente → `ok False` com `erro` legível; ação desconhecida → `ok False`.
- [ ] Antes: conferir `hyprctl dispatch` aceita essa sintaxe no 0.57 (`hyprctl dispatch workspace 2` num terminal); se não, usar a forma `hl.dsp.*` como o `hypridle.conf` faz e ledger a decisão.
- [ ] FAIL → implementar → PASS → commit `feat: ações de nível 1 (apps, música, volume, janelas…)`.

### Task 6: Comando de nível 2 e confirmação

**Files:** Create `ferramentas/comando.py`, `src/assistente_chibi/confirmacao.py`, `tests/test_comando.py`

**Interfaces:**
- Produces: `Confirmador` protocol `pedir(comando: str, motivo: str) -> Pedido`; `Pedido` com `aguardar(timeout=30) -> Literal["executar","cancelar","expirou"]` e `cancelar()`; `ConfirmadorNotify` (usa `notify-send --wait --action=executar=Executar --action=cancelar=Cancelar`, mata o processo ao cancelar); `bloqueado(comando: str) -> bool`; `executar_comando(comando, motivo, confirmador, ex) -> dict`.

- [ ] Testes: confirmador fake "executar" → roda `bash -c <cmd>` em `~` com timeout 30 e devolve `codigo` + `saida` truncada em 2000; "cancelar"/"expirou" → não roda, `ok False, cancelado True`; **Review Focus 3:** `bloqueado` True para `sudo x`, `ls; sudo rm -rf /`, `echo $(sudo id)`, `` `su` ``, `echo x | doas tee`, `pkexec bash`, e False para `ls ~/sudoku` e `echo pseudo`; bloqueado → nem chama o confirmador.
- [ ] FAIL → implementar (tokenizar por separadores de shell `;&|()$\`` e espaços, comparar palavras) → PASS.
- [ ] Manual: `python -c` disparando `ConfirmadorNotify().pedir("ls ~", "teste")` → notificação com 2 botões no swaync; clicar em cada um devolve o valor certo.
- [ ] Commit `feat: comando de terminal com confirmação por botão`.

### Task 7: Registro de ferramentas para o modelo

**Files:** Create `ferramentas/registro.py`, `tests/test_registro.py`

**Interfaces:**
- Consumes: Tasks 2, 4, 5, 6.
- Produces: `Registro(ex, confirmador, memoria, expressoes)` com `declaracoes() -> list[dict]` (schema JSON das 13 funções: nível 1 + `executar_comando` + `expressao` + `lembrar` + `esquecer`, descrições em pt-BR) e `async chamar(nome: str, args: dict) -> dict` (exceção ou `ok False` → `expressoes.ao_falha()`; nome desconhecido → `{"ok": False, "erro": ...}`).

- [ ] Testes: toda função declarada tem handler e vice-versa; `chamar("expressao", {"nome":"brava"})` muda a pose; erro dispara `triste`; `executar_comando` roda em thread sem bloquear o loop (fake confirmador com atraso).
- [ ] FAIL → implementar → PASS → commit `feat: registro e despacho das ferramentas`.

### Task 8: Áudio

**Files:** Create `src/assistente_chibi/audio.py`, `tests/test_audio.py`

**Interfaces:**
- Produces: `Microfone(taxa=16000, bloco_ms=50)` com `abrir(cb: Callable[[bytes], None])`, `fechar()`, `aberto: bool`; `AltoFalante(taxa=24000)` com `tocar(pcm: bytes)`, `limpar()`, `tocando: bool`, callbacks `ao_iniciar`/`ao_terminar`. PCM int16 mono little-endian.

- [ ] Testes com `sounddevice` mockado: `fechar()` sem `abrir()` não falha; `abrir` duas vezes não abre 2 streams; `ao_terminar` chamado quando a fila esvazia; `limpar()` interrompe e chama `ao_terminar`.
- [ ] FAIL → implementar → PASS.
- [ ] Manual: script `ferramentas/eco.py` grava 3 s e toca de volta → ouvir a própria voz.
- [ ] Commit `feat: microfone e alto-falante via PipeWire`.

### Task 9: Cérebro (Gemini Live e turnos)

**Files:** Create `cerebro/__init__.py`, `cerebro/base.py`, `cerebro/live.py`, `cerebro/turnos.py`, `src/assistente_chibi/segredo.py`, `tests/test_cerebro.py`

**Interfaces:**
- Produces: eventos `AudioSaida(pcm)`, `TextoSaida(texto)`, `TextoEntrada(texto)`, `Chamada(id, nome, args)`, `FimResposta()`, `Erro(msg)`; protocol `Cerebro` com `async conectar(instrucao, declaracoes)`, `async inicio_fala()`, `async enviar_audio(pcm)`, `async fim_fala()`, `async responder_chamada(id, resultado)`, `eventos() -> AsyncIterator`, `async fechar()`. `CerebroLive(cliente, modelo, voz)` (Live com detecção automática **desligada**; `activity_start/end`; transcrição de entrada e saída ligadas; reconecta sozinho se a sessão expirar). `CerebroTurnos(cliente, modelo, modelo_tts, voz)` (junta o áudio, `generate_content` com áudio + ferramentas, TTS da resposta). `ler_chave() -> str | None` via `secret-tool lookup service assistente-chibi conta gemini`.
- Modelo Live e voz: escolher os atuais da doc do `google-genai` (Live com áudio nativo + function calling + pt-BR); deixar em `config.toml`.

- [ ] Testes com cliente fake: mensagens do servidor (áudio, transcrição, tool_call, turn_complete) viram os eventos certos e na ordem; `inicio_fala/fim_fala` mandam activity start/end; turnos: `fim_fala` sem áudio não chama a API.
- [ ] FAIL → implementar → PASS.
- [ ] Manual (com chave): `ferramentas/conversa_teste.py` envia um WAV gravado e salva a resposta → ouvir; gerar **3 amostras de voz** femininas com a persona e mostrar ao usuário para escolher; gravar a escolha em `config.exemplo.toml`.
- [ ] Commit `feat: cérebro Gemini Live e backend de turnos`.

### Task 10: Mascote, placeholder e tela cheia

**Files:** Create `src/assistente_chibi/mascote.py`, `src/assistente_chibi/hypr.py`, `ferramentas/placeholder.py`, `ferramentas/normaliza_chibi.py` (copiar do scratchpad), `arte-placeholder/*.png`, `tests/test_hypr.py`

**Interfaces:**
- Produces: `Mascote(config, ao_pressionar, ao_soltar)` (GTK4 + Gtk4LayerShell: camada OVERLAY, âncoras BOTTOM|RIGHT, margem 16, sem zona exclusiva, sem foco de teclado) com `mostrar_pose(nome)`, `balao(texto | None)`, `visivel(bool)`; `interpretar_evento(linha: str) -> tuple[str, str] | None` e `async observar_tela_cheia(ao_mudar: Callable[[bool], None])` lendo `$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock`.
- `placeholder.py`: desenha com cairo uma **personagem chibi original** (não baseada em personagem existente), paleta Catppuccin, 14 poses com variações de olhos/boca/braços/efeitos, 640×640, pés em y=620.

- [ ] Testes: `interpretar_evento("fullscreen>>1")` → `("fullscreen","1")`; linha malformada → `None`.
- [ ] FAIL → implementar → PASS.
- [ ] Gerar placeholder; olhar a folha de contato.
- [ ] Manual: `python -m assistente_chibi.mascote --demo` mostra o mascote no canto, troca as 14 poses a cada 1 s, balão aparece; abrir um vídeo em tela cheia → some; sair → volta; mascote não rouba foco do teclado.
- [ ] Commits: `feat: placeholder original do mascote`, `feat: mascote GTK4 layer-shell e detecção de tela cheia`.

### Task 11: Daemon e CLI

**Files:** Create `src/assistente_chibi/daemon.py`, `src/assistente_chibi/cli.py`, `tests/test_daemon.py`

**Interfaces:**
- Consumes: tudo acima.
- Produces: `Assistente(cerebro, mic, falante, registro, expressoes, uso, memoria, confirmador, notificar)` com `async ptt_inicio()`, `async ptt_fim()`, `async rodar()`; servidor socket (`ptt start|stop`, `status`); CLI `assistente daemon | ptt start | ptt stop | chave | uso | status`.

- [ ] Testes com fakes (sem GTK/rede):
  - fluxo feliz: início → `ouvindo` + mic aberto; fim → mic fechado + `pensando`; eventos de áudio → `falando`; `FimResposta` + fila vazia → `parada`; uso registrado;
  - chamada de ferramenta → resultado devolvido ao cérebro;
  - **Review Focus 1:** fim em <0,3 s → não envia `fim_fala`/turno; start/stop/start/stop rápidos → termina em `parada`, mic fechado;
  - **Review Focus 2:** cérebro levanta erro ao conectar / chave ausente → `notificar` chamado, pose `triste`, mic fechado, daemon segue;
  - **Review Focus 4:** confirmação pendente + `TextoEntrada("sim, pode")` → nada executa; `TextoEntrada("não, cancela")` → `Pedido.cancelar()`; clique no mascote durante pendência → cancela;
  - **Review Focus 5:** `uso.estourou()` antes do início → não abre mic, ela avisa (áudio pré-gerado ou notificação) e volta a `parada`.
- [ ] FAIL → implementar → PASS (suíte inteira).
- [ ] `assistente chave` pede a chave (getpass) e grava com `secret-tool store`.
- [ ] Commit `feat: daemon, push-to-talk e CLI`.

### Task 12: Integração com o sistema

**Files:** Create `systemd/assistente-chibi.service`, `README.md`; Modify (com confirmação do usuário) `~/.config/hypr/conf/binds.lua`, `~/.config/hypr/conf/autostart.lua`

- [ ] Descobrir como o `hl.bind` do Hyprland 0.57 em Lua faz bind ao **soltar** (doc/fonte do Hyprland); testar num bind temporário que só dá `notify-send`.
- [ ] Bind `Super + A` pressionar → `assistente ptt start`, soltar → `assistente ptt stop`.
- [ ] Serviço systemd de usuário (`ExecStart=%h/assistente-chibi/.venv/bin/assistente daemon`, `Restart=on-failure`, `PartOf=graphical-session.target`) e início pelo `autostart.lua`.
- [ ] Usuário: `assistente chave`; copiar a arte para `arte/`.
- [ ] Manual ponta a ponta (usuário): segurar `Super+A` → "abre o Spotify" → ela responde e abre; "me chama de X" → nas próximas respostas usa X (e sobrevive a reiniciar o daemon); "quanto espaço tem no disco?" → pede confirmação → Executar → responde com o número; repetir e dizer "cancela" → cancela; ficar 10 min parado → `dormindo`; tela cheia → some.
- [ ] README: instalação, chave, arte (aviso de direitos), limite diário, segurança do nível 2.
- [ ] Commits: `feat: serviço systemd e atalho push-to-talk no Hyprland`, `docs: README`.
