import pytest

from assistente_chibi.voz_edge import VozComReserva, VozEdge, taxa_edge


def test_taxa_edge():
    assert taxa_edge(1.0) == "+0%"
    assert taxa_edge(1.1) == "+10%"
    assert taxa_edge(0.9) == "-10%"


def test_sintetizar_gera_mp3_e_decodifica_para_pcm():
    pedidos = []

    def gerar(texto, voz, taxa):
        pedidos.append((texto, voz, taxa))
        return b"MP3"

    def decodificar(mp3):
        assert mp3 == b"MP3"
        return b"\x01\x00\x02\x00"
    v = VozEdge("pt-BR-FranciscaNeural", 1.1, gerar=gerar, decodificar=decodificar)
    assert v.sintetizar("Oi.") == b"\x01\x00\x02\x00"
    assert pedidos == [("Oi.", "pt-BR-FranciscaNeural", "+10%")]


def test_mp3_vazio_e_erro():
    v = VozEdge(gerar=lambda *a: b"", decodificar=lambda m: b"x")
    with pytest.raises(RuntimeError):
        v.sintetizar("Oi.")


def test_reserva_quando_a_principal_falha():
    avisos = []

    class Quebra:
        def sintetizar(self, t):
            raise OSError("sem internet")

    class Kokoro:
        def sintetizar(self, t):
            return b"kk"
    v = VozComReserva(Quebra(), Kokoro(), avisar=avisos.append)
    assert v.sintetizar("Oi.") == b"kk"
    assert avisos and "sem internet" in avisos[0]


def test_reserva_nao_usada_quando_a_principal_funciona():
    class Boa:
        def sintetizar(self, t):
            return b"ok"

    class NaoUsar:
        def sintetizar(self, t):
            raise AssertionError("não devia usar")
    assert VozComReserva(Boa(), NaoUsar()).sintetizar("x") == b"ok"


def test_tenta_a_principal_de_novo_antes_de_trocar_de_voz():
    tentativas = []

    class Instavel:
        def sintetizar(self, t):
            tentativas.append(t)
            if len(tentativas) < 3:
                raise RuntimeError("No audio was received")
            return b"edge"

    class NaoUsar:
        def sintetizar(self, t):
            raise AssertionError("não devia trocar de voz")
    v = VozComReserva(Instavel(), NaoUsar(), espera_s=0)
    assert v.sintetizar("Oi.") == b"edge" and len(tentativas) == 3


def test_so_troca_depois_de_esgotar_as_tentativas():
    avisos, n = [], []

    class Fora:
        def sintetizar(self, t):
            n.append(1)
            raise RuntimeError("serviço fora")

    class Kokoro:
        def sintetizar(self, t):
            return b"kk"
    v = VozComReserva(Fora(), Kokoro(), avisar=avisos.append, espera_s=0)
    assert v.sintetizar("Oi.") == b"kk" and len(n) == 3
    assert "Oi." in avisos[0]
