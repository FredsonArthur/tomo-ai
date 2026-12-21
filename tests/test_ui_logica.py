"""
Testes da lógica da janela com o Qt falso (tests/qt_falso.py): rodam em qualquer máquina, sem tela.
Conferem o fluxo (chats, modos, streaming, erros, parar, reabrir), não a aparência.
"""

from __future__ import annotations

import sys
import unittest
from typing import Any, Dict, Iterator, List, Optional, Tuple
from unittest import mock

from rpgassistant.core.chats import GerenciadorDeChats
from rpgassistant.core.controller import ControladorDeChat
from rpgassistant.storage.database import Database
from rpgassistant.storage.repository import RepositorioChats
from tests import qt_falso
from tests.helpers import BaseTeste, OllamaFalso, RelogioFalso, modelo, pedacos, resposta

MODELO_PADRAO = "qwen2.5:3b"


def setUpModule() -> None:
    qt_falso.instalar()


def tearDownModule() -> None:
    qt_falso.remover()


def texto(bolha: Any) -> str:
    return str(bolha._texto.text())


def widgets() -> Any:
    return sys.modules["PySide6.QtWidgets"]


class JanelaBase(BaseTeste):
    """Base de testes para cenários de interação com `JanelaPrincipal` usando `qt_falso`."""

    ger: GerenciadorDeChats
    ctrl: ControladorDeChat
    janela: Any
    falso: OllamaFalso
    busca: Any

    def construir(self, gerenciador: Optional[GerenciadorDeChats] = None) -> Any:
        self.ger = gerenciador or GerenciadorDeChats(
            RepositorioChats(Database(":memory:"), agora=RelogioFalso())
        )
        self.ctrl = ControladorDeChat(self.ger)
        qt_falso.QShortcut.registrados.clear()
        widgets().QDialog.resultado = 1
        widgets().QMessageBox.resposta = widgets().QMessageBox.StandardButton.Yes
        widgets().QMessageBox.chamadas.clear()
        widgets().QInputDialog.retorno = ("", False)
        widgets().QMenu.escolher = None
        from rpgassistant.ui.janela import JanelaPrincipal

        self.janela = JanelaPrincipal(self.ctrl, iniciar_ollama=False)
        return self.janela

    def setUp(self) -> None:
        super().setUp()
        self.falso = self.usar_ollama(OllamaFalso(responder=modelo))
        self.busca = self.usar_busca("CTX-LIVROS", "Core | PHB", similaridade=0.8)
        self.construir()
        self.addCleanup(self.ger.fechar)

    def enviar(self, mensagem: str) -> None:
        self.janela.entrada.setPlainText(mensagem)
        self.janela.btn_enviar.clicked.emit()

    def bolhas(self) -> List[Any]:
        return list(self.janela.area.bolhas)

    def estilos(self) -> List[Optional[str]]:
        return [b.property("estilo") for b in self.bolhas()]


class AbrirTest(JanelaBase):
    """Testes da abertura inicial da janela, atalhos globais e verificação do Ollama."""

    def test_chat_novo_mostra_as_boas_vindas(self) -> None:
        j = self.janela
        self.assertEqual(j.lista.count(), 1)
        item = j.lista.item(0)
        assert item is not None
        self.assertEqual(item.text(), "[·]  Novo chat")
        self.assertEqual(j.area.quantidade, 1)
        self.assertIn("Como você quer usar", texto(self.bolhas()[0]))
        self.assertEqual(self.estilos(), ["aviso"])
        self.assertEqual(j.selo.text(), "Escolha o modo")
        self.assertFalse(j.painel.isVisible())
        self.assertEqual(j.btn_enviar.text(), "Enviar")
        self.assertFalse(j.ocupado)
        self.assertIn(MODELO_PADRAO, j.statusBar().mensagem)

    def test_atalhos(self) -> None:
        sequencias = [a.sequencia for a in qt_falso.QShortcut.registrados]
        self.assertEqual(sorted(sequencias), ["Ctrl+N", "F2"])

    def test_ollama_em_segundo_plano(self) -> None:
        from rpgassistant.ui import workers
        from rpgassistant.ui.janela import JanelaPrincipal

        casos: Tuple[Tuple[bool, str], ...] = (
            (True, "Ollama pronto"),
            (False, "não está rodando"),
        )
        for ativo, trecho in casos:
            with (
                self.subTest(ativo=ativo),
                mock.patch.object(workers, "iniciar_ollama", return_value=ativo),
            ):
                janela = JanelaPrincipal(self.ctrl, iniciar_ollama=True)
                self.assertIn(trecho, janela.statusBar().mensagem)


class AssistenteTest(JanelaBase):
    """Testes do fluxo do modo Assistente, streaming, bloqueios e tratamento de falhas."""

    def test_pergunta_e_resposta_com_fontes(self) -> None:
        self.enviar("Como funciona a condição Agarrado?")
        self.assertEqual(self.estilos(), ["aviso", "usuario", "assistente"])
        resposta_ia = self.bolhas()[-1]
        self.assertIn("Agarrado", texto(resposta_ia))
        assert resposta_ia._rodape is not None
        self.assertIn("Core | PHB", resposta_ia._rodape.text())
        self.assertIn("Prompt Tokens", resposta_ia._rodape.text())

        j = self.janela
        self.assertEqual(j.entrada.toPlainText(), "")
        self.assertFalse(j.ocupado)
        self.assertEqual(j.btn_enviar.text(), "Enviar")
        self.assertEqual(j.selo.text(), "Assistente")
        self.assertEqual(j.titulo.text(), "Como funciona a condição Agarrado?")
        item = j.lista.item(0)
        assert item is not None
        self.assertEqual(item.text(), "[A]  Como funciona a condição Agarrado?")
        self.assertTrue(j.painel.isVisible())
        self.assertIn("livros", j.lbl_sessao.text())

    def test_enter_envia_e_shift_enter_nao(self) -> None:
        j = self.janela
        j.entrada.setPlainText("Como funciona a condição Agarrado?")
        evento = type("Evento", (), {"key": lambda _s: 16777220, "modifiers": lambda _s: 0, "texto": ""})()
        j.entrada.keyPressEvent(evento)
        self.assertEqual(self.estilos(), ["aviso", "usuario", "assistente"])

        j.entrada.setPlainText("e se eu estiver cego?")
        shift = type(
            "Evento",
            (),
            {"key": lambda _s: 16777220, "modifiers": lambda _s: 2, "texto": "\n"},
        )()
        j.entrada.keyPressEvent(shift)
        self.assertEqual(len(self.bolhas()), 3)  # Shift+Enter só quebra a linha
        self.assertTrue(j.entrada.toPlainText().endswith("\n"))

    def test_mensagem_vazia_e_ignorada(self) -> None:
        self.enviar("   ")
        self.assertEqual(len(self.bolhas()), 1)
        self.assertEqual(self.falso.chamadas, [])

    def test_recusa_fora_do_tema(self) -> None:
        self.busca.similaridade = 0.05
        self.enviar("Qual a capital da França?")
        self.assertEqual(self.estilos(), ["aviso", "usuario", "recusa"])
        self.assertIn("Não consigo responder isso", texto(self.bolhas()[-1]))
        self.assertEqual(self.falso.chamadas, [])

    def test_biblioteca_faltando_mostra_como_instalar(self) -> None:
        self.busca.erro = ImportError("No module named 'langchain_chroma'", name="langchain_chroma")
        self.enviar("Como funciona a condição Agarrado?")
        self.assertEqual(self.estilos(), ["aviso", "erro"])
        self.assertIn("langchain_chroma", texto(self.bolhas()[-1]))
        self.assertIn("pip install -r requirements.txt", texto(self.bolhas()[-1]))
        self.assertFalse(self.janela.ocupado)

    def test_ajuda(self) -> None:
        self.enviar("/ajuda")
        self.assertEqual(self.estilos(), ["aviso", "usuario", "ajuda"])

    def test_primeira_mensagem_sem_pedido_repete_as_opcoes(self) -> None:
        self.enviar("oi")
        self.assertIn("Não entendi", texto(self.bolhas()[-1]))
        self.assertEqual(self.janela.selo.text(), "Escolha o modo")

    def test_ollama_fora_do_ar_mostra_o_erro_e_devolve_o_texto(self) -> None:
        chat_atual = self.ger.chat_atual
        assert chat_atual is not None
        antes = len(self.ger.mensagens(chat_atual.id))
        self.falso.falha = ConnectionError("fora do ar")
        self.enviar("Como funciona a condição Agarrado?")
        self.assertEqual(self.estilos(), ["aviso", "erro"])
        self.assertIn(f"ollama pull {MODELO_PADRAO}", texto(self.bolhas()[-1]))
        self.assertEqual(self.janela.entrada.toPlainText(), "Como funciona a condição Agarrado?")
        self.assertEqual(len(self.ger.mensagens(chat_atual.id)), antes)
        self.assertFalse(self.janela.ocupado)
        self.assertEqual(self.janela.btn_enviar.text(), "Enviar")

    def test_parar_a_geracao_desfaz_a_pergunta(self) -> None:
        def responder(kwargs: Dict[str, Any]) -> Any:
            if not kwargs.get("stream"):
                return resposta("x")

            def gerar() -> Iterator[Dict[str, Any]]:
                yield {"message": {"content": "Agar"}}
                assert self.janela._thread_atual is not None
                self.janela._thread_atual.parar()  # o usuário aperta "Parar" no meio da resposta
                yield {"message": {"content": "rado"}}

            return gerar()

        self.falso.responder = responder
        chat_atual = self.ger.chat_atual
        assert chat_atual is not None
        antes = len(self.ger.mensagens(chat_atual.id))
        self.enviar("Como funciona a condição Agarrado?")
        self.assertEqual(self.estilos(), ["aviso", "erro"])
        self.assertIn("interrompida", texto(self.bolhas()[-1]))
        self.assertEqual(self.janela.entrada.toPlainText(), "Como funciona a condição Agarrado?")
        self.assertEqual(len(self.ger.mensagens(chat_atual.id)), antes)
        self.assertFalse(self.janela.ocupado)

    def test_streaming_atualiza_a_bolha(self) -> None:
        j = self.janela
        j._autor_stream, j._estilo_stream = "Assistente", "assistente"
        j._ao_salvar([], True)
        bolha = j._bolha_stream
        assert bolha is not None
        self.assertEqual(texto(bolha), "…")
        j._ao_pedaco("Olá")
        self.assertEqual(texto(bolha), "Olá ▌")
        j._ao_pedaco("")
        self.assertEqual(texto(bolha), "…")

    def test_modelo_diz_nao_encontrado(self) -> None:
        self.falso.responder = (
            lambda kw: pedacos(["NAO_", "ENCONTRADO"]) if kw.get("stream") else resposta("NAO_ENCONTRADO")
        )
        self.enviar("Como funciona a condição Agarrado?")
        self.assertEqual(self.estilos(), ["aviso", "usuario", "recusa"])

    def test_controles_ficam_travados_enquanto_gera(self) -> None:
        j = self.janela
        j._definir_ocupado(True)
        self.assertEqual(
            (j.lista.isEnabled(), j.btn_novo.isEnabled(), j.painel.isEnabled()),
            (False, False, False),
        )
        self.assertIn("Parar", j.btn_enviar.text())
        j._enviar_texto("ignorada")
        j._novo_chat()
        self.assertEqual((len(self.bolhas()), len(self.ger.listar())), (1, 1))
        j._definir_ocupado(False)
        self.assertTrue(j.lista.isEnabled())


class MestreTest(JanelaBase):
    """Testes do modo Mestre, configuração de aventura e rastreamento de estado de combate."""

    def test_escolher_mestre_abre_a_configuracao_e_a_aventura(self) -> None:
        self.enviar("2")
        j = self.janela
        self.assertEqual(j.selo.text(), "Mestre")
        ultima = self.bolhas()[-1]
        self.assertIn("corredor escuro", texto(ultima))
        assert ultima._autor is not None
        self.assertEqual(ultima._autor.text(), "Mestre")
        chat_atual = self.ger.chat_atual
        assert chat_atual is not None
        estado = self.ger.estado(chat_atual.id)
        self.assertEqual(estado["cenario"], "Masmorra nas Ruínas de uma Tumba Antiga")
        self.assertTrue(j.painel.isVisible())
        self.assertIn("Cenário: Masmorra", j.lbl_sessao.text())
        self.assertFalse(j.btn_config.isVisible())
        item = j.lista.item(0)
        assert item is not None
        self.assertEqual(item.text(), "[M]  Masmorra nas Ruínas de uma Tumba Antiga")

    def test_cancelar_a_configuracao_deixa_o_botao_configurar(self) -> None:
        widgets().QDialog.resultado = 0
        self.enviar("2")
        j = self.janela
        self.assertTrue(j.btn_config.isVisible())
        self.assertIn("Falta configurar", j.lbl_sessao.text())
        widgets().QDialog.resultado = 1
        j.btn_config.clicked.emit()
        self.assertFalse(j.btn_config.isVisible())
        self.assertIn("corredor escuro", texto(self.bolhas()[-1]))

    def test_falha_ao_abrir_a_aventura_mantem_a_configuracao_pendente(self) -> None:
        self.falso.falha = ConnectionError("fora do ar")
        self.enviar("/mestre")
        j = self.janela
        self.assertEqual(self.estilos()[-1], "erro")
        self.assertTrue(j.btn_config.isVisible())
        self.falso.falha = None
        j.btn_config.clicked.emit()
        self.assertFalse(j.btn_config.isVisible())

    def test_combate_mostra_o_estado(self) -> None:
        self.enviar("2")
        self.enviar("Ataco o goblin com minha espada")
        ultima = self.bolhas()[-1]
        self.assertNotIn("[ESTADO", texto(ultima))
        assert ultima._rodape is not None
        self.assertIn("Estado do combate: Jogador PV 11/15", ultima._rodape.text())
        self.assertIn("Combate: Jogador PV 11/15", self.janela.lbl_sessao.text())


class JogadorTest(JanelaBase):
    """Testes do modo Jogador, troca de perfil e solicitação de feedback."""

    def test_configurar_trocar_perfil_e_jogar(self) -> None:
        self.enviar("3")
        j = self.janela
        self.assertEqual(j.selo.text(), "Jogador")
        self.assertTrue(j.controles_jogador.isVisible())
        self.assertEqual(j.combo_perfil.currentText(), "Iniciante")
        self.assertIn("Lia", texto(self.bolhas()[-1]))

        self.enviar("Vocês entram numa taverna barulhenta.")
        resposta_ia = self.bolhas()[-1]
        assert resposta_ia._autor is not None
        self.assertEqual(resposta_ia._autor.text(), "Lia")
        self.assertIn("[Ação]", texto(resposta_ia))
        autor_anterior = self.bolhas()[-2]._autor
        assert autor_anterior is not None
        self.assertEqual(autor_anterior.text(), "Você (Mestre)")

        j.combo_perfil.setCurrentText("Tático")
        chat_atual = self.ger.chat_atual
        assert chat_atual is not None
        self.assertEqual(self.ger.estado(chat_atual.id)["arquetipo"], "Tático")
        self.assertIn("Perfil de jogador alterado para Tático", texto(self.bolhas()[-1]))
        self.assertEqual(j.combo_perfil.currentText(), "Tático")

    def test_perfil_personalizado(self) -> None:
        self.enviar("/jogador")
        j = self.janela
        j.combo_perfil.setCurrentText("Personalizado")
        self.assertTrue(j.edit_perfil.isEnabled())
        j.edit_perfil.setText("muito desconfiado")
        j.edit_perfil.editingFinished.emit()
        chat_atual = self.ger.chat_atual
        assert chat_atual is not None
        estado = self.ger.estado(chat_atual.id)
        self.assertEqual(
            (estado["arquetipo"], estado["arquetipo_texto"]),
            ("Personalizado", "muito desconfiado"),
        )

    def test_campo_de_perfil_sem_mudanca_nao_gera_aviso(self) -> None:
        self.enviar("3")
        antes = len(self.bolhas())
        self.janela.edit_perfil.editingFinished.emit()
        self.assertEqual(len(self.bolhas()), antes)

    def test_feedback(self) -> None:
        self.enviar("3")
        j = self.janela
        self.enviar("Cena 1")
        j.btn_feedback.clicked.emit()
        self.assertEqual(self.estilos()[-1], "ajuda")
        self.assertIn("muito curta", texto(self.bolhas()[-1]))

        self.enviar("Cena 2")
        j.btn_feedback.clicked.emit()
        self.assertEqual(self.estilos()[-1], "feedback")
        autor_feedback = self.bolhas()[-1]._autor
        assert autor_feedback is not None
        self.assertEqual(autor_feedback.text(), "Mentor")
        self.assertIn("Pontos Fortes", texto(self.bolhas()[-1]))

    def test_dialogo_cancelado(self) -> None:
        widgets().QDialog.resultado = 0
        self.enviar("3")
        self.assertTrue(self.janela.btn_config.isVisible())
        self.assertFalse(self.janela.controles_jogador.isVisible())


class VariosChatsTest(JanelaBase):
    """Testes de múltiplos chats, alternância, renomeação e exclusão."""

    def test_novo_chat_e_alternar(self) -> None:
        self.enviar("Como funciona a condição Agarrado?")
        j = self.janela
        j._novo_chat()
        self.assertEqual(j.lista.count(), 2)
        item0 = j.lista.item(0)
        assert item0 is not None
        self.assertEqual(item0.text(), "[·]  Novo chat")
        self.assertEqual(len(self.bolhas()), 1)

        j.lista.setCurrentRow(1)  # volta ao primeiro chat
        self.assertEqual(self.estilos(), ["aviso", "usuario", "assistente"])
        self.assertEqual(j.titulo.text(), "Como funciona a condição Agarrado?")
        j.lista.setCurrentRow(0)
        self.assertEqual(len(self.bolhas()), 1)

    def test_novo_chat_reaproveita_o_vazio(self) -> None:
        self.janela._novo_chat()
        self.janela._novo_chat()
        self.assertEqual(self.janela.lista.count(), 1)

    def test_atalho_ctrl_n(self) -> None:
        self.enviar("Como funciona a condição Agarrado?")
        atalho = next(a for a in qt_falso.QShortcut.registrados if a.sequencia == "Ctrl+N")
        atalho.activated.emit()
        self.assertEqual(self.janela.lista.count(), 2)

    def test_renomear(self) -> None:
        j = self.janela
        widgets().QInputDialog.retorno = ("Minha campanha", True)
        atalho_f2 = next(a for a in qt_falso.QShortcut.registrados if a.sequencia == "F2")
        atalho_f2.activated.emit()
        item0 = j.lista.item(0)
        assert item0 is not None
        self.assertEqual((j.titulo.text(), item0.text()), ("Minha campanha", "[·]  Minha campanha"))

        widgets().QInputDialog.retorno = ("   ", True)
        j._renomear()
        self.assertEqual(j.titulo.text(), "Minha campanha")
        self.assertEqual(widgets().QMessageBox.chamadas[-1][0], "warning")

        widgets().QInputDialog.retorno = ("Outro", False)  # cancelou
        j._renomear()
        self.assertEqual(j.titulo.text(), "Minha campanha")

    def test_excluir_pelo_menu_de_contexto(self) -> None:
        self.enviar("Como funciona a condição Agarrado?")
        j = self.janela
        j._novo_chat()
        widgets().QMenu.escolher = "Excluir"
        j.lista.customContextMenuRequested.emit(1)  # botão direito no 2º item
        self.assertEqual(j.lista.count(), 1)
        item0 = j.lista.item(0)
        assert item0 is not None
        self.assertEqual(item0.text(), "[·]  Novo chat")

    def test_excluir_pede_confirmacao(self) -> None:
        self.enviar("Como funciona a condição Agarrado?")
        widgets().QMessageBox.resposta = widgets().QMessageBox.StandardButton.No
        self.janela._excluir()
        self.assertEqual(self.janela.lista.count(), 1)
        self.assertEqual(len(self.bolhas()), 3)

    def test_excluir_o_unico_chat_cria_um_novo(self) -> None:
        self.enviar("Como funciona a condição Agarrado?")
        self.janela._excluir()
        self.assertEqual(self.janela.lista.count(), 1)
        item0 = j.lista.item(0) if (j := self.janela) else None
        assert item0 is not None
        self.assertEqual(item0.text(), "[·]  Novo chat")
        self.assertEqual(len(self.bolhas()), 1)

    def test_renomear_com_menu_de_contexto(self) -> None:
        widgets().QMenu.escolher = "Renomear"
        widgets().QInputDialog.retorno = ("Por menu", True)
        self.janela.lista.customContextMenuRequested.emit(0)
        self.assertEqual(self.janela.titulo.text(), "Por menu")


class ReabrirTest(BaseTeste):
    """Fechar a janela e abrir de novo, com o banco em arquivo, traz tudo de volta."""

    def test_conversa_volta_depois_de_fechar(self) -> None:
        from rpgassistant.ui.janela import JanelaPrincipal

        self.usar_ollama(OllamaFalso(responder=modelo))
        self.usar_busca("CTX-LIVROS", "Core | PHB", similaridade=0.8)
        widgets().QDialog.resultado = 1

        ger1 = GerenciadorDeChats.abrir()
        self.addCleanup(ger1.fechar)
        janela = JanelaPrincipal(ControladorDeChat(ger1), iniciar_ollama=False)
        janela.entrada.setPlainText("Como funciona a condição Agarrado?")
        janela.btn_enviar.clicked.emit()
        janela.entrada.setPlainText("2")
        janela._novo_chat()
        janela.entrada.setPlainText("2")
        janela.btn_enviar.clicked.emit()
        janela.entrada.setPlainText("Ataco o goblin")
        janela.btn_enviar.clicked.emit()
        janela.close()

        # --- o app abre de novo ---
        ger2 = GerenciadorDeChats.abrir()
        self.addCleanup(ger2.fechar)
        nova = JanelaPrincipal(ControladorDeChat(ger2), iniciar_ollama=False)
        self.assertEqual(nova.lista.count(), 2)
        self.assertEqual(nova.selo.text(), "Mestre")  # abre no chat usado por último
        self.assertIn("Combate: Jogador PV 11/15", nova.lbl_sessao.text())  # estado de combate preservado
        self.assertIn("goblin ataca", texto(nova.area.bolhas[-1]))
        nova.lista.setCurrentRow(1)
        self.assertEqual(nova.titulo.text(), "Como funciona a condição Agarrado?")
        self.assertIn("Agarrado", texto(nova.area.bolhas[-1]))


if __name__ == "__main__":
    unittest.main()
