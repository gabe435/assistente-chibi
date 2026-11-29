"""Voz do Edge TTS (vozes neurais da Microsoft, grátis, sem chave, precisa de internet).

Só o TEXTO da resposta dela vai para a Microsoft; o áudio dele nunca sai daqui por este caminho.
Uso não oficial do serviço: se falhar, VozComReserva cai para a voz local (Kokoro).
Saída: PCM int16 mono 24 kHz, igual à voz local.
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import subprocess
import sys
import time
from typing import Callable

PRAZO_S = 15
COPIAS = 2


def taxa_edge(velocidade: float) -> str:
    return f"{round((velocidade - 1) * 100):+d}%"


def _gerar_mp3(texto: str, voz: str, taxa: str) -> bytes:
    import edge_tts

    async def juntar() -> bytes:
        partes = []
        async for pedaco in edge_tts.Communicate(texto, voz, rate=taxa).stream():
            if pedaco.get("type") == "audio":
                partes.append(pedaco["data"])
        return b"".join(partes)
    return asyncio.run(asyncio.wait_for(juntar(), PRAZO_S))     # roda numa thread, loop próprio


def _decodificar_mp3(mp3: bytes) -> bytes:
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", "24000",
                        "pipe:1"], input=mp3, capture_output=True, timeout=PRAZO_S)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg não decodificou o áudio: {p.stderr.decode(errors='replace')[:200]}")
    return p.stdout


class VozEdge:
    def __init__(self, voz: str = "pt-BR-FranciscaNeural", velocidade: float = 1.0,
                 gerar: Callable[[str, str, str], bytes] | None = None,
                 decodificar: Callable[[bytes], bytes] | None = None):
        self.voz, self.velocidade = voz, velocidade
        self._gerar = gerar or _gerar_mp3
        self._decodificar = decodificar or _decodificar_mp3

    def _um_pedido(self, texto: str) -> bytes:
        mp3 = self._gerar(texto, self.voz, taxa_edge(self.velocidade))
        if not mp3:
            raise RuntimeError("o Edge TTS não devolveu áudio")
        return mp3

    def sintetizar(self, texto: str) -> bytes:
        """Pedido em dobro: o servidor demora de 0,7 a 5 s de forma aleatória (e às vezes falha);
        dois pedidos ao mesmo tempo e fica o que chegar primeiro."""
        ex = cf.ThreadPoolExecutor(max_workers=COPIAS)
        futuros = [ex.submit(self._um_pedido, texto) for _ in range(COPIAS)]
        erro: Exception | None = None
        try:
            for f in cf.as_completed(futuros, timeout=PRAZO_S):
                try:
                    mp3 = f.result()
                except Exception as e:
                    erro = e
                    continue
                return self._decodificar(mp3)
        except cf.TimeoutError as e:
            erro = e
        finally:
            ex.shutdown(wait=False, cancel_futures=True)       # não espera o pedido mais lento
        raise RuntimeError(f"Edge TTS falhou: {erro}")


def _avisar_stderr(msg: str) -> None:
    print(f"[voz] {msg}", file=sys.stderr, flush=True)


class VozComReserva:
    """Tenta a voz principal algumas vezes (o Edge às vezes falha à toa, "No audio was received");
    só se todas falharem usa a reserva — trocar de voz no meio da fala é o último recurso."""

    def __init__(self, principal, reserva, avisar: Callable[[str], None] = _avisar_stderr,
                 tentativas: int = 3, espera_s: float = 0.3):
        self.principal, self.reserva, self.avisar = principal, reserva, avisar
        self.tentativas, self.espera_s = tentativas, espera_s

    def aquecer(self) -> None:
        aq = getattr(self.principal, "aquecer", None)
        if aq:
            aq()

    def sintetizar(self, texto: str) -> bytes:
        erro: Exception | None = None
        for i in range(self.tentativas):
            t0 = time.monotonic()
            try:
                pcm = self.principal.sintetizar(texto)
                _avisar_stderr(f"{texto[:30]!r} pronta em {time.monotonic() - t0:.1f} s"
                               + (f" (tentativa {i + 1})" if i else ""))
                return pcm
            except Exception as e:
                erro = e
                _avisar_stderr(f"tentativa {i + 1} falhou em {time.monotonic() - t0:.1f} s: {str(e)[:60]}")
                if i + 1 < self.tentativas:
                    time.sleep(self.espera_s)
        self.avisar(f"voz principal falhou {self.tentativas}x em {texto[:60]!r} ({erro}); usando a reserva")
        return self.reserva.sintetizar(texto)
