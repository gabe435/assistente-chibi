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
    assert pedidos and set(pedidos) == {("Oi.", "pt-BR-FranciscaNeural", "+10%")}   # pedido em dobro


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


def test_pedido_em_dobro_usa_o_que_chegar_primeiro():
    import threading
    import time as tm
    n = []
    trava = threading.Lock()

    def gerar(texto, voz, taxa):
        with trava:
            n.append(1)
            minha = len(n)
        if minha == 1:
            tm.sleep(0.6)                      # a 1ª está lenta
            return b"LENTO"
        return b"RAPIDO"
    v = VozEdge(gerar=gerar, decodificar=lambda m: m)
    t0 = tm.time()
    assert v.sintetizar("Oi.") == b"RAPIDO" and tm.time() - t0 < 0.4


def test_pedido_em_dobro_uma_falha_e_a_outra_salva():
    n = []

    def gerar(texto, voz, taxa):
        n.append(1)
        if len(n) == 1:
            raise RuntimeError("No audio was received")
        return b"OK"
    assert VozEdge(gerar=gerar, decodificar=lambda m: m).sintetizar("Oi.") == b"OK"


def test_pedido_em_dobro_as_duas_falham():
    def gerar(texto, voz, taxa):
        raise RuntimeError("fora")
    with pytest.raises(RuntimeError):
        VozEdge(gerar=gerar, decodificar=lambda m: m).sintetizar("Oi.")
