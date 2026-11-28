"""Monta a instrução de sistema: persona + o que ela lembra sobre o usuário."""
from __future__ import annotations

from .memoria import Memoria


def montar_instrucao(persona: str, memoria: Memoria) -> str:
    fatos = memoria.fatos()
    if not fatos:
        return persona.rstrip() + "\n"
    lista = "\n".join(f"- {f}" for f in fatos)
    return f"{persona.rstrip()}\n\n## O que você lembra sobre ele:\n{lista}\n"
