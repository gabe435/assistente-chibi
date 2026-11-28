import asyncio

import numpy as np

from assistente_chibi.cerebro.base import AudioSaida, FimResposta, TextoSaida
from assistente_chibi.cerebro.turnos import CerebroTurnos
from assistente_chibi.voz_local import VozLocal, frases, limpar_para_fala


class KokoroFake:
    def __init__(self):
        self.pedidos = []

    def create(self, texto, voice, speed, lang):
        self.pedidos.append((texto, voice, speed, lang))
        return np.array([0.0, 0.5, -1.0, 2.0], dtype=np.float32), 24000


def test_sintetizar_converte_para_int16_24k_e_corta_picos():
    k = KokoroFake()
    v = VozLocal(voz="pf_dora", velocidade=1.1, carregar=lambda: k)
    pcm = v.sintetizar("Oi.")
    assert np.frombuffer(pcm, dtype=np.int16).tolist() == [0, 16383, -32767, 32767]
    assert k.pedidos == [("Oi.", "pf_dora", 1.1, "pt-br")]


def test_modelo_carrega_uma_vez_so_no_primeiro_uso():
    cargas = []
    v = VozLocal(carregar=lambda: cargas.append(1) or KokoroFake())
    assert cargas == []
    v.sintetizar("a")
    v.sintetizar("b")
    assert cargas == [1]


def test_frases():
    assert frases("Abri o Spotify. Da próxima vez, peça direito! Certo?") == \
        ["Abri o Spotify.", "Da próxima vez, peça direito!", "Certo?"]
    assert frases("  sem pontuação  ") == ["sem pontuação"]
    assert frases("") == []


def test_limpar_para_fala_tira_markdown_e_emoji():
    assert limpar_para_fala("**Pronto**, abri o _Spotify_ 😤 `ok`") == "Pronto, abri o Spotify ok"


def test_turnos_com_voz_local_fala_frase_por_frase():
    class Resposta:
        def __init__(self, texto):
            from google.genai import types as t
            self.candidates = [type("C", (), {"content": t.Content(role="model", parts=[t.Part(text=texto)])})()]

    class Cliente:
        class models:
            @staticmethod
            def generate_content(**kw):
                return Resposta("Abri. Peça direito.")

    faladas = []

    class VozFake:
        def sintetizar(self, texto):
            faladas.append(texto)
            return b"\x01\x00" * 10

    c = CerebroTurnos(cliente=Cliente, modelo="m", modelo_tts="", voz="", voz_local=VozFake())

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 100)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    assert faladas == ["Abri.", "Peça direito."]
    assert TextoSaida("Abri. Peça direito.") in evs
    assert sum(isinstance(e, AudioSaida) for e in evs) == 2


def test_frase_longa_e_quebrada_em_pedacos_curtos():
    longa = ("Eu abri o navegador, procurei o que você pediu, encontrei três resultados parecidos, "
             "comparei os preços com calma e separei o melhor deles para você olhar depois com atenção") * 2
    pedacos = frases(longa)
    assert all(len(p) <= 200 for p in pedacos)
    assert " ".join(pedacos).replace("  ", " ") == longa.strip()


def test_frases_ignora_pedacos_sem_letras():
    assert frases("Hmpf. ... ! Tá bom.") == ["Hmpf.", "Tá bom."]
