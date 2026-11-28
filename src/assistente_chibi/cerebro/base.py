"""Eventos e contrato comum dos backends de IA."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import AsyncIterator, Protocol


@dataclass(frozen=True)
class AudioSaida:
    pcm: bytes           # int16 mono 24 kHz


@dataclass(frozen=True)
class TextoSaida:
    texto: str           # transcrição do que ela está falando


@dataclass(frozen=True)
class TextoEntrada:
    texto: str           # transcrição do que ele falou


@dataclass(frozen=True)
class Chamada:
    id: str
    nome: str
    args: dict = field(default_factory=dict)


@dataclass(frozen=True)
class FimResposta:
    pass


@dataclass(frozen=True)
class Emocao:
    nome: str            # expressão do mascote sem precisar de uma ida extra ao modelo


@dataclass(frozen=True)
class Erro:
    msg: str


Evento = AudioSaida | TextoSaida | TextoEntrada | Chamada | FimResposta | Erro | Emocao


class Cerebro(Protocol):
    async def conectar(self, instrucao: str, declaracoes: list[dict]) -> None: ...
    async def inicio_fala(self) -> None: ...
    async def enviar_audio(self, pcm: bytes) -> None: ...
    async def fim_fala(self) -> None: ...
    async def responder_chamada(self, id: str, nome: str, resultado: dict) -> None: ...
    def eventos(self) -> AsyncIterator[Evento]: ...
    async def fechar(self) -> None: ...
