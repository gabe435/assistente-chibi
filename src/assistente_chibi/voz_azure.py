"""Voz do Azure Speech (serviço oficial das vozes neurais da Microsoft; cota grátis F0 de 500 mil
caracteres/mês). Só o TEXTO da resposta dela vai para o Azure.

Pede PCM cru 24 kHz 16 bits mono, o mesmo formato da voz local: não precisa de ffmpeg.
A conexão HTTPS fica aberta entre as frases (sem refazer o TLS a cada uma).
"""
from __future__ import annotations

import threading
from typing import Callable
from xml.sax.saxutils import escape, quoteattr

from .voz_edge import taxa_edge

PRAZO_S = 10


def _postar_httpx():
    import httpx
    cliente = httpx.Client(timeout=PRAZO_S, http2=False,
                           limits=httpx.Limits(keepalive_expiry=300))

    def postar(url: str, headers: dict, dados: bytes) -> tuple[int, bytes]:
        r = cliente.post(url, headers=headers, content=dados)
        return r.status_code, r.content
    return postar


class VozAzure:
    def __init__(self, voz: str, regiao: str, chave: Callable[[], str | None], velocidade: float = 1.0,
                 postar: Callable[[str, dict, bytes], tuple[int, bytes]] | None = None):
        self.voz, self.regiao, self.velocidade = voz, regiao, velocidade
        self._ler_chave = chave
        self._chave: str | None = None
        self._postar = postar
        self._trava = threading.Lock()

    def _preparar(self) -> tuple[str, Callable]:
        with self._trava:
            if self._chave is None:
                self._chave = self._ler_chave()
                if not self._chave:
                    raise RuntimeError("sem chave do Azure Speech: rode `assistente chave-azure`")
            if self._postar is None:
                self._postar = _postar_httpx()
            return self._chave, self._postar

    def sintetizar(self, texto: str) -> bytes:
        chave, postar = self._preparar()
        ssml = (f"<speak version='1.0' xml:lang='pt-BR'><voice name={quoteattr(self.voz)}>"
                f"<prosody rate='{taxa_edge(self.velocidade)}'>{escape(texto)}</prosody></voice></speak>")
        status, pcm = postar(
            f"https://{self.regiao}.tts.speech.microsoft.com/cognitiveservices/v1",
            {"Ocp-Apim-Subscription-Key": chave, "Content-Type": "application/ssml+xml",
             "X-Microsoft-OutputFormat": "raw-24khz-16bit-mono-pcm", "User-Agent": "assistente-chibi"},
            ssml.encode())
        if status != 200:
            dica = {401: " (chave ou região erradas)", 429: " (cota/limite)", 400: " (voz não existe na região?)"}
            raise RuntimeError(f"Azure Speech respondeu {status}{dica.get(status, '')}")
        if not pcm:
            raise RuntimeError("o Azure Speech não devolveu áudio")
        return pcm
