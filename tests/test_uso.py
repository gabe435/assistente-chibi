from datetime import date

from assistente_chibi.uso import Uso


class Dia:
    def __init__(self, d):
        self.d = d

    def __call__(self):
        return self.d


def test_registrar_e_persistir(tmp_path):
    f = tmp_path / "uso.json"
    Uso(f, 60, Dia(date(2026, 11, 28))).registrar(90)
    assert Uso(f, 60, Dia(date(2026, 11, 28))).minutos_hoje() == 1.5


def test_dia_novo_zera_e_mantem_historico(tmp_path):
    f, dia = tmp_path / "uso.json", Dia(date(2026, 11, 28))
    u = Uso(f, 60, dia)
    u.registrar(120)
    dia.d = date(2026, 11, 29)
    assert u.minutos_hoje() == 0
    assert u.historico() == {"2026-11-28": 2.0}


def test_estourou_no_limite(tmp_path):
    u = Uso(tmp_path / "uso.json", 60, Dia(date(2026, 11, 28)))
    u.registrar(59.9 * 60)
    assert not u.estourou()
    u.registrar(0.1 * 60)
    assert u.estourou()


def test_continua_contando_apos_estourar(tmp_path):
    """Review Focus 5: a resposta em andamento termina e é contada; segue bloqueado."""
    u = Uso(tmp_path / "uso.json", 60, Dia(date(2026, 11, 28)))
    u.registrar(60 * 60)
    u.registrar(30)
    assert u.minutos_hoje() == 60.5 and u.estourou()


def test_arquivo_corrompido_nao_quebra(tmp_path):
    f = tmp_path / "uso.json"
    f.write_text("{lixo")
    u = Uso(f, 60, Dia(date(2026, 11, 28)))
    assert u.minutos_hoje() == 0
    u.registrar(60)
    assert u.minutos_hoje() == 1
