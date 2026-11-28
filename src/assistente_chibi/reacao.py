"""Reação ao ser carregada com o mouse: surpresa ao pegar, brava ao soltar, depois volta ao normal.

A "base" é a pose que a máquina de expressões quer mostrar; a reação, quando existe, fica por cima.
"""
from __future__ import annotations

POSE_PEGAR = "surpresa"
POSE_SOLTAR = "brava"
BRAVA_MS = 1800


class Reacao:
    def __init__(self):
        self.base = "parada"
        self._sobre: str | None = None
        self._token = 0

    @property
    def pose(self) -> str:
        return self._sobre or self.base

    def base_mudou(self, nome: str) -> str:
        self.base = nome
        return self.pose

    def pegar(self) -> str:
        self._token += 1
        self._sobre = POSE_PEGAR
        return self.pose

    def soltar(self, moveu: bool) -> int | None:
        """Devolve o token do timer da braveza (ou None se nem saiu do lugar)."""
        self._token += 1
        if not moveu:
            self._sobre = None
            return None
        self._sobre = POSE_SOLTAR
        return self._token

    def acabou(self, token: int) -> str | None:
        """Fim da braveza; ignora timers velhos. Devolve a pose a mostrar, ou None se nada mudou."""
        if token != self._token:
            return None
        self._sobre = None
        return self.pose
