import pytest

from assistente_chibi.ferramentas.comando import bloqueado, executar_comando
from assistente_chibi.ferramentas.executor import Resultado


class ExecutorFake:
    def __init__(self, saida="ok", codigo=0):
        self.chamadas = []
        self.saida, self.codigo = saida, codigo

    def rodar(self, argv, timeout=10):
        self.chamadas.append((list(argv), timeout))
        return Resultado(self.codigo, self.saida)


class PedidoFake:
    def __init__(self, resposta):
        self.resposta = resposta

    def aguardar(self, timeout=30):
        return self.resposta

    def cancelar(self):
        pass


class ConfirmadorFake:
    def __init__(self, resposta):
        self.resposta = resposta
        self.pedidos = []

    def pedir(self, comando, motivo):
        self.pedidos.append((comando, motivo))
        return PedidoFake(self.resposta)


def test_executar_quando_confirmado():
    ex, conf = ExecutorFake(saida="12G livre"), ConfirmadorFake("executar")
    r = executar_comando("df -h ~", "ver espaço", conf, ex)
    assert conf.pedidos == [("df -h ~", "ver espaço")]
    assert ex.chamadas == [(["bash", "-c", "df -h ~"], 30)]
    assert r == {"ok": True, "codigo": 0, "saida": "12G livre"}


def test_codigo_diferente_de_zero_volta_ok_false():
    r = executar_comando("false", "teste", ConfirmadorFake("executar"), ExecutorFake("", 1))
    assert r["ok"] is False and r["codigo"] == 1


@pytest.mark.parametrize("resposta", ["cancelar", "expirou"])
def test_nao_executa_se_nao_confirmado(resposta):
    ex = ExecutorFake()
    r = executar_comando("ls", "teste", ConfirmadorFake(resposta), ex)
    assert ex.chamadas == []
    assert r["ok"] is False and r["cancelado"] is True and r["motivo"] == resposta


def test_saida_truncada_em_2000():
    r = executar_comando("yes", "x", ConfirmadorFake("executar"), ExecutorFake("a" * 5000))
    assert len(r["saida"]) <= 2000 + 40 and r["saida"].endswith("[saída cortada]")


@pytest.mark.parametrize("cmd", [
    "sudo rm -rf /", "ls; sudo rm -rf /", "echo $(sudo id)", "echo `su`", "echo x | doas tee /etc/x",
    "pkexec bash", "ls&&sudo id", "  SUDO ls", "env sudo ls", "(su -c id)", "a||doas b",
])
def test_bloqueia_privilegio(cmd):
    assert bloqueado(cmd)


@pytest.mark.parametrize("cmd", ["ls ~/sudoku", "echo pseudo", "cat summary.txt", "du -sh ~/Downloads"])
def test_nao_bloqueia_parecidos(cmd):
    assert not bloqueado(cmd)


def test_bloqueado_nem_pergunta():
    ex, conf = ExecutorFake(), ConfirmadorFake("executar")
    r = executar_comando("ls; sudo reboot", "x", conf, ex)
    assert conf.pedidos == [] and ex.chamadas == []
    assert r["ok"] is False and r["bloqueado"] is True


def test_comando_vazio():
    assert executar_comando("   ", "x", ConfirmadorFake("executar"), ExecutorFake())["ok"] is False
