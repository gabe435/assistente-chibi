"""Normaliza poses chibi: fundo branco -> transparente, mesma escala (pela largura
da cabeça), pés na mesma linha de base, quadro fixo. Uso: normaliza_chibi.py ENTRADA SAIDA"""
import cv2, glob, os, sys, numpy as np
SRC, DST = sys.argv[1], sys.argv[2]
CANVAS, BASE, HEAD = 640, 620, 300     # quadro 640x640, pés em y=620, cabeça com 300 px
RENOMEAR = {"question": "perguntando"}
os.makedirs(DST, exist_ok=True)

def sem_fundo(img):
    """alpha=0 no branco conectado à borda (não apaga o branco da faixa/roupa)."""
    h, w = img.shape[:2]
    perto_branco = (np.abs(img.astype(int) - 255).max(axis=2) < 28).astype(np.uint8)
    mask = np.zeros((h + 2, w + 2), np.uint8)
    flood = perto_branco.copy()
    for x, y in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if flood[y, x]:
            cv2.floodFill(flood, mask, (x, y), 2)
    fundo = (flood == 2)
    alpha = np.where(fundo, 0, 255).astype(np.uint8)
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)          # borda suave
    return np.dstack([img, alpha])

def largura_cabeca(img):
    """largura do cabelo: maior região escura, nas linhas do topo dela."""
    escuro = (cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) < 70).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(escuro)
    k = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    ys, xs = (lab == k).nonzero()
    topo = ys < ys.min() + 0.18 * (ys.max() - ys.min())
    linhas = {}
    for y, x in zip(ys[topo], xs[topo]):
        a, b = linhas.get(y, (x, x)); linhas[y] = (min(a, x), max(b, x))
    return max(b - a for a, b in linhas.values())

for f in sorted(glob.glob(os.path.join(SRC, "*.jp*g")) + glob.glob(os.path.join(SRC, "*.png"))):
    nome = os.path.splitext(os.path.basename(f))[0]; nome = RENOMEAR.get(nome, nome)
    img = cv2.imread(f)
    rgba = sem_fundo(img)
    ys, xs = (rgba[:, :, 3] > 20).nonzero()
    rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    esc = HEAD / largura_cabeca(img)
    rgba = cv2.resize(rgba, None, fx=esc, fy=esc, interpolation=cv2.INTER_AREA)
    h, w = rgba.shape[:2]
    if h > BASE or w > CANVAS:                           # efeito grande: encolhe só o necessário
        k = min(BASE / h, CANVAS / w); rgba = cv2.resize(rgba, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        h, w = rgba.shape[:2]; print(f"  aviso: {nome} encolhido {k:.2f}x para caber")
    out = np.zeros((CANVAS, CANVAS, 4), np.uint8)
    x0, y0 = (CANVAS - w) // 2, BASE - h
    out[y0:y0 + h, x0:x0 + w] = rgba
    cv2.imwrite(os.path.join(DST, nome + ".png"), out)
    print(f"{nome:14s} escala {esc:.2f}  -> {w}x{h}")
