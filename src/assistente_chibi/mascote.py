"""Mascote: janela GTK4 na camada overlay (gtk4-layer-shell), canto inferior direito."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

from .config import POSES, Config  # noqa: E402

CSS = b"""
window.mascote, window.mascote.background, window.mascote > * {
  background: none; background-color: transparent; box-shadow: none; border: none;
}
.balao {
  background: alpha(#1e1e2e, 0.92); color: #cdd6f4;
  border: 2px solid #cba6f7; border-radius: 14px;
  padding: 8px 12px; font-size: 13px;
}
"""


class Mascote:
    def __init__(self, app: Gtk.Application, config: Config, ao_pressionar, ao_soltar):
        self._ao_pressionar, self._ao_soltar = ao_pressionar, ao_soltar
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        # acima de USER: o gtk.css do tema (~/.config/gtk-4.0) pinta o fundo de toda janela
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.janela = Gtk.ApplicationWindow(application=app, title="assistente-chibi")
        self.janela.add_css_class("mascote")
        Layer.init_for_window(self.janela)
        Layer.set_namespace(self.janela, "assistente-chibi")
        Layer.set_layer(self.janela, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(self.janela, Layer.KeyboardMode.NONE)
        for borda in (Layer.Edge.BOTTOM, Layer.Edge.RIGHT):
            Layer.set_anchor(self.janela, borda, True)
            Layer.set_margin(self.janela, borda, config.margem)

        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._balao = Gtk.Label(wrap=True, max_width_chars=28, xalign=0, visible=False)
        self._balao.add_css_class("balao")
        self._balao.set_halign(Gtk.Align.END)
        self._figura = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN)
        self._figura.set_size_request(config.altura_mascote, config.altura_mascote)
        self._figura.set_halign(Gtk.Align.END)
        caixa.append(self._balao)
        caixa.append(self._figura)
        self.janela.set_child(caixa)

        # carrega já reduzida: o tamanho natural da imagem é o que define o tamanho da camada
        self._texturas = {}
        for p in POSES:
            arq = config.dir_arte / f"{p}.png"
            if arq.is_file():
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(arq), -1, config.altura_mascote, True)
                self._texturas[p] = Gdk.Texture.new_for_pixbuf(pb)

        clique = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        clique.connect("pressed", lambda *a: self._ao_pressionar())
        clique.connect("released", lambda *a: self._ao_soltar())
        clique.connect("cancel", lambda *a: self._ao_soltar())
        self._figura.add_controller(clique)

        self.mostrar_pose("parada")
        self.janela.present()

    # Todos os métodos podem ser chamados de qualquer thread: repassam para o loop do GTK.
    def mostrar_pose(self, nome: str) -> None:
        GLib.idle_add(self._pose, nome)

    def balao(self, texto: str | None) -> None:
        GLib.idle_add(self._texto, texto)

    def visivel(self, sim: bool) -> None:
        GLib.idle_add(self.janela.set_visible, sim)

    def _pose(self, nome: str) -> bool:
        t = self._texturas.get(nome) or self._texturas.get("parada")
        if t is not None:
            self._figura.set_paintable(t)
        return False

    def _texto(self, texto: str | None) -> bool:
        self._balao.set_label(texto or "")
        self._balao.set_visible(bool(texto))
        return False


def _demo() -> None:
    """python -m assistente_chibi.mascote --demo : passa pelas 14 poses, 1 por segundo."""
    from .config import caminhos, carregar_config
    app = Gtk.Application(application_id="dev.assistente.chibi.demo")

    def ativar(app_):
        m = Mascote(app_, carregar_config(caminhos().config), lambda: print("pressionou"),
                    lambda: print("soltou"))
        poses = iter(POSES * 2)

        def proxima():
            try:
                p = next(poses)
            except StopIteration:
                app_.quit()
                return False
            m.mostrar_pose(p)
            m.balao(f"Pose: {p}. Clique em mim para testar." if p != "dormindo" else None)
            return True
        GLib.timeout_add(1000, proxima)
    app.connect("activate", ativar)
    app.run([])


if __name__ == "__main__":
    import sys
    if "--demo" in sys.argv:
        _demo()  # rode via: python -m assistente_chibi.demo
