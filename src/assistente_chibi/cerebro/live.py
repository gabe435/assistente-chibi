"""Backend Gemini Live: áudio em streaming nos dois sentidos, push-to-talk com VAD manual."""
from __future__ import annotations

import asyncio
import contextlib
from typing import AsyncIterator, Callable

from google.genai import types as t

from .base import AudioSaida, Chamada, Erro, Evento, FimResposta, TextoEntrada, TextoSaida

MIME_ENTRADA = "audio/pcm;rate=16000"


def traduzir(m: t.LiveServerMessage) -> list[Evento]:
    """Converte uma mensagem do servidor em eventos, na ordem: fala dele, áudio, texto, fim."""
    ev: list[Evento] = []
    sc = m.server_content
    if sc is not None:
        if sc.input_transcription and sc.input_transcription.text:
            ev.append(TextoEntrada(sc.input_transcription.text))
        if sc.model_turn and sc.model_turn.parts:
            for p in sc.model_turn.parts:
                if p.inline_data and p.inline_data.data:
                    ev.append(AudioSaida(p.inline_data.data))
        if sc.output_transcription and sc.output_transcription.text:
            ev.append(TextoSaida(sc.output_transcription.text))
        if sc.turn_complete:
            ev.append(FimResposta())
    if m.tool_call and m.tool_call.function_calls:
        for fc in m.tool_call.function_calls:
            ev.append(Chamada(fc.id or "", fc.name or "", dict(fc.args or {})))
    return ev


def escolher_modelo_live(modelos) -> str | None:
    """Entre os modelos da conta, prefere os de áudio nativo que suportam a API Live."""
    live = [m.name.removeprefix("models/") for m in modelos
            if "bidiGenerateContent" in (m.supported_actions or [])]
    nativos = [n for n in live if "native-audio" in n]
    return (nativos or live or [None])[0]


class CerebroLive:
    def __init__(self, modelo: str, voz: str, conectar: Callable | None = None, cliente=None):
        self.modelo, self.voz = modelo, voz
        self._conectar = conectar or cliente.aio.live.connect
        self._fila: asyncio.Queue[Evento] = asyncio.Queue()
        self._pilha: contextlib.AsyncExitStack | None = None
        self._sessao = None
        self._leitor: asyncio.Task | None = None
        self._handle: str | None = None          # retomada de sessão
        self._instrucao, self._decls = "", []

    def _config(self) -> t.LiveConnectConfig:
        return t.LiveConnectConfig(
            response_modalities=[t.Modality.AUDIO],
            system_instruction=t.Content(parts=[t.Part(text=self._instrucao)]),
            tools=[t.Tool(function_declarations=[t.FunctionDeclaration(**d) for d in self._decls])]
            if self._decls else None,
            speech_config=t.SpeechConfig(voice_config=t.VoiceConfig(
                prebuilt_voice_config=t.PrebuiltVoiceConfig(voice_name=self.voz))) if self.voz else None,
            realtime_input_config=t.RealtimeInputConfig(
                automatic_activity_detection=t.AutomaticActivityDetection(disabled=True)),
            input_audio_transcription=t.AudioTranscriptionConfig(),
            output_audio_transcription=t.AudioTranscriptionConfig(),
            session_resumption=t.SessionResumptionConfig(handle=self._handle),
            context_window_compression=t.ContextWindowCompressionConfig(
                sliding_window=t.SlidingWindow()),
        )

    async def conectar(self, instrucao: str, declaracoes: list[dict]) -> None:
        self._instrucao, self._decls = instrucao, declaracoes
        await self._abrir()

    async def _abrir(self) -> None:
        pilha = contextlib.AsyncExitStack()
        try:
            self._sessao = await pilha.enter_async_context(self._conectar(model=self.modelo,
                                                                           config=self._config()))
        except Exception as e:
            await pilha.aclose()
            raise ConnectionError(f"não consegui conectar ao Gemini: {e}") from e
        self._pilha = pilha
        self._leitor = asyncio.create_task(self._ler())

    async def _ler(self) -> None:
        try:
            async for m in self._sessao.receive():
                if m.session_resumption_update and m.session_resumption_update.new_handle:
                    self._handle = m.session_resumption_update.new_handle
                for e in traduzir(m):
                    self._fila.put_nowait(e)
                if m.go_away is not None:
                    asyncio.create_task(self._reconectar())
                    return
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._fila.put_nowait(Erro(f"conexão com o Gemini caiu: {e}"))
        # a sessão acabou (erro ou servidor fechou): marca desconectado para o próximo turno reconectar
        await self._fechar_sessao()

    async def _reconectar(self) -> None:
        await self._fechar_sessao()
        try:
            await self._abrir()
        except ConnectionError as e:
            self._fila.put_nowait(Erro(str(e)))

    async def _enviar(self, **kw) -> None:
        if self._sessao is None:
            raise ConnectionError("sem sessão com o Gemini")
        await self._sessao.send_realtime_input(**kw)

    async def inicio_fala(self) -> None:
        await self._enviar(activity_start=t.ActivityStart())

    async def enviar_audio(self, pcm: bytes) -> None:
        await self._enviar(audio=t.Blob(data=pcm, mime_type=MIME_ENTRADA))

    async def fim_fala(self) -> None:
        await self._enviar(activity_end=t.ActivityEnd())

    async def responder_chamada(self, id: str, nome: str, resultado: dict) -> None:
        await self._sessao.send_tool_response(
            function_responses=[t.FunctionResponse(id=id, name=nome, response=resultado)])

    async def eventos(self) -> AsyncIterator[Evento]:
        while True:
            yield await self._fila.get()

    @property
    def conectado(self) -> bool:
        return self._sessao is not None

    async def _fechar_sessao(self) -> None:
        if self._leitor is not None and self._leitor is not asyncio.current_task():
            self._leitor.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._leitor
        self._leitor = None
        if self._pilha is not None:
            with contextlib.suppress(Exception):
                await self._pilha.aclose()
        self._pilha, self._sessao = None, None

    async def fechar(self) -> None:
        await self._fechar_sessao()
