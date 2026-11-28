from assistente_chibi.hypr import interpretar_evento, socket_eventos


def test_evento_fullscreen():
    assert interpretar_evento("fullscreen>>1") == ("fullscreen", "1")
    assert interpretar_evento("fullscreen>>0\n") == ("fullscreen", "0")


def test_evento_com_dados_que_contem_separador():
    assert interpretar_evento("activewindow>>kitty,a>>b") == ("activewindow", "kitty,a>>b")


def test_linha_malformada():
    assert interpretar_evento("") is None
    assert interpretar_evento("semseparador") is None
    assert interpretar_evento(">>1") is None


def test_caminho_do_socket(monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "abc")
    assert str(socket_eventos()) == "/run/user/1000/hypr/abc/.socket2.sock"
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE")
    assert socket_eventos() is None


def test_precisa_preload(tmp_path, monkeypatch):
    from assistente_chibi import preload
    lib = tmp_path / "libgtk4-layer-shell.so.0"
    lib.write_text("")
    monkeypatch.setattr(preload, "CANDIDATOS", (str(lib),))
    assert preload.precisa_preload({}) == str(lib)
    assert preload.precisa_preload({"LD_PRELOAD": "/x/libfoo.so"}) == str(lib)
    assert preload.precisa_preload({"LD_PRELOAD": f"{lib}"}) is None
    monkeypatch.setattr(preload, "CANDIDATOS", (str(tmp_path / "nao-existe.so"),))
    assert preload.precisa_preload({}) is None
