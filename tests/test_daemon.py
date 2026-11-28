import asyncio
from datetime import date

import pytest

from assistente_chibi.cerebro.base import AudioSaida, Chamada, Erro, FimResposta, TextoEntrada, TextoSaida
from assistente_chibi.config import RAIZ_PROJETO
from assistente_chibi.daemon import Assistente
from assistente_chibi.expressoes import Estado, MaquinaExpressoes, carregar_tabela
from assistente_chibi.memoria import Memoria
from assistente_chibi.uso import Uso


class CerebroFake:
    def __init__(self, falhar=False):
        self.falhar, self.conectado = falhar, False
        self.log, self.fila = [], asyncio.Queue()

    async def conectar(self, instrucao, decls):
        if self.falhar:
            raise ConnectionError("sem internet")
        self.conectado = True
        self.log.append("conectar")

    async def inicio_fala(self):
        self.log.append("inicio")

    async def enviar_audio(self, pcm):
        self.log.append("audio")

    async def fim_fala(self):
        self.log.append("fim")

    async def responder_chamada(self, id, nome, res):
        self.log.append(("resposta", id, nome, res))

    async def eventos(self):
        while True:
            yield await self.fila.get()

    async def fechar(self):
        pass


class MicFake:
    def __init__(self):
        self.aberto, self.cb = False, None

    def abrir(self, cb):
        self.aberto, self.cb = True, cb
        cb(b"\x00\x00" * 800)                    # um bloco já chega

    def fechar(self):
        self.aberto, self.cb = False, None


class FalanteFake:
    def __init__(self):
        self.tocando, self.tocado = False, b""
        self.ao_iniciar = self.ao_terminar = None

    def tocar(self, pcm):
        self.tocado += pcm
        if not self.tocando:
            self.tocando = True
            self.ao_iniciar and self.ao_iniciar()

    def limpar(self):
        if self.tocando:
            self.tocando = False
            self.ao_terminar and self.ao_terminar()

    def terminar(self):                          # simula o fim natural do áudio
        self.limpar()


class TelaFake:
    def __init__(self):
        self.poses, self.baloes = [], []

    def mostrar_pose(self, p):
        self.poses.append(p)

    def balao(self, t):
        self.baloes.append(t)

    def visivel(self, v):
        pass


class PedidoFake:
    def __init__(self):
        self.cancelado = False

    def cancelar(self):
        self.cancelado = True


class RegistroFake:
    def __init__(self):
        self.pendente, self.chamadas = None, []

    def declaracoes(self):
        return []

    async def chamar(self, nome, args):
        self.chamadas.append((nome, args))
        return {"ok": True}

    def cancelar_pendente(self):
        if self.pendente is None:
            return False
        self.pendente.cancelar()
        return True


def montar(tmp_path, cerebro=None, limite=60, fabrica_falha=None, max_fala_s=60):
    exp = MaquinaExpressoes(carregar_tabela(RAIZ_PROJETO / "expressoes.toml"), 10)
    tela = TelaFake()
    exp.ao_mudar = tela.mostrar_pose
    notas = []
    c = cerebro or CerebroFake()

    def fabrica():
        if fabrica_falha:
            raise fabrica_falha
        return c
    a = Assistente(fabrica_cerebro=fabrica, mic=MicFake(), falante=FalanteFake(), registro=RegistroFake(),
                   expressoes=exp, uso=Uso(tmp_path / "uso.json", limite, lambda: date(2026, 11, 28)),
                   memoria=Memoria(tmp_path / "m.md"), persona="P", tela=tela,
                   notificar=notas.append, min_fala_s=0.1,
                   max_fala_s=max_fala_s)
    return a, c, exp, tela, notas


async def esperar(cond, t=1.0):
    for _ in range(int(t / 0.01)):
        if cond():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condição não aconteceu")


def test_fluxo_feliz(tmp_path):
    async def cenario():
        a, c, exp, tela, _ = montar(tmp_path)
        await a.ptt_inicio()
        assert a.mic.aberto and exp.pose() == "ouvindo"
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        assert not a.mic.aberto and exp.pose() == "pensando"
        assert c.log[:3] == ["conectar", "inicio", "audio"] and c.log[-1] == "fim"
        c.fila.put_nowait(TextoSaida("Abrindo"))
        c.fila.put_nowait(AudioSaida(b"\x01\x00" * 24000))      # 1 s de áudio
        await esperar(lambda: exp.pose() == "falando")
        c.fila.put_nowait(FimResposta())
        await asyncio.sleep(0.05)
        assert exp.pose() == "falando"                           # ainda tocando
        a.falante.terminar()
        await esperar(lambda: exp.pose() == "parada")
        assert "Abrindo" in tela.baloes
        assert a.uso.minutos_hoje() > 1 / 60                     # fala dele + áudio dela
        await a.parar()
    asyncio.run(cenario())


def test_chamada_de_ferramenta_responde_ao_cerebro(tmp_path):
    async def cenario():
        a, c, *_ = montar(tmp_path)
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        c.fila.put_nowait(Chamada("c1", "volume", {"nivel": 40}))
        await esperar(lambda: ("resposta", "c1", "volume", {"ok": True}) in c.log)
        assert a.registro.chamadas == [("volume", {"nivel": 40})]
        await a.parar()
    asyncio.run(cenario())


def test_toque_curto_nao_envia_turno(tmp_path):
    """Review Focus 1."""
    async def cenario():
        a, c, exp, *_ = montar(tmp_path)
        await a.ptt_inicio()
        await a.ptt_fim()
        await asyncio.sleep(0.2)
        assert "inicio" not in c.log and "fim" not in c.log
        assert not a.mic.aberto and exp.pose() == "parada"
        await a.parar()
    asyncio.run(cenario())


def test_start_stop_repetidos(tmp_path):
    """Review Focus 1."""
    async def cenario():
        a, c, exp, *_ = montar(tmp_path)
        for _ in range(3):
            await a.ptt_inicio()
            await a.ptt_inicio()
            await a.ptt_fim()
            await a.ptt_fim()
        await asyncio.sleep(0.2)
        assert not a.mic.aberto and exp.pose() == "parada" and "fim" not in c.log
        await a.parar()
    asyncio.run(cenario())


@pytest.mark.parametrize("falha", ["conectar", "fabrica"])
def test_sem_internet_ou_sem_chave(tmp_path, falha):
    """Review Focus 2."""
    async def cenario():
        if falha == "conectar":
            a, c, exp, _, notas = montar(tmp_path, cerebro=CerebroFake(falhar=True))
        else:
            a, c, exp, _, notas = montar(tmp_path, fabrica_falha=RuntimeError("sem chave da API"))
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        await esperar(lambda: notas)
        assert not a.mic.aberto and exp.pose() == "triste"
        assert exp.estado is Estado.OCIOSO                  # não fica preso em "ouvindo"
        assert ("sem internet" if falha == "conectar" else "sem chave") in notas[0]
        notas.clear()
        await a.ptt_inicio()                      # daemon segue vivo e tenta de novo
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        await esperar(lambda: notas)
        await a.parar()
    asyncio.run(cenario())


def test_confirmacao_sim_nao_executa_cancela_cancela(tmp_path):
    """Review Focus 4."""
    async def cenario():
        a, c, *_ = montar(tmp_path)
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        a.registro.pendente = PedidoFake()
        c.fila.put_nowait(TextoEntrada("sim, pode rodar"))
        await asyncio.sleep(0.05)
        assert not a.registro.pendente.cancelado
        c.fila.put_nowait(TextoEntrada("não, cancela isso"))
        await esperar(lambda: a.registro.pendente.cancelado)
        await a.parar()
    asyncio.run(cenario())


def test_clique_no_mascote_durante_confirmacao_cancela(tmp_path):
    async def cenario():
        a, c, *_ = montar(tmp_path)
        a.registro.pendente = PedidoFake()
        await a.clique_mascote_pressionar()
        await a.clique_mascote_soltar()
        assert a.registro.pendente.cancelado and not a.mic.aberto
        await a.parar()
    asyncio.run(cenario())


def test_clique_no_mascote_sem_pendencia_e_push_to_talk(tmp_path):
    async def cenario():
        a, c, exp, *_ = montar(tmp_path)
        await a.clique_mascote_pressionar()
        assert a.mic.aberto and exp.pose() == "ouvindo"
        await asyncio.sleep(0.15)
        await a.clique_mascote_soltar()
        assert c.log[-1] == "fim"
        await a.parar()
    asyncio.run(cenario())


def test_limite_diario_nao_abre_microfone(tmp_path):
    """Review Focus 5."""
    async def cenario():
        a, c, exp, _, notas = montar(tmp_path, limite=1)
        a.uso.registrar(61)
        await a.ptt_inicio()
        assert not a.mic.aberto and exp.pose() == "parada"
        assert notas and "limite" in notas[0].lower()
        await a.ptt_fim()
        assert "inicio" not in c.log
        await a.parar()
    asyncio.run(cenario())


def test_erro_do_cerebro_notifica_e_fica_triste(tmp_path):
    async def cenario():
        a, c, exp, _, notas = montar(tmp_path)
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        c.fila.put_nowait(Erro("conexão caiu"))
        await esperar(lambda: notas)
        assert exp.pose() == "triste" and exp.estado is Estado.OCIOSO
        await a.parar()
    asyncio.run(cenario())


def test_falar_por_cima_interrompe_audio(tmp_path):
    async def cenario():
        a, c, exp, *_ = montar(tmp_path)
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        c.fila.put_nowait(AudioSaida(b"\x01\x00" * 24000))
        await esperar(lambda: a.falante.tocando)
        await a.ptt_inicio()
        assert not a.falante.tocando and exp.pose() == "ouvindo"
        await a.parar()
    asyncio.run(cenario())


def test_status(tmp_path):
    async def cenario():
        a, *_ = montar(tmp_path)
        a.uso.registrar(90)
        return a.status()
    s = asyncio.run(cenario())
    assert "ocioso" in s and "parada" in s and "1.5/60" in s


def test_soltar_perdido_fecha_microfone_sozinho(tmp_path):
    """Se o Hyprland não mandar o 'ptt stop' (ex.: soltou o Super antes do A), o mic não fica aberto."""
    async def cenario():
        a, c, exp, *_ = montar(tmp_path, max_fala_s=0.3)
        await a.ptt_inicio()
        await esperar(lambda: not a.mic.aberto)
        await esperar(lambda: "fim" in c.log)
        assert exp.pose() == "pensando"
        await a.ptt_fim()                          # stop atrasado é ignorado
        await a.parar()
    asyncio.run(cenario())


def test_envio_falha_no_meio_nao_trava_e_reconecta(tmp_path):
    class CerebroQuebrado(CerebroFake):
        async def inicio_fala(self):
            self.conectado = False                    # sessão morreu
            raise ConnectionError("sessão fechada")

    async def cenario():
        c = CerebroQuebrado()
        a, _, exp, _, notas = montar(tmp_path, cerebro=c)
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()                             # não pode levantar
        await esperar(lambda: notas)
        assert exp.estado is Estado.OCIOSO and exp.pose() == "triste" and not a.mic.aberto
        await a.ptt_inicio()
        await asyncio.sleep(0.15)
        await a.ptt_fim()
        assert c.log.count("conectar") == 2           # tentou reconectar
        await a.parar()
    asyncio.run(cenario())


def test_timer_de_corte_antigo_nao_corta_fala_nova(tmp_path):
    class FalhaUmaVez(CerebroFake):
        async def conectar(self, instrucao, decls):
            if not self.log:
                self.log.append("falhou")
                raise ConnectionError("sem internet")
            await super().conectar(instrucao, decls)

    async def cenario():
        a, c, exp, _, notas = montar(tmp_path, cerebro=FalhaUmaVez(), max_fala_s=0.4)
        await a.ptt_inicio()                       # falha ao conectar em ~0.1 s, sem ptt_fim
        await esperar(lambda: notas)
        await asyncio.sleep(0.1)
        await a.ptt_inicio()                       # fala nova (conecta)
        await asyncio.sleep(0.3)                   # o timer antigo (0.4 s) dispara aqui
        assert a.mic.aberto, "timer da fala anterior cortou a fala nova"
        await a.parar()
    asyncio.run(cenario())
