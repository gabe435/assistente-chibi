from pathlib import Path

import pytest

from assistente_chibi.config import POSES, carregar_config


def _arte(dir_: Path, n: int) -> Path:
    dir_.mkdir(parents=True, exist_ok=True)
    for nome in POSES[:n]:
        (dir_ / f"{nome}.png").write_bytes(b"png")
    return dir_


def test_padroes_sem_arquivo(tmp_path):
    c = carregar_config(tmp_path / "nao-existe.toml", raiz=tmp_path)
    assert c.backend == "live"
    assert c.altura_mascote == 160
    assert c.margem == 16
    assert c.limite_diario_min == 60
    assert c.minutos_para_dormir == 10


def test_arquivo_sobrescreve_parcial(tmp_path):
    f = tmp_path / "config.toml"
    f.write_text("limite_diario_min = 30\n")
    c = carregar_config(f, raiz=tmp_path)
    assert c.limite_diario_min == 30
    assert c.backend == "live" and c.altura_mascote == 160


def test_backend_invalido_erro(tmp_path):
    f = tmp_path / "config.toml"
    f.write_text('backend = "x"\n')
    with pytest.raises(ValueError):
        carregar_config(f, raiz=tmp_path)


def test_arte_cai_no_placeholder(tmp_path):
    _arte(tmp_path / "arte", 13)
    ph = _arte(tmp_path / "arte-placeholder", 14)
    assert carregar_config(None, raiz=tmp_path).dir_arte == ph


def test_arte_completa_e_usada(tmp_path):
    arte = _arte(tmp_path / "arte", 14)
    _arte(tmp_path / "arte-placeholder", 14)
    assert carregar_config(None, raiz=tmp_path).dir_arte == arte


def test_quatorze_poses():
    assert len(POSES) == 14 and "perguntando" in POSES and "dormindo" in POSES


def test_campos_da_voz_local(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('backend = "turnos"\nvoz_local = "pf_dora"\nvelocidade_voz = 1.1\n')
    c = carregar_config(p, raiz=tmp_path)
    assert (c.voz_local, c.velocidade_voz) == ("pf_dora", 1.1)
    assert carregar_config(None, raiz=tmp_path).voz_local == "pf_dora"


def test_modelos_reserva(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('modelos_reserva = ["x", "y"]\n')
    assert carregar_config(p, raiz=tmp_path).modelos_reserva == ["x", "y"]
    assert carregar_config(None, raiz=tmp_path).modelos_reserva == []


def test_motor_de_voz(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('motor_voz = "edge"\nvoz_edge = "pt-BR-ThalitaMultilingualNeural"\n')
    c = carregar_config(p, raiz=tmp_path)
    assert (c.motor_voz, c.voz_edge) == ("edge", "pt-BR-ThalitaMultilingualNeural")
    assert carregar_config(None, raiz=tmp_path).motor_voz == "kokoro"
    p.write_text('motor_voz = "siri"\n')
    with pytest.raises(ValueError):
        carregar_config(p, raiz=tmp_path)


def test_motor_azure(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('motor_voz = "azure"\nregiao_azure = "eastus"\n')
    c = carregar_config(p, raiz=tmp_path)
    assert (c.motor_voz, c.regiao_azure, c.voz_azure) == ("azure", "eastus", "pt-BR-ThalitaMultilingualNeural")
