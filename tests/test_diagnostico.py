from __future__ import annotations

import unittest
from typing import Any, Callable, Iterable, List, Optional, Tuple
from unittest import mock

from rpgassistant import diagnostico
from rpgassistant.core.chats import GerenciadorDeChats
from tests.helpers import BaseTeste


def tudo_instalado(_pacote: str) -> str:
    return "1.0.0"


class ModeloInstaladoTest(unittest.TestCase):
    """Testes unitários para correspondência de nomes e tags de modelos em `modelo_instalado`."""

    def test_nomes(self) -> None:
        self.assertTrue(diagnostico.modelo_instalado("llama3", ["llama3:latest"]))
        self.assertTrue(diagnostico.modelo_instalado("llama3", ["llama3"]))
        self.assertTrue(diagnostico.modelo_instalado("llama3", ["qwen2.5:7b", "llama3:8b"]))
        self.assertFalse(diagnostico.modelo_instalado("llama3", ["llama3.1:8b"]))  # outro modelo, nome parecido
        self.assertFalse(diagnostico.modelo_instalado("llama3", []))


class ListarModelosTest(unittest.TestCase):
    """Testes para `_listar_modelos` com respostas em formato objeto, dicionário ou falha de conexão."""

    def listar(self, resposta_ollama: Any) -> Optional[List[str]]:
        modulo = mock.Mock()
        modulo.list.return_value = resposta_ollama
        with mock.patch.dict("sys.modules", {"ollama": modulo}):
            return diagnostico._listar_modelos()

    def test_formato_novo_com_objetos(self) -> None:
        modelos = [mock.Mock(model="llama3:latest"), mock.Mock(model="qwen2.5:7b")]
        self.assertEqual(self.listar(mock.Mock(models=modelos)), ["llama3:latest", "qwen2.5:7b"])

    def test_formato_antigo_com_dicionarios(self) -> None:
        self.assertEqual(
            self.listar({"models": [{"name": "llama3:latest"}, {"model": "mistral:7b"}]}),
            ["llama3:latest", "mistral:7b"],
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
        modelos: Optional[Iterable[str]] = ("llama3:latest",),
    ) -> diagnostico.Diagnostico:
        return diagnostico.coletar(
            versao,
            lambda: ativo,
            lambda: list(modelos) if modelos is not None else None,
        )

    def preparar_dados(self) -> None:
        livro = self.cfg.rulebooks_dir / "core" / "PHB.md"
        livro.parent.mkdir(parents=True)
        livro.write_text("# livro", encoding="utf-8")
        (self.cfg.rulebooks_dir / "suplements").mkdir()
        (self.cfg.rulebooks_dir / "suplements" / "Tasha.pdf").write_bytes(b"%PDF")
        (self.cfg.rulebooks_dir / "core" / "anotacoes.txt").write_text("não conta", encoding="utf-8")
        self.cfg.vectordb_dir.mkdir()
        (self.cfg.vectordb_dir / "chroma.sqlite3").write_bytes(b"x")

    def test_instalacao_completa_nao_tem_problemas(self) -> None:
        self.preparar_dados()
        d = self.coletar()
        self.assertEqual(d.livros, {"core": 1, "suplements": 1})
        self.assertTrue(d.base_vetorial)
        self.assertIsNone(d.chats)
        problemas_sem_python: List[str] = [p for p in diagnostico.problemas(d) if "Python" not in p]
        self.assertEqual(problemas_sem_python, [])

    def test_instalacao_vazia_lista_o_que_fazer(self) -> None:
        d = self.coletar(versao=lambda _pacote: None, ativo=False, modelos=None)
        texto_problemas = "\n".join(diagnostico.problemas(d))
        self.assertIn("pip install -r requirements.txt", texto_problemas)
        self.assertIn("Nenhum livro", texto_problemas)
        self.assertIn("ollama serve", texto_problemas)
        saida = diagnostico.formatar(d)
        self.assertIn("PySide6 NÃO INSTALADO", saida)
        self.assertIn("O QUE PRECISA DE ATENÇÃO", saida)

    def test_livros_sem_base_vetorial(self) -> None:
        self.preparar_dados()
        for arquivo in self.cfg.vectordb_dir.iterdir():
            arquivo.unlink()
        self.assertIn("python -m rpgassistant.indexar", "\n".join(diagnostico.problemas(self.coletar())))

    def test_modelo_nao_baixado(self) -> None:
        self.preparar_dados()
        d = self.coletar(modelos=("qwen2.5:7b",))
        self.assertIn("ollama pull llama3", "\n".join(diagnostico.problemas(d)))
        self.assertIn("NÃO baixado", diagnostico.formatar(d))

    def test_python_muito_novo_aparece_no_diagnostico(self) -> None:
        d = self.coletar()
        d.python = "3.15.0"
        lista_problemas = diagnostico.problemas(d)
        self.assertTrue(len(lista_problemas) >= 1)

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
        self.assertIn("banco de chats não abriu", "\n".join(diagnostico.problemas(d)))

    def test_formatar_nao_usa_emoji(self) -> None:
        saida = diagnostico.formatar(self.coletar())
        self.assertTrue(all(ord(c) < 0x2000 for c in saida), "a saída precisa caber em consoles sem UTF-8")


if __name__ == "__main__":
    unittest.main()