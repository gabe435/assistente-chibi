"""Orquestra tudo: push-to-talk, cérebro, ferramentas, voz, expressões e uso."""
from __future__ import annotations

import asyncio
import contextlib
import re
import time
from typing import Callable

from .cerebro.base import AudioSaida, Chamada, Erro, FimResposta, TextoEntrada, TextoSaida
from .expressoes import Estado, MaquinaExpressoes
from .memoria import Memoria
from .persona import montar_instrucao
from .uso import Uso

CANCELAR = re.compile(r"\b(n[ãa]o|cancela(r)?|para|pare|deixa)\b", re.IGNORECASE)
BYTES_POR_S_SAIDA = 24000 * 2       # 24 kHz int16 mono
BALAO_S = 4.0


class Assistente:
    def __init__(self, *, fabrica_cerebro: Callable, mic, falante, registro,
                 expressoes: MaquinaExpressoes, uso: Uso, memoria: Memoria, persona: str,
                 tela, notificar: Callable[[str], None], min_fala_s: float = 0.3,
                 max_fala_s: float = 60):
        self._fabrica = fabrica_cerebro
        self.cerebro = None
        self.mic, self.falante, self.registro = mic, falante, registro
        self.expressoes, self.uso, self.memoria = expressoes, uso, memoria
        self.persona, self.tela, self.notificar = persona, tela, notificar
        self.min_fala_s, self.max_fala_s = min_fala_s, max_fala_s
        self._corte: asyncio.TimerHandle | None = None

        self._loop: asyncio.AbstractEventLoop | None = None
        self._ativo = False                      # botão pressionado
        self._t0 = 0.0
        self._fila_audio: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._turno: asyncio.Task | None = None
        self._tarefas: set[asyncio.Task] = set()
        self._leitor: asyncio.Task | None = None
        self._relogio: asyncio.Task | None = None
        self._texto = ""
        self._resposta_completa = True
        self._clique_cancelou = False
        self._limpar_balao: asyncio.TimerHandle | None = None

        falante.ao_iniciar = lambda: self._no_loop(self._audio_comecou)
        falante.ao_terminar = lambda: self._no_loop(self._audio_terminou)

    # -- infraestrutura ------------------------------------------------------
    def _no_loop(self, fn) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(fn)

    def _iniciar_loop(self) -> None:
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
            self._relogio = asyncio.create_task(self._tick())

    def _tarefa(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self._tarefas.add(t)
        t.add_done_callback(self._tarefas.discard)
        return t

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(1)
            self.expressoes.tick()

    def _estado(self, e: Estado) -> None:
        self.expressoes.ao_estado(e)
        if e is Estado.OCIOSO:
            self._agendar_limpar_balao()

    def _agendar_limpar_balao(self) -> None:
        if self._limpar_balao:
            self._limpar_balao.cancel()

        def limpar():
            if self.expressoes.estado is Estado.OCIOSO:
                self.tela.balao(None)
        self._limpar_balao = self._loop.call_later(BALAO_S, limpar)

    # -- push-to-talk --------------------------------------------------------
    async def ptt_inicio(self) -> None:
        self._iniciar_loop()
        if self._ativo:
            return
        if self.uso.estourou():
            self.notificar(f"Limite diário de conversa atingido ({self.uso.limite_min} min). "
                           "Ela volta amanhã — ou aumente limite_diario_min no config.")
            return
        self.falante.limpar()                    # falar por cima interrompe a resposta
        self._ativo, self._t0 = True, time.monotonic()
        self._fila_audio = asyncio.Queue()
        self._texto, self._resposta_completa = "", False
        self._estado(Estado.OUVINDO)
        fila, loop = self._fila_audio, self._loop
        self.mic.abrir(lambda pcm: loop.call_soon_threadsafe(fila.put_nowait, pcm))
        self._turno = self._tarefa(self._comecar_turno(fila))
        # rede de segurança: se o "ptt stop" se perder, fecha o microfone sozinho
        if self._corte:
            self._corte.cancel()
        self._corte = self._loop.call_later(self.max_fala_s, lambda: self._tarefa(self.ptt_fim()))

    async def ptt_fim(self) -> None:
        if not self._ativo:
            return
        self._ativo = False
        if self._corte:
            self._corte.cancel()
            self._corte = None
        self.mic.fechar()
        duracao = time.monotonic() - self._t0
        turno, self._turno = self._turno, None
        if duracao < self.min_fala_s:
            if turno:
                turno.cancel()
            self._resposta_completa = True
            self._estado(Estado.OCIOSO)
            return
        self._fila_audio.put_nowait(None)        # fim do áudio
        if turno:
            with contextlib.suppress(asyncio.CancelledError):
                await turno
        if turno and not turno.cancelled() and turno.result():
            self.uso.registrar(duracao)

    async def _comecar_turno(self, fila: asyncio.Queue) -> bool:
        await asyncio.sleep(self.min_fala_s)
        if not await self._garantir_conexao():
            self._ativo = False
            self.mic.fechar()
            self._falhar()
            return False
        try:
            await self.cerebro.inicio_fala()
            while (pcm := await fila.get()) is not None:
                await self.cerebro.enviar_audio(pcm)
            await self.cerebro.fim_fala()
        except Exception as e:                   # sessão morreu no meio: próximo turno reconecta
            self._ativo = False
            self.mic.fechar()
            self.notificar(f"A conexão com o Gemini caiu: {e}")
            self._falhar()
            return False
        self._estado(Estado.PENSANDO)
        return True

    async def _garantir_conexao(self) -> bool:
        try:
            if self.cerebro is None:
                self.cerebro = await asyncio.to_thread(self._fabrica)
            if not getattr(self.cerebro, "conectado", False):
                await self.cerebro.conectar(montar_instrucao(self.persona, self.memoria),
                                            self.registro.declaracoes())
        except Exception as e:
            self.notificar(f"Não consegui falar com o Gemini: {e}")
            return False
        if self._leitor is None or self._leitor.done():
            self._leitor = self._tarefa(self._ler_eventos())
        return True

    # -- clique no mascote ---------------------------------------------------
    async def clique_mascote_pressionar(self) -> None:
        self._iniciar_loop()
        if self.registro.cancelar_pendente():    # clicar nela durante a confirmação = cancelar
            self._clique_cancelou = True
            return
        await self.ptt_inicio()

    async def clique_mascote_soltar(self) -> None:
        if self._clique_cancelou:
            self._clique_cancelou = False
            return
        await self.ptt_fim()

    # -- eventos do cérebro --------------------------------------------------
    async def _ler_eventos(self) -> None:
        async for ev in self.cerebro.eventos():
            if isinstance(ev, AudioSaida):
                self.falante.tocar(ev.pcm)
                self.uso.registrar(len(ev.pcm) / BYTES_POR_S_SAIDA)
            elif isinstance(ev, TextoSaida):
                self._texto += ev.texto
                self.tela.balao(self._texto.strip())
            elif isinstance(ev, TextoEntrada):
                if self.registro.pendente is not None and CANCELAR.search(ev.texto):
                    self.registro.cancelar_pendente()
            elif isinstance(ev, Chamada):
                self._tarefa(self._executar(ev))
            elif isinstance(ev, FimResposta):
                self._resposta_completa = True
                if not self.falante.tocando and not self._ativo and \
                        self.expressoes.estado in (Estado.PENSANDO, Estado.FALANDO):
                    self._estado(Estado.OCIOSO)
            elif isinstance(ev, Erro):
                self.notificar(ev.msg)
                self._falhar()

    async def _executar(self, ch: Chamada) -> None:
        res = await self.registro.chamar(ch.nome, ch.args)
        try:
            await self.cerebro.responder_chamada(ch.id, ch.nome, res)
        except Exception as e:
            self.notificar(f"Não consegui devolver o resultado ao Gemini: {e}")

    def _falhar(self) -> None:
        """Volta ao ocioso (sem ficar preso em ouvindo/pensando) e mostra a pose triste."""
        self._resposta_completa = True
        if not self._ativo:
            self._estado(Estado.OCIOSO)
        self.expressoes.ao_falha()

    def _audio_comecou(self) -> None:
        if not self._ativo:
            self._estado(Estado.FALANDO)

    def _audio_terminou(self) -> None:
        if self.expressoes.estado is Estado.FALANDO and self._resposta_completa:
            self._estado(Estado.OCIOSO)

    def status(self) -> str:
        return (f"{self.expressoes.estado.name.lower()} · {self.expressoes.pose()} · "
                f"{self.uso.minutos_hoje():.1f}/{self.uso.limite_min} min hoje")

    # -- encerrar ------------------------------------------------------------
    async def parar(self) -> None:
        self.mic.fechar()
        self.falante.limpar()
        for t in [*self._tarefas, self._relogio]:
            if t is not None:
                t.cancel()
        for t in [*self._tarefas, self._relogio]:
            if t is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await t
        if self.cerebro is not None:
            await self.cerebro.fechar()
