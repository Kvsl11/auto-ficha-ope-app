"""Janela do app."""

import logging
import queue
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox

import customtkinter as ctk

from . import VERSAO, atualizador, automacao, config, credenciais, rede

log = logging.getLogger(__name__)

FUNDO = "#EEF3F2"
CARTAO = "#FFFFFF"
BORDA = "#D5DFDD"
TEXTO = "#20302E"
SUAVE = "#5C6E6B"
VERDE = "#2F7A72"
VERDE_ESCURO = "#235D57"
VERDE_CLARO = "#DCEDEA"
VERMELHO = "#B3261E"
VERMELHO_ESCURO = "#8C1D18"
AMBAR = "#95590A"
AMBAR_CLARO = "#FFF1DB"

CORES_LOG = {"info": SUAVE, "ok": VERDE, "aviso": AMBAR, "erro": VERMELHO}

ESTADOS = {
    automacao.OCIOSO: ("Pronto para iniciar", SUAVE),
    automacao.ABRINDO: ("Abrindo o portal", AMBAR),
    automacao.EXECUTANDO: ("Executando", VERDE),
    automacao.PAUSADO: ("Pausado", AMBAR),
    automacao.AGUARDANDO: ("Aguardando você", AMBAR),
    automacao.PARANDO: ("Parando", VERMELHO),
}

INTERVALO_CONTROLE = 120
INTERVALO_ATUALIZACAO = 30 * 60


class Janela(ctk.CTk):
    def __init__(self, servicos=True):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=FUNDO)
        self.title(f"{config.TITULO}  {VERSAO}")
        self._posicionar(1080, 660)
        self.minsize(900, 560)
        if config.WINDOWS:
            self.iconbitmap(str(config.recurso("icone.ico")))

        self.eventos = queue.Queue()
        self.robo = automacao.Automacao(lambda *evento: self.eventos.put(evento))
        self.usuario_mexeu = False
        self.atualizacao_pronta = None
        self.bloqueado = False
        self.fechando = False
        self.inicio = None

        self._montar()
        self._preencher_credenciais()
        self._mostrar_estado(automacao.OCIOSO)

        self.bind("<Return>", lambda _e: self._iniciar())
        self.bind("<Escape>", lambda _e: self.robo.pausar())
        self.bind("<Key>", self._registrar_uso, add="+")
        self.bind("<Button>", self._registrar_uso, add="+")
        self.protocol("WM_DELETE_WINDOW", self._fechar)

        self._ciclo = self.after(80, self._ler_eventos)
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
        self.grid_rowconfigure(2, weight=1)

        topo = ctk.CTkFrame(self, fg_color=VERDE, corner_radius=0)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew")
        ctk.CTkLabel(
            topo, text=config.TITULO, text_color="white", font=self._fonte(19, True)
        ).pack(side="left", padx=20, pady=12)
        self.rotulo_versao = ctk.CTkLabel(
            topo, text=f"Versão {VERSAO}", text_color="white", font=self._fonte(13)
        )
        self.rotulo_versao.pack(side="right", padx=20)

        # Só aparece quando há algo a dizer (atualização ou bloqueio).
        self.faixa = ctk.CTkFrame(self, fg_color=VERDE_CLARO, corner_radius=0)
        self.faixa_texto = ctk.CTkLabel(self.faixa, text="", font=self._fonte(13, True))
        self.faixa_texto.pack(side="left", padx=20, pady=9)
        self.faixa_botao = ctk.CTkButton(
            self.faixa,
            text="Reiniciar agora",
            width=130,
            text_color="white",
            fg_color=VERDE,
            hover_color=VERDE_ESCURO,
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

    def _cartao(self, pai, titulo):
        cartao = ctk.CTkFrame(
            pai, fg_color=CARTAO, border_color=BORDA, border_width=1, corner_radius=8
        )
        ctk.CTkLabel(
            cartao, text=titulo, text_color=TEXTO, font=self._fonte(14, True)
        ).pack(anchor="w", padx=16, pady=(9, 2))
        return cartao

    def _campo(self, pai, rotulo, **opcoes):
        ctk.CTkLabel(
            pai, text=rotulo, text_color=SUAVE, font=self._fonte(12), height=20
        ).pack(anchor="w")
        campo = ctk.CTkEntry(
            pai,
            height=32,
            fg_color="white",
            border_color=BORDA,
            border_width=1,
            text_color=TEXTO,
            font=self._fonte(13),
            **opcoes,
        )
        campo.pack(fill="x")
        campo.bind("<FocusIn>", lambda _e: campo.configure(border_color=VERDE), add="+")
        campo.bind("<FocusOut>", lambda _e: campo.configure(border_color=BORDA), add="+")
        return campo

    def _caixa(self, pai, texto, variavel, comando=None):
        return ctk.CTkCheckBox(
            pai,
            text=texto,
            variable=variavel,
            command=comando,
            text_color=TEXTO,
            font=self._fonte(12),
            fg_color=VERDE,
            hover_color=VERDE_ESCURO,
            border_color=SUAVE,
            border_width=2,
            checkbox_width=18,
            checkbox_height=18,
        )

    def _montar_formulario(self):
        lado = ctk.CTkFrame(self, fg_color="transparent", width=370)
        lado.grid(row=2, column=0, sticky="ns", padx=(16, 8), pady=14)

        acesso = self._cartao(lado, "Acesso ao portal")
        acesso.pack(fill="x")
        corpo = ctk.CTkFrame(acesso, fg_color="transparent")
        corpo.pack(fill="x", padx=16, pady=(0, 12))
        self.campo_usuario = self._campo(corpo, "Usuário", width=336)
        self.campo_senha = self._campo(corpo, "Senha", show="•")
        opcoes = ctk.CTkFrame(corpo, fg_color="transparent")
        opcoes.pack(fill="x", pady=(9, 0))
        self.var_salvar = tk.BooleanVar(self)
        self.var_mostrar = tk.BooleanVar(self)
        self.caixa_salvar = self._caixa(opcoes, "Lembrar neste computador", self.var_salvar)
        self.caixa_salvar.pack(side="left")
        self._caixa(
            opcoes,
            "Mostrar senha",
            self.var_mostrar,
            lambda: self.campo_senha.configure(show="" if self.var_mostrar.get() else "•"),
        ).pack(side="right")

        fichas = self._cartao(lado, "Preenchimento das fichas")
        fichas.pack(fill="x", pady=(10, 0))
        corpo = ctk.CTkFrame(fichas, fg_color="transparent")
        corpo.pack(fill="x", padx=16, pady=(0, 12))
        self.modo = ctk.CTkSegmentedButton(
            corpo,
            values=["Zeradas", "Parciais"],
            command=lambda _v: self._ajustar_modo(),
            height=32,
            font=self._fonte(13, True),
            fg_color="#E3EAE9",
            unselected_color="#E3EAE9",
            unselected_hover_color=VERDE_CLARO,
            selected_color="#9FD0C9",
            selected_hover_color="#8CC4BC",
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
            wraplength=330,
            height=34,
        )
        self.ajuda_modo.pack(fill="x")
        grade = ctk.CTkFrame(corpo, fg_color="transparent")
        grade.pack(fill="x")
        self.campos_valor = []
        for coluna, nome in enumerate(automacao.NOMES):
            grade.grid_columnconfigure(coluna, weight=1, uniform="valor")
            celula = ctk.CTkFrame(grade, fg_color="transparent")
            celula.grid(row=0, column=coluna, sticky="ew", padx=(0 if coluna == 0 else 8, 0))
            self.campos_valor.append(self._campo(celula, nome, width=80))
        self.var_tela_cheia = tk.BooleanVar(self, value=True)
        self.caixa_tela = self._caixa(corpo, "Abrir o Chrome em tela cheia", self.var_tela_cheia)
        self.caixa_tela.pack(anchor="w", pady=(11, 0))

        botoes = ctk.CTkFrame(lado, fg_color="transparent")
        botoes.pack(fill="x", pady=(12, 0))
        self.botao_principal = ctk.CTkButton(
            botoes,
            height=42,
            font=self._fonte(14, True),
            fg_color=VERDE,
            hover_color=VERDE_ESCURO,
            text_color="white",
            text_color_disabled="#E6EFEE",
        )
        self.botao_principal.pack(side="left", fill="x", expand=True)
        self.botao_parar = ctk.CTkButton(
            botoes,
            text="Parar",
            width=100,
            height=42,
            font=self._fonte(14, True),
            fg_color=VERMELHO,
            hover_color=VERMELHO_ESCURO,
            text_color="white",
            command=self.robo.parar,
        )

    def _montar_atividade(self):
        cartao = ctk.CTkFrame(
            self, fg_color=CARTAO, border_color=BORDA, border_width=1, corner_radius=8
        )
        cartao.grid(row=2, column=1, sticky="nsew", padx=(8, 16), pady=14)
        cartao.grid_columnconfigure(0, weight=1)
        cartao.grid_rowconfigure(2, weight=1)

        self.rotulo_estado = ctk.CTkLabel(
            cartao, text="", font=self._fonte(18, True), anchor="w"
        )
        self.rotulo_estado.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 0))
        self.rotulo_numeros = ctk.CTkLabel(
            cartao, text="", text_color=SUAVE, font=self._fonte(13), anchor="w"
        )
        self.rotulo_numeros.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))
        self.numeros = (0, 0)

        self.atividade = ctk.CTkTextbox(
            cartao,
            wrap="word",
            state="disabled",
            fg_color="#F8FAFA",
            text_color=TEXTO,
            border_color=BORDA,
            border_width=1,
            corner_radius=6,
            font=self._fonte(13),
        )
        self.atividade.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 16))
        for nivel, cor in CORES_LOG.items():
            self.atividade.tag_config(nivel, foreground=cor)
        self._escrever_log("info", "Preencha os dados ao lado e clique em Iniciar.")
        self._atualizar_numeros()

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
                fg_color="white" if ligado else "#EDF1F0",
            )

    def _mostrar_estado(self, estado):
        texto, cor = ESTADOS[estado]
        self.rotulo_estado.configure(text=texto, text_color=cor)

        ocioso = estado == automacao.OCIOSO
        ajustavel = estado in (automacao.OCIOSO, automacao.PAUSADO, automacao.AGUARDANDO)
        for item in (self.campo_usuario, self.campo_senha, self.caixa_salvar, self.caixa_tela):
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
        )
        if ocioso or estado == automacao.PARANDO:
            self.botao_parar.pack_forget()
        else:
            self.botao_parar.pack(side="left", padx=(8, 0))

        if estado == automacao.ABRINDO:
            self.inicio = time.monotonic()
        elif ocioso:
            self._atualizar_numeros()
            self.inicio = None

    def _atualizar_numeros(self):
        fichas, linhas = self.numeros
        partes = [f"Fichas salvas: {fichas}", f"Linhas corrigidas: {linhas}"]
        if self.inicio is not None:
            minutos, segundos = divmod(int(time.monotonic() - self.inicio), 60)
            horas, minutos = divmod(minutos, 60)
            partes.append(f"Tempo: {horas:02}:{minutos:02}:{segundos:02}")
        self.rotulo_numeros.configure(text="     ".join(partes))

    def _escrever_log(self, nivel, texto):
        caixa = self.atividade
        no_fim = caixa.yview()[1] > 0.999
        caixa.configure(state="normal")
        caixa.insert("end", f"{datetime.now():%H:%M:%S}   {texto}\n", nivel)
        excesso = int(caixa.index("end-1c").split(".")[0]) - 2000
        if excesso > 0:
            caixa.delete("1.0", f"{excesso}.0")
        caixa.configure(state="disabled")
        if no_fim:  # não puxa a tela de quem rolou para ler algo acima
            caixa.see("end")

    def _mostrar_faixa(self, texto, *, alerta=False, botao=False, progresso=None):
        cor = AMBAR if alerta else VERDE_ESCURO
        self.faixa.configure(fg_color=AMBAR_CLARO if alerta else VERDE_CLARO)
        self.faixa_texto.configure(text=texto, text_color=cor)
        self.faixa_botao.pack_forget()
        self.faixa_barra.pack_forget()
        if botao:
            self.faixa_botao.pack(side="right", padx=20)
        if progresso is not None:
            self.faixa_barra.set(progresso)
            self.faixa_barra.pack(side="right", padx=20)
        self.faixa.grid(row=1, column=0, columnspan=2, sticky="ew")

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
            tela_cheia=self.var_tela_cheia.get(),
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
            messagebox.showwarning(config.TITULO, problema, parent=self)
            return
        self.robo.continuar(dados)

    def _fechar(self, depois=None):
        if self.fechando:
            return
        self.fechando = True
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

    def _ao_contadores(self, valor):
        self.numeros = valor
        self._atualizar_numeros()

    def _ao_alerta(self, texto):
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
