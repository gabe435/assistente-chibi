"""Teste manual de áudio: grava N segundos e toca de volta. Uso: python ferramentas/eco.py [segundos]"""
import sys
import threading
import time

import numpy as np

from assistente_chibi.audio import AltoFalante, Microfone

seg = float(sys.argv[1]) if len(sys.argv) > 1 else 3
blocos = []
mic = Microfone()
print(f"gravando {seg:.0f} s… fale algo")
mic.abrir(blocos.append)
time.sleep(seg)
mic.fechar()
pcm16 = np.frombuffer(b"".join(blocos), dtype=np.int16)
print(f"nível médio: {np.abs(pcm16).mean():.0f} (silêncio ~<100)")
pcm24 = np.interp(np.linspace(0, len(pcm16), int(len(pcm16) * 1.5), endpoint=False),
                  np.arange(len(pcm16)), pcm16).astype(np.int16)    # 16 kHz -> 24 kHz
fim = threading.Event()
f = AltoFalante()
f.ao_terminar = fim.set
print("tocando de volta…")
f.tocar(pcm24.tobytes())
fim.wait(seg + 2)
f.fechar()
