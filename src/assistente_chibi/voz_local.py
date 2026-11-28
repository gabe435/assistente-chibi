"""Voz local (Kokoro, roda no processador, grátis e offline). Saída: PCM int16 mono 24 kHz."""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path
from typing import Callable

import numpy as np

DIR_MODELO = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "assistente-chibi" / "voz"
MODELO = "kokoro-v1.0.int8.onnx"
VOZES = "voices-v1.0.bin"
URL_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"

_FIM_FRASE = re.compile(r"(?<=[.!?…])\s+")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")


MAX_PEDACO = 200     # o Kokoro aceita até 510 fonemas por vez; 200 letras ficam bem abaixo disso


def _quebrar(frase: str) -> list[str]:
    """Quebra uma frase longa em pedaços de até MAX_PEDACO, de preferência na vírgula, senão no espaço."""
    pedacos = []
    while len(frase) > MAX_PEDACO:
        corte = frase.rfind(", ", 0, MAX_PEDACO)
        corte = corte + 1 if corte > 0 else frase.rfind(" ", 0, MAX_PEDACO)
        if corte <= 0:
            corte = MAX_PEDACO
        pedacos.append(frase[:corte].strip())
        frase = frase[corte:].strip()
    return pedacos + ([frase] if frase else [])


def frases(texto: str) -> list[str]:
    """Frases para falar; pedaços sem nenhuma letra/número (só pontuação) são pulados."""
    return [p for f in _FIM_FRASE.split(texto.strip()) if f.strip() for p in _quebrar(f.strip())
            if any(c.isalnum() for c in p)]


def limpar_para_fala(texto: str) -> str:
    """Tira markdown e emoji, que o sintetizador leria em voz alta."""
    t = _EMOJI.sub("", texto)
    t = re.sub(r"[*_`#>~]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _carregar_kokoro(dir_modelo: Path = DIR_MODELO):
    from kokoro_onnx import Kokoro
    modelo, vozes = dir_modelo / MODELO, dir_modelo / VOZES
    if not (modelo.is_file() and vozes.is_file()):
        raise RuntimeError(f"modelo de voz não encontrado em {dir_modelo} — baixe {MODELO} e {VOZES} "
                           f"de {URL_BASE}")
    return Kokoro(str(modelo), str(vozes))


class VozLocal:
    def __init__(self, voz: str = "pf_dora", velocidade: float = 1.0, carregar: Callable | None = None):
        self.voz, self.velocidade = voz, velocidade
        self._carregar = carregar or _carregar_kokoro
        self._kokoro = None
        self._trava = threading.Lock()

    def sintetizar(self, texto: str) -> bytes:
        with self._trava:                        # carrega uma vez; onnxruntime não gosta de chamadas paralelas
            if self._kokoro is None:
                self._kokoro = self._carregar()
            amostras, _taxa = self._kokoro.create(texto, voice=self.voz, speed=self.velocidade, lang="pt-br")
        return (np.clip(np.asarray(amostras, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2").tobytes()
