from assistente_chibi.audio import AltoFalante, Microfone


class StreamFake:
    criados = []

    def __init__(self, **kw):
        self.kw, self.ativo, self.fechado = kw, False, False
        StreamFake.criados.append(self)

    def start(self):
        self.ativo = True

    def stop(self):
        self.ativo = False

    def close(self):
        self.fechado = True


def setup_function():
    StreamFake.criados = []


def test_microfone_fechar_sem_abrir():
    m = Microfone(fabrica=StreamFake)
    m.fechar()
    assert not m.aberto


def test_microfone_abre_um_stream_so_e_entrega_bytes():
    blocos = []
    m = Microfone(fabrica=StreamFake)
    m.abrir(blocos.append)
    m.abrir(blocos.append)
    assert len(StreamFake.criados) == 1 and m.aberto
    s = StreamFake.criados[0]
    assert s.kw["samplerate"] == 16000 and s.kw["channels"] == 1 and s.kw["dtype"] == "int16"
    assert s.kw["blocksize"] == 800                     # 50 ms a 16 kHz
    s.kw["callback"](memoryview(b"\x01\x00" * 800), 800, None, None)
    assert blocos == [b"\x01\x00" * 800]
    m.fechar()
    assert not m.aberto and s.fechado


def test_microfone_ignora_bloco_apos_fechar():
    blocos = []
    m = Microfone(fabrica=StreamFake)
    m.abrir(blocos.append)
    cb = StreamFake.criados[0].kw["callback"]
    m.fechar()
    cb(memoryview(b"\x00\x00"), 1, None, None)
    assert blocos == []


def _puxar(stream, n_bytes):
    saida = bytearray(n_bytes)
    stream.kw["callback"](saida, n_bytes // 2, None, None)
    return bytes(saida)


def test_falante_toca_e_avisa_inicio_e_fim():
    eventos = []
    f = AltoFalante(fabrica=StreamFake)
    f.ao_iniciar = lambda: eventos.append("ini")
    f.ao_terminar = lambda: eventos.append("fim")
    f.tocar(b"\x05\x00" * 10)
    f.tocar(b"\x06\x00" * 10)
    assert f.tocando and eventos == ["ini"]
    s = StreamFake.criados[0]
    assert s.kw["samplerate"] == 24000 and s.ativo
    assert _puxar(s, 30) == b"\x05\x00" * 10 + b"\x06\x00" * 5
    assert _puxar(s, 30) == b"\x06\x00" * 5 + b"\x00" * 20     # completa com silêncio
    assert eventos == ["ini", "fim"] and not f.tocando


def test_falante_limpar_interrompe():
    eventos = []
    f = AltoFalante(fabrica=StreamFake)
    f.ao_terminar = lambda: eventos.append("fim")
    f.tocar(b"\x05\x00" * 1000)
    f.limpar()
    assert eventos == ["fim"] and not f.tocando
    assert _puxar(StreamFake.criados[0], 10) == b"\x00" * 10
    f.limpar()
    assert eventos == ["fim"]
