from assistente_chibi.posicao import Posicao, arrastar, carregar, limitar, salvar


def test_arrastar_para_a_esquerda_e_para_cima_aumenta_as_margens():
    # ancorado embaixo à direita: mover o mouse para a esquerda/cima aumenta as margens
    assert arrastar(Posicao(16, 16), dx=-100, dy=-50) == Posicao(116, 66)
    assert arrastar(Posicao(116, 66), dx=30, dy=20) == Posicao(86, 46)


def test_limitar_mantem_ela_inteira_na_tela():
    assert limitar(Posicao(-40, 5000), largura_tela=1536, altura_tela=960, tamanho=160) == Posicao(0, 800)
    assert limitar(Posicao(9999, -3), 1536, 960, 160) == Posicao(1376, 0)
    assert limitar(Posicao(300, 200), 1536, 960, 160) == Posicao(300, 200)


def test_salvar_e_carregar(tmp_path):
    p = tmp_path / "sub" / "posicao.json"
    assert carregar(p, Posicao(16, 16)) == Posicao(16, 16)          # sem arquivo: padrão (canto)
    salvar(p, Posicao(120, 80))
    assert carregar(p, Posicao(16, 16)) == Posicao(120, 80)


def test_arquivo_corrompido_volta_ao_canto(tmp_path):
    p = tmp_path / "posicao.json"
    p.write_text("{lixo")
    assert carregar(p, Posicao(16, 16)) == Posicao(16, 16)
    p.write_text('{"direita": "x", "baixo": 3}')
    assert carregar(p, Posicao(16, 16)) == Posicao(16, 16)
