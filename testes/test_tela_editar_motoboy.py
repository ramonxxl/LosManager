"""
Teste de GUI do popup "Editar Motoboy" dos Relatórios
(`screens.relatorios.JanelaEditarMotoboy`): pedido que foi marcado
com entrega mas o cliente retirou. Ao virar "Retirada", a taxa de
entrega tem que sair do pedido — antes ela continuava em "Taxa
Motoboy" no relatório e no total do Caixa.

Troca `database.conexao.banco` por um `Banco(":memory:")` no setUp
(mesmo padrão de `test_tela_produtos_criacao.py`), porque o popup
grava pelo `repositorios.motoboys` sem passar `banco=`.
"""

import unittest

from database import conexao
from testes.gui_ambiente import ambiente_grafico, fechar_janela


class TesteEditarMotoboyPelaTela(unittest.TestCase):
    """Popup Editar Motoboy: retirada tira a taxa de entrega do pedido"""

    @classmethod
    def setUpClass(cls):
        cls._ambiente = ambiente_grafico()
        cls._ambiente.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._ambiente.__exit__(None, None, None)

    def setUp(self):
        self._banco_producao = conexao.banco
        self.banco = conexao.Banco(":memory:")
        conexao.banco = self.banco

        self.banco.executar("INSERT INTO motoboys(nome) VALUES('Carlos')")
        self.banco.executar(
            """
            INSERT INTO pedidos(numero, subtotal, desconto, acrescimo, total, motoboy_id, status)
            VALUES(7, 40.0, 0, 5.0, 45.0, NULL, 'Finalizado')
            """
        )
        self.pedido_id = self.banco.ultimo_id()

    def tearDown(self):
        conexao.banco = self._banco_producao

    def abrir_popup(self, motoboy_atual):
        import customtkinter as ctk
        from screens.relatorios import JanelaEditarMotoboy

        self.root = ctk.CTk()
        self.salvou = []
        janela = JanelaEditarMotoboy(
            self.root, self.pedido_id, 7, motoboy_atual,
            lambda: self.salvou.append(True)
        )
        self.root.update()
        return janela

    def pedido(self):
        return self.banco.buscar_um(
            "SELECT motoboy_id, acrescimo, total FROM pedidos WHERE id=?",
            (self.pedido_id,)
        )

    def test_retirada_ja_vem_marcada_e_salvar_tira_a_taxa(self):
        """Pedido em Retirada com taxa: caixa de tirar a taxa já vem marcada e Salvar zera a taxa"""
        from screens.relatorios import SEM_MOTOBOY

        janela = self.abrir_popup(SEM_MOTOBOY)

        try:
            self.assertIsNotNone(janela.check_taxa)
            self.assertTrue(janela.var_tirar_taxa.get())

            janela.salvar()
            self.root.update()

            self.assertEqual(self.pedido(), (None, 0.0, 40.0))
            self.assertEqual(self.salvou, [True])
        finally:
            fechar_janela(self.root)

    def test_escolher_motoboy_desmarca_e_mantem_a_taxa(self):
        """Escolher um motoboy de verdade desmarca a caixa e a taxa continua no pedido"""
        from screens.relatorios import SEM_MOTOBOY

        janela = self.abrir_popup(SEM_MOTOBOY)

        try:
            janela.combo.set("Carlos")
            janela._ao_trocar_motoboy("Carlos")
            self.assertFalse(janela.var_tirar_taxa.get())

            janela.salvar()
            self.root.update()

            motoboy_id, acrescimo, total = self.pedido()
            self.assertIsNotNone(motoboy_id)
            self.assertEqual((acrescimo, total), (5.0, 45.0))
        finally:
            fechar_janela(self.root)


if __name__ == "__main__":
    unittest.main()
