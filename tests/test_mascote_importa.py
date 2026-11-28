def test_modulo_do_mascote_importa():
    """Sem tela não dá para abrir a janela, mas pelo menos erros de sintaxe/CSS-bytes aparecem aqui."""
    import assistente_chibi.mascote as m
    assert "@keyframes quique" in m.CSS
