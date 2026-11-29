import pytest

from assistente_chibi.voz_azure import VozAzure


class Post:
    def __init__(self, status=200, corpo=b"\x01\x00\x02\x00"):
        self.status, self.corpo, self.pedidos = status, corpo, []

    def __call__(self, url, headers, dados):
        self.pedidos.append((url, headers, dados))
        return self.status, self.corpo


def test_pede_pcm_24khz_na_regiao_com_a_chave():
    p = Post()
    v = VozAzure("pt-BR-ThalitaMultilingualNeural", "brazilsouth", chave=lambda: "K", velocidade=1.1, postar=p)
    assert v.sintetizar("Oi.") == b"\x01\x00\x02\x00"
    url, h, dados = p.pedidos[0]
    assert url == "https://brazilsouth.tts.speech.microsoft.com/cognitiveservices/v1"
    assert h["Ocp-Apim-Subscription-Key"] == "K"
    assert h["X-Microsoft-OutputFormat"] == "raw-24khz-16bit-mono-pcm"
    ssml = dados.decode()
    assert "pt-BR-ThalitaMultilingualNeural" in ssml and "+10%" in ssml and "Oi." in ssml


def test_texto_e_escapado_no_ssml():
    p = Post()
    VozAzure("v", "r", chave=lambda: "K", postar=p).sintetizar("A & B <c>")
    assert "A &amp; B &lt;c&gt;" in p.pedidos[0][2].decode()


def test_le_a_chave_uma_vez_so():
    lidas = []
    v = VozAzure("v", "r", chave=lambda: lidas.append(1) or "K", postar=Post())
    v.sintetizar("Um.")
    v.sintetizar("Dois.")
    assert lidas == [1]


def test_sem_chave_explica_o_comando():
    with pytest.raises(RuntimeError, match="chave-azure"):
        VozAzure("v", "r", chave=lambda: None, postar=Post()).sintetizar("Oi.")


def test_chave_recusada_explica():
    with pytest.raises(RuntimeError, match="401"):
        VozAzure("v", "r", chave=lambda: "K", postar=Post(401, b"")).sintetizar("Oi.")


def test_resposta_vazia_e_erro():
    with pytest.raises(RuntimeError):
        VozAzure("v", "r", chave=lambda: "K", postar=Post(200, b"")).sintetizar("Oi.")


def test_aquecer_abre_a_conexao_no_host_da_voz():
    tocados = []
    v = VozAzure("v", "brazilsouth", chave=lambda: "K", postar=Post(),
                 tocar=lambda url, h: tocados.append((url, h["Ocp-Apim-Subscription-Key"])))
    v.aquecer()
    assert tocados and tocados[0][0].startswith("https://brazilsouth.tts.speech.microsoft.com/")
    assert tocados[0][1] == "K"


def test_aquecer_nao_repete_se_acabou_de_usar():
    tocados = []
    v = VozAzure("v", "r", chave=lambda: "K", postar=Post(), tocar=lambda u, h: tocados.append(u))
    v.sintetizar("Oi.")
    v.aquecer()
    assert tocados == []


def test_aquecer_engole_erro():
    def tocar(u, h):
        raise OSError("sem rede")
    VozAzure("v", "r", chave=lambda: "K", postar=Post(), tocar=tocar).aquecer()
    VozAzure("v", "r", chave=lambda: None, postar=Post(), tocar=tocar).aquecer()   # sem chave também


def test_reserva_repassa_o_aquecer():
    from assistente_chibi.voz_edge import VozComReserva
    n = []

    class Principal:
        def aquecer(self):
            n.append(1)
    VozComReserva(Principal(), object()).aquecer()
    VozComReserva(object(), object()).aquecer()          # principal sem aquecer: nada acontece
    assert n == [1]
