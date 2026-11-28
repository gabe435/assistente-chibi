"""CLI `assistente`: daemon, push-to-talk via socket Unix, chave da API, uso e status."""
from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import socket
import sys
from pathlib import Path

COMANDOS = ("ptt start", "ptt stop", "status")


async def tratar_comando(assistente, linha: str) -> str:
    linha = linha.strip()
    if linha == "ptt start":
        await assistente.ptt_inicio()
        return "ok"
    if linha == "ptt stop":
        await assistente.ptt_fim()
        return "ok"
    if linha == "status":
        return assistente.status()
    return f"erro: comando desconhecido ({', '.join(COMANDOS)})"


async def servir(caminho: Path, assistente) -> asyncio.AbstractServer:
    caminho.unlink(missing_ok=True)

    async def cliente(leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        try:
            linha = (await asyncio.wait_for(leitor.readline(), 5)).decode(errors="replace")
            try:
                resp = await tratar_comando(assistente, linha)
            except Exception as e:                      # nunca derruba o servidor
                resp = f"erro: {e}"
            escritor.write(resp.encode() + b"\n")
            await escritor.drain()
        except (asyncio.TimeoutError, ConnectionError):
            pass
        finally:
            escritor.close()

    antigo = os.umask(0o177)                            # socket só do usuário (0600)
    try:
        srv = await asyncio.start_unix_server(cliente, path=str(caminho))
    finally:
        os.umask(antigo)
    return srv


def enviar(caminho: Path, comando: str, timeout: float = 5) -> str | None:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(caminho))
            s.sendall(comando.encode() + b"\n")
            dados = b""
            while not dados.endswith(b"\n"):
                pedaco = s.recv(4096)
                if not pedaco:
                    break
                dados += pedaco
        return dados.decode(errors="replace").strip()
    except OSError:
        return None


def _cmd_chave_azure() -> int:
    from .segredo import guardar_chave
    print("Cole a KEY 1 do recurso Speech (portal.azure.com > seu recurso > Chaves e ponto de extremidade).")
    print("Ela não aparece na tela. A região vai no config.toml (regiao_azure).")
    if guardar_chave(getpass.getpass("Chave: "), conta="azure"):
        print("Chave do Azure guardada no chaveiro do sistema.")
        return 0
    print("Não consegui guardar a chave (vazia, ou o gnome-keyring não está rodando).", file=sys.stderr)
    return 1


def _cmd_chave() -> int:
    from .segredo import guardar_chave
    print("Cole a chave da API do Gemini (aistudio.google.com/apikey). Ela não aparece na tela.")
    chave = getpass.getpass("Chave: ")
    if guardar_chave(chave):
        print("Chave guardada no chaveiro do sistema.")
        return 0
    print("Não consegui guardar a chave (vazia, ou o gnome-keyring não está rodando).", file=sys.stderr)
    return 1


def _cmd_uso() -> int:
    from .config import caminhos, carregar_config
    from .uso import Uso
    cam = caminhos()
    cfg = carregar_config(cam.config)
    u = Uso(cam.uso, cfg.limite_diario_min)
    print(f"Hoje: {u.minutos_hoje():.1f} de {cfg.limite_diario_min} min")
    for dia, minutos in sorted(u.historico().items())[-7:]:
        print(f"  {dia}: {minutos:.1f} min")
    return 0


def _cmd_modelos() -> int:
    from google import genai
    from .segredo import ler_chave
    chave = ler_chave()
    if not chave:
        print("Sem chave: rode `assistente chave`.", file=sys.stderr)
        return 1
    cliente = genai.Client(api_key=chave)      # manter referência: a lista é paginada sob demanda
    for m in cliente.models.list():
        print(f"{m.name.removeprefix('models/')}: {', '.join(m.supported_actions or [])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="assistente", description="Assistente chibi de voz.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("daemon", help="roda o assistente (normalmente via systemd)")
    ptt = sub.add_parser("ptt", help="push-to-talk")
    ptt.add_argument("acao", choices=["start", "stop"])
    sub.add_parser("chave", help="guarda a chave da API do Gemini no chaveiro")
    sub.add_parser("chave-azure", help="guarda a chave do Azure Speech (voz) no chaveiro")
    sub.add_parser("uso", help="minutos usados hoje e nos últimos dias")
    sub.add_parser("status", help="estado do daemon")
    sub.add_parser("modelos", help="lista os modelos do Gemini disponíveis na chave")
    a = p.parse_args(argv)

    if a.cmd == "daemon":
        from .servico import rodar_daemon
        return rodar_daemon()
    if a.cmd == "chave":
        return _cmd_chave()
    if a.cmd == "chave-azure":
        return _cmd_chave_azure()
    if a.cmd == "uso":
        return _cmd_uso()
    if a.cmd == "modelos":
        return _cmd_modelos()

    from .config import caminhos
    resp = enviar(caminhos().socket, f"ptt {a.acao}" if a.cmd == "ptt" else "status")
    if resp is None:
        print("O daemon não está rodando (systemctl --user start assistente-chibi).", file=sys.stderr)
        return 1
    print(resp)
    return 0 if not resp.startswith("erro") else 1


if __name__ == "__main__":
    sys.exit(main())
