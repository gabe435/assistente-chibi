"""Contador de minutos de áudio por dia, com limite diário (trava de custo)."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Callable


class Uso:
    def __init__(self, caminho: Path, limite_min: int, hoje: Callable[[], date] = date.today):
        self.caminho = caminho
        self.limite_min = limite_min
        self._hoje = hoje

    def _ler(self) -> dict[str, float]:
        try:
            dados = json.loads(self.caminho.read_text())
            return {str(k): float(v) for k, v in dados.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def registrar(self, segundos: float) -> None:
        dados = self._ler()
        k = self._hoje().isoformat()
        dados[k] = round(dados.get(k, 0.0) + segundos / 60, 4)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps(dados, indent=1, sort_keys=True))
        tmp.replace(self.caminho)

    def minutos_hoje(self) -> float:
        return self._ler().get(self._hoje().isoformat(), 0.0)

    def estourou(self) -> bool:
        return self.minutos_hoje() >= self.limite_min

    def historico(self) -> dict[str, float]:
        hoje = self._hoje().isoformat()
        return {k: v for k, v in self._ler().items() if k != hoje}
