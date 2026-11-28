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
