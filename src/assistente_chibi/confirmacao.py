"""Confirmação de comandos por notificação com botões (swaync via notify-send)."""
from __future__ import annotations

import subprocess
import threading

from .ferramentas.comando import Resposta, TIMEOUT_S


class PedidoNotify:
    def __init__(self, proc: subprocess.Popen):
        self._proc = proc
        self._cancelado = threading.Event()

    def aguardar(self, timeout: float = TIMEOUT_S) -> Resposta:
        try:
            saida, _ = self._proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.communicate()
            return "cancelar" if self._cancelado.is_set() else "expirou"
        if self._cancelado.is_set():
            return "cancelar"
        # só o clique no botão "Executar" executa; fechar a notificação = cancelar
        return "executar" if saida.strip() == "executar" else "cancelar"

    def cancelar(self) -> None:
        self._cancelado.set()
        if self._proc.poll() is None:
            self._proc.kill()


class ConfirmadorNotify:
    def __init__(self, app: str = "Assistente"):
        self.app = app

    def pedir(self, comando: str, motivo: str) -> PedidoNotify:
        corpo = f"{motivo}\n\n<tt>{_escapar(comando)}</tt>"
        proc = subprocess.Popen(
            ["notify-send", "--wait", "-u", "critical", "-a", self.app,
             "--action=executar=Executar", "--action=cancelar=Cancelar",
             "Posso rodar este comando?", corpo],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        return PedidoNotify(proc)


def _escapar(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
