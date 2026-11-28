"""Posição do mascote: margens a partir do canto inferior direito, salvas entre reinícios."""
from __future__ import annotations

import json
from pathlib import Path
from typing import NamedTuple


class Posicao(NamedTuple):
    direita: int      # distância da borda direita da tela
    baixo: int        # distância da borda de baixo


def arrastar(p: Posicao, dx: float, dy: float) -> Posicao:
    """Ancorado embaixo/à direita: mouse para a esquerda (dx<0) ou para cima (dy<0) aumenta a margem."""
    return Posicao(round(p.direita - dx), round(p.baixo - dy))


def limitar(p: Posicao, largura_tela: int, altura_tela: int, tamanho: int) -> Posicao:
    return Posicao(min(max(p.direita, 0), max(largura_tela - tamanho, 0)),
                   min(max(p.baixo, 0), max(altura_tela - tamanho, 0)))


def carregar(caminho: Path, padrao: Posicao) -> Posicao:
    try:
        d = json.loads(caminho.read_text())
        return Posicao(int(d["direita"]), int(d["baixo"]))
    except (OSError, ValueError, KeyError, TypeError):
        return padrao


def salvar(caminho: Path, p: Posicao) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(p._asdict()))
    tmp.replace(caminho)
