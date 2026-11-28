from pathlib import Path

import pytest

from assistente_chibi.ferramentas import nivel1
from assistente_chibi.ferramentas.executor import Resultado

HYPR = str(Path.home() / ".config/hypr/scripts")


class ExecutorFake:
    def __init__(self, saida="", codigo=0):
        self.chamadas: list[list[str]] = []
        self.saida, self.codigo = saida, codigo

    def rodar(self, argv, timeout=10):
        self.chamadas.append(list(argv))
        return Resultado(self.codigo, self.saida)


@pytest.fixture
def apps(tmp_path):
    d = tmp_path / "applications"
    d.mkdir()
    (d / "spotify.desktop").write_text("[Desktop Entry]\nName=Spotify\nExec=spotify\n")
    (d / "org.gnome.Nautilus.desktop").write_text("[Desktop Entry]\nName=Arquivos\nName[en]=Files\n")
    (d / "oculto.desktop").write_text("[Desktop Entry]\nName=Oculto\nNoDisplay=true\n")
    return [d]


def test_abrir_app_por_nome(apps):
    ex = ExecutorFake()
    r = nivel1.abrir_app("spotify", ex, dirs=apps)
    assert r["ok"] and ex.chamadas == [["setsid", "-f", "gtk-launch", "spotify.desktop"]]


def test_abrir_app_pelo_name_case_insensitive(apps):
    ex = ExecutorFake()
    assert nivel1.abrir_app("ARQUIVOS", ex, dirs=apps)["ok"]
    assert ex.chamadas == [["setsid", "-f", "gtk-launch", "org.gnome.Nautilus.desktop"]]


def test_abrir_app_inexistente(apps):
    ex = ExecutorFake()
    r = nivel1.abrir_app("photoshop", ex, dirs=apps)
    assert not r["ok"] and "photoshop" in r["erro"] and ex.chamadas == []


def test_abrir_app_ignora_nodisplay(apps):
    assert not nivel1.abrir_app("oculto", ExecutorFake(), dirs=apps)["ok"]


@pytest.mark.parametrize("acao,argv", [
    ("tocar_pausar", ["playerctl", "play-pause"]),
    ("proxima", ["playerctl", "next"]),
    ("anterior", ["playerctl", "previous"]),
    ("o_que_toca", ["playerctl", "metadata", "--format", "{{artist}} - {{title}}"]),
])
def test_musica(acao, argv):
    ex = ExecutorFake(saida="Banda - Música")
    r = nivel1.musica(acao, ex)
    assert r["ok"] and ex.chamadas == [argv]


def test_musica_o_que_toca_devolve_texto():
    assert nivel1.musica("o_que_toca", ExecutorFake(saida="Banda - Música\n"))["tocando"] == "Banda - Música"


def test_volume_nivel_e_limite():
    ex = ExecutorFake()
    nivel1.volume(40, ex=ex)
    nivel1.volume(150, ex=ex)
    nivel1.volume(-5, ex=ex)
    assert ex.chamadas == [
        ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.40"],
        ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1.00"],
        ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.00"],
    ]


def test_volume_mudo():
    ex = ExecutorFake()
    nivel1.volume(mudo=True, ex=ex)
    nivel1.volume(mudo=False, ex=ex)
    assert ex.chamadas == [["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"],
                           ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"]]


def test_volume_sem_argumento_erro():
    assert not nivel1.volume(ex=ExecutorFake())["ok"]


def test_wallpaper():
    ex = ExecutorFake()
    nivel1.wallpaper("aleatorio", ex)
    nivel1.wallpaper("escolher", ex)
    assert ex.chamadas == [[f"{HYPR}/wallpaper.sh"], [f"{HYPR}/wallpick.sh"]]


@pytest.mark.parametrize("acao,alvo,lua", [
    ("ir_workspace", "3", "hl.dsp.focus({ workspace = 3 })"),
    ("mover_para_workspace", "2", "hl.dsp.window.move({ workspace = 2 })"),
    ("fechar", "", "hl.dsp.window.close()"),
    ("tela_cheia", "", "hl.dsp.window.fullscreen()"),
])
def test_janela(acao, alvo, lua):
    ex = ExecutorFake()
    assert nivel1.janela(acao, alvo, ex)["ok"]
    assert ex.chamadas == [["hyprctl", "dispatch", lua]]


def test_janela_workspace_invalido_nao_injeta_lua():
    ex = ExecutorFake()
    r = nivel1.janela("ir_workspace", "1 }) hl.dsp.exit() --", ex)
    assert not r["ok"] and ex.chamadas == []


def test_modo_jogo_notificacoes_bloquear():
    ex = ExecutorFake()
    nivel1.modo_jogo(ex)
    nivel1.notificacoes("painel", ex)
    nivel1.notificacoes("limpar", ex)
    nivel1.notificacoes("nao_perturbe", ex)
    nivel1.bloquear_tela(ex)
    assert ex.chamadas == [[f"{HYPR}/gamemode-toggle.sh"], ["swaync-client", "-t"],
                           ["swaync-client", "-C"], ["swaync-client", "-d"],
                           ["loginctl", "lock-session"]]


def test_acao_desconhecida():
    ex = ExecutorFake()
    for r in (nivel1.musica("dançar", ex), nivel1.janela("voar", "", ex),
              nivel1.notificacoes("x", ex), nivel1.wallpaper("x", ex), nivel1.info("x")):
        assert not r["ok"]
    assert ex.chamadas == []


def test_comando_que_falha_vira_erro():
    r = nivel1.musica("proxima", ExecutorFake(saida="No players found", codigo=1))
    assert not r["ok"] and "No players found" in r["erro"]


def test_info(tmp_path):
    bat = tmp_path / "BAT0"
    bat.mkdir()
    (bat / "capacity").write_text("57\n")
    (bat / "status").write_text("Discharging\n")
    assert nivel1.info("bateria", base_bateria=tmp_path) == {"ok": True, "bateria": 57, "carregando": False}
    assert nivel1.info("hora")["ok"] and ":" in nivel1.info("hora")["hora"]
    assert nivel1.info("data")["ok"]
