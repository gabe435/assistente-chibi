"""Memória local: um fato por linha, num arquivo de texto editável à mão."""
from __future__ import annotations

import difflib
import unicodedata
from pathlib import Path

LIMIAR = 0.5


def _normal(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _semelhanca(trecho: str, fato: str) -> float:
    """Maior entre a semelhança de texto e a fração das palavras do trecho presentes no fato."""
    t, f = _normal(trecho), _normal(fato)
    palavras = [p for p in t.split() if len(p) > 2]
    cobertura = sum(p in f.split() for p in palavras) / len(palavras) if palavras else 0.0
    return max(difflib.SequenceMatcher(None, t, f).ratio(), cobertura)


class Memoria:
    def __init__(self, caminho: Path):
        self.caminho = caminho

    def fatos(self) -> list[str]:
        if not self.caminho.is_file():
            return []
        linhas = (l.strip() for l in self.caminho.read_text().splitlines())
        return [l[2:] if l.startswith("- ") else l for l in linhas if l]

    def _salvar(self, fatos: list[str]) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.caminho.write_text("".join(f"- {f}\n" for f in fatos))

    def lembrar(self, fato: str) -> None:
        fato = " ".join(fato.split())
        fatos = self.fatos()
        if fato and fato not in fatos:
            self._salvar(fatos + [fato])

    def esquecer(self, trecho: str) -> str | None:
        fatos = self.fatos()
        if not fatos or not trecho.strip():
            return None
        melhor = max(fatos, key=lambda f: _semelhanca(trecho, f))
        if _semelhanca(trecho, melhor) < LIMIAR:
            return None
        fatos.remove(melhor)
        self._salvar(fatos)
        return melhor
