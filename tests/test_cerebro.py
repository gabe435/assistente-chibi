import asyncio
import time

from google.genai import types as t

from assistente_chibi.cerebro.base import (AudioSaida, Chamada, Erro, FimResposta, TextoEntrada,
                                           TextoSaida)
from assistente_chibi.cerebro.live import CerebroLive, escolher_modelo_live, traduzir
from assistente_chibi.cerebro.turnos import CerebroTurnos


def msg(**kw):
    return t.LiveServerMessage(**kw)


def test_traduz_audio_texto_e_fim_na_ordem():
    m = msg(server_content=t.LiveServerContent(
        input_transcription=t.Transcription(text="abre o spotify"),
        model_turn=t.Content(parts=[t.Part(inline_data=t.Blob(data=b"\x01\x02", mime_type="audio/pcm;rate=24000"))]),
        output_transcription=t.Transcription(text="Abrindo."),
        turn_complete=True))
    assert traduzir(m) == [TextoEntrada("abre o spotify"), AudioSaida(b"\x01\x02"),
                           TextoSaida("Abrindo."), FimResposta()]


def test_traduz_chamada_de_ferramenta():
    m = msg(tool_call=t.LiveServerToolCall(function_calls=[
        t.FunctionCall(id="c1", name="volume", args={"nivel": 40})]))
    assert traduzir(m) == [Chamada("c1", "volume", {"nivel": 40})]


def test_traduz_mensagem_vazia():
    assert traduzir(msg(setup_complete=t.LiveServerSetupComplete())) == []


class SessaoFake:
    def __init__(self, mensagens=()):
        self.enviados = []
        self.mensagens = list(mensagens)

    async def send_realtime_input(self, **kw):
        self.enviados.append(("realtime", kw))

    async def send_tool_response(self, **kw):
        self.enviados.append(("tool", kw))

    async def receive(self):
        for m in self.mensagens:
            yield m
        await asyncio.sleep(3600)


class Conector:
    """Substitui client.aio.live.connect: async context manager que devolve a sessão fake."""
    def __init__(self, sessao):
        self.sessao, self.configs = sessao, []

    def __call__(self, model, config):
        conector = self

        class _Ctx:
            async def __aenter__(self_):
                conector.configs.append((model, config))
                return conector.sessao

            async def __aexit__(self_, *a):
                return False
        return _Ctx()


def test_live_conecta_com_vad_manual_e_transcricoes():
    con = Conector(SessaoFake())
    c = CerebroLive(modelo="m-live", voz="Voz", conectar=con)

    async def cenario():
        await c.conectar("PERSONA", [{"name": "x", "description": "d",
                                      "parameters": {"type": "object", "properties": {}}}])
        await c.fechar()
    asyncio.run(cenario())
    modelo, cfg = con.configs[0]
    assert modelo == "m-live"
    assert cfg.realtime_input_config.automatic_activity_detection.disabled is True
    assert cfg.input_audio_transcription is not None and cfg.output_audio_transcription is not None
    assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Voz"
    assert cfg.tools[0].function_declarations[0].name == "x"
    assert "PERSONA" in str(cfg.system_instruction)


def test_live_envia_activity_e_audio_e_resposta_de_ferramenta():
    s = SessaoFake()
    c = CerebroLive(modelo="m", voz="", conectar=Conector(s))

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x01")
        await c.fim_fala()
        await c.responder_chamada("c1", "volume", {"ok": True})
        await c.fechar()
    asyncio.run(cenario())
    tipos = [list(kw)[0] if k == "realtime" else k for k, kw in s.enviados]
    assert tipos == ["activity_start", "audio", "activity_end", "tool"]
    assert s.enviados[1][1]["audio"].mime_type == "audio/pcm;rate=16000"
    fr = s.enviados[3][1]["function_responses"][0]
    assert (fr.id, fr.name, fr.response) == ("c1", "volume", {"ok": True})


def test_live_eventos_chegam_pela_fila():
    s = SessaoFake([msg(server_content=t.LiveServerContent(turn_complete=True))])
    c = CerebroLive(modelo="m", voz="", conectar=Conector(s))

    async def cenario():
        await c.conectar("P", [])
        ev = await asyncio.wait_for(anext(c.eventos()), 1)
        await c.fechar()
        return ev
    assert asyncio.run(cenario()) == FimResposta()


def test_live_erro_ao_conectar_vira_excecao_clara():
    def quebra(model, config):
        raise RuntimeError("sem internet")
    c = CerebroLive(modelo="m", voz="", conectar=quebra)
    try:
        asyncio.run(c.conectar("P", []))
    except ConnectionError as e:
        assert "sem internet" in str(e)
    else:
        raise AssertionError("devia falhar")


def test_escolher_modelo_live():
    class M:
        def __init__(self, name, actions):
            self.name, self.supported_actions = name, actions
    modelos = [M("models/gemini-x-flash", ["generateContent"]),
               M("models/gemini-y-live", ["bidiGenerateContent"]),
               M("models/gemini-z-native-audio", ["bidiGenerateContent"])]
    assert escolher_modelo_live(modelos) == "gemini-z-native-audio"
    assert escolher_modelo_live(modelos[:2]) == "gemini-y-live"
    assert escolher_modelo_live(modelos[:1]) is None


def test_turnos_fim_sem_audio_nao_chama_api():
    chamadas = []

    class Cliente:
        class models:
            @staticmethod
            def generate_content(**kw):
                chamadas.append(kw)
    c = CerebroTurnos(cliente=Cliente, modelo="m", modelo_tts="tts", voz="v")

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.fim_fala()
        return await asyncio.wait_for(anext(c.eventos()), 1)
    assert asyncio.run(cenario()) == FimResposta() and chamadas == []


def test_erro_e_evento():
    assert Erro("x") == Erro("x")


def test_segredo_ler_e_guardar():
    from types import SimpleNamespace as NS
    from assistente_chibi.segredo import guardar_chave, ler_chave
    vistos = []

    def rodar(argv, **kw):
        vistos.append((argv, kw.get("input")))
        return NS(returncode=0, stdout="abc123\n" if "lookup" in argv else "")
    assert ler_chave(rodar) == "abc123"
    assert guardar_chave("  xyz ", rodar) is True
    assert vistos[1][1] == "xyz" and "xyz" not in vistos[1][0]       # chave vai por stdin, não no argv
    assert ler_chave(lambda a, **k: NS(returncode=1, stdout="")) is None
    assert guardar_chave("   ", rodar) is False


class SessaoQueAcaba(SessaoFake):
    async def receive(self):
        for m in self.mensagens:
            yield m                                   # e termina: servidor fechou a sessão


class SessaoQueQuebra(SessaoFake):
    async def receive(self):
        raise ConnectionResetError("caiu")
        yield


def test_live_sessao_encerrada_marca_desconectado():
    for sessao in (SessaoQueAcaba(), SessaoQueQuebra()):
        c = CerebroLive(modelo="m", voz="", conectar=Conector(sessao))

        async def cenario():
            await c.conectar("P", [])
            for _ in range(50):
                if not c.conectado:
                    break
                await asyncio.sleep(0.01)
            return c.conectado
        assert asyncio.run(cenario()) is False, type(sessao).__name__


def test_turnos_gemini_que_nao_responde_vira_erro_e_nao_trava():
    class Cliente:
        class models:
            @staticmethod
            def generate_content(**kw):
                time.sleep(1)
    c = CerebroTurnos(cliente=Cliente, modelo="m", modelo_tts="", voz="", timeout_s=0.2)

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 10)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    assert isinstance(evs[0], Erro) and "demorou" in evs[0].msg


def test_turnos_ferramenta_sem_resposta_nao_trava():
    from google.genai import types as gt

    class R:
        candidates = [type("C", (), {"content": gt.Content(role="model", parts=[
            gt.Part(function_call=gt.FunctionCall(name="volume", args={"nivel": 10}))])})()]

    class Transcricao:
        candidates = [type("C", (), {"content": gt.Content(role="model", parts=[gt.Part(text="volume 10")])})()]
    n = []

    class Cliente:
        class models:
            @staticmethod
            def generate_content(**kw):
                n.append(1)
                return Transcricao() if len(n) == 1 else R()
    c = CerebroTurnos(cliente=Cliente, modelo="m", modelo_tts="", voz="", timeout_s=0.2)

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 10)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    assert isinstance(evs[1], Chamada) and any(isinstance(e, Erro) for e in evs)


def test_turnos_cai_para_modelo_reserva_quando_sobrecarregado():
    from google.genai import types as gt

    class ErroApi(Exception):
        def __init__(self, code):
            super().__init__(f"{code} erro")
            self.code = code

    usados = []

    class R:
        candidates = [type("C", (), {"content": gt.Content(role="model", parts=[gt.Part(text="Oi.")])})()]

    class Cliente:
        class models:
            @staticmethod
            def generate_content(model, **kw):
                usados.append(model)
                if model == "a":
                    raise ErroApi(503)
                if model == "b":
                    raise ErroApi(429)
                return R()

    class VozFake:
        def sintetizar(self, t):
            return b"\x00\x00"

    c = CerebroTurnos(cliente=Cliente, modelo="a", modelo_tts="", voz="", voz_local=VozFake(),
                      reservas=["b", "c"])

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 10)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    assert usados == ["a", "b", "c", "c"] and TextoSaida("Oi.") in evs
    assert not any(isinstance(e, Erro) for e in evs)


def test_turnos_erro_que_nao_e_de_disponibilidade_nao_tenta_reserva():
    class ErroApi(Exception):
        code = 400

    usados = []

    class Cliente:
        class models:
            @staticmethod
            def generate_content(model, **kw):
                usados.append(model)
                raise ErroApi("pedido inválido")
    c = CerebroTurnos(cliente=Cliente, modelo="a", modelo_tts="", voz="", reservas=["b"])

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 10)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    assert usados == ["a"] and isinstance(evs[0], Erro)


def test_turnos_transcreve_primeiro_e_responde_ao_texto():
    from google.genai import types as gt
    chamadas = []

    def resp(texto):
        return type("R", (), {"candidates": [type("C", (), {"content": gt.Content(
            role="model", parts=[gt.Part(text=texto)])})()]})()

    class Cliente:
        class models:
            @staticmethod
            def generate_content(model, contents, config=None):
                chamadas.append((list(contents) if isinstance(contents, list) else contents, config))
                return resp("abre o Spotify pra mim") if len(chamadas) == 1 else resp("Abrindo.")
    decl = {"name": "abrir_app", "description": "d", "parameters": {"type": "object", "properties": {}}}

    class VozFake:
        def sintetizar(self, t):
            return b"\x00\x00"
    c = CerebroTurnos(cliente=Cliente, modelo="m", modelo_tts="", voz="", voz_local=VozFake())

    async def cenario():
        await c.conectar("PERSONA", [decl])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 10)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    (conteudo1, cfg1), (conteudo2, cfg2) = chamadas
    # 1º pedido: só transcrição — áudio, sem ferramentas nem persona
    assert conteudo1[-1].parts[0].inline_data.mime_type == "audio/wav"
    assert cfg1.tools is None and "PERSONA" not in str(cfg1.system_instruction)
    # 2º pedido: o texto transcrito como fala dele, com persona e ferramentas
    assert conteudo2[-1].role == "user" and conteudo2[-1].parts[0].text == "abre o Spotify pra mim"
    assert cfg2.tools and "PERSONA" in str(cfg2.system_instruction)
    assert evs[0] == TextoEntrada("abre o Spotify pra mim")       # permite o "cancela" por voz
    assert TextoSaida("Abrindo.") in evs


def test_turnos_transcricao_vazia_nao_chama_o_modelo_de_resposta():
    from google.genai import types as gt
    n = []

    class Cliente:
        class models:
            @staticmethod
            def generate_content(model, contents, config=None):
                n.append(1)
                return type("R", (), {"candidates": [type("C", (), {"content": gt.Content(
                    role="model", parts=[gt.Part(text="  ")])})()]})()
    c = CerebroTurnos(cliente=Cliente, modelo="m", modelo_tts="", voz="")

    async def cenario():
        await c.conectar("P", [])
        await c.inicio_fala()
        await c.enviar_audio(b"\x00\x00" * 10)
        await c.fim_fala()
        evs = []
        async for e in c.eventos():
            evs.append(e)
            if isinstance(e, FimResposta):
                return evs
    evs = asyncio.run(asyncio.wait_for(cenario(), 2))
    assert n == [1] and evs == [FimResposta()]


def test_turnos_so_fica_conectado_depois_de_receber_persona_e_ferramentas():
    c = CerebroTurnos(cliente=None, modelo="m", modelo_tts="", voz="")
    assert c.conectado is False                   # o daemon depende disso para mandar persona e ferramentas
    asyncio.run(c.conectar("P", []))
    assert c.conectado is True
