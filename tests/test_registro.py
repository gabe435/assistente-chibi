import asyncio
import time

from assistente_chibi.config import RAIZ_PROJETO
from assistente_chibi.expressoes import Estado, MaquinaExpressoes, carregar_tabela
from assistente_chibi.ferramentas.executor import Resultado
from assistente_chibi.ferramentas.registro import Registro
from assistente_chibi.memoria import Memoria


class ExecutorFake:
    def __init__(self, codigo=0):
        self.chamadas, self.codigo = [], codigo

    def rodar(self, argv, timeout=10):
        self.chamadas.append(list(argv))
        return Resultado(self.codigo, "saida")


class PedidoLento:
    def __init__(self, atraso, resposta):
        self.atraso, self.resposta, self.cancelado = atraso, resposta, False

    def aguardar(self, timeout=30):
        time.sleep(self.atraso)
        return "cancelar" if self.cancelado else self.resposta

    def cancelar(self):
        self.cancelado = True


class ConfirmadorFake:
    def __init__(self, atraso=0.0, resposta="executar"):
        self.atraso, self.resposta, self.ultimo = atraso, resposta, None

    def pedir(self, comando, motivo):
        self.ultimo = PedidoLento(self.atraso, self.resposta)
        return self.ultimo


def registro(tmp_path, ex=None, conf=None):
    exp = MaquinaExpressoes(carregar_tabela(RAIZ_PROJETO / "expressoes.toml"), 10)
    return Registro(ex or ExecutorFake(), conf or ConfirmadorFake(), Memoria(tmp_path / "m.md"), exp), exp


def test_13_funcoes_declaradas_com_handler(tmp_path):
    r, _ = registro(tmp_path)
    nomes = [d["name"] for d in r.declaracoes()]
    assert len(nomes) == 13 == len(set(nomes))
    assert set(nomes) == set(r.handlers)
    for d in r.declaracoes():
        assert d["description"] and d["parameters"]["type"] == "object"


def test_chamar_expressao_muda_pose(tmp_path):
    r, exp = registro(tmp_path)
    exp.ao_estado(Estado.FALANDO)
    assert asyncio.run(r.chamar("expressao", {"nome": "brava"}))["ok"]
    assert exp.pose() == "brava"


def test_lembrar_e_esquecer(tmp_path):
    r, _ = registro(tmp_path)
    asyncio.run(r.chamar("lembrar", {"fato": "me chamar de Capitão"}))
    assert r.memoria.fatos() == ["me chamar de Capitão"]
    assert asyncio.run(r.chamar("esquecer", {"trecho": "capitão"}))["esquecido"] == "me chamar de Capitão"


def test_falha_mostra_triste(tmp_path):
    r, exp = registro(tmp_path, ex=ExecutorFake(codigo=1))
    out = asyncio.run(r.chamar("musica", {"acao": "proxima"}))
    assert out["ok"] is False and exp.pose() == "triste"


def test_excecao_vira_erro_e_triste(tmp_path):
    r, exp = registro(tmp_path)
    out = asyncio.run(r.chamar("volume", {"nivel": "muito"}))
    assert out["ok"] is False and "erro" in out and exp.pose() == "triste"


def test_funcao_desconhecida(tmp_path):
    r, _ = registro(tmp_path)
    assert asyncio.run(r.chamar("formatar_disco", {}))["ok"] is False


def test_comando_nao_bloqueia_loop_e_expoe_pendente(tmp_path):
    conf = ConfirmadorFake(atraso=0.3)
    r, exp = registro(tmp_path, conf=conf)

    async def cenario():
        tarefa = asyncio.create_task(r.chamar("executar_comando", {"comando": "ls", "motivo": "x"}))
        await asyncio.sleep(0.05)
        vivo = True                               # o loop respondeu enquanto aguardava
        assert r.pendente is conf.ultimo and exp.pose() == "perguntando"
        out = await tarefa
        return vivo, out

    vivo, out = asyncio.run(cenario())
    assert vivo and out["ok"] and r.pendente is None


def test_cancelar_pendente(tmp_path):
    conf = ConfirmadorFake(atraso=0.3)
    r, _ = registro(tmp_path, conf=conf)

    async def cenario():
        tarefa = asyncio.create_task(r.chamar("executar_comando", {"comando": "ls", "motivo": "x"}))
        await asyncio.sleep(0.05)
        assert r.cancelar_pendente() is True
        return await tarefa

    out = asyncio.run(cenario())
    assert out["cancelado"] and r.cancelar_pendente() is False
