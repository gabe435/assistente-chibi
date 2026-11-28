"""Mascote: janela GTK4 na camada overlay (gtk4-layer-shell), canto inferior direito.

- Tamanho FIXO (altura_mascote, em pixels lógicos); as imagens são carregadas na resolução real da tela
  (escala do monitor), então ficam nítidas e nunca são ampliadas.
- O balão de fala é uma janela separada, logo acima dela: aparecer/sumir não muda o tamanho da Rukia.
- Mouse (qualquer botão): só arrastar e soltar para mudar de lugar; a posição fica salva.
  Falar é só pelo atalho (Super + A).
"""
from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

from .config import POSES, Config  # noqa: E402
from .posicao import Posicao, arrastar, carregar, limitar, salvar  # noqa: E402
from .reacao import BRAVA_MS, Reacao  # noqa: E402

CSS = """
window.mascote, window.mascote.background, window.balao-janela, window.balao-janela.background {
  background: none; background-color: transparent; box-shadow: none; border: none;
}
window.mascote.arrastando { opacity: 0.55; }
/* quique ao pousar: achata, pula, assenta. translateY compensa a escala (origem no centro)
   para os pés ficarem no chão. */
@keyframes quique {
  0%   { transform: translateY(12px) scale(1.12, 0.85); }
  35%  { transform: translateY(-10px) scale(0.94, 1.06); }
  65%  { transform: translateY(3px) scale(1.04, 0.97); }
  100% { transform: none; }
}
picture.quique { animation: quique 400ms ease-out; }
.balao {
  background: alpha(#1e1e2e, 0.92); color: #cdd6f4;
  border: 2px solid #cba6f7; border-radius: 14px;
  padding: 8px 12px; font-size: 13px;
}
"""
ESPACO_BALAO = 6


def _escala_tela() -> float:
    mons = Gdk.Display.get_default().get_monitors()
    escalas = [mons.get_item(i).get_scale() for i in range(mons.get_n_items())]
    return max(escalas, default=1.0)


def _tamanho_tela() -> tuple[int, int]:
    mons = Gdk.Display.get_default().get_monitors()
    if mons.get_n_items() == 0:
        return 1920, 1080
    g = mons.get_item(0).get_geometry()
    return g.width, g.height


def _camada(janela: Gtk.Window, nome: str) -> None:
    Layer.init_for_window(janela)
    Layer.set_namespace(janela, nome)
    Layer.set_layer(janela, Layer.Layer.OVERLAY)
    Layer.set_keyboard_mode(janela, Layer.KeyboardMode.NONE)
    Layer.set_anchor(janela, Layer.Edge.BOTTOM, True)
    Layer.set_anchor(janela, Layer.Edge.RIGHT, True)


class Mascote:
    def __init__(self, app: Gtk.Application, config: Config, arquivo_posicao: Path | None = None):
        self._tam = config.altura_mascote
        self._arquivo_posicao = arquivo_posicao
        padrao = Posicao(config.margem, config.margem)
        self._pos = carregar(arquivo_posicao, padrao) if arquivo_posicao else padrao
        self._pos = limitar(self._pos, *_tamanho_tela(), self._tam)
        self._visivel = True
        self._reacao = Reacao()

        prov = Gtk.CssProvider()
        prov.load_from_string(CSS)
        # acima de USER: o gtk.css do tema (~/.config/gtk-4.0) pinta o fundo de toda janela
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

        # -- a Rukia: tamanho fixo ------------------------------------------
        self.janela = Gtk.ApplicationWindow(application=app, title="assistente-chibi", resizable=False)
        self.janela.add_css_class("mascote")
        _camada(self.janela, "assistente-chibi")
        self._figura = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN,
                                   hexpand=False, vexpand=False)
        self._figura.set_size_request(self._tam, self._tam)
        self.janela.set_child(self._figura)
        self.janela.set_default_size(self._tam, self._tam)

        # imagens na resolução física (ex.: 160 lógicos × 1,25 = 200 px), reduzidas com boa qualidade
        px = round(self._tam * _escala_tela())
        self._texturas = {}
        for p in POSES:
            arq = config.dir_arte / f"{p}.png"
            if arq.is_file():
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(arq), px, px, True)
                self._texturas[p] = Gdk.Texture.new_for_pixbuf(pb)

        arraste = Gtk.GestureDrag(button=0)          # 0 = qualquer botão
        arraste.connect("drag-begin", self._arraste_inicio)
        arraste.connect("drag-end", self._arraste_fim)
        self._figura.add_controller(arraste)

        # -- balão: janela própria, logo acima dela --------------------------
        self._balao_janela = Gtk.Window(application=app, title="assistente-chibi-balao", resizable=False)
        self._balao_janela.add_css_class("balao-janela")
        _camada(self._balao_janela, "assistente-chibi-balao")
        self._balao = Gtk.Label(wrap=True, width_chars=22, max_width_chars=30, xalign=0)
        self._balao.add_css_class("balao")
        self._balao_janela.set_child(self._balao)

        self._aplicar_posicao()
        self._pose("parada")
        self.janela.present()

    # -- posição ---------------------------------------------------------------
    def _aplicar_posicao(self) -> None:
        Layer.set_margin(self.janela, Layer.Edge.RIGHT, self._pos.direita)
        Layer.set_margin(self.janela, Layer.Edge.BOTTOM, self._pos.baixo)
        Layer.set_margin(self._balao_janela, Layer.Edge.RIGHT, self._pos.direita)
        Layer.set_margin(self._balao_janela, Layer.Edge.BOTTOM, self._pos.baixo + self._tam + ESPACO_BALAO)

    def _arraste_inicio(self, *_):
        self.janela.add_css_class("arrastando")
        self._figura.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
        self._mostrar_textura(self._reacao.pegar())            # "ei!": surpresa ao ser pega

    def _arraste_fim(self, _g, dx: float, dy: float):
        # arraste e solte: a janela não se move durante o arraste (mover ao vivo no Wayland treme),
        # então o deslocamento recebido é exatamente o do mouse
        self.janela.remove_css_class("arrastando")
        self._figura.set_cursor(None)
        moveu = abs(dx) >= 4 or abs(dy) >= 4
        token = self._reacao.soltar(moveu)
        self._mostrar_textura(self._reacao.pose)
        if not moveu:
            return
        self._pos = limitar(arrastar(self._pos, dx, dy), *_tamanho_tela(), self._tam)
        self._aplicar_posicao()
        self._quicar()
        GLib.timeout_add(BRAVA_MS, self._fim_braveza, token)  # brava um pouco, depois volta
        if self._arquivo_posicao:
            try:
                salvar(self._arquivo_posicao, self._pos)
            except OSError:
                pass

    # -- API (qualquer thread: repassa para o loop do GTK) ---------------------
    def mostrar_pose(self, nome: str) -> None:
        GLib.idle_add(self._pose, nome)

    def balao(self, texto: str | None) -> None:
        GLib.idle_add(self._texto, texto)

    def visivel(self, sim: bool) -> None:
        GLib.idle_add(self._mostrar, sim)

    def _quicar(self) -> None:
        # remove e recoloca a classe no próximo quadro para a animação recomeçar sempre
        self._figura.remove_css_class("quique")
        GLib.idle_add(lambda: self._figura.add_css_class("quique") or False)
        GLib.timeout_add(450, lambda: self._figura.remove_css_class("quique") or False)

    def _fim_braveza(self, token: int) -> bool:
        pose = self._reacao.acabou(token)
        if pose is not None:
            self._mostrar_textura(pose)
        return False

    def _pose(self, nome: str) -> bool:
        self._mostrar_textura(self._reacao.base_mudou(nome))
        return False

    def _mostrar_textura(self, nome: str) -> None:
        t = self._texturas.get(nome) or self._texturas.get("parada")
        if t is not None:
            self._figura.set_paintable(t)

    def _texto(self, texto: str | None) -> bool:
        # esconde e mostra de novo: assim a janela do balão encolhe quando o texto fica menor
        self._balao_janela.set_visible(False)
        self._balao.set_label(texto or "")
        if texto and self._visivel:
            self._balao_janela.set_default_size(1, 1)
            self._balao_janela.present()
        return False

    def _mostrar(self, sim: bool) -> bool:
        self._visivel = sim
        self.janela.set_visible(sim)
        if not sim:
            self._balao_janela.set_visible(False)
        elif self._balao.get_label():
            self._balao_janela.present()
        return False


def _demo() -> None:
    """python -m assistente_chibi.demo : passa pelas 14 poses, 1 por segundo."""
    from .config import caminhos, carregar_config
    app = Gtk.Application(application_id="dev.assistente.chibi.demo")

    def ativar(app_):
        m = Mascote(app_, carregar_config(caminhos().config))
        poses = iter(POSES * 2)

        def proxima():
            try:
                p = next(poses)
            except StopIteration:
                app_.quit()
                return False
            m.mostrar_pose(p)
            m.balao(None if p == "dormindo" else
                    f"Pose: {p}." + (" Um texto mais comprido para testar o balão." if len(p) % 2 else ""))
            return True
        GLib.timeout_add(1000, proxima)
    app.connect("activate", ativar)
    app.run([])
