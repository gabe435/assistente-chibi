"""Testa se um modelo do Gemini responde em ÁUDIO pela API generateContent.

Uso: .venv/bin/python ferramentas/teste_omni.py [modelo]   (padrão: gemini-omni-flash-preview)
Não mostra a chave. Se vier áudio, toca no alto-falante.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from google import genai  # noqa: E402
from google.genai import types as t  # noqa: E402

from assistente_chibi.segredo import ler_chave  # noqa: E402

MODELO = sys.argv[1] if len(sys.argv) > 1 else "gemini-omni-flash-preview"
PEDIDO = "Responda em português, em uma frase curta e com voz feminina: oi, tudo bem com você?"


def tocar(pcm: bytes, taxa: int) -> None:
    import numpy as np
    import sounddevice as sd
    sd.play(np.frombuffer(pcm, dtype=np.int16), taxa, blocking=True)


def mostrar(r) -> bool:
    teve_audio = False
    partes = (r.candidates[0].content.parts or []) if r.candidates and r.candidates[0].content else []
    if not partes:
        print("  (resposta sem conteúdo)")
    for p in partes:
        if p.inline_data and p.inline_data.data:
            mime = p.inline_data.mime_type or "?"
            print(f"  ÁUDIO: {len(p.inline_data.data)} bytes, tipo {mime}")
            m = re.search(r"rate=(\d+)", mime)
            if "pcm" in mime.lower() or "l16" in mime.lower():
                print("  tocando…")
                tocar(p.inline_data.data, int(m.group(1)) if m else 24000)
            teve_audio = True
        elif p.text:
            print(f"  TEXTO: {p.text[:200]}")
    return teve_audio


def main() -> int:
    chave = ler_chave()
    if not chave:
        print("Sem chave: rode `assistente chave`.")
        return 1
    cliente = genai.Client(api_key=chave)

    print(f"[1] {MODELO} pedindo resposta em ÁUDIO")
    try:
        r = cliente.models.generate_content(
            model=MODELO, contents=PEDIDO,
            config=t.GenerateContentConfig(response_modalities=["AUDIO"]))
        if mostrar(r):
            print("\nRESULTADO: funciona com áudio ✔")
            return 0
    except Exception as e:
        print(f"  erro: {str(e)[:300]}")

    print(f"\n[2] {MODELO} sem pedir modalidade (só para ver o que ele devolve)")
    try:
        mostrar(cliente.models.generate_content(model=MODELO, contents=PEDIDO))
    except Exception as e:
        print(f"  erro: {str(e)[:300]}")
    print("\nRESULTADO: não veio áudio ✘")
    return 1


if __name__ == "__main__":
    sys.exit(main())
