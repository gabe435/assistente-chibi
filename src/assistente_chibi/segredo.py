"""Chave da API no chaveiro do sistema (Secret Service via secret-tool). Nunca em arquivo."""
from __future__ import annotations

import subprocess

ATRIBUTOS = ["service", "assistente-chibi", "conta", "gemini"]


def ler_chave(rodar=subprocess.run) -> str | None:
    try:
        p = rodar(["secret-tool", "lookup", *ATRIBUTOS], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    chave = (p.stdout or "").strip()
    return chave if p.returncode == 0 and chave else None


def guardar_chave(chave: str, rodar=subprocess.run) -> bool:
    chave = chave.strip()
    if not chave:
        return False
    p = rodar(["secret-tool", "store", "--label=Assistente chibi: chave Gemini", *ATRIBUTOS],
              input=chave, capture_output=True, text=True, timeout=30)
    return p.returncode == 0
