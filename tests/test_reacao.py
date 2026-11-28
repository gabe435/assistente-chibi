from assistente_chibi.reacao import Reacao


def test_sem_arraste_mostra_a_pose_normal():
    r = Reacao()
    assert r.base_mudou("falando") == "falando" and r.pose == "falando"


def test_pegar_surpresa_soltar_brava_depois_volta():
    r = Reacao()
    r.base_mudou("parada")
    assert r.pegar() == "surpresa"
    assert r.base_mudou("pensando") == "surpresa"      # enquanto segura, a reação manda
    token = r.soltar(moveu=True)
    assert r.pose == "brava"
    assert r.acabou(token) == "pensando"               # volta para a pose atual dela, não a antiga


def test_soltar_sem_mover_volta_direto():
    r = Reacao()
    r.base_mudou("parada")
    r.pegar()
    assert r.soltar(moveu=False) is None and r.pose == "parada"


def test_timer_antigo_nao_corta_reacao_nova():
    r = Reacao()
    r.base_mudou("parada")
    r.pegar()
    t1 = r.soltar(moveu=True)
    r.pegar()                                          # pegou de novo antes da braveza acabar
    assert r.acabou(t1) is None and r.pose == "surpresa"
