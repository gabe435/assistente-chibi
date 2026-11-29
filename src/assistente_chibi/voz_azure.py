"""Voz do Azure Speech (serviço oficial das vozes neurais da Microsoft; cota grátis F0 de 500 mil
caracteres/mês). Só o TEXTO da resposta dela vai para o Azure.

Pede PCM cru 24 kHz 16 bits mono, o mesmo formato da voz local: não precisa de ffmpeg.
A conexão HTTPS fica aberta entre as frases (sem refazer o TLS a cada uma).
"""
from __future__ import annotations

import threading
import time
from typing import Callable
from xml.sax.saxutils import escape, quoteattr

from .voz_edge import taxa_edge

PRAZO_S = 10
AINDA_QUENTE_S = 60          # usada há menos que isso: a conexão ainda está aberta


def _transporte_httpx():
    import httpx
    cliente = httpx.Client(timeout=PRAZO_S, http2=False,
                           limits=httpx.Limits(keepalive_expiry=300))

    def postar(url: str, headers: dict, dados: bytes) -> tuple[int, bytes]:
        r = cliente.post(url, headers=headers, content=dados)
        return r.status_code, r.content

    def tocar(url: str, headers: dict) -> None:
        cliente.head(url, headers=headers)          # a resposta não importa: só abre a conexão (TLS)
    return postar, tocar


class VozAzure:
    def __init__(self, voz: str, regiao: str, chave: Callable[[], str | None], velocidade: float = 1.0,
                 postar: Callable[[str, dict, bytes], tuple[int, bytes]] | None = None,
                 tocar: Callable[[str, dict], None] | None = None):
        self.voz, self.regiao, self.velocidade = voz, regiao, velocidade
        self._ler_chave = chave
        self._chave: str | None = None
        self._postar, self._tocar = postar, tocar
        self._trava = threading.Lock()
        self._usada = float("-inf")
        self._host = f"https://{regiao}.tts.speech.microsoft.com"

    def _preparar(self) -> tuple[str, Callable]:
        with self._trava:
            if self._chave is None:
                self._chave = self._ler_chave()
                if not self._chave:
                    raise RuntimeError("sem chave do Azure Speech: rode `assistente chave-azure`")
            if self._postar is None:
                self._postar, self._tocar = _transporte_httpx()
            return self._chave, self._postar

    def aquecer(self) -> None:
        """Abre a conexão enquanto ele ainda está falando; a 1ª frase não paga o TLS. Nunca falha."""
        if time.monotonic() - self._usada < AINDA_QUENTE_S:
            return
        try:
            chave, _ = self._preparar()
            if self._tocar is not None:
                self._tocar(f"{self._host}/cognitiveservices/voices/list", {"Ocp-Apim-Subscription-Key": chave})
                self._usada = time.monotonic()
        except Exception:
            pass

    def sintetizar(self, texto: str) -> bytes:
        chave, postar = self._preparar()
        self._usada = time.monotonic()
        ssml = (f"<speak version='1.0' xml:lang='pt-BR'><voice name={quoteattr(self.voz)}>"
                f"<prosody rate='{taxa_edge(self.velocidade)}'>{escape(texto)}</prosody></voice></speak>")
        status, pcm = postar(
            f"{self._host}/cognitiveservices/v1",
            {"Ocp-Apim-Subscription-Key": chave, "Content-Type": "application/ssml+xml",
             "X-Microsoft-OutputFormat": "raw-24khz-16bit-mono-pcm", "User-Agent": "assistente-chibi"},
            ssml.encode())
        if status != 200:
            dica = {401: " (chave ou região erradas)", 429: " (cota/limite)", 400: " (voz não existe na região?)"}
            raise RuntimeError(f"Azure Speech respondeu {status}{dica.get(status, '')}")
        if not pcm:
            raise RuntimeError("o Azure Speech não devolveu áudio")
        return pcm
