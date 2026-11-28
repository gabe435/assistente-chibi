"""Desenha a personagem placeholder ORIGINAL (14 poses, 640x640, pés em y=620) com cairo.

Uso: python ferramentas/placeholder.py [pasta_saida]   (padrão: arte-placeholder/)
Visual próprio: cabelo lavanda curto com dois coquinhos, moletom azul com broche de lua,
paleta Catppuccin Mocha. Serve até a arte definitiva ir para arte/.
"""
import math
import sys
from pathlib import Path

import cairo

C = {  # Catppuccin Mocha
    "pele": (0.96, 0.88, 0.86), "cabelo": (0.71, 0.60, 0.90), "cabelo2": (0.58, 0.47, 0.80),
    "moletom": (0.54, 0.71, 0.98), "moletom2": (0.40, 0.55, 0.85), "calca": (0.27, 0.28, 0.35),
    "olho": (0.12, 0.12, 0.18), "iris": (0.52, 0.38, 0.80), "branco": (1, 1, 1),
    "boca": (0.55, 0.25, 0.30), "rubor": (0.95, 0.55, 0.66), "amarelo": (0.98, 0.89, 0.69),
    "vermelho": (0.95, 0.55, 0.66), "verde": (0.65, 0.89, 0.63), "azul": (0.54, 0.71, 0.98),
    "contorno": (0.12, 0.12, 0.18),
}
W = H = 640
BASE = 620
CX, CAB_Y, CAB_R = 320, 250, 150          # cabeça grande (chibi)


def cor(cr, nome, a=1.0):
    cr.set_source_rgba(*C[nome], a)


def preencher_contorno(cr, nome, lw=6):
    cor(cr, nome)
    cr.fill_preserve()
    cor(cr, "contorno")
    cr.set_line_width(lw)
    cr.stroke()


def elipse(cr, x, y, rx, ry):
    cr.save()
    cr.translate(x, y)
    cr.scale(rx, ry)
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    cr.restore()


def corpo(cr, bracos):
    # pernas
    for dx in (-38, 38):
        cr.rectangle(CX + dx - 26, 520, 52, BASE - 520 - 10)
        preencher_contorno(cr, "calca")
        elipse(cr, CX + dx, BASE - 10, 34, 14)
        preencher_contorno(cr, "olho")
    # tronco (moletom)
    cr.move_to(CX - 95, 535)
    cr.curve_to(CX - 105, 440, CX - 70, 385, CX, 385)
    cr.curve_to(CX + 70, 385, CX + 105, 440, CX + 95, 535)
    cr.close_path()
    preencher_contorno(cr, "moletom")
    # bolso e broche de lua
    cr.rectangle(CX - 45, 480, 90, 34)
    preencher_contorno(cr, "moletom2", 4)
    cr.arc(CX + 42, 425, 12, 0, 2 * math.pi)
    cor(cr, "amarelo")
    cr.fill()
    cr.arc(CX + 48, 421, 10, 0, 2 * math.pi)
    cor(cr, "moletom")
    cr.fill()
    # braços: lista de (lado, ângulo em graus a partir de "para baixo")
    for lado, ang in bracos:
        ox, oy = CX + lado * 85, 415
        a = math.radians(ang)
        ex, ey = ox + lado * math.sin(a) * 95, oy + math.cos(a) * 95
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cor(cr, "contorno")
        cr.set_line_width(44)
        cr.move_to(ox, oy)
        cr.line_to(ex, ey)
        cr.stroke()
        cor(cr, "moletom")
        cr.set_line_width(32)
        cr.move_to(ox, oy)
        cr.line_to(ex, ey)
        cr.stroke()
        cr.arc(ex, ey, 18, 0, 2 * math.pi)
        preencher_contorno(cr, "pele", 5)


def cabeca(cr):
    # coquinhos
    for dx in (-105, 105):
        cr.arc(CX + dx, CAB_Y - 120, 42, 0, 2 * math.pi)
        preencher_contorno(cr, "cabelo")
    # cabelo de trás
    elipse(cr, CX, CAB_Y + 10, CAB_R + 18, CAB_R + 8)
    preencher_contorno(cr, "cabelo2")
    # rosto
    elipse(cr, CX, CAB_Y + 25, CAB_R - 10, CAB_R - 22)
    preencher_contorno(cr, "pele")
    # franja
    cr.move_to(CX - CAB_R - 8, CAB_Y + 10)
    cr.curve_to(CX - CAB_R, CAB_Y - 150, CX + CAB_R, CAB_Y - 150, CX + CAB_R + 8, CAB_Y + 10)
    for i, x in enumerate(range(CX + CAB_R - 20, CX - CAB_R, -55)):
        cr.line_to(x - 28, CAB_Y - 20 + (i % 2) * 18)
        cr.line_to(x - 55, CAB_Y + 5)
    cr.close_path()
    preencher_contorno(cr, "cabelo")


def olhos(cr, tipo):
    for dx in (-60, 60):
        x, y = CX + dx, CAB_Y + 45
        cor(cr, "olho")
        cr.set_line_width(7)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        if tipo == "aberto" or tipo == "arregalado":
            r = 30 if tipo == "aberto" else 36
            elipse(cr, x, y, r * 0.8, r)
            cr.fill()
            elipse(cr, x, y + 6, r * 0.55, r * 0.7)
            cor(cr, "iris")
            cr.fill()
            cr.arc(x - 8, y - 12, 9 if tipo == "aberto" else 6, 0, 2 * math.pi)
            cor(cr, "branco")
            cr.fill()
        elif tipo == "fechado":           # arco feliz ^ ^
            cr.arc(x, y + 10, 24, math.pi * 1.15, math.pi * 1.85)
            cr.stroke()
        elif tipo == "dormindo":          # linha curva para baixo
            cr.arc(x, y - 6, 24, math.pi * 0.15, math.pi * 0.85)
            cr.stroke()
        elif tipo == "espiral":
            cr.move_to(x, y)
            for k in range(1, 60):
                a = k * 0.35
                cr.line_to(x + math.cos(a) * k * 0.45, y + math.sin(a) * k * 0.45)
            cr.stroke()
        elif tipo == "meio":              # pálpebra meio fechada (orgulhosa)
            elipse(cr, x, y + 6, 24, 22)
            cr.fill()
            cor(cr, "pele")
            cr.rectangle(x - 30, y - 30, 60, 26)
            cr.fill()
            cor(cr, "olho")
            cr.move_to(x - 28, y - 4)
            cr.line_to(x + 28, y - 4)
            cr.stroke()


def sobrancelhas(cr, tipo):
    if tipo is None:
        return
    cor(cr, "cabelo2")
    cr.set_line_width(9)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for lado in (-1, 1):
        x = CX + lado * 60
        if tipo == "brava":
            cr.move_to(x - lado * 28, CAB_Y - 12)
            cr.line_to(x + lado * 28, CAB_Y + 4)
        elif tipo == "triste":
            cr.move_to(x - lado * 28, CAB_Y + 4)
            cr.line_to(x + lado * 28, CAB_Y - 12)
        elif tipo == "alta":
            cr.move_to(x - 26, CAB_Y - 18)
            cr.curve_to(x - 10, CAB_Y - 30, x + 10, CAB_Y - 30, x + 26, CAB_Y - 18)
        cr.stroke()


def boca(cr, tipo):
    x, y = CX, CAB_Y + 110
    cor(cr, "boca")
    cr.set_line_width(7)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if tipo == "sorriso":
        cr.arc(x, y - 14, 22, math.pi * 0.2, math.pi * 0.8)
        cr.stroke()
    elif tipo == "aberta":
        elipse(cr, x, y, 18, 16)
        cr.fill()
    elif tipo == "grande":
        cr.move_to(x - 32, y - 8)
        cr.curve_to(x - 26, y + 34, x + 26, y + 34, x + 32, y - 8)
        cr.close_path()
        cr.fill()
    elif tipo == "reta":
        cr.move_to(x - 16, y)
        cr.line_to(x + 16, y)
        cr.stroke()
    elif tipo == "triste":
        cr.arc(x, y + 18, 18, math.pi * 1.2, math.pi * 1.8)
        cr.stroke()
    elif tipo == "bico":
        cr.move_to(x - 14, y + 4)
        cr.curve_to(x - 4, y - 8, x + 4, y - 8, x + 14, y + 4)
        cr.stroke()
    elif tipo == "ondulada":
        cr.move_to(x - 24, y)
        for i in range(1, 7):
            cr.line_to(x - 24 + i * 8, y + (6 if i % 2 else -6))
        cr.stroke()


def rubor(cr, a=0.45):
    for dx in (-95, 95):
        elipse(cr, CX + dx, CAB_Y + 90, 26, 14)
        cor(cr, "rubor", a)
        cr.fill()


def texto(cr, s, x, y, tam, nome="olho", ang=0.0):
    cr.save()
    cr.translate(x, y)
    cr.rotate(ang)
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(tam)
    cor(cr, nome)
    cr.move_to(0, 0)
    cr.show_text(s)
    cr.restore()


def estrela(cr, x, y, r, nome="amarelo"):
    cr.move_to(x, y - r)
    for i in range(1, 8):
        rr = r if i % 2 == 0 else r * 0.35
        a = -math.pi / 2 + i * math.pi / 4
        cr.line_to(x + math.cos(a) * rr, y + math.sin(a) * rr)
    cr.close_path()
    cor(cr, nome)
    cr.fill()


POSES = {
    # pose: (braços, olhos, sobrancelhas, boca, extras)
    "parada": ([(-1, 15), (1, 15)], "meio", None, "sorriso", []),
    "ouvindo": ([(-1, 15), (1, 150)], "aberto", "alta", "aberta", ["brilho_azul"]),
    "pensando": ([(-1, 15), (1, 165)], "aberto", "alta", "reta", ["bolinhas"]),
    "falando": ([(-1, 15), (1, 110)], "aberto", None, "aberta", []),
    "perguntando": ([(-1, 15), (1, 140)], "meio", "alta", "reta", ["interrogacao", "brilho_amarelo"]),
    "brava": ([(-1, 40), (1, 40)], "meio", "brava", "bico", ["raiva"]),
    "dormindo": ([(-1, 10), (1, 10)], "dormindo", None, "reta", ["zzz"]),
    "bocejando": ([(-1, 170), (1, 170)], "fechado", None, "grande", []),
    "feliz": ([(-1, 15), (1, 15)], "fechado", None, "sorriso", ["estrelas", "rubor"]),
    "surpresa": ([(-1, 130), (1, 130)], "arregalado", "alta", "aberta", ["exclamacao"]),
    "envergonhada": ([(-1, 25), (1, 25)], "meio", "triste", "ondulada", ["rubor_forte", "gota"]),
    "triste": ([(-1, 10), (1, 10)], "aberto", "triste", "triste", ["lagrima"]),
    "comemorando": ([(-1, 160), (1, 160)], "fechado", None, "grande", ["confete"]),
    "confusa": ([(-1, 15), (1, 165)], "espiral", None, "ondulada", ["interrogacoes"]),
}


def extras(cr, lista):
    for e in lista:
        if e in ("rubor", "rubor_forte"):
            rubor(cr, 0.45 if e == "rubor" else 0.8)
        elif e == "zzz":
            for i, (x, y, t) in enumerate([(470, 150, 40), (510, 105, 52), (555, 55, 64)]):
                texto(cr, "z", x, y, t, "azul")
        elif e == "bolinhas":
            for x, y, r in [(470, 110, 10), (500, 80, 15), (540, 45, 22)]:
                cr.arc(x, y, r, 0, 2 * math.pi)
                preencher_contorno(cr, "branco", 4)
        elif e == "interrogacao":
            cr.rectangle(470, 330, 70, 90)
            preencher_contorno(cr, "branco", 5)
            texto(cr, "?", 488, 400, 70)
        elif e == "interrogacoes":
            texto(cr, "?", 470, 110, 70, "azul", 0.2)
            texto(cr, "?", 110, 120, 56, "azul", -0.2)
        elif e == "exclamacao":
            texto(cr, "!", 470, 100, 90, "amarelo", 0.15)
        elif e == "raiva":
            for a in range(4):
                cr.save()
                cr.translate(450, 110)
                cr.rotate(a * math.pi / 2)
                cr.move_to(8, 8)
                cr.curve_to(30, 10, 10, 30, 8, 8)
                cor(cr, "vermelho")
                cr.set_line_width(9)
                cr.stroke()
                cr.restore()
        elif e == "gota":
            cr.move_to(450, 150)
            cr.curve_to(430, 190, 470, 190, 450, 150)
            preencher_contorno(cr, "azul", 4)
        elif e == "lagrima":
            for dx in (-60, 60):
                cr.move_to(CX + dx + 10, CAB_Y + 80)
                cr.curve_to(CX + dx - 6, CAB_Y + 115, CX + dx + 26, CAB_Y + 115, CX + dx + 10, CAB_Y + 80)
                cor(cr, "azul", 0.9)
                cr.fill()
        elif e == "estrelas":
            for x, y, r in [(110, 200, 22), (530, 180, 26), (90, 330, 14), (555, 320, 16)]:
                estrela(cr, x, y, r)
        elif e == "confete":
            cores = ["vermelho", "amarelo", "verde", "azul", "cabelo"]
            for i in range(26):
                x = 70 + (i * 97) % 500
                y = 40 + (i * 53) % 260
                cr.save()
                cr.translate(x, y)
                cr.rotate(i * 0.7)
                cr.rectangle(-9, -5, 18, 10)
                cor(cr, cores[i % len(cores)])
                cr.fill()
                cr.restore()


def brilho(cr, nome):
    for r, a in [(60, 0.10), (40, 0.18), (22, 0.28)]:
        elipse(cr, CX, 360, 230 + r, 270 + r)
        cor(cr, nome, a)
        cr.fill()


def desenhar(nome):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(s)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    bracos, tipo_olho, sobr, tipo_boca, ex = POSES[nome]
    if "brilho_azul" in ex:
        brilho(cr, "azul")
    if "brilho_amarelo" in ex:
        brilho(cr, "amarelo")
    corpo(cr, bracos)
    cabeca(cr)
    olhos(cr, tipo_olho)
    sobrancelhas(cr, sobr)
    boca(cr, tipo_boca)
    extras(cr, [e for e in ex if not e.startswith("brilho")])
    return s


def main():
    saida = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "arte-placeholder")
    saida.mkdir(parents=True, exist_ok=True)
    for nome in POSES:
        desenhar(nome).write_to_png(str(saida / f"{nome}.png"))
    print(f"{len(POSES)} poses em {saida}")


if __name__ == "__main__":
    main()
