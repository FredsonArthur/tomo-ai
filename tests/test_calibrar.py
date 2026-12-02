from __future__ import annotations

import contextlib
import io
import unittest
from typing import Callable, Dict, List, Optional, Tuple
from unittest import mock

from rpgassistant import calibrar
from rpgassistant.errors import BaseVaziaError
from rpgassistant.services.rag import ResultadoBusca
from tests.helpers import BaseTeste


class SugerirLimiarTest(BaseTeste):
    """Testes unitários para cálculo de limiar e leitura de perguntas em `calibrar`."""

    def test_grupos_separados_sugere_um_valor_entre_eles(self) -> None:
        s = calibrar.sugerir_limiar([0.5, 0.6, 0.7], [0.1, 0.2, 0.3])
        self.assertTrue(s.separavel)
        self.assertEqual((s.acertos, s.total), (6, 6))
        self.assertGreater(s.limiar, 0.3)
        self.assertLessEqual(s.limiar, 0.5)
        self.assertEqual((s.minimo_dentro, s.maximo_fora), (0.5, 0.3))

    def test_grupos_sobrepostos_erra_o_minimo(self) -> None:
        s = calibrar.sugerir_limiar([0.2, 0.6, 0.7, 0.8], [0.3, 0.1, 0.15])
        self.assertFalse(s.separavel)
        self.assertEqual((s.acertos, s.total), (6, 7))  # só a pergunta de dentro com 0.2 fica de fora
        self.assertGreater(s.limiar, 0.3)

    def test_precisa_dos_dois_grupos(self) -> None:
        with self.assertRaises(ValueError):
            calibrar.sugerir_limiar([], [0.1])
        with self.assertRaises(ValueError):
            calibrar.sugerir_limiar([0.5], [])

    def test_ler_perguntas_ignora_linhas_vazias_e_comentarios(self) -> None:
        arquivo = self.pasta / "perguntas.txt"
        arquivo.write_text(
            "# comentário\n\nComo funciona agarrar?\n  Qual o dano de queda?  \n",
            encoding="utf-8",
        )
        self.assertEqual(
            calibrar.ler_perguntas(arquivo),
            ["Como funciona agarrar?", "Qual o dano de queda?"],
        )


class ComandosParaAplicarTest(unittest.TestCase):
    """O comando que o script sugere precisa funcionar em cada terminal."""

    def test_um_comando_para_cada_terminal(self) -> None:
        comandos: Dict[str, str] = dict(calibrar.comandos_para_aplicar(0.35))
        self.assertEqual(set(comandos), {"Linux/macOS", "Windows (PowerShell)", "Windows (cmd)"})
        self.assertEqual(comandos["Linux/macOS"], "RPG_RELEVANCIA_MINIMA=0.35 python main.py")
        self.assertEqual(comandos["Windows (PowerShell)"], '$env:RPG_RELEVANCIA_MINIMA = "0.35"; python main.py')
        # As aspas do cmd evitam um espaço sobrando no valor da variável.
        self.assertEqual(comandos["Windows (cmd)"], 'set "RPG_RELEVANCIA_MINIMA=0.35" && python main.py')

    def test_o_valor_sempre_tem_duas_casas(self) -> None:
        for _, comando in calibrar.comandos_para_aplicar(0.3):
            self.assertIn("0.30", comando)


class CalibrarTest(BaseTeste):
    """Testes do fluxo completo de calibração e execução via CLI em `calibrar`."""

    def executar(
        self,
        buscar: Callable[[str], ResultadoBusca],
        dentro: List[str],
        fora: List[str],
    ) -> Tuple[calibrar.SugestaoLimiar, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            sugestao = calibrar.calibrar(dentro, fora, buscar=buscar)
        return sugestao, saida.getvalue()

    def test_relatorio_e_sugestao(self) -> None:
        notas: Dict[str, Optional[float]] = {"d1": 0.6, "d2": 0.55, "f1": 0.1, "f2": 0.2}
        buscar = lambda pergunta: ResultadoBusca("", "", notas[pergunta], 1)
        sugestao, texto = self.executar(buscar, ["d1", "d2"], ["f1", "f2"])
        self.assertTrue(sugestao.separavel)
        self.assertIn("Limiar atual: 0.30", texto)
        self.assertIn("passa", texto)
        self.assertIn("recusa", texto)
        self.assertIn(f"RPG_RELEVANCIA_MINIMA={sugestao.limiar:.2f}", texto)
        # O relatório mostra o comando de cada terminal, não só o do Linux/macOS.
        self.assertIn("Windows (PowerShell)", texto)
        self.assertIn("Windows (cmd)", texto)

    def test_pergunta_sem_trechos_conta_como_zero(self) -> None:
        buscar = lambda pergunta: ResultadoBusca("", "", None if pergunta == "f1" else 0.5, 0)
        sugestao, _ = self.executar(buscar, ["d1"], ["f1"])
        self.assertEqual(sugestao.maximo_fora, 0.0)

    def test_main_sem_base_explica_e_retorna_erro(self) -> None:
        def sem_base(_pergunta: str) -> ResultadoBusca:
            raise BaseVaziaError("A base de livros ainda não foi indexada. Rode: python -m rpgassistant.indexar")

        saida = io.StringIO()
        with mock.patch.object(calibrar.rag, "buscar_contexto", sem_base), contextlib.redirect_stdout(saida):
            codigo = calibrar.main([])
        self.assertEqual(codigo, 1)
        self.assertIn("rpgassistant.indexar", saida.getvalue())


if __name__ == "__main__":
    unittest.main()