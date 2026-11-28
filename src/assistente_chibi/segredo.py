"""Chave da API no chaveiro do sistema (Secret Service via secret-tool). Nunca em arquivo."""
from __future__ import annotations

import subprocess

ATRIBUTOS = ["service", "assistente-chibi", "conta", "gemini"]
NOMES = {"gemini": "chave Gemini", "azure": "chave Azure Speech"}


def _atributos(conta: str) -> list[str]:
    return ["service", "assistente-chibi", "conta", conta]


def ler_chave(rodar=subprocess.run, conta: str = "gemini") -> str | None:
    try:
        p = rodar(["secret-tool", "lookup", *_atributos(conta)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    chave = (p.stdout or "").strip()
    return chave if p.returncode == 0 and chave else None


def guardar_chave(chave: str, rodar=subprocess.run, conta: str = "gemini") -> bool:
    chave = chave.strip()
    if not chave:
        return False
    p = rodar(["secret-tool", "store", f"--label=Assistente chibi: {NOMES.get(conta, conta)}",
               *_atributos(conta)],
              input=chave, capture_output=True, text=True, timeout=30)
    return p.returncode == 0
