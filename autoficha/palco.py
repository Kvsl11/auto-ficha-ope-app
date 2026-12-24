"""Peças da tela que mostram o robô trabalhando: a página ao vivo e as etapas."""

import io
import math
import tkinter as tk

from PIL import Image, ImageTk

SETA = (0, 0, 0, 17, 4, 13, 7, 20, 10, 19, 7, 12, 13, 12)
CTRL = 0x4


class Palco(tk.Canvas):
    """A página do Chrome ao vivo, com o cursor do robô por cima.

    Enquanto `livre`, o mouse e o teclado do usuário vão para a página.
    """

    def __init__(self, pai, cor, fundo, borda, fonte):
        super().__init__(pai, bg=fundo, highlightthickness=0, bd=0, takefocus=True)
        self.cor = cor
        self.borda = borda
        self.fonte = fonte
        self.visao = None
        self.livre = False
        self._quadro = None  # (imagem, largura e altura da página)
        self._foto = None
        self._area = (0, 0, 1, 1)  # x, y e tamanho da imagem no palco
        self._refazer = False
        self._cursor = None  # onde o cursor está, em pontos da página
        self._destino = None
        self._legenda = ""
        self._onda = 0
        self._resta = 0

        self.bind("<Configure>", lambda _e: setattr(self, "_refazer", True))
        self.bind("<Motion>", lambda e: self._mouse(e, "mover"))
        self.bind("<ButtonPress-1>", self._apertar)
        self.bind("<B1-Motion>", lambda e: self._mouse(e, "arrastar"))
        self.bind("<Double-Button-1>", lambda e: self._apertar(e, 2))
        self.bind("<Triple-Button-1>", lambda e: self._apertar(e, 3))
        self.bind("<ButtonRelease-1>", lambda e: self._mouse(e, "soltar", self._vezes))
        self.bind("<MouseWheel>", self._rolar)
        self.bind("<Button-4>", lambda e: self._mouse(e, "rolar", 0, -100))
        self.bind("<Button-5>", lambda e: self._mouse(e, "rolar", 0, 100))
        self.bind("<Key>", self._tecla)
        self._vezes = 1

    def ligar(self, visao):
        self.visao = visao
        self._quadro = self._foto = self._cursor = self._destino = None
        self.delete("all")

    def liberar(self, livre):
        self.livre = livre
        self.configure(cursor="hand2" if livre else "arrow")
        if livre:
            self._destino = self._cursor = None
            self.delete("robo")

    def apontar(self, x, y, legenda):
        """O cursor do robô vai até este ponto da página."""
        if self._cursor is None:
            self._cursor = (x, y + 60)
        self._destino = (x, y)
        self._legenda = legenda
        self._onda = 0
        self._resta = 60

    # ---- desenho, chamado pela animação da janela ----

    def atualizar(self):
        novo = self.visao.quadro_novo() if self.visao else None
        if novo:
            self._quadro = (Image.open(io.BytesIO(novo[0])), *novo[1:])
        if self._quadro and (novo or self._refazer):
            self._refazer = False
            self._desenhar_pagina()

    def _desenhar_pagina(self):
        imagem, largura, altura = self._quadro
        w, h = self.winfo_width() - 2, self.winfo_height() - 2
        escala = min(w / largura, h / altura)
        if escala <= 0.02:
            return
        medida = (max(1, int(largura * escala)), max(1, int(altura * escala)))
        self._area = (1 + (w - medida[0]) // 2, 1 + (h - medida[1]) // 2, *medida)
        if imagem.size != medida:
            imagem = imagem.resize(medida, Image.Resampling.BICUBIC, reducing_gap=2)
        self._foto = ImageTk.PhotoImage(imagem, master=self)
        self.delete("pagina")
        self.create_image(*self._area[:2], image=self._foto, anchor="nw", tags="pagina")
        x, y = self._area[:2]
        self.create_rectangle(
            x - 1, y - 1, x + medida[0], y + medida[1], outline=self.borda, tags="pagina"
        )
        self.tag_lower("pagina")

    def mover_cursor(self):
        if self._destino is None or self._quadro is None:
            return
        self.delete("robo")
        if self._resta <= 0:
            return
        self._resta -= 1
        self._cursor = tuple(
            a + (b - a) * 0.45 for a, b in zip(self._cursor, self._destino)
        )
        px, py = self._para_tela(*self._destino)
        self._onda += 1
        if self._onda <= 14:  # onda do clique
            raio = 6 + self._onda * 2
            self.create_oval(
                px - raio, py - raio, px + raio, py + raio,
                outline=self.cor, width=max(1, 4 - self._onda // 4), tags="robo",
            )
        x, y = self._para_tela(*self._cursor)
        pontos = [v + (x if i % 2 == 0 else y) for i, v in enumerate(SETA)]
        self.create_polygon(pontos, fill=self.cor, outline="white", width=1.5, tags="robo")
        if self._legenda:
            # Perto da borda direita, a legenda vai para o outro lado do cursor.
            direita = x < self.winfo_width() * 0.7
            texto = self.create_text(
                x + 24 if direita else x - 14, y + 26, text=self._legenda, fill="white",
                font=self.fonte, anchor="w" if direita else "e", tags="robo",
            )
            a, b, c, d = self.bbox(texto)
            fundo = self.create_rectangle(
                a - 8, b - 4, c + 8, d + 4, fill=self.cor, outline="", tags="robo"
            )
            self.tag_raise(texto, fundo)

    def _para_tela(self, x, y):
        _, largura, altura = self._quadro
        ex, ey, w, h = self._area
        return ex + x * w / largura, ey + y * h / altura

    # ---- mouse e teclado do usuário ----

    def _ponto(self, evento):
        """Ponto da página sob o mouse, ou None."""
        if not (self.livre and self.visao and self._quadro):
            return None
        _, largura, altura = self._quadro
        ex, ey, w, h = self._area
        x, y = (evento.x - ex) / w * largura, (evento.y - ey) / h * altura
        return (round(x), round(y)) if 0 <= x < largura and 0 <= y < altura else None

    def _mouse(self, evento, acao, *mais):
        ponto = self._ponto(evento)
        if ponto:
            self.visao.fazer(getattr(self.visao, acao), *ponto, *mais)

    def _rolar(self, evento):
        # No Windows cada passo vale 120; no Mac, 1.
        passos = evento.delta / 120 if abs(evento.delta) >= 120 else evento.delta
        self._mouse(evento, "rolar", 0, -100 * passos)

    def _apertar(self, evento, vezes=1):
        self.focus_set()
        self._vezes = vezes
        ponto = self._ponto(evento)
        if not ponto:
            return
        visao, onde = self.visao, (evento.x_root, evento.y_root)
        if vezes > 1:
            visao.fazer(visao.apertar, *ponto, vezes)
            return

        def apertar():
            lista = visao.opcoes(*ponto)
            if lista:
                self._lista = (lista, ponto, onde)  # aberta por mostrar_lista
            else:
                visao.apertar(*ponto)

        visao.fazer(apertar)

    _lista = None

    def mostrar_lista(self):
        """Abre aqui a lista suspensa que o usuário clicou na página."""
        if not self._lista:
            return
        (textos, atual), ponto, onde = self._lista
        self._lista = None
        menu = tk.Menu(self, tearoff=False, font=self.fonte)
        for i, texto in enumerate(textos):
            menu.add_command(
                label=("✓ " if i == atual else "    ") + texto,
                columnbreak=i > 0 and i % 25 == 0,
                command=lambda i=i: self.visao
                and self.visao.fazer(self.visao.escolher, *ponto, i),
            )
        menu.tk_popup(*onde)

    def _tecla(self, evento):
        if not (self.livre and self.visao):
            return None
        visao, letra = self.visao, evento.char
        if evento.state & CTRL and not (letra and letra.isprintable()):
            if evento.keysym.lower() == "v":
                try:
                    visao.fazer(visao.colar, self.clipboard_get())
                except tk.TclError:
                    pass  # nada copiado
            elif evento.keysym.lower() == "a":
                visao.fazer(visao.selecionar_tudo)
        else:
            visao.fazer(visao.tecla, evento.keysym, letra)
        return "break"


class Etapas(tk.Canvas):
    """As etapas da ficha atual: feitas, a de agora girando e as que faltam."""

    def __init__(self, pai, nomes, escala, fonte, fonte_atual, cores):
        self.passo = int(38 * escala)
        super().__init__(
            pai, height=self.passo * len(nomes), bg=cores["fundo"], highlightthickness=0, bd=0
        )
        self.nomes, self.escala, self.cores = nomes, escala, cores
        self.fontes = (fonte, fonte_atual)
        self.atual = None
        self.girando = False
        self._giro = 0

    def ir_para(self, numero):
        self.atual = numero
        self._giro = 0
        self.desenhar()

    def animar(self):
        if self.girando and self.atual is not None:
            self._giro += 1
            self.desenhar()

    def desenhar(self):
        self.delete("all")
        e, cores = self.escala, self.cores
        x, raio = 13 * e, 10 * e
        for i, nome in enumerate(self.nomes):
            y = self.passo * (i + 0.5)
            feita = self.atual is not None and i < self.atual
            agora = i == self.atual
            if i:
                self.create_line(
                    x, y - self.passo + raio + 3 * e, x, y - raio - 3 * e,
                    fill=cores["ativa"] if feita or agora else cores["trilho"], width=2 * e,
                )
            caixa = (x - raio, y - raio, x + raio, y + raio)
            if feita:
                self.create_oval(*caixa, fill=cores["ativa"], outline="")
                self.create_line(
                    x - 4.5 * e, y + 0.5 * e, x - 1 * e, y + 4 * e, x + 5 * e, y - 4 * e,
                    fill="white", width=2 * e, capstyle="round", joinstyle="round",
                )
            else:
                self.create_oval(*caixa, outline=cores["trilho"], width=3 * e)
                if agora:
                    self.create_arc(
                        *caixa, start=-self._giro * 13, extent=110, style="arc",
                        outline=cores["ativa"], width=3 * e,
                    )
                    miolo = raio * (0.32 + 0.08 * math.sin(self._giro / 5))
                    self.create_oval(
                        x - miolo, y - miolo, x + miolo, y + miolo, fill=cores["ativa"], outline=""
                    )
            self.create_text(
                x + raio + 12 * e, y, text=nome, anchor="w", font=self.fontes[agora],
                fill=cores["ativa"] if agora else cores["texto"] if feita else cores["apagado"],
            )
