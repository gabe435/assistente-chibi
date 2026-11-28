"""gtk4-layer-shell precisa ser carregado antes da libwayland-client.

Em Python isso só funciona com LD_PRELOAD; este módulo reinicia o processo com ele.
Chame `garantir_layer_shell()` antes de importar qualquer coisa do GTK.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

CANDIDATOS = ("/usr/lib64/libgtk4-layer-shell.so.0", "/usr/lib/libgtk4-layer-shell.so.0",
              "/usr/lib/x86_64-linux-gnu/libgtk4-layer-shell.so.0")


def precisa_preload(env: dict[str, str]) -> str | None:
    """Devolve o caminho da lib se ainda não estiver no LD_PRELOAD (e existir); senão None."""
    atual = env.get("LD_PRELOAD", "")
    if "libgtk4-layer-shell" in atual:
        return None
    return next((c for c in CANDIDATOS if Path(c).exists()), None)


def garantir_layer_shell() -> None:
    lib = precisa_preload(dict(os.environ))
    if lib is None:
        return
    env = dict(os.environ)
    env["LD_PRELOAD"] = f"{lib} {env['LD_PRELOAD']}".strip() if env.get("LD_PRELOAD") else lib
    os.execve(sys.executable, [sys.executable, *sys.orig_argv[1:]], env)
