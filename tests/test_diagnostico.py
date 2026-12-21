from __future__ import annotations

import unittest
from typing import Any, Callable, Iterable, List, Optional
from unittest import mock

from rpgassistant import diagnostico
from rpgassistant.core.chats import GerenciadorDeChats
from tests.helpers import BaseTeste

MODELO_PADRAO = "qwen2.5:3b"
TAG_PADRAO = f"{MODELO_PADRAO}:latest"


def tudo_instalado(_pacote: str) -> str:
    return "1.0.0"


class ModeloInstaladoTest(unittest.TestCase):
    """Testes unitários para correspondência de nomes e tags de modelos em `modelo_instalado`."""

    def test_nomes(self) -> None:
        self.assertTrue(diagnostico.modelo_instalado(MODELO_PADRAO, [TAG_PADRAO]))
        self.assertTrue(diagnostico.modelo_instalado(MODELO_PADRAO, [MODELO_PADRAO]))
        self.assertTrue(diagnostico.modelo_instalado(MODELO_PADRAO, [TAG_PADRAO, "qwen2.5:7b"]))
        self.assertFalse(diagnostico.modelo_instalado(MODELO_PADRAO, ["qwen2.5:7b"]))  # tag diferente
        self.assertFalse(diagnostico.modelo_instalado(MODELO_PADRAO, []))


class ListarModelosTest(unittest.TestCase):
    """Testes para `_listar_modelos` com respostas em formato objeto, dicionário ou falha de conexão."""

    def listar(self, resposta_ollama: Any) -> Optional[List[str]]:
        modulo = mock.Mock()
        modulo.list.return_value = resposta_ollama
        with mock.patch.dict("sys.modules", {"ollama": modulo}):
            return diagnostico._listar_modelos()

    def test_formato_novo_com_objetos(self) -> None:
        modelos = [mock.Mock(model=TAG_PADRAO), mock.Mock(model="qwen2.5:7b")]
        self.assertEqual(self.listar(mock.Mock(models=modelos)), [TAG_PADRAO, "qwen2.5:7b"])

    def test_formato_antigo_com_dicionarios(self) -> None:
        self.assertEqual(
            self.listar({"models": [{"name": TAG_PADRAO}, {"model": "mistral:7b"}]}),
            [TAG_PADRAO, "mistral:7b"],
        )

    def test_falha_devolve_none(self) -> None:
        modulo = mock.Mock()
        modulo.list.side_effect = ConnectionError("fora do ar")
        with mock.patch.dict("sys.modules", {"ollama": modulo}):
            self.assertIsNone(diagnostico._listar_modelos())


class DiagnosticoTest(BaseTeste):
    """Testes de coleta, avaliação de problemas e formatação textual do diagnóstico do Tomo AI."""

    def coletar(
        self,
        versao: Callable[[str], Optional[str]] = tudo_instalado,
        ativo: bool = True,
        modelos: Optional[Iterable[str]] = (TAG_PADRAO,),
    ) -> diagnostico.Diagnostico:
        return diagnostico.coletar(
            versao,
            lambda: ativo,
            lambda: list(modelos) if modelos is not None else None,
        )

    def preparar_dados(self) -> None:
        fontes_chat, vdb_chat = self.cfg.garantir_pastas_do_chat("chat_teste")
        (fontes_chat / "ficha.md").write_text("# ficha", encoding="utf-8")
        (fontes_chat / "mapa.png").write_bytes(b"\x89PNG")
        (vdb_chat / "chroma.sqlite3").write_bytes(b"x")

    def test_instalacao_completa_nao_tem_problemas(self) -> None:
        self.preparar_dados()
        d = self.coletar()
        self.assertEqual(d.fontes_por_chat, 2)
        self.assertEqual(d.chats_indexados, 1)
        self.assertTrue(d.base_vetorial)
        self.assertIsNone(d.chats)
        problemas_sem_python: List[str] = [p for p in diagnostico.problemas(d) if "Python" not in p]
        self.assertEqual(problemas_sem_python, [])

    def test_instalacao_vazia_lista_o_que_fazer_sem_exigir_base_global(self) -> None:
        d = self.coletar(versao=lambda _pacote: None, ativo=False, modelos=None)
        texto_problemas = "\n".join(diagnostico.problemas(d))
        self.assertIn("pip install -r requirements.txt", texto_problemas)
        self.assertIn("ollama serve", texto_problemas)
        self.assertNotIn("Nenhum livro", texto_problemas)
        saida = diagnostico.formatar(d)
        self.assertIn("PySide6 NAO INSTALADO", saida)
        self.assertIn("O QUE PRECISA DE ATENCAO", saida)

    def test_chat_sem_indice_nao_e_erro_de_instalacao(self) -> None:
        fontes_chat, _ = self.cfg.garantir_pastas_do_chat("chat_novo")
        (fontes_chat / "notas.md").write_text("# notas", encoding="utf-8")
        d = self.coletar()
        self.assertEqual(d.fontes_por_chat, 1)
        self.assertEqual(d.chats_indexados, 0)
        self.assertFalse(d.base_vetorial)
        problemas_sem_python: List[str] = [p for p in diagnostico.problemas(d) if "Python" not in p]
        self.assertEqual(problemas_sem_python, [])

    def test_modelo_nao_baixado(self) -> None:
        self.preparar_dados()
        d = self.coletar(modelos=("qwen2.5:7b",))
        self.assertIn(f"ollama pull {MODELO_PADRAO}", "\n".join(diagnostico.problemas(d)))
        self.assertIn("NAO baixado", diagnostico.formatar(d))

    def test_versao_python_incompativel_aparece_no_diagnostico(self) -> None:
        with mock.patch("rpgassistant.ambiente.verificar_python") as verificar:
            verificar.return_value = [mock.Mock(texto="Versao do Python nao suportada")]
            d = self.coletar()
            d.python = "3.8.0"
            lista_problemas = diagnostico.problemas(d)
            self.assertIn("Versao do Python nao suportada", lista_problemas)

    def test_banco_de_chats_existente_e_banco_corrompido(self) -> None:
        g1 = GerenciadorDeChats.abrir()
        self.addCleanup(g1.fechar)
        g1.novo_chat()
        g1.fechar()
        self.assertEqual(self.coletar().chats, 1)

        g2 = GerenciadorDeChats.abrir()
        self.addCleanup(g2.fechar)
        g2.fechar()
        self.cfg.chats_db.write_bytes(b"isto nao e um banco " * 100)
        d = self.coletar()
        self.assertTrue(d.erro_banco)
        self.assertIn("banco de chats nao abriu", "\n".join(diagnostico.problemas(d)))

    def test_formatar_nao_usa_emoji(self) -> None:
        saida = diagnostico.formatar(self.coletar())
        self.assertTrue(all(ord(c) < 0x2000 for c in saida), "a saída precisa caber em consoles sem UTF-8")


if __name__ == "__main__":
    unittest.main()
