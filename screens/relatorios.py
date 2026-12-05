import customtkinter as ctk
from tkinter import ttk, messagebox
from datetime import datetime

from database.conexao import banco
from utils import impressora
from utils import config
from utils import busca
from utils import calendario
from utils import tema
from utils import responsivo
from repositorios import motoboys as repositorio_motoboys
from repositorios import fidelidade as repositorio_fidelidade
from repositorios import reimpressao as repositorio_reimpressao

SEM_MOTOBOY = "Retirada (sem motoboy)"


class Relatorios(ctk.CTkFrame):

    def __init__(self, master):
        super().__init__(master)

        self.pack(fill="both", expand=True, padx=20, pady=20)

        self.todos_pedidos = []

        self.criar_interface()
        self.carregar_pedidos()
        self.aplicar_filtro()
        self.atualizar_fidelidade()

    # ======================================================

    def criar_interface(self):

        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True)

        titulo = ctk.CTkLabel(
            self.scroll,
            text="Relatórios e Histórico de Pedidos",
            font=("Arial", 28, "bold")
        )
        titulo.pack(pady=(5, 15))

        topo = ctk.CTkFrame(self.scroll)
        topo.pack(fill="x")

        ctk.CTkLabel(topo, text="Período").grid(row=0, column=0, padx=10, pady=15)

        self.periodo = ctk.CTkSegmentedButton(
            topo,
            values=["Hoje", "7 dias", "Este mês", "Mês anterior", "Tudo"],
            command=self.selecionar_periodo
        )
        self.periodo.set("Hoje")
        self.periodo.grid(row=0, column=1, padx=10)

        ctk.CTkLabel(
            topo, text="🔍 Buscar (cliente ou nº do pedido)"
        ).grid(row=0, column=2, padx=(30, 10))

        self.busca = ctk.CTkEntry(
            topo, width=280, placeholder_text="Ex: João  ou  7"
        )
        self.busca.grid(row=0, column=3, padx=10)
        self.busca.bind("<KeyRelease>", lambda evento: self.aplicar_filtro())

        # ---------------- Filtro por intervalo de datas ----------------
        # Linha própria (não cabe junto com o período em telas 1366px)
        # e dentro de um frame, pra as larguras daqui não mexerem nas
        # colunas do grid de cima. Quando há data inicial e/ou final
        # escolhida, ela manda no filtro; clicar num período volta a
        # valer o período. Escolher só a inicial filtra "a partir de";
        # só a final filtra "até"; as duas juntas dão um intervalo
        # (ex: um mês específico, ou qualquer range arbitrário — pro
        # caso de "mês anterior" já existir um atalho pronto no
        # Período acima, mas nada impede escolher outro intervalo à mão).

        linha_data = ctk.CTkFrame(topo, fg_color="transparent")
        linha_data.grid(row=1, column=0, columnspan=4, sticky="w", padx=10, pady=(0, 6))

        self.data_inicio_filtro = None
        self.data_fim_filtro = None

        ctk.CTkButton(
            linha_data,
            text="📅 Data inicial",
            width=140,
            command=self.abrir_calendario_inicio
        ).pack(side="left")

        ctk.CTkButton(
            linha_data,
            text="📅 Data final",
            width=140,
            command=self.abrir_calendario_fim
        ).pack(side="left", padx=(8, 0))

        self.botao_limpar_data = ctk.CTkButton(
            linha_data,
            text="✖ Limpar",
            width=90,
            fg_color="#777",
            hover_color="#555",
            command=self.limpar_intervalo_filtro
        )
        # Só aparece quando há data inicial/final escolhida (ver
        # atualizar_rotulo_intervalo)

        self.lbl_data_filtro = ctk.CTkLabel(
            topo,
            text="Nenhuma data escolhida (usando o período acima)",
            font=("Arial", 13, "italic"),
            text_color="gray",
            wraplength=900,
            justify="left"
        )
        # Fica na linha de baixo (não dentro de linha_data, ao lado dos
        # botões) porque um intervalo por extenso ("Mostrando de
        # 01/08/2026 até 31/08/2026") junto com eles estourava a
        # largura em 1366px.
        self.lbl_data_filtro.grid(row=2, column=0, columnspan=4, sticky="w", padx=10, pady=(0, 6))

        # Filtro rápido pra achar pedidos que ficaram sem motoboy
        # registrado (esquecimento na hora do pedido, ver "Editar
        # Motoboy" abaixo) — sem ele, com o histórico cheio, procurar
        # os poucos pedidos faltando era manual, um por um. Linha
        # própria, senão não cabia ao lado dos botões de data em
        # 1366px.
        linha_motoboy_filtro = ctk.CTkFrame(topo, fg_color="transparent")
        linha_motoboy_filtro.grid(row=3, column=0, columnspan=4, sticky="w", padx=10, pady=(0, 12))

        self.somente_sem_motoboy = ctk.CTkCheckBox(
            linha_motoboy_filtro,
            text="🛵 Só pedidos sem motoboy",
            command=self.aplicar_filtro
        )
        self.somente_sem_motoboy.pack(side="left")

        # ---------------- Cards de resumo ----------------

        self.cards_frame = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.cards_frame.pack(fill="x", pady=15)

        # Popula com valores zerados só pra existir de verdade (com sua
        # altura real) antes da tabela ser dimensionada logo abaixo —
        # os valores certos vêm de aplicar_filtro() ao final do __init__.
        self.atualizar_cards([])

        # ---------------- Taxa por motoboy no período ----------------
        # Mesmo filtro (período/data/busca) da tabela principal — dá pra
        # ver quanto cada motoboy tem a receber de taxa de entrega.

        bloco_motoboys = ctk.CTkFrame(self.scroll)
        bloco_motoboys.pack(fill="x", pady=(0, 15))

        ctk.CTkLabel(
            bloco_motoboys,
            text="Taxa de Entrega por Motoboy no período",
            font=("Arial", 14, "bold")
        ).pack(anchor="w", padx=15, pady=(10, 6))

        self.tabela_motoboys = ttk.Treeview(
            bloco_motoboys,
            columns=("motoboy", "entregas", "total"),
            show="headings",
            height=4
        )
        self.tabela_motoboys.heading("motoboy", text="Motoboy")
        self.tabela_motoboys.heading("entregas", text="Entregas")
        self.tabela_motoboys.heading("total", text="Taxa total")
        self.tabela_motoboys.column("motoboy", width=260, anchor="w")
        self.tabela_motoboys.column("entregas", width=100, anchor="center")
        self.tabela_motoboys.column("total", width=120, anchor="e")
        self.tabela_motoboys.pack(fill="x", padx=15, pady=(0, 15))

        # ---------------- Programa de Fidelidade (regra 15) ----------------
        # Ao contrário dos cards acima, é histórico vitalício do
        # cliente — não faz sentido filtrar "pedidos de hoje que
        # contam pra fidelidade", então não usa período/data/busca.

        bloco_fidelidade = ctk.CTkFrame(self.scroll)
        bloco_fidelidade.pack(fill="x", pady=(0, 15))

        ctk.CTkLabel(
            bloco_fidelidade,
            text="🎁 Programa de Fidelidade",
            font=("Arial", 14, "bold")
        ).pack(anchor="w", padx=15, pady=(10, 2))

        ctk.CTkLabel(
            bloco_fidelidade,
            text="Histórico total (vitalício) — não é filtrado pelo período/data "
                 "escolhidos acima.",
            font=("Arial", 11),
            text_color="gray"
        ).pack(anchor="w", padx=15, pady=(0, 8))

        self.cards_fidelidade_frame = ctk.CTkFrame(bloco_fidelidade, fg_color="transparent")
        self.cards_fidelidade_frame.pack(fill="x", padx=15, pady=(0, 10))

        ctk.CTkLabel(
            bloco_fidelidade,
            text="Clientes mais fiéis",
            font=("Arial", 13, "bold")
        ).pack(anchor="w", padx=15, pady=(0, 6))

        self.tabela_fidelidade = ttk.Treeview(
            bloco_fidelidade,
            columns=("cliente", "pedidos", "recompensas"),
            show="headings",
            height=5
        )
        self.tabela_fidelidade.heading("cliente", text="Cliente")
        self.tabela_fidelidade.heading("pedidos", text="Pedidos")
        self.tabela_fidelidade.heading("recompensas", text="Recompensas disponíveis")
        self.tabela_fidelidade.column("cliente", width=260, anchor="w")
        self.tabela_fidelidade.column("pedidos", width=100, anchor="center")
        self.tabela_fidelidade.column("recompensas", width=160, anchor="center")
        self.tabela_fidelidade.pack(fill="x", padx=15, pady=(0, 15))

        # ---------------- Ações sobre o pedido selecionado ----------------
        # Criado (e empacotado) antes da tabela só para medir a altura
        # real que ele ocupa; a tabela é inserida visualmente ANTES
        # dele via pack(before=...) logo abaixo.

        acoes_pedido = ctk.CTkFrame(self.scroll, fg_color="transparent")
        acoes_pedido.pack(fill="x", pady=(0, 10))

        botoes_pedido = ctk.CTkFrame(acoes_pedido, fg_color="transparent")
        botoes_pedido.pack(fill="x")

        ctk.CTkButton(
            botoes_pedido,
            text="🔍 Ver Pedido",
            width=140,
            command=self.ver_pedido
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            botoes_pedido,
            text="🖨 Reimprimir Cupom",
            width=170,
            command=self.reimprimir_cupom
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            botoes_pedido,
            text="🚫 Cancelar Pedido Selecionado",
            fg_color=tema.COR_VERMELHO,
            hover_color="#B93601",
            width=240,
            command=self.cancelar_pedido
        ).pack(side="left")

        ctk.CTkButton(
            botoes_pedido,
            text="↩️ Reverter Cancelamento",
            fg_color="#777",
            hover_color="#555",
            width=200,
            command=self.reverter_cancelamento
        ).pack(side="left", padx=(10, 0))

        ctk.CTkButton(
            botoes_pedido,
            text="✏️ Editar Motoboy",
            fg_color="#777",
            hover_color="#555",
            width=170,
            command=self.editar_motoboy
        ).pack(side="left", padx=(10, 0))

        # Texto explicativo abaixo dos botões, e com `wraplength`: ao
        # lado deles e sem quebra, ele esticava a linha para ~1900px e
        # ficava cortado em telas 1366x768.
        ctk.CTkLabel(
            acoes_pedido,
            text="Cancelar devolve automaticamente ao estoque os produtos e "
                 "ingredientes usados no pedido. Reverter faz o inverso, caso "
                 "o cancelamento tenha sido por engano. Editar Motoboy só "
                 "corrige quem ficou com a entrega, sem mexer no resto do "
                 "pedido. Todos pedem a senha de administrador e o pedido "
                 "continua no histórico. Reimprimir só imprime o cupom de "
                 "novo, marcado como 2ª via.",
            font=("Arial", 12),
            text_color="gray",
            wraplength=900,
            justify="left"
        ).pack(anchor="w", pady=(8, 0))

        # ---------------- Zona de perigo: zerar relatórios ----------------

        zona_perigo = ctk.CTkFrame(self.scroll, border_width=1, border_color="#a33")
        zona_perigo.pack(fill="x", pady=(15, 15))

        ctk.CTkLabel(
            zona_perigo,
            text="⚠️ Zona de Perigo",
            font=("Arial", 14, "bold"),
            text_color="#a33"
        ).pack(anchor="w", padx=15, pady=(12, 2))

        ctk.CTkLabel(
            zona_perigo,
            text="Apaga pedidos de verdade do banco de dados. Pede a senha "
                 "cadastrada em Configurações e uma confirmação extra.",
            font=("Arial", 12),
            text_color="gray"
        ).pack(anchor="w", padx=15, pady=(0, 10))

        botoes_perigo = ctk.CTkFrame(zona_perigo, fg_color="transparent")
        botoes_perigo.pack(anchor="w", padx=15, pady=(0, 15))

        ctk.CTkButton(
            botoes_perigo,
            text="🗑 Zerar Pedidos de Hoje",
            fg_color="#c80",
            hover_color="#960",
            width=200,
            command=lambda: self.zerar_pedidos(apenas_hoje=True)
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            botoes_perigo,
            text="🗑 Zerar TODO o Histórico",
            fg_color="#a33",
            hover_color="#822",
            width=200,
            command=lambda: self.zerar_pedidos(apenas_hoje=False)
        ).pack(side="left")

        # ---------------- Tabela ----------------
        # Vem por último na construção (pra já poder medir a altura de
        # tudo que ficou acima E abaixo dela), mas é inserida
        # visualmente antes de "acoes_pedido" via pack(before=...).

        linhas = responsivo.linhas_para_tabela(self, self.scroll, pady_tabela=10)

        self.tabela = ttk.Treeview(
            self.scroll,
            columns=("id", "numero", "data", "hora", "cliente", "total", "pagamento", "motoboy", "status"),
            show="headings",
            height=linhas
        )

        colunas = [
            ("numero", "Nº", 70, "center"),
            ("data", "Data", 90, "center"),
            ("hora", "Hora", 70, "center"),
            ("cliente", "Cliente", 220, "w"),
            ("total", "Total", 100, "e"),
            ("pagamento", "Pagamento", 110, "center"),
            ("motoboy", "Motoboy", 140, "w"),
            ("status", "Status", 100, "center"),
        ]

        for chave, texto, largura, ancora in colunas:
            self.tabela.heading(chave, text=texto)
            self.tabela.column(chave, width=largura, anchor=ancora)

        # Coluna "id" fica fora de displaycolumns: guarda o id do pedido
        # sem mostrar na tela (é só pra saber o que cancelar depois).
        self.tabela["displaycolumns"] = [chave for chave, *_ in colunas]

        self.tabela.tag_configure("cancelado", foreground="gray")

        self.tabela.pack(fill="x", pady=10, before=acoes_pedido)

        responsivo.tornar_dinamica(self, self.scroll, lambda: self.tabela, pady_tabela=10)

    # ======================================================
    # ZERAR RELATÓRIOS (protegido por senha)
    # ======================================================

    def zerar_pedidos(self, apenas_hoje):

        senha_cadastrada = config.obter("senha_reset").strip()

        if not senha_cadastrada:
            messagebox.showwarning(
                "Segurança",
                "Você ainda não cadastrou uma senha de administrador.\n\n"
                "Vá em Configurações → Segurança e cadastre uma senha antes "
                "de usar esta função."
            )
            return

        janela = ctk.CTkInputDialog(
            text="Digite a senha de administrador:",
            title="Confirmar Senha"
        )
        senha_digitada = janela.get_input()

        if senha_digitada is None:
            return

        if senha_digitada != senha_cadastrada:
            messagebox.showerror("Segurança", "Senha incorreta.")
            return

        escopo = (
            "os pedidos de HOJE" if apenas_hoje
            else "TODO o histórico de pedidos (todos os dias)"
        )

        confirmar = messagebox.askyesno(
            "Confirmação final",
            f"Isso vai apagar {escopo} permanentemente do banco de dados.\n\n"
            "Essa ação NÃO pode ser desfeita. Deseja continuar?"
        )

        if not confirmar:
            return

        if apenas_hoje:

            hoje = datetime.now().strftime("%d/%m/%Y")

            pedidos_do_dia = banco.buscar(
                "SELECT id FROM pedidos WHERE data=?", (hoje,)
            )

            for (pedido_id,) in pedidos_do_dia:
                banco.executar(
                    "DELETE FROM itens_pedido WHERE pedido_id=?", (pedido_id,)
                )
                banco.executar(
                    "DELETE FROM movimentos_ingrediente WHERE pedido_id=?", (pedido_id,)
                )

            banco.executar("DELETE FROM pedidos WHERE data=?", (hoje,))

            mensagem = "Os pedidos de hoje foram zerados."

        else:

            banco.executar("DELETE FROM itens_pedido")
            banco.executar("DELETE FROM movimentos_ingrediente")
            banco.executar("DELETE FROM pedidos")

            mensagem = "Todo o histórico de pedidos foi zerado."

        messagebox.showinfo("Relatórios", mensagem)

        self.carregar_pedidos()
        self.aplicar_filtro()

    # ======================================================
    # VER PEDIDO (o que foi vendido naquele pedido)
    # ======================================================

    def ver_pedido(self):

        selecionado = self.tabela.selection()

        if not selecionado:
            messagebox.showwarning(
                "Relatórios",
                "Selecione um pedido na lista para ver os itens."
            )
            return

        pedido_id = self.tabela.item(selecionado[0], "values")[0]

        JanelaDetalhePedido(self, pedido_id)

    # ======================================================
    # REIMPRIMIR CUPOM (2ª via; não mexe em estoque nem caixa)
    # ======================================================

    def reimprimir_cupom(self):

        selecionado = self.tabela.selection()

        if not selecionado:
            messagebox.showwarning(
                "Relatórios",
                "Selecione um pedido na lista para reimprimir o cupom."
            )
            return

        pedido_id = self.tabela.item(selecionado[0], "values")[0]

        try:
            pedido, itens = repositorio_reimpressao.dados_do_pedido(pedido_id)

        except repositorio_reimpressao.ReimpressaoInvalida as erro:
            messagebox.showwarning("Reimprimir Cupom", str(erro))
            return

        try:
            impressora.imprimir_cupom(
                config.obter_dados_loja(), pedido, itens, segunda_via=True
            )

        except Exception as erro:
            messagebox.showerror(
                "Reimprimir Cupom",
                f"Não foi possível imprimir o cupom:\n\n{erro}\n\n"
                "Verifique se a impressora está ligada e selecionada "
                "em Configurações."
            )
            return

        messagebox.showinfo(
            "Reimprimir Cupom",
            f"2ª via do pedido Nº {pedido['numero']:04d} enviada para impressão!"
        )

    # ======================================================
    # CANCELAR PEDIDO (devolve estoque de produto + ingredientes)
    # ======================================================

    def cancelar_pedido(self):

        selecionado = self.tabela.selection()

        if not selecionado:
            messagebox.showwarning(
                "Relatórios",
                "Selecione um pedido na lista para cancelar."
            )
            return

        valores = self.tabela.item(selecionado[0], "values")
        pedido_id, numero, status_atual = valores[0], valores[1], valores[8]

        if status_atual == "Cancelado":
            messagebox.showinfo("Relatórios", f"O pedido Nº {numero} já está cancelado.")
            return

        senha_cadastrada = config.obter("senha_reset").strip()

        if not senha_cadastrada:
            messagebox.showwarning(
                "Segurança",
                "Você ainda não cadastrou uma senha de administrador.\n\n"
                "Vá em Configurações → Segurança e cadastre uma senha antes "
                "de cancelar pedidos."
            )
            return

        janela_senha = ctk.CTkInputDialog(
            text="Digite a senha de administrador para cancelar o pedido:",
            title="Confirmar Senha"
        )
        senha_digitada = janela_senha.get_input()

        if senha_digitada is None:
            return

        if senha_digitada != senha_cadastrada:
            messagebox.showerror("Segurança", "Senha incorreta.")
            return

        confirmar = messagebox.askyesno(
            "Cancelar Pedido",
            f"Cancelar o pedido Nº {numero}?\n\n"
            "O estoque de produtos e de ingredientes usados nesse pedido "
            "será devolvido automaticamente. O pedido continua no "
            "histórico, só marcado como \"Cancelado\" — essa ação não "
            "apaga nada."
        )

        if not confirmar:
            return

        try:
            self.devolver_estoque_pedido(pedido_id)

            # Pedido cancelado não conta pra fidelidade (regra do
            # programa) — estorna o ponto (e a recompensa que ele
            # tiver gerado, se ainda não resgatada) na mesma transação.
            repositorio_fidelidade.estornar_pedido_concluido(pedido_id, banco=banco)

            banco.executar_sem_commit(
                "UPDATE pedidos SET status='Cancelado' WHERE id=?", (pedido_id,)
            )

        except Exception as erro:
            banco.rollback()
            messagebox.showerror(
                "Erro ao cancelar pedido",
                f"Não foi possível cancelar o pedido:\n\n{erro}"
            )
            return

        banco.commit()

        messagebox.showinfo(
            "Relatórios",
            f"Pedido Nº {numero} cancelado. Estoque devolvido."
        )

        self.carregar_pedidos()
        self.aplicar_filtro()
        self.atualizar_fidelidade()

    # ======================================================
    # REVERTER CANCELAMENTO (desfaz um cancelamento feito por engano)
    # ======================================================

    def reverter_cancelamento(self):

        selecionado = self.tabela.selection()

        if not selecionado:
            messagebox.showwarning(
                "Relatórios",
                "Selecione um pedido na lista para reverter o cancelamento."
            )
            return

        valores = self.tabela.item(selecionado[0], "values")
        pedido_id, numero, status_atual = valores[0], valores[1], valores[8]

        if status_atual != "Cancelado":
            messagebox.showinfo("Relatórios", f"O pedido Nº {numero} não está cancelado.")
            return

        senha_cadastrada = config.obter("senha_reset").strip()

        if not senha_cadastrada:
            messagebox.showwarning(
                "Segurança",
                "Você ainda não cadastrou uma senha de administrador.\n\n"
                "Vá em Configurações → Segurança e cadastre uma senha antes "
                "de reverter cancelamentos."
            )
            return

        janela_senha = ctk.CTkInputDialog(
            text="Digite a senha de administrador para reverter o cancelamento:",
            title="Confirmar Senha"
        )
        senha_digitada = janela_senha.get_input()

        if senha_digitada is None:
            return

        if senha_digitada != senha_cadastrada:
            messagebox.showerror("Segurança", "Senha incorreta.")
            return

        confirmar = messagebox.askyesno(
            "Reverter Cancelamento",
            f"Reverter o cancelamento do pedido Nº {numero}?\n\n"
            "O pedido volta a valer como \"Finalizado\", contando de novo "
            "no faturamento, e o estoque de produtos e ingredientes usados "
            "nele será descontado outra vez."
        )

        if not confirmar:
            return

        try:
            self.reconsumir_estoque_pedido(pedido_id)

            # Inverso exato do estorno em cancelar_pedido: devolve o
            # ponto de fidelidade (e a recompensa, se fizer sentido).
            repositorio_fidelidade.reverter_estorno_pedido(pedido_id, banco=banco)

            banco.executar_sem_commit(
                "UPDATE pedidos SET status='Finalizado' WHERE id=?", (pedido_id,)
            )

        except Exception as erro:
            banco.rollback()
            messagebox.showerror(
                "Erro ao reverter cancelamento",
                f"Não foi possível reverter o cancelamento:\n\n{erro}"
            )
            return

        banco.commit()

        messagebox.showinfo(
            "Relatórios",
            f"Cancelamento do pedido Nº {numero} revertido. Estoque descontado novamente."
        )

        self.carregar_pedidos()
        self.aplicar_filtro()
        self.atualizar_fidelidade()

    # ======================================================
    # EDITAR MOTOBOY (corrige um nome esquecido na hora do pedido)
    # ======================================================

    def editar_motoboy(self):

        selecionado = self.tabela.selection()

        if not selecionado:
            messagebox.showwarning(
                "Relatórios",
                "Selecione um pedido na lista para editar o motoboy."
            )
            return

        valores = self.tabela.item(selecionado[0], "values")
        pedido_id, numero = valores[0], valores[1]

        senha_cadastrada = config.obter("senha_reset").strip()

        if not senha_cadastrada:
            messagebox.showwarning(
                "Segurança",
                "Você ainda não cadastrou uma senha de administrador.\n\n"
                "Vá em Configurações → Segurança e cadastre uma senha antes "
                "de editar o motoboy de um pedido."
            )
            return

        janela_senha = ctk.CTkInputDialog(
            text="Digite a senha de administrador para editar o motoboy:",
            title="Confirmar Senha"
        )
        senha_digitada = janela_senha.get_input()

        if senha_digitada is None:
            return

        if senha_digitada != senha_cadastrada:
            messagebox.showerror("Segurança", "Senha incorreta.")
            return

        motoboy_atual = banco.buscar_um(
            """
            SELECT m.nome FROM pedidos p
            LEFT JOIN motoboys m ON m.id = p.motoboy_id
            WHERE p.id = ?
            """,
            (pedido_id,)
        )
        nome_atual = motoboy_atual[0] if motoboy_atual and motoboy_atual[0] else SEM_MOTOBOY

        def ao_salvar():
            self.carregar_pedidos()
            self.aplicar_filtro()

        JanelaEditarMotoboy(self, pedido_id, numero, nome_atual, ao_salvar)

    # ======================================================

    def reconsumir_estoque_pedido(self, pedido_id):
        """Desconta de novo o estoque de produto e ingredientes de um
        pedido que estava cancelado — o inverso exato de
        `devolver_estoque_pedido`, e o mesmo raciocínio de abatimento de
        `Pedidos.gravar_pedido()`. Roda dentro da transação manual de
        `reverter_cancelamento`."""

        agora = datetime.now()
        data_str = agora.strftime("%d/%m/%Y")
        hora_str = agora.strftime("%H:%M")

        itens = banco.buscar(
            "SELECT produto_id, quantidade FROM itens_pedido WHERE pedido_id=?",
            (pedido_id,)
        )

        for produto_id, quantidade in itens:

            banco.executar_sem_commit(
                "UPDATE produtos SET estoque = MAX(0, estoque - ?) WHERE id=?",
                (quantidade, produto_id)
            )

            receita = banco.buscar(
                "SELECT ingrediente_id, quantidade FROM receita_produto WHERE produto_id=?",
                (produto_id,)
            )

            for ingrediente_id, quantidade_unitaria in receita:

                quantidade_total = quantidade_unitaria * quantidade

                banco.executar_sem_commit(
                    "UPDATE ingredientes SET estoque_atual = MAX(0, estoque_atual - ?) WHERE id=?",
                    (quantidade_total, ingrediente_id)
                )

                banco.executar_sem_commit(
                    """
                    INSERT INTO movimentos_ingrediente
                        (ingrediente_id, tipo, quantidade, pedido_id, data, hora)
                    VALUES (?, 'saida', ?, ?, ?, ?)
                    """,
                    (ingrediente_id, quantidade_total, pedido_id, data_str, hora_str)
                )

    # ======================================================

    def devolver_estoque_pedido(self, pedido_id):
        """Devolve ao estoque cada produto vendido no pedido e, se o
        produto tiver receita, também cada ingrediente usado — o
        inverso exato do abatimento feito em `Pedidos.gravar_pedido()`.
        Roda dentro da transação manual de `cancelar_pedido`."""

        agora = datetime.now()
        data_str = agora.strftime("%d/%m/%Y")
        hora_str = agora.strftime("%H:%M")

        itens = banco.buscar(
            "SELECT produto_id, quantidade FROM itens_pedido WHERE pedido_id=?",
            (pedido_id,)
        )

        for produto_id, quantidade in itens:

            banco.executar_sem_commit(
                "UPDATE produtos SET estoque = estoque + ? WHERE id=?",
                (quantidade, produto_id)
            )

            receita = banco.buscar(
                "SELECT ingrediente_id, quantidade FROM receita_produto WHERE produto_id=?",
                (produto_id,)
            )

            for ingrediente_id, quantidade_unitaria in receita:

                quantidade_total = quantidade_unitaria * quantidade

                banco.executar_sem_commit(
                    "UPDATE ingredientes SET estoque_atual = estoque_atual + ? WHERE id=?",
                    (quantidade_total, ingrediente_id)
                )

                banco.executar_sem_commit(
                    """
                    INSERT INTO movimentos_ingrediente
                        (ingrediente_id, tipo, quantidade, pedido_id, data, hora)
                    VALUES (?, 'devolucao', ?, ?, ?, ?)
                    """,
                    (ingrediente_id, quantidade_total, pedido_id, data_str, hora_str)
                )

    # ======================================================

    def carregar_pedidos(self):

        self.todos_pedidos = banco.buscar(
            """
            SELECT p.id, p.numero, p.data, p.hora,
                   COALESCE(c.nome, 'Cliente Balcão'), p.total, p.pagamento, p.status,
                   p.subtotal, p.desconto, p.acrescimo, m.nome
            FROM pedidos p
            LEFT JOIN clientes c ON c.id = p.cliente_id
            LEFT JOIN motoboys m ON m.id = p.motoboy_id
            ORDER BY p.id DESC
            """
        )

    # ======================================================

    def selecionar_periodo(self, valor=None):
        """Clicar num período descarta o intervalo de datas — os dois
        filtros são alternativos, não somados."""

        if self.data_inicio_filtro is not None or self.data_fim_filtro is not None:
            self.data_inicio_filtro = None
            self.data_fim_filtro = None
            self.atualizar_rotulo_intervalo()

        self.aplicar_filtro()

    # ======================================================
    # INTERVALO DE DATAS (data inicial / data final, alternativo ao
    # Período — permite qualquer intervalo arbitrário, ex: um mês
    # específico de anos anteriores, não só os atalhos prontos)
    # ======================================================

    def abrir_calendario_inicio(self):

        calendario.escolher_data(
            self,
            ao_escolher=self.definir_data_inicio,
            data_inicial=self.data_inicio_filtro
        )

    def abrir_calendario_fim(self):

        calendario.escolher_data(
            self,
            ao_escolher=self.definir_data_fim,
            data_inicial=self.data_fim_filtro
        )

    def definir_data_inicio(self, data_texto):

        self.data_inicio_filtro = data_texto

        # Se a inicial ficou depois da final já escolhida, troca as
        # duas em vez de deixar um intervalo invertido (que não bateria
        # com nenhum pedido).
        if self.data_fim_filtro and self._como_data(data_texto) > self._como_data(self.data_fim_filtro):
            self.data_inicio_filtro, self.data_fim_filtro = self.data_fim_filtro, self.data_inicio_filtro

        self.atualizar_rotulo_intervalo()
        self.aplicar_filtro()

    def definir_data_fim(self, data_texto):

        self.data_fim_filtro = data_texto

        if self.data_inicio_filtro and self._como_data(data_texto) < self._como_data(self.data_inicio_filtro):
            self.data_inicio_filtro, self.data_fim_filtro = self.data_fim_filtro, self.data_inicio_filtro

        self.atualizar_rotulo_intervalo()
        self.aplicar_filtro()

    def limpar_intervalo_filtro(self):

        self.data_inicio_filtro = None
        self.data_fim_filtro = None
        self.atualizar_rotulo_intervalo()
        self.aplicar_filtro()

    @staticmethod
    def _como_data(texto):
        return datetime.strptime(texto, "%d/%m/%Y")

    def atualizar_rotulo_intervalo(self):

        inicio = self.data_inicio_filtro
        fim = self.data_fim_filtro

        if inicio and fim:
            texto = f"Mostrando apenas {inicio}" if inicio == fim else f"Mostrando de {inicio} até {fim}"
        elif inicio:
            texto = f"Mostrando a partir de {inicio}"
        elif fim:
            texto = f"Mostrando até {fim}"
        else:
            texto = None

        if texto:
            self.lbl_data_filtro.configure(
                text=texto,
                text_color=tema.COR_LARANJA,
                font=("Arial", 13, "bold")
            )
            self.botao_limpar_data.pack(side="left", padx=(8, 0))
        else:
            self.lbl_data_filtro.configure(
                text="Nenhuma data escolhida (usando o período acima)",
                text_color="gray",
                font=("Arial", 13, "italic")
            )
            self.botao_limpar_data.pack_forget()

    # ======================================================

    def aplicar_filtro(self):

        agora = datetime.now()
        periodo = self.periodo.get()
        termo = self.busca.get().strip().lower()

        # Mês anterior: dezembro do ano anterior quando "agora" é
        # janeiro, senão o mês anterior no mesmo ano.
        mes_anterior = agora.month - 1 or 12
        ano_do_mes_anterior = agora.year - 1 if agora.month == 1 else agora.year

        inicio_dt = self._como_data(self.data_inicio_filtro) if self.data_inicio_filtro else None
        fim_dt = self._como_data(self.data_fim_filtro) if self.data_fim_filtro else None

        filtrados = []

        for pedido_id, numero, data, hora, cliente, total, pagamento, status, subtotal, desconto, acrescimo, motoboy in self.todos_pedidos:

            try:
                data_dt = datetime.strptime(data, "%d/%m/%Y")
            except (ValueError, TypeError):
                data_dt = None

            # Intervalo de datas escolhido no calendário manda no
            # filtro; sem ele, vale o período selecionado.
            if inicio_dt or fim_dt:

                if data_dt is None:
                    continue

                if inicio_dt and data_dt.date() < inicio_dt.date():
                    continue

                if fim_dt and data_dt.date() > fim_dt.date():
                    continue

            else:

                if periodo == "Hoje" and data_dt and data_dt.date() != agora.date():
                    continue

                if periodo == "7 dias" and data_dt and (agora - data_dt).days > 7:
                    continue

                if periodo == "Este mês" and data_dt and (
                    data_dt.month != agora.month or data_dt.year != agora.year
                ):
                    continue

                if periodo == "Mês anterior" and data_dt and (
                    data_dt.month != mes_anterior or data_dt.year != ano_do_mes_anterior
                ):
                    continue

            if termo:
                if not busca.contem(termo, cliente) and termo not in str(numero):
                    continue

            if self.somente_sem_motoboy.get() and motoboy:
                continue

            filtrados.append((
                pedido_id, numero, data, hora, cliente, total, pagamento, status,
                subtotal, desconto, acrescimo, motoboy
            ))

        for linha in self.tabela.get_children():
            self.tabela.delete(linha)

        for pedido_id, numero, data, hora, cliente, total, pagamento, status, subtotal, desconto, acrescimo, motoboy in filtrados:

            cancelado = status == "Cancelado"

            self.tabela.insert(
                "", "end",
                values=(
                    pedido_id, f"{numero:04d}", data, hora, cliente,
                    f"R$ {total:.2f}", pagamento, motoboy or SEM_MOTOBOY,
                    status or "Finalizado"
                ),
                tags=("cancelado",) if cancelado else ()
            )

        # Cards de resumo só contam pedidos não cancelados, senão o
        # faturamento ficaria inflado com vendas que foram desfeitas.
        validos = [p for p in filtrados if p[7] != "Cancelado"]

        self.atualizar_cards(validos)
        self.atualizar_motoboys(validos)

    # ======================================================

    def atualizar_cards(self, filtrados):

        for widget in self.cards_frame.winfo_children():
            widget.destroy()

        # Total pago pelo cliente (produtos + taxa) x venda de produtos x
        # taxa de motoboy, separados pelo mesmo motivo do Caixa: a taxa de
        # entrega só repassa pro motoboy, não é faturamento da pastelaria.
        # Respeita o período selecionado (Hoje / 7 dias / Este mês / Tudo),
        # então dá pra ver o total semanal e mensal de cada um.
        total_geral = sum(p[5] for p in filtrados)
        total_vendas = sum((p[8] or 0.0) - (p[9] or 0.0) for p in filtrados)
        total_motoboy = sum(p[10] or 0.0 for p in filtrados)
        quantidade = len(filtrados)
        ticket_medio = total_geral / quantidade if quantidade else 0.0

        self.card(self.cards_frame, "Pedidos no período", str(quantidade), 0)
        self.card(self.cards_frame, "Vendas no período", f"R$ {total_vendas:.2f}", 1)
        self.card(self.cards_frame, "Taxa Motoboy no período", f"R$ {total_motoboy:.2f}", 2)
        self.card(self.cards_frame, "Ticket Médio", f"R$ {ticket_medio:.2f}", 3)

    # ======================================================

    def atualizar_motoboys(self, filtrados):
        """Agrupa a taxa de entrega (acréscimo) por motoboy, dentro do
        mesmo filtro de período/data/busca já aplicado à tabela
        principal. Pedido com taxa mas sem motoboy escolhido entra
        como "Sem motoboy", pra não esconder taxa não atribuída;
        pedido sem taxa e sem motoboy (balcão, sem entrega) não entra
        na tabela — não tem nada pra separar ali."""

        for linha in self.tabela_motoboys.get_children():
            self.tabela_motoboys.delete(linha)

        totais = {}
        contagem = {}

        for pedido in filtrados:

            acrescimo = pedido[10] or 0.0
            motoboy = pedido[11]

            if not motoboy and acrescimo <= 0:
                continue

            nome = motoboy or "Sem motoboy"

            totais[nome] = totais.get(nome, 0.0) + acrescimo
            contagem[nome] = contagem.get(nome, 0) + 1

        for nome in sorted(totais):
            self.tabela_motoboys.insert(
                "", "end",
                values=(nome, contagem[nome], f"R$ {totais[nome]:.2f}")
            )

    # ======================================================

    def atualizar_fidelidade(self):
        """Números do Programa de Fidelidade (regra 15) — vitalícios,
        não passam pelo filtro de período/data/busca da tabela
        principal, porque fidelidade é histórico do cliente, não do
        dia."""

        resumo = repositorio_fidelidade.resumo_relatorio()

        for widget in self.cards_fidelidade_frame.winfo_children():
            widget.destroy()

        self.card(self.cards_fidelidade_frame, "Clientes participantes", str(resumo["clientes_participantes"]), 0)
        self.card(self.cards_fidelidade_frame, "Pedidos contabilizados", str(resumo["pedidos_contabilizados"]), 1)
        self.card(self.cards_fidelidade_frame, "Recompensas geradas", str(resumo["recompensas_geradas"]), 2)
        self.card(self.cards_fidelidade_frame, "Recompensas resgatadas", str(resumo["recompensas_resgatadas"]), 3)
        self.card(self.cards_fidelidade_frame, "Disponíveis agora", str(resumo["recompensas_disponiveis"]), 4)

        for linha in self.tabela_fidelidade.get_children():
            self.tabela_fidelidade.delete(linha)

        for nome, total_pedidos, recompensas_disponiveis in resumo["ranking"]:
            self.tabela_fidelidade.insert(
                "", "end",
                values=(nome, total_pedidos, recompensas_disponiveis)
            )

    # ======================================================

    def card(self, master, titulo, valor, coluna):

        c = ctk.CTkFrame(master)
        c.grid(row=0, column=coluna, padx=10, sticky="nsew")
        master.grid_columnconfigure(coluna, weight=1)

        ctk.CTkLabel(c, text=titulo, font=("Arial", 14)).pack(pady=(15, 5))
        ctk.CTkLabel(c, text=valor, font=("Arial", 22, "bold")).pack(pady=(0, 15))


# ==========================================================
# JANELA: DETALHE DO PEDIDO (o que foi vendido)
# ==========================================================


class JanelaDetalhePedido(ctk.CTkToplevel):

    def __init__(self, master, pedido_id):
        super().__init__(master.winfo_toplevel())

        self.pedido_id = pedido_id

        self.title("Detalhe do Pedido")
        self.transient(master.winfo_toplevel())

        self.montar_conteudo()

        # Tamanho aplicado só depois que o Tk roda os `after` internos
        # do CustomTkinter — direto no __init__ a janela abre minúscula.
        self.after(60, self._ajustar_tamanho)

        self.grab_set()

    # ======================================================

    def _ajustar_tamanho(self):

        self.update_idletasks()

        largura = min(max(self.winfo_reqwidth(), 620), max(int(self.winfo_screenwidth() * 0.9), 620))
        altura = min(max(self.winfo_reqheight(), 460), max(int(self.winfo_screenheight() * 0.85), 460))

        self.geometry(f"{largura}x{altura}")
        self.minsize(620, 460)

    # ======================================================

    def montar_conteudo(self):

        pedido = banco.buscar_um(
            """
            SELECT p.numero, p.data, p.hora, COALESCE(c.nome, 'Cliente Balcão'),
                   p.subtotal, p.desconto, p.acrescimo, p.total,
                   p.pagamento, p.status
            FROM pedidos p
            LEFT JOIN clientes c ON c.id = p.cliente_id
            WHERE p.id = ?
            """,
            (self.pedido_id,)
        )

        if pedido is None:
            ctk.CTkLabel(
                self,
                text="Pedido não encontrado.",
                font=("Arial", 15)
            ).pack(padx=30, pady=30)
            return

        (numero, data, hora, cliente, subtotal, desconto,
         acrescimo, total, pagamento, status) = pedido

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=15, pady=15)

        # ---------------- Cabeçalho ----------------

        ctk.CTkLabel(
            scroll,
            text=f"Pedido Nº {int(numero):04d}",
            font=("Arial", 22, "bold")
        ).pack(anchor="w")

        if status == "Cancelado":
            ctk.CTkLabel(
                scroll,
                text="🚫 PEDIDO CANCELADO",
                font=("Arial", 14, "bold"),
                text_color=tema.COR_VERMELHO
            ).pack(anchor="w", pady=(4, 0))

        ctk.CTkLabel(
            scroll,
            text=f"{data} às {hora}  •  Cliente: {cliente}  •  Pagamento: {pagamento}",
            font=("Arial", 13),
            text_color="gray"
        ).pack(anchor="w", pady=(4, 12))

        # ---------------- Itens ----------------

        itens = banco.buscar(
            """
            SELECT COALESCE(pr.nome, 'Produto removido'), i.quantidade,
                   i.valor_unitario, i.subtotal, i.observacao
            FROM itens_pedido i
            LEFT JOIN produtos pr ON pr.id = i.produto_id
            WHERE i.pedido_id = ?
            ORDER BY i.id
            """,
            (self.pedido_id,)
        )

        tabela = ttk.Treeview(
            scroll,
            columns=("produto", "observacao", "qtd", "valor", "subtotal"),
            show="headings",
            height=max(len(itens), 3)
        )

        for chave, texto, largura, ancora in [
            ("produto", "Produto", 240, "w"),
            ("observacao", "Observação", 190, "w"),
            ("qtd", "Qtd", 60, "center"),
            ("valor", "Valor", 90, "e"),
            ("subtotal", "Subtotal", 90, "e"),
        ]:
            tabela.heading(chave, text=texto)
            tabela.column(chave, width=largura, anchor=ancora)

        for nome, qtd, valor_unitario, item_subtotal, observacao in itens:
            tabela.insert(
                "", "end",
                values=(
                    nome,
                    observacao or "",
                    qtd,
                    f"R$ {valor_unitario:.2f}",
                    f"R$ {item_subtotal:.2f}"
                )
            )

        tabela.pack(fill="x", pady=(0, 12))

        if not itens:
            ctk.CTkLabel(
                scroll,
                text="Este pedido não tem itens registrados.",
                text_color="gray"
            ).pack(anchor="w", pady=(0, 12))

        # ---------------- Totais ----------------

        totais = ctk.CTkFrame(scroll)
        totais.pack(fill="x")

        def linha_total(rotulo, valor, negrito=False):
            fonte = ("Arial", 15, "bold") if negrito else ("Arial", 13)
            linha = ctk.CTkFrame(totais, fg_color="transparent")
            linha.pack(fill="x", padx=15, pady=3)
            ctk.CTkLabel(linha, text=rotulo, font=fonte).pack(side="left")
            ctk.CTkLabel(linha, text=valor, font=fonte).pack(side="right")

        ctk.CTkLabel(totais, text="").pack(pady=2)
        linha_total("Vendas (produtos)", f"R$ {(subtotal or 0.0) - (desconto or 0.0):.2f}")

        if acrescimo:
            linha_total("Taxa motoboy", f"R$ {acrescimo:.2f}")

        linha_total("TOTAL", f"R$ {total:.2f}", negrito=True)
        ctk.CTkLabel(totais, text="").pack(pady=2)

        ctk.CTkButton(
            scroll,
            text="Fechar",
            width=120,
            command=self.destroy
        ).pack(anchor="e", pady=(12, 0))


# ==========================================================
# EDITAR MOTOBOY — popup simples pra corrigir só esse campo
# ==========================================================

class JanelaEditarMotoboy(ctk.CTkToplevel):

    def __init__(self, master, pedido_id, numero, motoboy_atual, ao_salvar):
        super().__init__(master.winfo_toplevel())

        self.pedido_id = pedido_id
        self.ao_salvar = ao_salvar

        self.title("Editar Motoboy")
        self.transient(master.winfo_toplevel())

        self.montar_conteudo(numero, motoboy_atual)

        # Tamanho aplicado só depois que o Tk roda os `after` internos
        # do CustomTkinter — direto no __init__ a janela abre minúscula.
        self.after(60, self._ajustar_tamanho)

        self.grab_set()

    # ======================================================

    def _ajustar_tamanho(self):

        self.update_idletasks()

        largura = min(max(self.winfo_reqwidth(), 380), max(int(self.winfo_screenwidth() * 0.9), 380))
        altura = min(max(self.winfo_reqheight(), 220), max(int(self.winfo_screenheight() * 0.85), 220))

        self.geometry(f"{largura}x{altura}")
        self.minsize(380, 220)

    # ======================================================

    def montar_conteudo(self, numero, motoboy_atual):

        ctk.CTkLabel(
            self,
            text=f"Pedido Nº {int(numero):04d}",
            font=("Arial", 18, "bold")
        ).pack(padx=20, pady=(20, 5), anchor="w")

        ctk.CTkLabel(
            self,
            text="Corrige o motoboy do pedido. Se o cliente retirou, dá pra tirar a taxa de entrega também.",
            font=("Arial", 12),
            text_color="gray",
            wraplength=340,
            justify="left"
        ).pack(padx=20, anchor="w")

        self.motoboys_cache = repositorio_motoboys.listar_ativos()
        nomes = [SEM_MOTOBOY] + [nome for _id, nome in self.motoboys_cache]

        self.combo = ctk.CTkComboBox(
            self, values=nomes, width=280, command=self._ao_trocar_motoboy
        )
        self.combo.set(motoboy_atual if motoboy_atual in nomes else SEM_MOTOBOY)
        self.combo.pack(padx=20, pady=(15, 5))

        # Cliente marcou entrega mas retirou: a taxa precisa sair do
        # pedido, senão continua em "Taxa Motoboy" e no total do Caixa.
        # Só aparece se o pedido tem taxa; já vem marcado em Retirada.
        self.taxa = repositorio_motoboys.taxa_do_pedido(self.pedido_id)
        self.var_tirar_taxa = ctk.BooleanVar(value=False)
        self.check_taxa = None

        if self.taxa > 0:
            self.check_taxa = ctk.CTkCheckBox(
                self,
                text=f"Tirar a taxa de entrega (R$ {self.taxa:.2f}) do pedido",
                variable=self.var_tirar_taxa
            )
            self.check_taxa.pack(padx=20, pady=(5, 10), anchor="w")
            self._ao_trocar_motoboy(self.combo.get())

        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(pady=(5, 20))

        ctk.CTkButton(
            botoes,
            text="Salvar",
            width=120,
            fg_color="#2a7",
            hover_color="#186",
            command=self.salvar
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            botoes,
            text="Cancelar",
            width=120,
            fg_color="#777",
            hover_color="#555",
            command=self.destroy
        ).pack(side="left")

    # ======================================================

    def _ao_trocar_motoboy(self, nome_escolhido):
        """Retirada marca "tirar a taxa" sozinho; motoboy de verdade
        desmarca (a entrega aconteceu, a taxa é dele)."""

        if self.check_taxa is not None:
            self.var_tirar_taxa.set(nome_escolhido == SEM_MOTOBOY)

    # ======================================================

    def salvar(self):

        nome_escolhido = self.combo.get()

        motoboy = next(
            (m for m in self.motoboys_cache if m[1] == nome_escolhido),
            None
        )
        motoboy_id = motoboy[0] if motoboy else None

        repositorio_motoboys.trocar_motoboy_do_pedido(
            self.pedido_id,
            motoboy_id,
            tirar_taxa=self.var_tirar_taxa.get()
        )

        self.destroy()
        self.ao_salvar()
