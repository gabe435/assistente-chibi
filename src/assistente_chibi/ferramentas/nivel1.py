"""Ações prontas (nível 1): executam direto, sem confirmação."""
from __future__ import annotations

import configparser
from datetime import datetime
from pathlib import Path

from .executor import Executor

SCRIPTS = Path.home() / ".config/hypr/scripts"
DIRS_APPS = [Path("/usr/share/applications"), Path.home() / ".local/share/applications",
             Path("/var/lib/flatpak/exports/share/applications"),
             Path.home() / ".local/share/flatpak/exports/share/applications"]
SINK = "@DEFAULT_AUDIO_SINK@"


def _erro(msg: str) -> dict:
    return {"ok": False, "erro": msg}


def _rodar(ex: Executor, argv: list[str], **extra) -> dict:
    r = ex.rodar(argv)
    if r.codigo != 0:
        return _erro(r.saida or f"{argv[0]} falhou (código {r.codigo})")
    return {"ok": True, **extra}


# -- apps --------------------------------------------------------------------
def _nomes_desktop(arq: Path) -> tuple[list[str], bool]:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(arq, encoding="utf-8")
        e = cp["Desktop Entry"]
    except (configparser.Error, KeyError, UnicodeDecodeError):
        return [], True
    oculto = e.get("NoDisplay", "false").lower() == "true" or e.get("Hidden", "false").lower() == "true"
    nomes = [v for k, v in e.items() if k == "Name" or k.startswith("Name[")]
    return nomes, oculto


def abrir_app(nome: str, ex: Executor, dirs: list[Path] | None = None) -> dict:
    alvo = nome.strip().lower()
    candidatos = []
    for d in dirs if dirs is not None else DIRS_APPS:
        for arq in sorted(d.glob("*.desktop")) if d.is_dir() else []:
            nomes, oculto = _nomes_desktop(arq)
            if oculto:
                continue
            chaves = [arq.stem.lower()] + [n.lower() for n in nomes]
            if alvo in chaves:
                return _rodar(ex, ["setsid", "-f", "gtk-launch", arq.name], app=arq.stem)
            if any(alvo in c for c in chaves):
                candidatos.append(arq)
    if len(candidatos) == 1:
        return _rodar(ex, ["setsid", "-f", "gtk-launch", candidatos[0].name], app=candidatos[0].stem)
    if candidatos:
        return _erro(f"mais de um app parecido com {nome!r}: "
                     + ", ".join(c.stem for c in candidatos[:5]))
    return _erro(f"não achei nenhum app chamado {nome!r}")


# -- música / volume ---------------------------------------------------------
_MUSICA = {"tocar_pausar": ["play-pause"], "proxima": ["next"], "anterior": ["previous"],
           "o_que_toca": ["metadata", "--format", "{{artist}} - {{title}}"]}


def musica(acao: str, ex: Executor) -> dict:
    if acao not in _MUSICA:
        return _erro(f"ação de música desconhecida: {acao}")
    argv = ["playerctl", *_MUSICA[acao]]
    if acao == "o_que_toca":
        r = ex.rodar(argv)
        return {"ok": True, "tocando": r.saida.strip()} if r.codigo == 0 else _erro(r.saida or "nada tocando")
    return _rodar(ex, argv)


def volume(nivel: int | None = None, mudo: bool | None = None, *, ex: Executor) -> dict:
    if mudo is not None:
        return _rodar(ex, ["wpctl", "set-mute", SINK, "1" if mudo else "0"], mudo=mudo)
    if nivel is None:
        return _erro("informe o nível (0 a 100) ou mudo")
    n = max(0, min(100, int(nivel)))
    return _rodar(ex, ["wpctl", "set-volume", SINK, f"{n / 100:.2f}"], volume=n)


# -- visual / janelas --------------------------------------------------------
def wallpaper(acao: str, ex: Executor) -> dict:
    scripts = {"aleatorio": "wallpaper.sh", "escolher": "wallpick.sh"}
    if acao not in scripts:
        return _erro(f"ação de wallpaper desconhecida: {acao}")
    return _rodar(ex, [str(SCRIPTS / scripts[acao])])


def janela(acao: str, alvo: str = "", ex: Executor | None = None) -> dict:
    precisa_ws = acao in ("ir_workspace", "mover_para_workspace")
    if precisa_ws and not alvo.strip().isdigit():
        return _erro(f"workspace inválido: {alvo!r}")
    lua = {
        "ir_workspace": f"hl.dsp.focus({{ workspace = {alvo.strip()} }})",
        "mover_para_workspace": f"hl.dsp.window.move({{ workspace = {alvo.strip()} }})",
        "fechar": "hl.dsp.window.close()",
        "tela_cheia": "hl.dsp.window.fullscreen()",
    }.get(acao)
    if lua is None:
        return _erro(f"ação de janela desconhecida: {acao}")
    return _rodar(ex, ["hyprctl", "dispatch", lua])


def modo_jogo(ex: Executor) -> dict:
    return _rodar(ex, [str(SCRIPTS / "gamemode-toggle.sh")])


def notificacoes(acao: str, ex: Executor) -> dict:
    flags = {"painel": "-t", "limpar": "-C", "nao_perturbe": "-d"}
    if acao not in flags:
        return _erro(f"ação de notificações desconhecida: {acao}")
    return _rodar(ex, ["swaync-client", flags[acao]])


def bloquear_tela(ex: Executor) -> dict:
    return _rodar(ex, ["loginctl", "lock-session"])


# -- informações -------------------------------------------------------------
def info(tipo: str, base_bateria: Path = Path("/sys/class/power_supply")) -> dict:
    agora = datetime.now()
    if tipo == "hora":
        return {"ok": True, "hora": agora.strftime("%H:%M")}
    if tipo == "data":
        return {"ok": True, "data": agora.strftime("%d/%m/%Y"), "dia_semana": agora.isoweekday()}
    if tipo == "bateria":
        for b in sorted(base_bateria.glob("BAT*")):
            try:
                cap = int((b / "capacity").read_text().strip())
                status = (b / "status").read_text().strip()
            except (OSError, ValueError):
                continue
            return {"ok": True, "bateria": cap, "carregando": status in ("Charging", "Full")}
        return _erro("não achei bateria")
    return _erro(f"tipo de informação desconhecido: {tipo}")
