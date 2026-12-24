"""Janela do app."""

import logging
import math
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import VERSAO, atualizador, automacao, config, credenciais, preferencias, rede
from .cartoes import CERTA, CORRIGIDA, FALHOU, Fichas
from .palco import Etapas, Palco

log = logging.getLogger(__name__)

FUNDO = "#FFFFFF"
PAINEL = "#F3F7F6"
CAIXA = "#FFFFFF"
TRILHO = "#E3EBE9"
BORDA = "#CBD8D5"
TEXTO = "#1B2B29"
SUAVE = "#566865"
APAGADO = "#687B77"
VERDE = "#2F7A72"
VERDE_HOVER = "#235D57"
VERDE_CLARO = "#DCEDEA"
SOL = "#955600"
SOL_CLARO = "#FFF1D6"
CORAL = "#BE261B"
CORAL_CLARO = "#FCE6E3"

# nível: (marca no início da linha, cor)
NIVEIS = {
    "info": ("›", SUAVE),
    "ok": ("✓", VERDE),
    "aviso": ("!", SOL),
    "erro": ("×", CORAL),
}

ESTADOS = {
    automacao.OCIOSO: ("Pronto para iniciar", SUAVE),
    automacao.ABRINDO: ("Abrindo o portal", SOL),
    automacao.EXECUTANDO: ("Preenchendo as fichas", VERDE),
    automacao.PAUSADO: ("Pausado", SOL),
    automacao.AGUARDANDO: ("Sua vez", SOL),
    automacao.PARANDO: ("Encerrando", CORAL),
}
DETALHES = {
    automacao.OCIOSO: "Preencha os dados ao lado e clique em Iniciar.",
    automacao.ABRINDO: "Entrando com o seu acesso.",
    automacao.EXECUTANDO: "Para pausar, tecle Esc.",
    automacao.PAUSADO: "O Chrome continua aberto. Mude os valores se quiser e clique em Continuar.",
    automacao.PARANDO: "Fechando o Chrome.",
}

INTERVALO_CONTROLE = 120
INTERVALO_ATUALIZACAO = 30 * 60


def misturar(cor, fundo, quanto):
    """Cor entre as duas: o tkinter não tem transparência."""
    pares = zip(bytes.fromhex(cor[1:]), bytes.fromhex(fundo[1:]))
    return "#" + "".join(f"{round(a + (b - a) * quanto):02x}" for a, b in pares)


def _olho(cortado):
    """Olho aberto, ou com um risco: desenhado grande e reduzido, para ficar liso."""
    n = 8  # quantas vezes maior que os 20 pontos finais
    imagem = Image.new("RGBA", (20 * n, 20 * n))
    desenho, traco = ImageDraw.Draw(imagem), round(1.7 * n)

    def curva(sentido):
        return [
            (n * (1.5 + 17 * i / 60), n * (10 + sentido * 6 * math.sin(math.pi * i / 60) ** 0.9))
            for i in range(61)
        ]

    desenho.line(curva(-1) + curva(1)[::-1] + curva(-1)[:2], fill=SUAVE, width=traco, joint="curve")
    desenho.ellipse([7.2 * n, 7.2 * n, 12.8 * n, 12.8 * n], outline=SUAVE, width=traco)
    if cortado:
        risco = [(3.4 * n, 16.6 * n), (16.6 * n, 3.4 * n)]
        # O vão transparente separa o risco do olho.
        desenho.line([(x + 1.5 * n, y + 1.5 * n) for x, y in risco], fill=(0, 0, 0, 0), width=traco)
        desenho.line(risco, fill=SUAVE, width=traco)
        for x, y in risco:
            r = traco / 2
            desenho.ellipse([x - r, y - r, x + r, y + r], fill=SUAVE)
    return ctk.CTkImage(imagem, size=(20, 20))


class CampoSenha(ctk.CTkEntry):
    """Campo com o olhinho: aberto mostra a senha, com um risco a esconde."""

    def __init__(self, pai, **opcoes):
        super().__init__(pai, show="•", **opcoes)
        self.a_vista = False
        self._olhos = {False: _olho(True), True: _olho(False)}
        self.olho = ctk.CTkButton(
            self, text="", image=self._olhos[False], width=32, height=30, corner_radius=8,
            fg_color=opcoes["fg_color"], hover_color=BORDA, command=self.alternar, cursor="hand2",
        )
        self.olho.place(relx=1, x=-5, rely=0.5, anchor="e")

    def _create_grid(self):
        super()._create_grid()  # refeito também quando a escala da tela muda
        margem = self._apply_widget_scaling(self._corner_radius)
        self._entry.grid_configure(padx=(margem, self._apply_widget_scaling(44)))

    def alternar(self):
        self.a_vista = not self.a_vista
        self.configure(show="" if self.a_vista else "•")
        self.olho.configure(image=self._olhos[self.a_vista])


class Janela(ctk.CTk):
    def __init__(self, servicos=True):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=FUNDO)
        self.title(f"{config.TITULO}  {VERSAO}")
        self._posicionar(1140, 700)
        self.minsize(940, 600)
        if config.WINDOWS:
            self.iconbitmap(str(config.recurso("icone.ico")))

        self.eventos = queue.Queue()
        self.robo = automacao.Automacao(lambda *evento: self.eventos.put(evento))
        self.usuario_mexeu = False
        self.atualizacao_pronta = None
        self.bloqueado = False
        self.fechando = False
        self.inicio = None
        self.aviso = ""
        self.fila_log = deque()
        self.digitando = None
        self.visao = None  # o Chrome ao vivo, enquanto o robô trabalha
        self.ampliado = False
        self.tamanho_antes = None
        self.flutuante = None
        self.estado_janela = None  # guardado enquanto o app sai da frente
        self.barra_a_vista = True
        self.lugar_flutuante = None  # onde o usuário arrastou
        self.registros = []  # caixas onde o log é escrito

        self._montar()
        self._preencher_credenciais()
        self._mostrar_estado(automacao.OCIOSO)

        self.bind("<Return>", lambda _e: self._iniciar())
        self.bind("<Escape>", lambda _e: self.robo.pausar())
        self.bind("<Key>", self._registrar_uso, add="+")
        self.bind("<Button>", self._registrar_uso, add="+")
        self.protocol("WM_DELETE_WINDOW", self._fechar)

        self._ciclo = self.after(80, self._ler_eventos)
        self._quadro = 0
        self._animacao = self.after(33, self._animar)
        if servicos:
            threading.Thread(target=self._vigiar_controle, daemon=True).start()
            if config.EMPACOTADO:
                threading.Thread(target=self._vigiar_atualizacoes, daemon=True).start()

    # ---- montagem ----

    def _posicionar(self, largura, altura):
        escala = self._get_window_scaling()
        tela_l = self.winfo_screenwidth() / escala
        tela_a = self.winfo_screenheight() / escala
        largura = int(min(largura, tela_l - 40))
        altura = int(min(altura, tela_a - 90))
        x = int((tela_l - largura) / 2 * escala)
        y = int(max((tela_a - altura) / 2 - 25, 0) * escala)
        self.geometry(f"{largura}x{altura}+{x}+{y}")

    def _montar(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Só aparece quando há algo a dizer (atualização ou bloqueio).
        self.faixa = ctk.CTkFrame(self, fg_color=VERDE_CLARO, corner_radius=0)
        self.faixa_texto = ctk.CTkLabel(self.faixa, text="", font=self._fonte(13, True))
        self.faixa_texto.pack(side="left", padx=20, pady=9)
        self.faixa_botao = ctk.CTkButton(
            self.faixa,
            text="Reiniciar agora",
            width=140,
            height=34,
            corner_radius=10,
            font=self._fonte(13, True),
            text_color="white",
            fg_color=VERDE,
            hover_color=VERDE_HOVER,
            command=self._reiniciar,
        )
        self.faixa_barra = ctk.CTkProgressBar(
            self.faixa, width=220, progress_color=VERDE, fg_color="white"
        )

        self._montar_formulario()
        self._montar_atividade()

    @staticmethod
    def _fonte(tamanho, negrito=False):
        familia = "Segoe UI" if config.WINDOWS else "Roboto"
        return ctk.CTkFont(familia, tamanho, "bold" if negrito else "normal")

    def _fonte_tk(self, tamanho, negrito=False):
        """Para o que é desenhado em Canvas, que não segue a escala do Windows."""
        fonte = self._fonte(tamanho, negrito)
        pontos = -round(tamanho * self._get_window_scaling())
        return (fonte.cget("family"), pontos, "bold" if negrito else "normal")

    def _campo(self, pai, rotulo, tipo=ctk.CTkEntry, **opcoes):
        ctk.CTkLabel(
            pai, text=rotulo, text_color=SUAVE, font=self._fonte(12), height=22
        ).pack(anchor="w")
        campo = tipo(
            pai,
            height=40,
            corner_radius=10,
            fg_color=CAIXA,
            border_color=BORDA,
            border_width=1,
            text_color=TEXTO,
            font=self._fonte(14),
            **opcoes,
        )
        campo.pack(fill="x")
        campo.bind("<FocusIn>", lambda _e: campo.configure(border_color=VERDE), add="+")
        campo.bind("<FocusOut>", lambda _e: campo.configure(border_color=BORDA), add="+")
        return campo

    def _chave(self, pai, texto, variavel, comando=None):
        return ctk.CTkSwitch(
            pai,
            text=texto,
            variable=variavel,
            command=comando,
            text_color=TEXTO,
            font=self._fonte(12),
            switch_width=36,
            switch_height=18,
            fg_color=BORDA,
            progress_color=VERDE,
            button_color=VERDE_HOVER,
            button_hover_color=VERDE_HOVER,
        )

    def _montar_formulario(self):
        self.lado = lado = ctk.CTkFrame(self, fg_color=PAINEL, corner_radius=0)
        lado.grid(row=1, column=0, sticky="ns")
        corpo = ctk.CTkFrame(lado, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=24, pady=(18, 20))

        marca = ctk.CTkFrame(corpo, fg_color="transparent")
        marca.pack(fill="x")
        ctk.CTkLabel(
            marca, text=config.TITULO, text_color=TEXTO, font=self._fonte(20, True)
        ).pack(side="left")
        self.rotulo_versao = ctk.CTkLabel(
            marca, text=f"Versão {VERSAO}", text_color=APAGADO, font=self._fonte(12)
        )
        self.rotulo_versao.pack(side="right")

        # Primeiro o rodapé: em telas baixas, os botões nunca podem sumir.
        botoes = ctk.CTkFrame(corpo, fg_color="transparent")
        botoes.pack(side="bottom", fill="x", pady=(12, 0))
        self.botao_principal = ctk.CTkButton(
            botoes,
            height=50,
            corner_radius=12,
            font=self._fonte(16, True),
            fg_color=VERDE,
            hover_color=VERDE_HOVER,
            text_color="white",
            text_color_disabled=APAGADO,
        )
        self.botao_principal.pack(side="left", fill="x", expand=True)
        self.botao_parar = ctk.CTkButton(
            botoes,
            text="Encerrar",
            width=104,
            height=50,
            corner_radius=12,
            font=self._fonte(16, True),
            fg_color=CORAL_CLARO,
            hover_color="#F8D2CD",
            text_color=CORAL,
            command=self.robo.parar,
        )

        self._montar_andamento(corpo)
        self.formulario = corpo = ctk.CTkFrame(corpo, fg_color="transparent")
        corpo.pack(fill="both", expand=True)
        self._titulo(corpo, "Acesso ao portal", 14)
        self.campo_usuario = self._campo(corpo, "Usuário", width=340)
        self.campo_senha = self._campo(corpo, "Senha", CampoSenha)
        opcoes = ctk.CTkFrame(corpo, fg_color="transparent")
        opcoes.pack(fill="x", pady=(10, 0))
        self.var_salvar = tk.BooleanVar(self)
        self.caixa_salvar = self._chave(opcoes, "Lembrar acesso", self.var_salvar)
        self.caixa_salvar.pack(side="left")

        self._titulo(corpo, "Como preencher", 18)
        self.modo = ctk.CTkSegmentedButton(
            corpo,
            values=["Zeradas", "Parciais"],
            command=lambda _v: self._ajustar_modo(),
            height=42,
            corner_radius=12,
            border_width=4,
            font=self._fonte(14, True),
            fg_color=TRILHO,
            unselected_color=TRILHO,
            unselected_hover_color=BORDA,
            selected_color="white",
            selected_hover_color="white",
            text_color_disabled=SUAVE,
            text_color=TEXTO,
        )
        self.modo.set("Zeradas")
        self.modo.pack(fill="x", pady=(4, 6))
        self.ajuda_modo = ctk.CTkLabel(
            corpo,
            text="",
            text_color=SUAVE,
            font=self._fonte(12),
            justify="left",
            anchor="w",
            wraplength=340,
            height=34,
        )
        self.ajuda_modo.pack(fill="x")
        grade = ctk.CTkFrame(corpo, fg_color="transparent")
        grade.pack(fill="x")
        self.campos_valor = []
        for coluna, nome in enumerate(automacao.NOMES):
            grade.grid_columnconfigure(coluna, weight=1, uniform="valor")
            celula = ctk.CTkFrame(grade, fg_color="transparent")
            celula.grid(row=0, column=coluna, sticky="ew", padx=(0 if coluna == 0 else 10, 0))
            self.campos_valor.append(self._campo(celula, nome, width=80))

        escolhas = preferencias.carregar()
        self.var_fundo = tk.BooleanVar(self, value=escolhas["segundo_plano"])
        self.var_mouse = tk.BooleanVar(self, value=escolhas["mostrar_mouse"])
        self.robo.mostrar_mouse = escolhas["mostrar_mouse"]
        self._chave(
            corpo, "Trabalhar em segundo plano", self.var_fundo, self._mudar_fundo
        ).pack(anchor="w", pady=(16, 0))
        self.ajuda_fundo = ctk.CTkLabel(
            corpo, text="", text_color=SUAVE, font=self._fonte(12), anchor="w", height=20
        )
        self.ajuda_fundo.pack(fill="x")
        self._explicar_fundo()
        self._chave(
            corpo, "Mostrar o cursor do robô no Chrome", self.var_mouse, self._mudar_mouse
        ).pack(anchor="w", pady=(8, 0))

    def _montar_andamento(self, pai):
        """Fica no lugar do formulário enquanto o robô trabalha."""
        self.andamento = ctk.CTkFrame(pai, fg_color="transparent")
        self.rotulo_ficha = ctk.CTkLabel(
            self.andamento, text="", text_color=TEXTO, font=self._fonte(15, True),
            width=340, height=24, anchor="w",
        )
        self.rotulo_ficha.pack(fill="x", pady=(18, 6))
        self.etapas = Etapas(
            self.andamento,
            automacao.ETAPAS,
            self._get_window_scaling(),
            self._fonte_tk(14),
            self._fonte_tk(14, True),
            dict(fundo=PAINEL, trilho=BORDA, ativa=VERDE, texto=TEXTO, apagado=APAGADO),
        )
        self.etapas.pack(fill="x")
        # A ficha de agora: os três campos acendem conforme o robô escreve.
        self.rotulo_acao = ctk.CTkLabel(
            self.andamento, text="", text_color=SUAVE, font=self._fonte(14), height=24, anchor="w"
        )
        self.rotulo_acao.pack(fill="x", pady=(22, 6))
        grade = ctk.CTkFrame(self.andamento, fg_color="transparent")
        grade.pack(fill="x")
        self.escritos = {}
        for coluna, nome in enumerate(automacao.NOMES):
            grade.grid_columnconfigure(coluna, weight=1, uniform="escrito")
            quadro = ctk.CTkFrame(
                grade, fg_color=CAIXA, corner_radius=12, border_width=2, border_color=CAIXA
            )
            quadro.grid(row=0, column=coluna, sticky="ew", padx=(0 if coluna == 0 else 10, 0))
            ctk.CTkLabel(
                quadro, text=nome, text_color=SUAVE, font=self._fonte(12), height=18
            ).pack(padx=8, pady=(10, 0))
            valor = ctk.CTkLabel(
                quadro, text="-", text_color=TEXTO, font=self._fonte(22, True), height=32, width=80
            )
            valor.pack(padx=8, pady=(0, 10))
            self.escritos[nome] = (quadro, valor)

    def _titulo(self, pai, texto, acima):
        ctk.CTkLabel(
            pai, text=texto, text_color=TEXTO, font=self._fonte(15, True), height=24
        ).pack(anchor="w", pady=(acima, 0))

    def _montar_atividade(self):
        area = ctk.CTkFrame(self, fg_color="transparent")
        area.grid(row=1, column=1, sticky="nsew", padx=24, pady=20)
        area.grid_columnconfigure((0, 1, 2), weight=1, uniform="numero")
        area.grid_rowconfigure(3, weight=1)

        topo = ctk.CTkFrame(area, fg_color="transparent")
        topo.grid(row=0, column=0, columnspan=3, sticky="ew")
        botoes = ctk.CTkFrame(topo, fg_color="transparent", width=1, height=1)
        botoes.pack(side="right", padx=(10, 0))
        # Só existem com a tela ampliada, quando o painel da esquerda some.
        self.botao_parar_topo = self._botao(botoes, "Encerrar", self.robo.parar, CORAL_CLARO, CORAL)
        self.botao_continuar_topo = self._botao(
            botoes, "Continuar", self._continuar, VERDE, "white"
        )
        self.botao_ampliar = self._botao(botoes, "Mudar valores", self._alternar_ampliado)
        self.botao_ver = self._botao(botoes, "Ver o Chrome", self._alternar_chrome)
        # O sinal pulsa enquanto o robô trabalha.
        lado = int(44 * self._get_window_scaling())
        self.sinal = tk.Canvas(
            topo, width=lado, height=lado, bg=FUNDO, highlightthickness=0, bd=0
        )
        self.sinal.pack(side="left", padx=(0, 10))
        textos = ctk.CTkFrame(topo, fg_color="transparent")
        textos.pack(side="left", fill="x", expand=True)
        self.rotulo_estado = ctk.CTkLabel(
            textos, text="", font=self._fonte(26, True), anchor="w", height=34
        )
        self.rotulo_estado.pack(fill="x")
        self.rotulo_detalhe = ctk.CTkLabel(
            textos, text="", text_color=SUAVE, font=self._fonte(14), anchor="w",
            justify="left", wraplength=600, height=22,
        )
        self.rotulo_detalhe.pack(fill="x")
        textos.bind(
            "<Configure>",
            lambda e: self.rotulo_detalhe.configure(
                wraplength=max(200, int(e.width / self._get_window_scaling()) - 8)
            ),
        )

        self.barra = ctk.CTkProgressBar(
            area, height=4, corner_radius=2, fg_color=TRILHO, progress_color=VERDE,
            mode="indeterminate", indeterminate_speed=0.6,
        )
        self.barra.set(0)
        self.barra.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(14, 14))

        self.valores = []
        self.quadros_numeros = []
        for coluna, nome in enumerate(("Fichas salvas", "Linhas corrigidas", "Tempo")):
            quadro = ctk.CTkFrame(area, fg_color=PAINEL, corner_radius=14)
            quadro.grid(row=2, column=coluna, sticky="ew", padx=(0 if coluna == 0 else 12, 0))
            self.quadros_numeros.append(quadro)
            valor = ctk.CTkLabel(
                quadro, text="0", text_color=TEXTO, font=self._fonte(32, True), height=40, anchor="w"
            )
            valor.pack(fill="x", padx=18, pady=(12, 0))
            ctk.CTkLabel(
                quadro, text=nome, text_color=SUAVE, font=self._fonte(13), height=20, anchor="w"
            ).pack(fill="x", padx=18, pady=(0, 12))
            self.valores.append(valor)
        self.numeros = (0, 0)
        self.brilho = [0, 0]
        self.aceso = None  # [campo que acabou de ser escrito, quadros que faltam]

        self.atividade = ctk.CTkFrame(area, fg_color=PAINEL, corner_radius=14)
        cabeca = ctk.CTkFrame(self.atividade, fg_color="transparent")
        cabeca.pack(fill="x", padx=(18, 10), pady=(10, 4))
        self.titulo_atividade = ctk.CTkLabel(
            cabeca, text="Fichas", text_color=TEXTO, font=self._fonte(16, True)
        )
        self.titulo_atividade.pack(side="left")
        self.botao_detalhes = ctk.CTkButton(
            cabeca, text="Detalhes", width=96, height=32, corner_radius=8,
            font=self._fonte(13, True), fg_color="transparent", text_color=VERDE,
            hover_color=VERDE_CLARO, command=self._alternar_detalhes,
        )
        self.botao_detalhes.pack(side="right")
        self.lista = Fichas(
            self.atividade,
            self._get_window_scaling(),
            [self._fonte_tk(15, True), self._fonte_tk(13), self._fonte_tk(13, True)],
            dict(fundo=PAINEL, trilho=BORDA, ativa=VERDE, ativa_clara=VERDE_CLARO,
                 ativa_escura=VERDE_HOVER, texto=TEXTO, suave=SUAVE, erro=CORAL,
                 erro_claro=CORAL_CLARO),
        )
        self.lista.pack(fill="both", expand=True, padx=(14, 8), pady=(0, 14))
        self.registro = self._caixa_log(self.atividade, 14, PAINEL, 72)
        self.atividade.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(14, 0))
        self.palco = Palco(area, PAINEL, BORDA, self._fonte_tk(13, True))
        self._escrever_log("info", "Tudo pronto. O andamento aparece aqui.")
        self._atualizar_numeros()

    def _botao(self, pai, texto, comando, fundo=VERDE_CLARO, cor=VERDE_HOVER):
        return ctk.CTkButton(
            pai, text=texto, command=comando, width=112, height=40, corner_radius=10,
            font=self._fonte(14, True), fg_color=fundo, text_color=cor,
            hover_color=misturar(fundo, "#000000", 0.08),
        )

    def _caixa_log(self, pai, tamanho, fundo, tabulacao):
        caixa = ctk.CTkTextbox(
            pai,
            wrap="word",
            state="disabled",
            fg_color=fundo,
            text_color=TEXTO,
            corner_radius=14,
            border_spacing=14 if fundo == PAINEL else 8,
            scrollbar_button_color=BORDA,
            scrollbar_button_hover_color=APAGADO,
            font=self._fonte(tamanho),
            spacing1=3,
            spacing3=3,
        )
        medida = self._get_window_scaling()
        recuo = int((tabulacao + 20) * medida)
        caixa.configure(tabs=(int(tabulacao * medida), recuo))
        caixa.tag_config("hora", foreground=APAGADO)
        caixa.tag_config("linha", lmargin2=recuo)
        for nivel, (_marca, cor) in NIVEIS.items():
            caixa.tag_config(nivel, foreground=cor)
        # O cursor é sempre o último caractere; o texto entra antes dele.
        caixa.configure(state="normal")
        caixa.insert("end", "▌", "cursor")
        caixa.configure(state="disabled")
        self.registros.append(caixa)
        return caixa

    def _alternar_detalhes(self):
        """Troca os cartões das fichas pelo registro escrito, e vice-versa."""
        detalhes = not self.registro.winfo_manager()
        sai, entra = (self.lista, self.registro) if detalhes else (self.registro, self.lista)
        sai.pack_forget()
        entra.pack(fill="both", expand=True, padx=(14, 8), pady=(0, 14))
        if detalhes:
            self.update_idletasks()
            self.registro.see("end")
        self.titulo_atividade.configure(text="Registro" if detalhes else "Fichas")
        self.botao_detalhes.configure(text="Voltar às fichas" if detalhes else "Detalhes")

    # ---- o Chrome ao vivo ----

    def _mudar_fundo(self):
        ligado = self.var_fundo.get()
        preferencias.salvar(segundo_plano=ligado)
        self._explicar_fundo()
        if self.visao and self.visao.visivel == ligado:
            self._alternar_chrome()

    def _mudar_mouse(self):
        self.robo.mostrar_mouse = self.var_mouse.get()
        preferencias.salvar(mostrar_mouse=self.robo.mostrar_mouse)

    def _explicar_fundo(self):
        self.ajuda_fundo.configure(
            text="Ligado: o Chrome só aparece se você pedir."
            if self.var_fundo.get()
            else "Desligado: o Chrome abre em tela cheia."
        )

    def _alternar_chrome(self):
        """Mostra a janela do Chrome ou volta com ela para o segundo plano."""
        visao = self.visao
        if not visao:
            return
        visao.fazer(visao.mostrar, not visao.visivel)
        visao.fazer(self.eventos.put, ("tela", None))

    def _alternar_ampliado(self):
        self._ampliar(not self.ampliado)

    def _ampliar(self, ampliar):
        """A página toma a janela toda, para dar espaço de colocar os filtros."""
        ampliar = ampliar and self.visao is not None and not self.visao.visivel
        if ampliar != self.ampliado:
            self.ampliado = ampliar
            if ampliar and self.state() == "normal":
                self.tamanho_antes = self.geometry()
                self._posicionar(1600, 1000)
            elif not ampliar and self.tamanho_antes:
                if self.state() == "normal":
                    self.geometry(self.tamanho_antes)
                self.tamanho_antes = None
        self._arrumar()

    def _arrumar(self):
        """Mostra as partes da janela que fazem sentido agora."""
        estado, vendo = self.robo.estado, self.visao is not None
        # A página só entra no app na hora de filtrar.
        com_pagina = vendo and estado == automacao.AGUARDANDO and not self.visao.visivel
        trabalhando = estado in (automacao.ABRINDO, automacao.EXECUTANDO, automacao.PARANDO)
        sua_vez = estado in (automacao.PAUSADO, automacao.AGUARDANDO)

        if self.ampliado:
            self.lado.grid_remove()
        else:
            self.lado.grid()
        mostrar, esconder = self.formulario, self.andamento
        if vendo and trabalhando:
            mostrar, esconder = esconder, mostrar
        if not mostrar.winfo_manager():
            esconder.pack_forget()
            mostrar.pack(fill="both", expand=True)

        for parte in (self.barra, *self.quadros_numeros):
            if self.ampliado:
                parte.grid_remove()
            else:
                parte.grid()
        if vendo:
            self.visao.fazer(self.visao.transmitir, com_pagina)
        if com_pagina:
            self.atividade.grid_remove()
            self.palco.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(14, 0))
        else:
            self.palco.grid_remove()
            self.atividade.grid()
        self.palco.liberar(com_pagina)

        self.botao_ampliar.configure(text="Mudar valores" if self.ampliado else "Voltar à página")
        for botao, usar in (
            (self.botao_ver, vendo),
            (self.botao_ampliar, com_pagina),
            (self.botao_continuar_topo, self.ampliado and sua_vez),
            (self.botao_parar_topo, self.ampliado and estado != automacao.PARANDO),
        ):
            botao.pack_forget()
            if usar:
                botao.pack(side="left", padx=(8, 0))
        chrome_visivel = vendo and bool(self.visao.visivel)
        self._mostrar_flutuante(chrome_visivel)
        self._sumir(chrome_visivel)

    def _sumir(self, sumir):
        """Com o Chrome à vista, o app sai da frente; só a barra flutuante fica."""
        if sumir and self.estado_janela is None:
            self.estado_janela = self.state()
            self.withdraw()
        elif not sumir and self.estado_janela is not None:
            antes, self.estado_janela = self.estado_janela, None
            self.deiconify()
            if antes == "zoomed":
                self.state("zoomed")
            self.lift()
            self.focus_force()

    def _acompanhar_chrome(self):
        """A barra só aparece com o Chrome do robô na frente, não sobre outros programas."""
        na_frente = self.visao.na_frente() if self.visao else None
        if na_frente is None:
            return
        self.barra_a_vista = na_frente
        self._posicionar_barra()  # sempre: o Chrome pode ter ido para outra tela

    def _posicionar_barra(self):
        """No centro da parte de baixo da tela, ou onde o usuário a colocou."""
        barra = self.flutuante
        largura = max(barra.winfo_width(), barra.winfo_reqwidth())
        altura = max(barra.winfo_height(), barra.winfo_reqheight())
        esquerda, topo, direita, base = (self.visao and self.visao.tela()) or (
            0, 0, barra.winfo_screenwidth(), barra.winfo_screenheight()
        )
        x, y = self.lugar_flutuante or (
            (esquerda + direita - largura) // 2,
            max(topo, base - altura - 10),
        )
        if not self.barra_a_vista:
            y += 20000  # em vez de esconder: reaparecer tiraria o foco do Chrome
        if (x, y) != (barra.winfo_x(), barra.winfo_y()):
            barra.geometry(f"+{x}+{y}")

    def _mostrar_flutuante(self, mostrar):
        """Com o Chrome em tela cheia, uma barra por cima dele traz os controles."""
        if self.flutuante:
            self.flutuante.destroy()
            self.flutuante = None
        if not mostrar:
            self.lugar_flutuante = None  # na próxima vez, volta ao centro
            return
        estado = self.robo.estado
        texto, cor = ESTADOS[estado]
        self.flutuante = barra = tk.Toplevel(self, bg=BORDA)
        barra.overrideredirect(True)
        barra.attributes("-topmost", True)
        corpo = ctk.CTkFrame(barra, fg_color=FUNDO, corner_radius=0)
        corpo.pack(padx=1, pady=1)
        rotulo = ctk.CTkLabel(
            corpo, text=texto, text_color=cor, font=self._fonte(15, True), cursor="fleur"
        )
        rotulo.pack(side="left", padx=(18, 10), pady=12)
        if estado == automacao.AGUARDANDO:
            ctk.CTkLabel(
                corpo, text=self.aviso, text_color=SUAVE, font=self._fonte(13),
                wraplength=360, justify="left",
            ).pack(side="left", padx=(0, 8), pady=10)
        if estado in (automacao.PAUSADO, automacao.AGUARDANDO):
            self._botao(corpo, "Continuar", self._continuar, VERDE, "white").pack(
                side="left", padx=(8, 0)
            )
        elif estado == automacao.EXECUTANDO:
            self._botao(corpo, "Pausar", self.robo.pausar, VERDE, "white").pack(
                side="left", padx=(8, 0)
            )
        self._chave(corpo, "Cursor", self.var_mouse, self._mudar_mouse).pack(
            side="left", padx=(14, 6)
        )
        self._botao(corpo, "Segundo plano", self._alternar_chrome).pack(
            side="left", padx=(8, 0)
        )
        self._botao(corpo, "Encerrar", self.robo.parar, CORAL_CLARO, CORAL).pack(
            side="left", padx=(8, 12)
        )
        barra.update_idletasks()
        self.barra_a_vista = True
        self._posicionar_barra()
        self._acompanhar_chrome()
        # O tamanho final só é conhecido depois que o Windows aplica a escala da tela.
        barra.bind("<Configure>", lambda e: self._posicionar_barra() if e.widget is barra else None)

        def arrastar(evento):
            self.lugar_flutuante = (evento.x_root - 40, evento.y_root - 20)
            self._posicionar_barra()

        rotulo.bind("<B1-Motion>", arrastar)

    # ---- estado da tela ----

    def _ajustar_modo(self):
        zeradas = self.modo.get() == "Zeradas"
        self.ajuda_modo.configure(
            text="Fichas sem nenhum valor: usa os números digitados abaixo."
            if zeradas
            else "Fichas com linhas faltando: copia os valores da linha "
            "preenchida mais próxima."
        )
        livre = self.robo.estado in (
            automacao.OCIOSO,
            automacao.PAUSADO,
            automacao.AGUARDANDO,
        )
        for campo in self.campos_valor:
            ligado = zeradas and livre
            campo.configure(
                state="normal" if ligado else "disabled",
                fg_color=CAIXA if ligado else PAINEL,
                text_color=TEXTO if ligado else APAGADO,
            )

    def _mostrar_estado(self, estado):
        texto, cor = ESTADOS[estado]
        self.rotulo_estado.configure(
            text=texto, text_color=TEXTO if estado == automacao.OCIOSO else cor
        )
        self.rotulo_detalhe.configure(text=DETALHES.get(estado) or self.aviso)
        self.cor_sinal = cor
        if estado in (automacao.ABRINDO, automacao.EXECUTANDO, automacao.PARANDO):
            self.barra.configure(progress_color=cor)
            self.barra.start()
        else:
            self.barra.stop()
            self.barra.configure(progress_color=TRILHO)

        ocioso = estado == automacao.OCIOSO
        ajustavel = estado in (automacao.OCIOSO, automacao.PAUSADO, automacao.AGUARDANDO)
        for item in (self.campo_usuario, self.campo_senha, self.caixa_salvar):
            item.configure(state="normal" if ocioso else "disabled")
        self.modo.configure(state="normal" if ajustavel else "disabled")
        self._ajustar_modo()

        rotulo, comando = {
            automacao.OCIOSO: ("Iniciar", self._iniciar),
            automacao.EXECUTANDO: ("Pausar", self.robo.pausar),
            automacao.PAUSADO: ("Continuar", self._continuar),
            automacao.AGUARDANDO: ("Continuar", self._continuar),
        }.get(estado, (texto, None))
        self.botao_principal.configure(
            text=rotulo,
            command=comando,
            state="normal" if comando and not self.bloqueado else "disabled",
            fg_color=VERDE if comando and not self.bloqueado else TRILHO,
        )
        if ocioso or estado == automacao.PARANDO:
            self.botao_parar.pack_forget()
        else:
            self.botao_parar.pack(side="left", padx=(10, 0))

        self.etapas.girando = self.lista.girando = estado == automacao.EXECUTANDO
        if estado == automacao.ABRINDO:
            self.lista.limpar()
        elif ocioso:
            self.lista.terminar(FALHOU, "Interrompida")
        if estado in (automacao.OCIOSO, automacao.ABRINDO, automacao.AGUARDANDO):
            self.rotulo_ficha.configure(text="Entrando no portal")
            self.etapas.ir_para(None)
        # Na hora dos filtros, a página ocupa a janela.
        self._ampliar(
            estado == automacao.AGUARDANDO
            and self.visao is not None
            and not self.visao.visivel
        )

        if estado == automacao.ABRINDO:
            self.inicio = time.monotonic()
        elif ocioso:
            self._atualizar_numeros()
            self.inicio = None

    def _atualizar_numeros(self):
        for rotulo, numero in zip(self.valores, self.numeros):
            rotulo.configure(text=str(numero))
        if self.inicio is not None:
            minutos, segundos = divmod(int(time.monotonic() - self.inicio), 60)
            horas, minutos = divmod(minutos, 60)
            self.valores[2].configure(
                text=f"{horas}:{minutos:02}:{segundos:02}" if horas else f"{minutos:02}:{segundos:02}"
            )

    def _escrever_log(self, nivel, texto):
        """Põe na fila; _digitar escreve aos poucos, sem travar a janela."""
        if nivel == "aviso":
            self.aviso = texto
        self.lista.dizer(texto)
        self.fila_log.append((nivel, f"{datetime.now():%H:%M:%S}", texto))

    def _digitar(self):
        if not self.digitando:
            if not self.fila_log:
                return
            nivel, hora, texto = self.fila_log.popleft()
            partes = [(f"{hora}\t", "hora"), (f"{NIVEIS[nivel][0]}\t", nivel)]
            self.digitando = [nivel, texto + "\n"]
        else:
            partes = []
        nivel, resto = self.digitando
        # Com mensagens na fila, digita mais rápido para nunca ficar para trás.
        quantos = len(resto) if len(self.fila_log) > 3 else 2 + 4 * len(self.fila_log)
        partes.append((resto[:quantos], nivel))
        self.digitando = [nivel, resto[quantos:]] if resto[quantos:] else None

        for caixa in self.registros:
            no_fim = caixa.yview()[1] > 0.999
            caixa.configure(state="normal")
            for trecho, marca in partes:
                caixa.insert("end-2c", trecho, (marca, "linha"))
            excesso = int(caixa.index("end-1c").split(".")[0]) - 2000
            if excesso > 0:
                caixa.delete("1.0", f"{excesso}.0")
            caixa.configure(state="disabled")
            if no_fim:  # não puxa a tela de quem rolou para ler algo acima
                caixa.see("end")

    def _animar(self):
        self._quadro += 1
        self._digitar()
        if self._quadro % 2 == 0:
            self._desenhar_sinal()
            self.etapas.animar()
            self.lista.animar()
        if self.visao and self.palco.winfo_viewable() and self._quadro % 2 == 0:
            self.palco.atualizar()
            self.palco.mostrar_lista()
            self.palco.atualizar_ponteiro()
        if self.flutuante and self._quadro % 4 == 0:
            self._acompanhar_chrome()
        if self.aceso:
            self.aceso[1] -= 1
            if self.aceso[1] == 0:
                self.aceso[0].configure(border_color=CAIXA)
                self.aceso = None
        if self._quadro % 16 == 0:
            aceso = self.digitando or self._quadro % 32 == 0
            for caixa in self.registros:
                apagado = caixa.cget("fg_color")
                caixa.tag_config("cursor", foreground=VERDE if aceso else apagado)
        for i, resta in enumerate(self.brilho):
            if resta:
                self.brilho[i] -= 1
                if self.brilho[i] == 0:
                    self.valores[i].configure(text_color=TEXTO)
        self._animacao = self.after(33, self._animar)

    def _desenhar_sinal(self):
        tela, lado = self.sinal, int(self.sinal["width"])
        meio, raio = lado / 2, lado * 0.17
        vivo = self.robo.estado != automacao.OCIOSO
        tela.delete("all")
        if vivo:
            fase = (self._quadro % 48) / 48
            onda = raio + (lado * 0.47 - raio) * fase
            tela.create_oval(
                meio - onda, meio - onda, meio + onda, meio + onda,
                outline=misturar(self.cor_sinal, FUNDO, fase), width=max(1, lado // 20),
            )
            raio *= 1 + 0.08 * math.sin(self._quadro / 7)
        tela.create_oval(
            meio - raio, meio - raio, meio + raio, meio + raio, fill=self.cor_sinal, outline=""
        )

    def _mostrar_faixa(self, texto, *, alerta=False, botao=False, progresso=None):
        cor = SOL if alerta else VERDE_HOVER
        self.faixa.configure(fg_color=SOL_CLARO if alerta else VERDE_CLARO)
        self.faixa_texto.configure(text=texto, text_color=cor)
        self.faixa_botao.pack_forget()
        self.faixa_barra.pack_forget()
        if botao:
            self.faixa_botao.pack(side="right", padx=20)
        if progresso is not None:
            self.faixa_barra.set(progresso)
            self.faixa_barra.pack(side="right", padx=20)
        self.faixa.grid(row=0, column=0, columnspan=2, sticky="ew")

    # ---- ações ----

    def _registrar_uso(self, _evento):
        self.usuario_mexeu = True

    def _preencher_credenciais(self):
        usuario, senha = credenciais.carregar()
        if usuario:
            self.campo_usuario.insert(0, usuario)
            self.campo_senha.insert(0, senha)
            self.var_salvar.set(True)

    def _dados(self):
        fazenda, zona, talhao = (c.get().strip() for c in self.campos_valor)
        zeradas = self.modo.get() == "Zeradas"
        return automacao.Dados(
            usuario=self.campo_usuario.get().strip(),
            senha=self.campo_senha.get(),
            modo=automacao.ZERADAS if zeradas else automacao.PARCIAIS,
            fazenda=fazenda if zeradas else "",
            zona=zona if zeradas else "",
            talhao=talhao if zeradas else "",
            segundo_plano=self.var_fundo.get(),
        )

    def _iniciar(self):
        if self.robo.ativo or self.bloqueado:
            return
        dados = self._dados()
        problema = automacao.validar(dados)
        if problema:
            messagebox.showwarning(config.TITULO, problema, parent=self)
            return
        try:
            if self.var_salvar.get():
                credenciais.salvar(dados.usuario, dados.senha)
            else:
                credenciais.remover()
        except Exception:
            log.exception("Falha ao salvar credenciais")
            self._escrever_log("aviso", "Não foi possível salvar as credenciais.")
        self.robo.iniciar(dados)

    def _continuar(self):
        dados = self._dados()
        problema = automacao.validar_valores(dados)
        if problema:
            self._sumir(False)
            messagebox.showwarning(config.TITULO, problema, parent=self)
            return
        self.robo.continuar(dados)

    def _fechar(self, depois=None):
        if self.fechando:
            return
        self.fechando = True
        self._mostrar_flutuante(False)
        self.withdraw()

        def encerrar():
            self.robo.encerrar()
            self.eventos.put(("sair", depois))

        threading.Thread(target=encerrar, daemon=True).start()

    def _reiniciar(self):
        if self.robo.ativo and not messagebox.askyesno(
            config.TITULO,
            "O robô está em execução e será encerrado. Reiniciar agora?",
            parent=self,
        ):
            return
        self._fechar(lambda: atualizador.abrir(sys.executable, "--reiniciado"))

    # ---- eventos vindos das outras threads ----

    def _ler_eventos(self):
        while True:
            try:
                tipo, valor = self.eventos.get_nowait()
            except queue.Empty:
                break
            if tipo == "sair":
                self.after_cancel(self._animacao)
                self.destroy()
                if valor:
                    valor()
                return
            if not self.fechando:
                try:
                    getattr(self, f"_ao_{tipo}")(valor)
                except Exception:
                    log.exception("Erro ao tratar o evento %s", tipo)
        if self.inicio is not None:
            self._atualizar_numeros()
        self._ciclo = self.after(80, self._ler_eventos)

    def _ao_log(self, valor):
        self._escrever_log(*valor)

    def _ao_estado(self, estado):
        self._mostrar_estado(estado)

    def _ao_visao(self, visao):
        self.visao = visao
        self.palco.ligar(visao)
        if not visao:
            self._ampliar(False)
        self._arrumar()

    def _ao_tela(self, _valor):
        """O Chrome acabou de aparecer ou de ir para o segundo plano."""
        if not self.visao:
            return
        self._ampliar(self.robo.estado == automacao.AGUARDANDO)

    def _ao_etapa(self, numero):
        if numero == 0:
            self.rotulo_ficha.configure(text=f"Ficha {self.robo.fichas + 1}")
            for _quadro, valor in self.escritos.values():
                valor.configure(text="-")
        self.etapas.ir_para(numero)

    def _ao_ficha(self, valor):
        acao, *dados = valor
        if acao == "abrir":
            self.lista.abrir(*dados)
        elif acao == "valores":
            self.lista.mudar(valores=dados[0])
        elif acao == "falhou":
            self.lista.terminar(FALHOU, f"Não concluída: {dados[0]}")
        elif acao == "parada":
            ficha = self.lista.fichas[-1]
            self.lista.mudar(texto=ficha["texto"] + ", continua na lista")
        elif acao == "salva":
            linhas, segundos = dados
            if linhas:
                texto = f"{linhas} {'correção' if linhas == 1 else 'correções'} em {segundos:.0f} s"
                self.lista.terminar(CORRIGIDA, texto)
            else:
                self.lista.terminar(CERTA, "Já estava certa")

    def _ao_foco(self, valor):
        if valor and self.robo.estado == automacao.EXECUTANDO:
            nome = valor.partition(" ")[0]
            fazendo = "Escrevendo" if nome in self.escritos else "Clicando em"
            if self.lista.fichas and self.lista.fichas[-1]["estado"] == "aberta":
                self.lista.mudar(texto=f"{fazendo} {valor}")
        nome, _, numero = valor.partition(" ")
        if nome in self.escritos:
            self.rotulo_acao.configure(text=f"Escrevendo {valor}")
            quadro, rotulo = self.escritos[nome]
            rotulo.configure(text=numero)
            if self.aceso:
                self.aceso[0].configure(border_color=CAIXA)
            quadro.configure(border_color=VERDE)
            self.aceso = [quadro, 14]
        elif valor:
            self.rotulo_acao.configure(text=f"Clicando em {valor}")

    def _ao_contadores(self, valor):
        for i, (antes, agora) in enumerate(zip(self.numeros, valor)):
            if agora > antes:  # acende o número que acabou de subir
                self.valores[i].configure(text_color=VERDE)
                self.brilho[i] = 24
        self.numeros = valor
        self._atualizar_numeros()

    def _ao_alerta(self, texto):
        self._sumir(False)
        self.deiconify()
        self.lift()
        messagebox.showerror(config.TITULO, texto, parent=self)

    def _ao_controle(self, valor):
        ativo, mensagem = valor
        if ativo == (not self.bloqueado):
            return
        self.bloqueado = not ativo
        if self.bloqueado:
            self.robo.parar()
            self._escrever_log("erro", f"Sistema bloqueado: {mensagem}")
            self._mostrar_faixa(f"Sistema bloqueado: {mensagem}", alerta=True)
        else:
            self._escrever_log("ok", "Sistema liberado.")
            self.faixa.grid_remove()
            if self.atualizacao_pronta:
                self._ao_atualizado(self.atualizacao_pronta)
        self._mostrar_estado(self.robo.estado)

    def _ao_baixando(self, valor):
        versao, fracao = valor
        if not self.bloqueado:
            self._mostrar_faixa(f"Baixando a versão {versao}...", progresso=fracao)

    def _ao_atualizado(self, versao):
        self.atualizacao_pronta = versao
        if not self.usuario_mexeu and not self.robo.ativo:
            self._reiniciar()  # acabou de abrir: troca sem incomodar
        elif not self.bloqueado:
            self._mostrar_faixa(
                f"Versão {versao} instalada. Ela entra em uso ao reabrir o app.",
                botao=True,
            )

    def _ao_atualizacao_falhou(self, texto):
        if not self.bloqueado:
            self.faixa.grid_remove()
        self._escrever_log("aviso", f"Atualização não concluída: {texto}")

    # ---- vigias (threads) ----

    def _vigiar_controle(self):
        while True:
            try:
                controle = rede.ler_json(config.URL_CONTROLE)
                self.eventos.put(
                    (
                        "controle",
                        (
                            controle.get("ativo", True) is not False,
                            controle.get("mensagem") or "procure o administrador.",
                        ),
                    )
                )
            except Exception as erro:  # sem internet, o app continua utilizável
                log.warning("Não foi possível consultar o controle: %s", erro)
            time.sleep(INTERVALO_CONTROLE)

    def _vigiar_atualizacoes(self):
        atual = VERSAO
        while True:
            versao = None
            try:
                dados = atualizador.procurar(atual)
                if dados:
                    versao = dados["versao"]
                    self._baixar(dados)
                    atual = versao
            except Exception as erro:
                log.exception("Falha na atualização")
                if versao:  # falha só ao procurar (ex.: sem internet) fica no log
                    self.eventos.put(("atualizacao_falhou", automacao.resumo(erro)))
            time.sleep(INTERVALO_ATUALIZACAO)

    def _baixar(self, dados):
        versao = dados["versao"]
        ultimo = [-1]

        def progresso(fracao):
            if int(fracao * 50) != ultimo[0]:
                ultimo[0] = int(fracao * 50)
                self.eventos.put(("baixando", (versao, fracao)))

        atualizador.baixar_e_instalar(dados, sys.executable, progresso)
        self.eventos.put(("atualizado", versao))
