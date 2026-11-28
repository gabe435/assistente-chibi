"""Nível 2: comando de terminal livre, só com confirmação explícita por botão."""
from __future__ import annotations

import re
from typing import Literal, Protocol

from .executor import Executor

PROIBIDOS = {"sudo", "pkexec", "su", "doas", "run0"}
LIMITE_SAIDA = 2000
TIMEOUT_S = 30
_SEPARADORES = re.compile(r"[\s;&|()$`<>{}\"'\\=]+")

Resposta = Literal["executar", "cancelar", "expirou"]


class Pedido(Protocol):
    def aguardar(self, timeout: float = TIMEOUT_S) -> Resposta: ...
    def cancelar(self) -> None: ...


class Confirmador(Protocol):
    def pedir(self, comando: str, motivo: str) -> Pedido: ...


def bloqueado(comando: str) -> bool:
    """True se qualquer palavra do comando (em qualquer posição) for um programa de privilégio."""
    for palavra in _SEPARADORES.split(comando.lower()):
        if palavra.rsplit("/", 1)[-1] in PROIBIDOS:
            return True
    return False


def _truncar(s: str) -> str:
    return s if len(s) <= LIMITE_SAIDA else s[:LIMITE_SAIDA] + "\n[saída cortada]"


def executar_comando(comando: str, motivo: str, confirmador: Confirmador, ex: Executor) -> dict:
    comando = comando.strip()
    if not comando:
        return {"ok": False, "erro": "comando vazio"}
    if bloqueado(comando):
        return {"ok": False, "bloqueado": True,
                "erro": "comandos com sudo/pkexec/su/doas não são permitidos"}
    resposta = confirmador.pedir(comando, motivo).aguardar(TIMEOUT_S)
    if resposta != "executar":
        return {"ok": False, "cancelado": True, "motivo": resposta}
    r = ex.rodar(["bash", "-c", comando], timeout=TIMEOUT_S)
    return {"ok": r.codigo == 0, "codigo": r.codigo, "saida": _truncar(r.saida)}
