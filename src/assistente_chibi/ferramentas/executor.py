"""Roda programas externos (substituível por um fake nos testes)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Resultado:
    codigo: int
    saida: str


class Executor(Protocol):
    def rodar(self, argv: list[str], timeout: float = 10) -> Resultado: ...


class ExecutorReal:
    def __init__(self, cwd: str | None = None):
        self.cwd = cwd

    def rodar(self, argv: list[str], timeout: float = 10) -> Resultado:
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                               cwd=self.cwd, stdin=subprocess.DEVNULL)
            return Resultado(p.returncode, (p.stdout + p.stderr).strip())
        except FileNotFoundError:
            return Resultado(127, f"programa não encontrado: {argv[0]}")
        except subprocess.TimeoutExpired:
            return Resultado(124, f"tempo esgotado ({timeout:.0f} s)")
