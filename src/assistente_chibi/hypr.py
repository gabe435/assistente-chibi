"""Eventos do Hyprland (socket2): saber quando há janela em tela cheia."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Callable


def socket_eventos() -> Path | None:
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    run = os.environ.get("XDG_RUNTIME_DIR")
    if not sig or not run:
        return None
    return Path(run) / "hypr" / sig / ".socket2.sock"


def interpretar_evento(linha: str) -> tuple[str, str] | None:
    nome, sep, dados = linha.strip().partition(">>")
    if not sep or not nome:
        return None
    return nome, dados


async def observar_tela_cheia(ao_mudar: Callable[[bool], None], reconectar_s: float = 5) -> None:
    """Chama ao_mudar(True/False) quando a janela ativa entra/sai de tela cheia. Roda para sempre."""
    while True:
        caminho = socket_eventos()
        if caminho is None:
            return
        try:
            leitor, escritor = await asyncio.open_unix_connection(str(caminho))
            try:
                while linha := await leitor.readline():
                    ev = interpretar_evento(linha.decode(errors="replace"))
                    if ev and ev[0] == "fullscreen":
                        ao_mudar(ev[1] != "0")
            finally:
                escritor.close()
        except OSError:
            pass
        await asyncio.sleep(reconectar_s)
