from assistente_chibi.memoria import Memoria
from assistente_chibi.persona import montar_instrucao


def test_lembrar_persiste_entre_instancias(tmp_path):
    f = tmp_path / "memoria.md"
    Memoria(f).lembrar("me chamar de Capitão")
    assert Memoria(f).fatos() == ["me chamar de Capitão"]


def test_lembrar_ignora_vazio_e_duplicata(tmp_path):
    m = Memoria(tmp_path / "m.md")
    m.lembrar("gosta de café")
    m.lembrar("gosta de café")
    m.lembrar("   ")
    assert m.fatos() == ["gosta de café"]


def test_esquecer_parecido(tmp_path):
    m = Memoria(tmp_path / "m.md")
    m.lembrar("me chamar de Capitão")
    m.lembrar("acorda às 7h")
    assert m.esquecer("apelido capitão") == "me chamar de Capitão"
    assert m.fatos() == ["acorda às 7h"]


def test_esquecer_sem_parecido(tmp_path):
    m = Memoria(tmp_path / "m.md")
    m.lembrar("acorda às 7h")
    assert m.esquecer("xyz") is None
    assert m.fatos() == ["acorda às 7h"]


def test_instrucao_sem_fatos(tmp_path):
    txt = montar_instrucao("PERSONA", Memoria(tmp_path / "m.md"))
    assert txt.startswith("PERSONA") and "O que você lembra" not in txt


def test_instrucao_com_fatos(tmp_path):
    m = Memoria(tmp_path / "m.md")
    m.lembrar("me chamar de Capitão")
    m.lembrar("acorda às 7h")
    txt = montar_instrucao("PERSONA", m)
    assert "O que você lembra sobre ele:" in txt
    assert "- me chamar de Capitão" in txt and "- acorda às 7h" in txt
