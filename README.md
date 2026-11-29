# assistente-chibi

Assistente de voz para Linux (Hyprland) com um mascote chibi no canto da tela.
Você segura um atalho e fala; ela responde em voz alta usando o Gemini e controla o PC.

![Algumas das 14 expressões da mascote](docs/img/previa.png)

- **Conversa por voz** com push-to-talk (`Super + A` segurado).
- **Mascote** fica no canto; arraste com o mouse para mudar de lugar (a posição fica salva).
- **Dois modos:** `live` (Gemini Live, áudio nos dois sentidos, precisa de cota paga) e `turnos`
  (o Gemini ouve o áudio e responde em texto numa única chamada, e uma voz sintetizada fala; funciona
  no nível grátis). No `turnos`, `modelos_reserva` entra em ação se o modelo principal estiver
  sobrecarregado. Do soltar do atalho até ela começar a falar leva cerca de 2,5 s com a voz do Azure.
- **Personalidade** em `persona.md`: séria, confiante e um pouco mandona. Ela lembra fatos
  (apelidos, preferências) em `~/.local/share/assistente-chibi/memoria.md`.
- **Mascote** GTK4 na camada overlay, com 14 expressões. Ele some quando há janela em tela cheia
  e dorme depois de 10 min parado.

## Voz

`motor_voz` no `config.toml`:

- `kokoro`: local, offline, constante, mas robótica.
- `edge`: vozes neurais da Microsoft pelo Edge, grátis e sem chave, mas a espera varia de 1 a 6 s.
- `azure`: as mesmas vozes pelo serviço oficial (Azure Speech), estável. Crie um recurso **Speech**
  no portal.azure.com (plano F0, grátis: 500 mil caracteres/mês), rode `assistente chave-azure`
  com a KEY 1 e ponha a região dele em `regiao_azure`.

Se a voz online falhar, ela usa a Kokoro naquela frase.

## Requisitos

Fedora (testado no 44) com Hyprland 0.57+, uwsm, PipeWire e swaync.
Pacotes: `python3-gobject gtk4 gtk4-layer-shell libnotify playerctl wireplumber libsecret`.

## Instalação

```bash
git clone https://github.com/gabe435/assistente-chibi.git ~/assistente-chibi && cd ~/assistente-chibi
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q                      # tudo verde

.venv/bin/assistente chave               # cola a chave (aistudio.google.com/apikey)
.venv/bin/assistente modelos             # o que a sua chave pode usar

# voz local (modo turnos): ~120 MB
mkdir -p ~/.local/share/assistente-chibi/voz && cd ~/.local/share/assistente-chibi/voz
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
  curl -fLO "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"; done
cd ~/assistente-chibi
mkdir -p ~/.config/assistente-chibi && cp config.exemplo.toml ~/.config/assistente-chibi/config.toml

mkdir -p ~/.config/systemd/user
cp systemd/assistente-chibi.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now assistente-chibi
```

Atalho no Hyprland (config em Lua), com um bind ao apertar e outro ao soltar:

```lua
local assistente = os.getenv("HOME") .. "/assistente-chibi/.venv/bin/assistente"
hl.bind("SUPER + A", hl.dsp.exec_cmd(assistente .. " ptt start"), { desc = "Assistente: segure para falar" })
hl.bind("SUPER + A", hl.dsp.exec_cmd(assistente .. " ptt stop"),  { release = true, desc = "Assistente: soltar" })
```

Se o "soltar" se perder (por exemplo, se você soltar o Super antes do A), o microfone fecha
sozinho depois de 60 s.

## Comandos

| Comando | O que faz |
|---|---|
| `assistente daemon` | roda o assistente (normalmente pelo systemd) |
| `assistente ptt start` / `stop` | começa / termina de falar |
| `assistente status` | estado, pose e minutos de hoje |
| `assistente uso` | minutos de hoje e dos últimos 7 dias |
| `assistente chave` | guarda a chave da API no chaveiro do sistema |
| `assistente chave-azure` | guarda a chave do Azure Speech (voz `motor_voz = "azure"`) |
| `assistente modelos` | lista os modelos que a sua chave pode usar |

Erros e o tempo de cada resposta aparecem em `journalctl --user -u assistente-chibi`.

## Arte

A personagem padrão (`arte-placeholder/`) é **original**, desenhada por `ferramentas/placeholder.py`.
Para usar outra, coloque 14 PNGs em `arte/` com os nomes de `config.POSES`. Se as imagens vierem
com tamanhos diferentes, iguale com `ferramentas/normaliza_chibi.py`.

A prévia no topo usa a minha arte (gerada com IA) da Rukia, personagem de *Bleach* (© Tite Kubo).
É fan art sem fins comerciais; os 14 PNGs completos **não vão para o git** (`arte/`). Personagens de
terceiros têm dono: use a arte só para você e não redistribua.

## Custo: limite diário

O Gemini Live cobra por minuto de áudio, e a assinatura Gemini Pro (app) **não** cobre a API.
Por isso existe `limite_diario_min` (padrão: **60**) no `config.toml`. Ao atingir o limite, ela
avisa e para de ouvir até o dia seguinte. Acompanhe com `assistente uso`.

## Segurança

- **Ações prontas (nível 1):** abrir apps, música, volume, wallpaper, workspaces, notificações,
  bloquear a tela, hora/bateria. Rodam direto.
- **Comandos de terminal (nível 2):** ela pede confirmação por uma notificação com os botões
  **Executar / Cancelar**. **Só o clique em Executar roda o comando.** Por voz você só consegue
  *cancelar* ("não", "cancela", "deixa"). Sem resposta em 30 s,
  nada roda.
- `sudo`, `pkexec`, `su`, `doas` e `run0` são recusados, mesmo escondidos dentro do comando.
- A chave da API fica só no Secret Service (gnome-keyring), nunca em arquivo. O socket de
  controle é `0600`.
- O áudio só é capturado enquanto o atalho está pressionado.

## Desenvolvimento

`python -m assistente_chibi.demo` passa o mascote pelas 14 poses. Os testes usam fakes, sem GTK,
microfone ou rede.
