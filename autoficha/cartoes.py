"""Lista de fichas da execução: um cartão para cada uma, a mais nova em cima."""

import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk

ABERTA, CORRIGIDA, CERTA, FALHOU = "aberta", "corrigida", "certa", "falhou"
SUAVIZAR = 4  # desenha maior e reduz: o tkinter sozinho deixa as curvas serrilhadas


class Fichas(tk.Canvas):
    def __init__(self, pai, escala, fontes, cores):
        """fontes: título, texto e etiqueta."""
        super().__init__(pai, bg=cores["fundo"], highlightthickness=0, bd=0)
        self.e, self.cores = escala, cores
        self.fontes = [tkfont.Font(self, font=f) for f in fontes]
        self.passo = int(74 * escala)
        self.fichas = []
        self.vazio = ""
        self.rolado = 0
        self.descida = 0.0  # de 1 a 0 enquanto um cartão novo entra
        self.giro = 0
        self.girando = False
        self._imagens = {}
        self.bind("<Configure>", lambda _e: self.desenhar())
        self.bind("<MouseWheel>", lambda e: self._rolar(-e.delta / 120))
        self.bind("<Button-4>", lambda _e: self._rolar(-1))
        self.bind("<Button-5>", lambda _e: self._rolar(1))

    # ---- o que aconteceu ----

    def limpar(self):
        self.fichas, self.rolado = [], 0
        self.desenhar()

    def dizer(self, texto):
        """Texto mostrado enquanto não há fichas."""
        self.vazio = texto
        if not self.fichas:
            self.desenhar()

    def abrir(self, nome, data):
        self.terminar(FALHOU, "Interrompida")
        self.fichas.append(
            dict(nome=nome, data=data, estado=ABERTA, texto="Abrindo a ficha", valores=())
        )
        self.descida = 1.0
        if self.rolado:  # quem está olhando as antigas continua vendo as mesmas
            self.rolado += self.passo
            self.descida = 0.0
        self.desenhar()

    def mudar(self, **dados):
        if self.fichas:
            self.fichas[-1].update(dados)
            self.desenhar()

    def terminar(self, estado, texto):
        if self.fichas and self.fichas[-1]["estado"] == ABERTA:
            self.mudar(estado=estado, texto=texto)

    # ---- desenho ----

    def animar(self):
        aberta = self.girando and self.fichas and self.fichas[-1]["estado"] == ABERTA
        if self.descida or aberta:
            self.descida = self.descida * 0.72 if self.descida > 0.02 else 0.0
            self.giro += 1
            self.desenhar()

    def _rolar(self, passos):
        maximo = max(0, len(self.fichas) * self.passo - self.winfo_height())
        self.rolado = min(maximo, max(0, self.rolado + int(passos * self.passo)))
        self.desenhar()

    def _imagem(self, chave, largura, altura, pintar):
        if chave not in self._imagens:
            if len(self._imagens) > 60:
                self._imagens.clear()
            s = SUAVIZAR
            grande = Image.new("RGBA", (largura * s, altura * s))
            pintar(ImageDraw.Draw(grande), s)
            self._imagens[chave] = ImageTk.PhotoImage(
                grande.resize((largura, altura), Image.LANCZOS), master=self
            )
        return self._imagens[chave]

    def _caixa(self, x, y, largura, altura, raio, cor, borda=None):
        largura, altura = int(largura), int(altura)

        def pintar(d, s):
            d.rounded_rectangle(
                (0, 0, largura * s - 1, altura * s - 1), raio * s, fill=cor,
                outline=borda, width=int(2 * self.e * s) if borda else 0,
            )

        imagem = self._imagem((largura, altura, cor, borda), largura, altura, pintar)
        self.create_image(int(x), int(y), image=imagem, anchor="nw")

    def _sinal(self, x, y, estado):
        lado, cores = int(34 * self.e), self.cores
        giro = self.giro % 28 if estado == ABERTA else 0

        def pintar(d, s):
            t = lado * s
            if estado == ABERTA:
                m = t * 0.06
                d.arc((m, m, t - m, t - m), 0, 360, fill=cores["trilho"], width=int(t * 0.11))
                a = giro * 360 / 28
                d.arc((m, m, t - m, t - m), a, a + 100, fill=cores["ativa"], width=int(t * 0.11))
                return
            fundo, traco = {
                CORRIGIDA: (cores["ativa"], "white"),
                CERTA: (cores["ativa_clara"], cores["ativa"]),
                FALHOU: (cores["erro_claro"], cores["erro"]),
            }[estado]
            d.ellipse((0, 0, t - 1, t - 1), fill=fundo)
            if estado == FALHOU:
                linhas = [[(0.36, 0.36), (0.64, 0.64)], [(0.64, 0.36), (0.36, 0.64)]]
            else:
                linhas = [[(0.29, 0.52), (0.44, 0.67), (0.72, 0.35)]]
            for linha in linhas:
                pontos = [(px * t, py * t) for px, py in linha]
                d.line(pontos, fill=traco, width=int(t * 0.09), joint="curve")
                r = t * 0.045
                for px, py in pontos:
                    d.ellipse((px - r, py - r, px + r, py + r), fill=traco)

        imagem = self._imagem(("sinal", estado, giro), lado, lado, pintar)
        self.create_image(int(x), int(y), image=imagem)

    def _caber(self, texto, fonte, largura):
        if fonte.measure(texto) <= largura:
            return texto
        while texto and fonte.measure(texto + "…") > largura:
            texto = texto[:-1]
        return texto + "…"

    def desenhar(self):
        self.delete("all")
        largura, altura = self.winfo_width(), self.winfo_height()
        if largura < 50:
            return
        if not self.fichas:
            self.create_text(
                largura / 2, altura / 2, text=self.vazio, fill=self.cores["suave"],
                font=self.fontes[1], width=largura * 0.7, justify="center",
            )
            return
        inicio = -self.rolado - self.descida * self.passo
        for i, ficha in enumerate(reversed(self.fichas)):
            y = inicio + i * self.passo
            if y > altura:
                break
            if y + self.passo > 0:
                self._cartao(ficha, y, largura - int(10 * self.e))
        total = len(self.fichas) * self.passo
        if total > altura + self.passo // 4:
            barra = max(30 * self.e, altura * altura / total)
            topo = (altura - barra) * min(1, self.rolado / max(1, total - altura))
            self._caixa(
                largura - 5 * self.e, topo, 5 * self.e, barra, 2.5 * self.e, self.cores["trilho"]
            )

    def _cartao(self, ficha, y, largura):
        e, cores, (titulo, texto, etiqueta) = self.e, self.cores, self.fontes
        aberta, altura = ficha["estado"] == ABERTA, self.passo - int(8 * e)
        self._caixa(0, y, largura, altura, 14 * e, "white", cores["ativa"] if aberta else None)
        meio = y + altura / 2
        self._sinal(34 * e, meio, ficha["estado"])

        # Etiquetas à direita; se a janela for estreita, só as que couberem.
        x = largura - 16 * e
        etiquetas = [f"{n} {v}" for n, v in ficha["valores"]]
        for rotulo in reversed(etiquetas):
            l = etiqueta.measure(rotulo) + 22 * e
            if x - l < largura * 0.45:
                break
            x -= l
            self._caixa(x, meio - 14 * e, l, 28 * e, 14 * e, cores["ativa_clara"])
            self.create_text(
                x + l / 2, meio, text=rotulo, font=etiqueta, fill=cores["ativa_escura"]
            )
            x -= 6 * e

        esquerda, cabe = 64 * e, x - 74 * e
        self.create_text(
            esquerda, meio - 11 * e, anchor="w", font=titulo, fill=cores["texto"],
            text=self._caber(ficha["nome"], titulo, cabe),
        )
        partes = [p for p in (ficha["texto"], ficha["data"]) if p]
        self.create_text(
            esquerda, meio + 12 * e, anchor="w", font=texto,
            fill=cores["ativa"] if aberta else cores["erro"] if ficha["estado"] == FALHOU
            else cores["suave"],
            text=self._caber("   ".join(partes), texto, cabe),
        )
