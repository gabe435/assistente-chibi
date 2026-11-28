"""Backend reserva (abordagem C): junta a fala, pede a resposta em texto e converte em voz (TTS)."""
from __future__ import annotations

import asyncio
import io
import sys
import time
import wave
from typing import AsyncIterator

from google.genai import types as t

from .base import AudioSaida, Chamada, Erro, Evento, FimResposta, TextoEntrada, TextoSaida

MAX_RODADAS_FERRAMENTA = 5
PEDIDO_TRANSCRICAO = ("Transcreva exatamente o que foi dito neste áudio, em português do Brasil. "
                      "É alguém falando com a assistente do computador dele, então pode conter nomes de apps e "
                      "termos de PC (ex.: Spotify, Firefox, Discord, Steam, wallpaper, volume, workspace). "
                      "Responda só com a transcrição, sem comentários. Se não houver fala, responda vazio.")


def _texto(r) -> str:
    c = r.candidates[0].content if r.candidates else None
    return "".join(p.text or "" for p in (c.parts or [])) if c else ""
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
        self._conectado = False
        self._funcionou: str | None = None        # último modelo que respondeu: tentado primeiro
        self.timeout_s = timeout_s               # Gemini; ferramentas têm o triplo (confirmação leva até 30 s)
        self._fila: asyncio.Queue[Evento] = asyncio.Queue()
        self._audio = bytearray()
        self._historico: list[t.Content] = []
        self._respostas: asyncio.Queue[tuple[str, str, dict]] = asyncio.Queue()
        self._instrucao, self._decls = "", []

    async def conectar(self, instrucao: str, declaracoes: list[dict]) -> None:
        self._instrucao, self._decls = instrucao, declaracoes
        self._conectado = True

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
            # 1) transcrever: os modelos lite tratam áudio como "algo a transcrever", não como pedido
            _log(f"turno: transcrevendo ({len(pcm)} bytes de áudio)")
            r = await self._gerar([t.Content(role="user", parts=[
                t.Part(inline_data=t.Blob(data=_wav(pcm), mime_type="audio/wav")),
                t.Part(text=PEDIDO_TRANSCRICAO)])], t.GenerateContentConfig())
            fala = _texto(r).strip()
            _log(f"turno: ouvi {fala[:80]!r}")
            if not fala:
                return
            self._fila.put_nowait(TextoEntrada(fala))          # permite o "cancela" por voz
            # 2) responder ao texto, com persona e ferramentas
            self._historico.append(t.Content(role="user", parts=[t.Part(text=fala)]))
            texto = ""
            for _ in range(MAX_RODADAS_FERRAMENTA):
                r = await self._gerar(self._historico, self._cfg())
                conteudo = r.candidates[0].content
                self._historico.append(conteudo)
                chamadas = [p.function_call for p in conteudo.parts or [] if p.function_call]
                if not chamadas:
                    texto = _texto(r)
                    _log(f"turno: resposta ({len(texto)} caracteres): {texto[:80]!r}")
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

    async def _gerar(self, contents: list, config):
        """Pede ao modelo principal; se estiver indisponível, tenta os reservas. Lembra o que funcionou."""
        ultimo: Exception | None = None
        ordem = [self._funcionou] if self._funcionou else []
        ordem += [m for m in [self.modelo, *self.reservas] if m not in ordem]
        for modelo in ordem:
            try:
                t0 = time.monotonic()
                # cliente síncrono numa thread: o transporte assíncrono travava nos primeiros pedidos
                r = await asyncio.wait_for(asyncio.to_thread(
                    self.cliente.models.generate_content,
                    model=modelo, contents=list(contents), config=config), self.timeout_s)
                _log(f"turno: {modelo} respondeu em {time.monotonic() - t0:.1f} s")
                self._funcionou = modelo
                return r
            except asyncio.TimeoutError as e:
                motivo, ultimo = "demorou demais", e
            except Exception as e:
                if getattr(e, "code", None) not in INDISPONIVEL:
                    raise
                motivo, ultimo = f"indisponível ({e.code})", e
            _log(f"turno: {modelo} {motivo}")
            if modelo == self._funcionou:
                self._funcionou = None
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
        return self._conectado                   # False até receber persona e ferramentas

    async def fechar(self) -> None:
        pass
