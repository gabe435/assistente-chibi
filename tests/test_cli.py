import asyncio

from assistente_chibi.cli import enviar, servir, tratar_comando


class AssistenteFake:
    def __init__(self):
        self.log = []

    async def ptt_inicio(self):
        self.log.append("inicio")

    async def ptt_fim(self):
        self.log.append("fim")

    def status(self):
        return "ocioso · parada · 3.0/60 min hoje"


def test_tratar_comando():
    a = AssistenteFake()

    async def cenario():
        r1 = await tratar_comando(a, "ptt start")
        r2 = await tratar_comando(a, "ptt stop")
        r3 = await tratar_comando(a, "status")
        r4 = await tratar_comando(a, "rm -rf /")
        return r1, r2, r3, r4
    r1, r2, r3, r4 = asyncio.run(cenario())
    assert (r1, r2) == ("ok", "ok") and a.log == ["inicio", "fim"]
    assert "parada" in r3
    assert r4.startswith("erro")


def test_socket_ida_e_volta(tmp_path):
    a = AssistenteFake()
    sock = tmp_path / "s.sock"

    async def cenario():
        srv = await servir(sock, a)
        resp = await asyncio.to_thread(enviar, sock, "ptt start")
        modo = sock.stat().st_mode & 0o777
        srv.close()
        await srv.wait_closed()
        return resp, modo
    resp, modo = asyncio.run(cenario())
    assert resp == "ok" and a.log == ["inicio"]
    assert modo == 0o600


def test_enviar_sem_daemon(tmp_path):
    assert enviar(tmp_path / "nada.sock", "status") is None


def test_segredo_guarda_chaves_separadas_por_conta():
    from assistente_chibi.segredo import guardar_chave, ler_chave
    vistos = []

    class P:
        returncode, stdout = 0, "K\n"

    def rodar(cmd, **kw):
        vistos.append(cmd)
        return P()
    assert guardar_chave("K", rodar=rodar, conta="azure")
    assert ler_chave(rodar=rodar, conta="azure") == "K"
    assert all(c[c.index("conta") + 1] == "azure" for c in vistos)
    ler_chave(rodar=rodar)
    assert vistos[-1][vistos[-1].index("conta") + 1] == "gemini"       # padrão continua o Gemini
