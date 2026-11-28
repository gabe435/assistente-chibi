"""python -m assistente_chibi.demo : mostra o mascote passando pelas 14 poses."""
from .preload import garantir_layer_shell

garantir_layer_shell()

from .mascote import _demo  # noqa: E402

_demo()
