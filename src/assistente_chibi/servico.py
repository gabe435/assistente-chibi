"""Monta as peças reais e roda o daemon. GTK na thread principal, asyncio numa thread própria."""
from __future__ import annotations

import asyncio
import signal
import subprocess
import sys
import threading
from pathlib import Path

from .preload import garantir_layer_shell


def _notificar(msg: str) -> None:
    print(f"[assistente] {msg}", file=sys.stderr, flush=True)       # vai para o journal
    subprocess.Popen(["notify-send", "-a", "Assistente", "-i", "dialog-information", "Assistente", msg],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _fabrica_cerebro(cfg):
    """Roda numa thread (bloqueia): lê a chave, cria o cliente e escolhe o backend."""
    def fabrica():
        from google import genai
        from .segredo import ler_chave
        chave = ler_chave()
        if not chave:
            raise RuntimeError("sem chave da API — rode `assistente chave` no terminal")
        from google.genai import types as gt
        # sem novas tentativas silenciosas: numa conversa, erro (ex.: cota 429) tem que aparecer na hora
        cliente = genai.Client(api_key=chave, http_options=gt.HttpOptions(
            timeout=20_000, retry_options=gt.HttpRetryOptions(attempts=1)))   # timeout em ms
        if cfg.backend == "turnos":
            from .cerebro.turnos import CerebroTurnos
            if not cfg.modelo_turnos:
                raise RuntimeError("backend turnos precisa de modelo_turnos no config.toml")
            voz_local = None
            if not cfg.modelo_tts:                           # sem TTS do Gemini: voz local / Edge
                from .voz_local import VozLocal
                voz_local = VozLocal(cfg.voz_local, cfg.velocidade_voz)
                if cfg.motor_voz == "edge":
                    from .voz_edge import VozComReserva, VozEdge
                    voz_local = VozComReserva(VozEdge(cfg.voz_edge, cfg.velocidade_voz), voz_local)
                elif cfg.motor_voz == "azure":
                    from .voz_azure import VozAzure
                    from .voz_edge import VozComReserva
                    azure = VozAzure(cfg.voz_azure, cfg.regiao_azure, lambda: ler_chave(conta="azure"),
                                     cfg.velocidade_voz)
                    voz_local = VozComReserva(azure, voz_local, tentativas=2)
            return CerebroTurnos(cliente, cfg.modelo_turnos, cfg.modelo_tts, cfg.voz, voz_local=voz_local,
                                 reservas=cfg.modelos_reserva)
        from .cerebro.live import CerebroLive, escolher_modelo_live
        modelo = cfg.modelo_live or escolher_modelo_live(cliente.models.list())
        if not modelo:
            raise RuntimeError("nenhum modelo da API Live disponível nesta chave")
        return CerebroLive(modelo=modelo, voz=cfg.voz, cliente=cliente)
    return fabrica


def rodar_daemon() -> int:
    garantir_layer_shell()                       # pode reiniciar o processo com LD_PRELOAD

    from .mascote import Mascote             # fixa as versões do GTK antes do import abaixo
    from gi.repository import GLib, Gtk  # noqa: E402

    from .audio import AltoFalante, Microfone
    from .cli import servir
    from .config import caminhos, carregar_config
    from .confirmacao import ConfirmadorNotify
    from .daemon import Assistente
    from .expressoes import MaquinaExpressoes, carregar_tabela
    from .ferramentas.executor import ExecutorReal
    from .ferramentas.registro import Registro
    from .hypr import observar_tela_cheia
    from .memoria import Memoria
    from .uso import Uso

    cam = caminhos()
    cfg = carregar_config(cam.config)
    for p in (cam.memoria, cam.uso):
        p.parent.mkdir(parents=True, exist_ok=True)
    memoria = Memoria(cam.memoria)
    expressoes = MaquinaExpressoes(carregar_tabela(cam.expressoes), cfg.minutos_para_dormir)

    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, name="asyncio", daemon=True).start()

    def no_loop(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop)

    app = Gtk.Application(application_id="dev.assistente.chibi")
    estado: dict = {}

    def ativar(app_):
        if "assistente" in estado:               # já ativo (segunda instância)
            return
        app_.hold()
        mascote = Mascote(app_, cfg, arquivo_posicao=cam.posicao)
        expressoes.ao_mudar = mascote.mostrar_pose
        a = Assistente(fabrica_cerebro=_fabrica_cerebro(cfg), mic=Microfone(), falante=AltoFalante(),
                       registro=Registro(ExecutorReal(cwd=str(Path.home())), ConfirmadorNotify(),
                                         memoria, expressoes),
                       expressoes=expressoes, uso=Uso(cam.uso, cfg.limite_diario_min), memoria=memoria,
                       persona=cam.persona.read_text(encoding="utf-8"), tela=mascote,
                       notificar=_notificar)
        estado["assistente"] = a

        async def iniciar():
            a._iniciar_loop()                    # relógio de expressões (dormir)
            estado["servidor"] = await servir(cam.socket, a)
            estado["tela_cheia"] = asyncio.create_task(
                observar_tela_cheia(lambda cheia: mascote.visivel(not cheia)))
        no_loop(iniciar()).result(10)

    def encerrar(*_):
        a = estado.get("assistente")

        async def parar():
            if "servidor" in estado:
                estado["servidor"].close()
            if "tela_cheia" in estado:
                estado["tela_cheia"].cancel()
            if a is not None:
                await a.parar()
        try:
            no_loop(parar()).result(5)
        except Exception:
            pass
        loop.call_soon_threadsafe(loop.stop)
        app.quit()
        return GLib.SOURCE_REMOVE

    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, encerrar)
    app.connect("activate", ativar)
    return app.run([])
