"""Configuração e caminhos do assistente."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

POSES = (
    "parada", "ouvindo", "pensando", "falando", "perguntando",
    "brava", "dormindo", "bocejando", "feliz", "surpresa",
    "envergonhada", "triste", "comemorando", "confusa",
)
BACKENDS = ("live", "turnos")
MOTORES_VOZ = ("kokoro", "edge", "azure")
RAIZ_PROJETO = Path(__file__).resolve().parents[2]


@dataclass
class Config:
    backend: str = "live"
    modelo_live: str = ""
    modelo_turnos: str = ""
    modelos_reserva: list[str] = field(default_factory=list)   # turnos: se o principal estiver fora
    modelo_tts: str = ""
    voz: str = ""
    motor_voz: str = "kokoro"   # "kokoro" (local), "edge" ou "azure" (Microsoft, online; caem p/ kokoro)
    voz_edge: str = "pt-BR-FranciscaNeural"
    voz_azure: str = "pt-BR-ThalitaMultilingualNeural"
    regiao_azure: str = "brazilsouth"
    voz_local: str = "pf_dora"          # Kokoro, usada no backend turnos quando modelo_tts está vazio
    velocidade_voz: float = 1.0
    altura_mascote: int = 160
    margem: int = 16
    limite_diario_min: int = 60
    minutos_para_dormir: int = 10
    dir_arte: Path = field(default=Path("."))


@dataclass(frozen=True)
class Caminhos:
    config: Path
    memoria: Path
    uso: Path
    socket: Path
    persona: Path
    expressoes: Path
    posicao: Path


def caminhos(raiz: Path = RAIZ_PROJETO) -> Caminhos:
    home = Path.home()
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "assistente-chibi"
    dados = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share")) / "assistente-chibi"
    run = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    return Caminhos(
        config=cfg / "config.toml",
        memoria=dados / "memoria.md",
        uso=dados / "uso.json",
        socket=run / "assistente-chibi.sock",
        persona=raiz / "persona.md",
        expressoes=raiz / "expressoes.toml",
        posicao=dados / "posicao.json",
    )


def _arte_completa(d: Path) -> bool:
    return d.is_dir() and all((d / f"{p}.png").is_file() for p in POSES)


def carregar_config(caminho: Path | None = None, raiz: Path = RAIZ_PROJETO) -> Config:
    """Lê o TOML (se existir) por cima dos padrões. Arte: `arte/` se completa, senão o placeholder."""
    dados = {}
    if caminho is not None and caminho.is_file():
        dados = tomllib.loads(caminho.read_text())
    conhecidos = {f.name for f in fields(Config)} - {"dir_arte"}
    desconhecidos = set(dados) - conhecidos
    if desconhecidos:
        raise ValueError(f"opções desconhecidas no config: {sorted(desconhecidos)}")
    c = Config(**dados)
    if c.motor_voz not in MOTORES_VOZ:
        raise ValueError(f"motor_voz inválido: {c.motor_voz!r} (use {' ou '.join(MOTORES_VOZ)})")
    if c.backend not in BACKENDS:
        raise ValueError(f"backend inválido: {c.backend!r} (use {' ou '.join(BACKENDS)})")
    c.dir_arte = raiz / "arte" if _arte_completa(raiz / "arte") else raiz / "arte-placeholder"
    return c
