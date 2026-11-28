from assistente_chibi.config import RAIZ_PROJETO
from assistente_chibi.expressoes import Estado, MaquinaExpressoes, carregar_tabela


class Relogio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def maquina():
    r = Relogio()
    m = MaquinaExpressoes(carregar_tabela(RAIZ_PROJETO / "expressoes.toml"), minutos_dormir=10, agora=r)
    return m, r


def test_tabela_mapeia_os_5_estados():
    t = carregar_tabela(RAIZ_PROJETO / "expressoes.toml")
    assert t == {"OCIOSO": "parada", "OUVINDO": "ouvindo", "PENSANDO": "pensando",
                 "FALANDO": "falando", "PERGUNTANDO": "perguntando"}


def test_estados_viram_poses():
    m, _ = maquina()
    assert m.pose() == "parada"
    for e, p in [(Estado.OUVINDO, "ouvindo"), (Estado.PENSANDO, "pensando"),
                 (Estado.FALANDO, "falando"), (Estado.PERGUNTANDO, "perguntando")]:
        m.ao_estado(e)
        assert m.pose() == p


def test_emocao_vale_ate_sair_de_falando():
    m, _ = maquina()
    m.ao_estado(Estado.FALANDO)
    m.ao_emocao("brava")
    assert m.pose() == "brava"
    m.ao_estado(Estado.FALANDO)          # continua falando: mantém
    assert m.pose() == "brava"
    m.ao_estado(Estado.OCIOSO)
    assert m.pose() == "parada"


def test_emocao_antes_de_falar_aparece_ao_falar():
    m, _ = maquina()
    m.ao_estado(Estado.PENSANDO)
    m.ao_emocao("feliz")
    m.ao_estado(Estado.FALANDO)
    assert m.pose() == "feliz"


def test_emocao_invalida_ignorada():
    m, _ = maquina()
    m.ao_emocao("dançando")
    assert m.pose() == "parada"


def test_falha_mostra_triste_ate_proximo_estado():
    m, _ = maquina()
    m.ao_falha()
    assert m.pose() == "triste"
    m.ao_estado(Estado.OUVINDO)
    assert m.pose() == "ouvindo"


def test_dorme_apos_10_min_ocioso():
    m, r = maquina()
    r.t += 9 * 60
    m.tick()
    assert m.pose() == "parada"
    r.t += 61
    m.tick()
    assert m.pose() == "dormindo"


def test_acorda_bocejando_e_depois_ouve():
    m, r = maquina()
    r.t += 11 * 60
    m.tick()
    m.ao_estado(Estado.OUVINDO)
    assert m.pose() == "bocejando"
    r.t += 1.0
    m.tick()
    assert m.pose() == "bocejando"
    r.t += 0.6
    m.tick()
    assert m.pose() == "ouvindo"


def test_callback_ao_mudar_so_quando_muda():
    m, _ = maquina()
    vistos = []
    m.ao_mudar = vistos.append
    m.ao_estado(Estado.OUVINDO)
    m.ao_estado(Estado.OUVINDO)
    m.ao_estado(Estado.PENSANDO)
    assert vistos == ["ouvindo", "pensando"]


def test_nao_dorme_fora_do_ocioso():
    m, r = maquina()
    m.ao_estado(Estado.FALANDO)
    r.t += 20 * 60
    m.tick()
    assert m.pose() == "falando"
