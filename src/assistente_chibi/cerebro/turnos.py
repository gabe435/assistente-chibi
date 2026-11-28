"""Backend reserva (abordagem C): junta a fala, pede a resposta em texto e converte em voz (TTS)."""
from __future__ import annotations

import asyncio
import io
import sys
import time
import wave
from typing import AsyncIterator

from google.genai import types as t

from .base import AudioSaida, Chamada, Erro, Evento, FimResposta, TextoSaida

MAX_RODADAS_FERRAMENTA = 5
INDISPONIVEL = {404, 429, 500, 503}  # modelo sumiu, sem cota, ou sobrecarregado → tenta o reserva
BLOCO_SAIDA = 4800    # 100 ms a 24 kHz int16


def _wav(pcm: bytes, taxa: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(pcm)
    return buf.getvalue()


def _log(msg: str) -> None:
    print(f"[cerebro] {msg}", file=sys.stderr, flush=True)


class CerebroTurnos:
    def __init__(self, cliente, modelo: str, modelo_tts: str, voz: str, voz_local=None,
                 timeout_s: float = 15, reservas: list[str] | None = None):
        """voz_local: objeto com sintetizar(texto) -> pcm 24 kHz; se presente, substitui o TTS do Gemini."""
        self.cliente, self.modelo, self.modelo_tts, self.voz = cliente, modelo, modelo_tts, voz
        self.voz_local = voz_local
        self.reservas = list(reservas or [])
        self.timeout_s = timeout_s               # Gemini; ferramentas têm o triplo (confirmação leva até 30 s)
        self._fila: asyncio.Queue[Evento] = asyncio.Queue()
        self._audio = bytearray()
        self._historico: list[t.Content] = []
        self._respostas: asyncio.Queue[tuple[str, str, dict]] = asyncio.Queue()
        self._instrucao, self._decls = "", []

    async def conectar(self, instrucao: str, declaracoes: list[dict]) -> None:
        self._instrucao, self._decls = instrucao, declaracoes

    async def inicio_fala(self) -> None:
        self._audio.clear()

    async def enviar_audio(self, pcm: bytes) -> None:
        self._audio.extend(pcm)

    async def fim_fala(self) -> None:
        if not self._audio:
            self._fila.put_nowait(FimResposta())
            return
        pcm, self._audio = bytes(self._audio), bytearray()
        asyncio.create_task(self._turno(pcm))

    async def responder_chamada(self, id: str, nome: str, resultado: dict) -> None:
        self._respostas.put_nowait((id, nome, resultado))

    def _cfg(self) -> t.GenerateContentConfig:
        return t.GenerateContentConfig(
            system_instruction=self._instrucao,
            tools=[t.Tool(function_declarations=[t.FunctionDeclaration(**d) for d in self._decls])]
            if self._decls else None)

    async def _turno(self, pcm: bytes) -> None:
        try:
            self._historico.append(t.Content(role="user", parts=[
                t.Part(inline_data=t.Blob(data=_wav(pcm), mime_type="audio/wav"))]))
            texto = ""
            for _ in range(MAX_RODADAS_FERRAMENTA):
                _log(f"turno: pedindo resposta ({len(pcm)} bytes de áudio)")
                r = await self._gerar()
                conteudo = r.candidates[0].content
                self._historico.append(conteudo)
                chamadas = [p.function_call for p in conteudo.parts or [] if p.function_call]
                if not chamadas:
                    texto = "".join(p.text or "" for p in conteudo.parts or [])
                    _log(f"turno: resposta em texto ({len(texto)} caracteres)")
                    break
                partes = []
                for fc in chamadas:
                    _log(f"turno: ferramenta {fc.name}")
                    self._fila.put_nowait(Chamada(fc.id or fc.name, fc.name, dict(fc.args or {})))
                    _, nome, res = await asyncio.wait_for(self._respostas.get(), self.timeout_s * 3)
                    partes.append(t.Part(function_response=t.FunctionResponse(name=nome, response=res)))
                self._historico.append(t.Content(role="user", parts=partes))
            if texto:
                self._fila.put_nowait(TextoSaida(texto))
                await self._falar(texto)
        except asyncio.TimeoutError:
            self._fila.put_nowait(Erro("o Gemini demorou demais para responder"))
        except Exception as e:
            self._fila.put_nowait(Erro(f"falha no Gemini: {e}"))
        finally:
            self._fila.put_nowait(FimResposta())

    async def _gerar(self):
        """Pede a resposta ao modelo principal; se ele estiver indisponível, tenta os reservas em ordem."""
        ultimo: Exception | None = None
        for modelo in [self.modelo, *self.reservas]:
            try:
                t0 = time.monotonic()
                # cliente síncrono numa thread: o transporte assíncrono travava nos primeiros pedidos
                r = await asyncio.wait_for(asyncio.to_thread(
                    self.cliente.models.generate_content,
                    model=modelo, contents=list(self._historico), config=self._cfg()), self.timeout_s)
                _log(f"turno: {modelo} respondeu em {time.monotonic() - t0:.1f} s")
                return r
            except asyncio.TimeoutError as e:
                motivo, ultimo = "demorou demais", e
            except Exception as e:
                if getattr(e, "code", None) not in INDISPONIVEL:
                    raise
                motivo, ultimo = f"indisponível ({e.code})", e
            _log(f"turno: {modelo} {motivo}")
        raise ultimo

    async def _falar(self, texto: str) -> None:
        if self.voz_local is not None:
            from ..voz_local import frases, limpar_para_fala
            for frase in frases(limpar_para_fala(texto)):          # começa a falar na 1ª frase
                pcm = await asyncio.to_thread(self.voz_local.sintetizar, frase)
                self._fila.put_nowait(AudioSaida(pcm))
            return
        r = await asyncio.to_thread(self.cliente.models.generate_content,
            model=self.modelo_tts, contents=texto,
            config=t.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=t.SpeechConfig(voice_config=t.VoiceConfig(
                    prebuilt_voice_config=t.PrebuiltVoiceConfig(voice_name=self.voz)))))
        pcm = r.candidates[0].content.parts[0].inline_data.data
        for i in range(0, len(pcm), BLOCO_SAIDA):
            self._fila.put_nowait(AudioSaida(pcm[i:i + BLOCO_SAIDA]))

    async def eventos(self) -> AsyncIterator[Evento]:
        while True:
            yield await self._fila.get()

    @property
    def conectado(self) -> bool:
        return True

    async def fechar(self) -> None:
        pass
