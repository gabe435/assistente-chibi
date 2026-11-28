"""Decide qual pose o mascote mostra, a partir do estado, emoções, falhas e tempo."""
from __future__ import annotations

import enum
import time
import tomllib
from pathlib import Path
from typing import Callable

from .config import POSES

BOCEJO_S = 1.5


class Estado(enum.Enum):
    OCIOSO = "OCIOSO"
    OUVINDO = "OUVINDO"
    PENSANDO = "PENSANDO"
    FALANDO = "FALANDO"
    PERGUNTANDO = "PERGUNTANDO"


def carregar_tabela(caminho: Path) -> dict[str, str]:
    tabela = tomllib.loads(caminho.read_text())["estados"]
    faltando = {e.value for e in Estado} - set(tabela)
    if faltando:
        raise ValueError(f"expressoes.toml sem os estados: {sorted(faltando)}")
    return dict(tabela)


class MaquinaExpressoes:
    def __init__(self, tabela: dict[str, str], minutos_dormir: int,
                 agora: Callable[[], float] = time.monotonic):
        self.tabela = tabela
        self.dormir_s = minutos_dormir * 60
        self._agora = agora
        self.ao_mudar: Callable[[str], None] | None = None
        self.estado = Estado.OCIOSO
        self._desde = agora()          # início do estado atual (para dormir)
        self._emocao: str | None = None
        self._falha = False
        self._dormindo = False
        self._bocejo_ate: float | None = None
        self._ultima = self.pose()

    # -- consultas ---------------------------------------------------------
    def pose(self) -> str:
        if self._bocejo_ate is not None:
            return "bocejando"
        if self._dormindo:
            return "dormindo"
        if self._falha:
            return "triste"
        if self._emocao and self.estado in (Estado.FALANDO, Estado.PENSANDO):
            return self._emocao if self.estado is Estado.FALANDO else self.tabela[self.estado.value]
        return self.tabela[self.estado.value]

    # -- eventos -----------------------------------------------------------
    def ao_estado(self, e: Estado) -> None:
        if e is not Estado.FALANDO and self.estado is Estado.FALANDO:
            self._emocao = None                  # emoção dura até ela terminar de falar
        if e is Estado.OUVINDO and self._dormindo:
            self._bocejo_ate = self._agora() + BOCEJO_S
        self._dormindo = False
        self._falha = False
        if e is not self.estado:
            self._desde = self._agora()
        self.estado = e
        self._avisar()

    def ao_emocao(self, nome: str) -> None:
        if nome in POSES:
            self._emocao = nome
            self._avisar()

    def ao_falha(self) -> None:
        self._falha = True
        self._avisar()

    def tick(self) -> None:
        agora = self._agora()
        if self._bocejo_ate is not None and agora >= self._bocejo_ate:
            self._bocejo_ate = None
        if (self.estado is Estado.OCIOSO and not self._dormindo
                and agora - self._desde >= self.dormir_s):
            self._dormindo = True
            self._falha = False
        self._avisar()

    def _avisar(self) -> None:
        p = self.pose()
        if p != self._ultima:
            self._ultima = p
            if self.ao_mudar:
                self.ao_mudar(p)
