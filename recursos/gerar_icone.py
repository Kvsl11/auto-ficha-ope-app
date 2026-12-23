"""Gera icone.ico e icone.png (só é preciso rodar de novo se quiser mudar o desenho)."""

from pathlib import Path

from PIL import Image, ImageDraw

L = 512
imagem = Image.new("RGBA", (L, L))
d = ImageDraw.Draw(imagem)
d.rounded_rectangle((16, 16, 496, 496), 96, fill="#2F7A72")
d.rounded_rectangle((136, 96, 376, 416), 24, fill="white")
for y in (160, 216):
    d.rounded_rectangle((176, y, 336, y + 22), 11, fill="#9CC4BF")
d.line((184, 322, 236, 370, 332, 278), fill="#2F7A72", width=34, joint="curve")
imagem.save(Path(__file__).with_name("icone.png"))
imagem.save(
    Path(__file__).with_name("icone.ico"),
    sizes=[(t, t) for t in (16, 24, 32, 48, 64, 128, 256)],
)
