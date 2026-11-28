"""Microfone e alto-falante (PipeWire via sounddevice). PCM int16 mono little-endian."""
from __future__ import annotations

import threading
from typing import Callable


def _entrada(**kw):
    import sounddevice as sd
    return sd.RawInputStream(**kw)


def _saida(**kw):
    import sounddevice as sd
    return sd.RawOutputStream(**kw)


class Microfone:
    def __init__(self, taxa: int = 16000, bloco_ms: int = 50, fabrica=_entrada):
        self.taxa, self.bloco = taxa, taxa * bloco_ms // 1000
        self._fabrica = fabrica
        self._stream = None
        self._cb: Callable[[bytes], None] | None = None

    @property
    def aberto(self) -> bool:
        return self._stream is not None

    def abrir(self, cb: Callable[[bytes], None]) -> None:
        if self._stream is not None:
            return
        self._cb = cb

        def _callback(indata, frames, tempo, status):
            alvo = self._cb
            if alvo is not None:
                alvo(bytes(indata))

        self._stream = self._fabrica(samplerate=self.taxa, channels=1, dtype="int16",
                                     blocksize=self.bloco, callback=_callback)
        self._stream.start()

    def fechar(self) -> None:
        self._cb = None
        s, self._stream = self._stream, None
        if s is not None:
            s.stop()
            s.close()


class AltoFalante:
    def __init__(self, taxa: int = 24000, fabrica=_saida):
        self.taxa = taxa
        self._fabrica = fabrica
        self._stream = None
        self._buf = bytearray()
        self._trava = threading.Lock()
        self.tocando = False
        self.ao_iniciar: Callable[[], None] | None = None
        self.ao_terminar: Callable[[], None] | None = None

    def _garantir_stream(self) -> None:
        if self._stream is None:
            self._stream = self._fabrica(samplerate=self.taxa, channels=1, dtype="int16",
                                         callback=self._callback)
            self._stream.start()

    def _callback(self, outdata, frames, tempo, status) -> None:
        n = len(outdata)
        terminou = False
        with self._trava:
            pedaco = bytes(self._buf[:n])
            del self._buf[:n]
            if self.tocando and not self._buf:
                self.tocando = False
                terminou = True
        outdata[:len(pedaco)] = pedaco
        if len(pedaco) < n:
            outdata[len(pedaco):] = b"\x00" * (n - len(pedaco))
        if terminou and self.ao_terminar:
            self.ao_terminar()

    def tocar(self, pcm: bytes) -> None:
        if not pcm:
            return
        self._garantir_stream()
        with self._trava:
            self._buf.extend(pcm)
            comecou = not self.tocando
            self.tocando = True
        if comecou and self.ao_iniciar:
            self.ao_iniciar()

    def limpar(self) -> None:
        with self._trava:
            self._buf.clear()
            estava = self.tocando
            self.tocando = False
        if estava and self.ao_terminar:
            self.ao_terminar()

    def fechar(self) -> None:
        self.limpar()
        s, self._stream = self._stream, None
        if s is not None:
            s.stop()
            s.close()
