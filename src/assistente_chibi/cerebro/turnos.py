"""Backend reserva (abordagem C): junta a fala, pede a resposta em texto e converte em voz (TTS)."""
from __future__ import annotations

import asyncio
import io
import wave
from typing import AsyncIterator

from google.genai import types as t

from .base import AudioSaida, Chamada, Erro, Evento, FimResposta, TextoSaida

MAX_RODADAS_FERRAMENTA = 5
BLOCO_SAIDA = 4800    # 100 ms a 24 kHz int16


def _wav(pcm: bytes, taxa: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(pcm)
    return buf.getvalue()


class CerebroTurnos:
    def __init__(self, cliente, modelo: str, modelo_tts: str, voz: str):
        self.cliente, self.modelo, self.modelo_tts, self.voz = cliente, modelo, modelo_tts, voz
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
                r = await self.cliente.aio.models.generate_content(
                    model=self.modelo, contents=self._historico, config=self._cfg())
                conteudo = r.candidates[0].content
                self._historico.append(conteudo)
                chamadas = [p.function_call for p in conteudo.parts or [] if p.function_call]
                if not chamadas:
                    texto = "".join(p.text or "" for p in conteudo.parts or [])
                    break
                partes = []
                for fc in chamadas:
                    self._fila.put_nowait(Chamada(fc.id or fc.name, fc.name, dict(fc.args or {})))
                    _, nome, res = await self._respostas.get()
                    partes.append(t.Part(function_response=t.FunctionResponse(name=nome, response=res)))
                self._historico.append(t.Content(role="user", parts=partes))
            if texto:
                self._fila.put_nowait(TextoSaida(texto))
                await self._falar(texto)
        except Exception as e:
            self._fila.put_nowait(Erro(f"falha no Gemini: {e}"))
        finally:
            self._fila.put_nowait(FimResposta())

    async def _falar(self, texto: str) -> None:
        r = await self.cliente.aio.models.generate_content(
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
