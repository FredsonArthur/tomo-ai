from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from unittest import mock

import instalar
from tests.helpers import BaseTeste

VersaoPython = Tuple[int, int]
DetectorVersao = Callable[[List[str]], Optional[VersaoPython]]


class VersaoTest(unittest.TestCase):
    """Testes para validação e escolha de interpretadores Python compatíveis em `instalar`."""

    def test_versao_aceita(self) -> None:
        casos: Tuple[Tuple[Optional[VersaoPython], bool], ...] = (
            ((3, 9), False),
            ((3, 10), True),
            ((3, 12), True),
            ((3, 13), True),
            ((3, 14), False),
            ((3, 15), False),
            (None, False),
        )
        for versao, esperado in casos:
            with self.subTest(versao=versao):
                self.assertEqual(instalar.versao_aceita(versao), esperado)

    def test_escolher_python_pega_o_primeiro_compativel(self) -> None:
        versoes: Dict[Tuple[str, ...], VersaoPython] = {
            ("atual",): (3, 15),
            ("py", "-3.12"): (3, 12),
            ("py", "-3.13"): (3, 13),
        }
        lista: List[List[str]] = [["atual"], ["py", "-3.12"], ["py", "-3.13"]]
        self.assertEqual(
            instalar.escolher_python(lista, lambda c: versoes.get(tuple(c))),
            ["py", "-3.12"],
        )

    def test_o_python_atual_vale_se_for_compativel(self) -> None:
        detector: DetectorVersao = lambda c: (3, 13) if c == ["atual"] else (3, 12)
        self.assertEqual(instalar.escolher_python([["atual"], ["py", "-3.12"]], detector), ["atual"])

    def test_nenhum_compativel(self) -> None:
        detector: DetectorVersao = lambda c: None if c[0] == "py" else (3, 15)
        self.assertIsNone(instalar.escolher_python([["atual"], ["py", "-3.12"]], detector))

    def test_versao_do_python_de_um_executavel_de_verdade(self) -> None:
        versao = instalar.versao_do_python([sys.executable])
        atual: VersaoPython = (sys.version_info.major, sys.version_info.minor)
        self.assertEqual(versao, atual)
        self.assertIsNone(instalar.versao_do_python(["programa-que-nao-existe-xyz"]))


class CaminhosTest(unittest.TestCase):
    """Testes para descoberta de candidatos a executável e caminhos do ambiente virtual."""

    def test_candidatos_no_windows_usam_o_py_launcher(self) -> None:
        with mock.patch.object(sys, "platform", "win32"):
            lista = instalar.candidatos()
        self.assertEqual(lista[0], [sys.executable])
        self.assertIn(["py", "-3.12"], lista)

    def test_candidatos_no_linux_so_com_o_que_esta_instalado(self) -> None:
        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(
                instalar.shutil,
                "which",
                lambda nome: "/usr/bin/" + nome if nome == "python3.12" else None,
            ),
        ):
            lista = instalar.candidatos()
        self.assertEqual(lista, [[sys.executable], ["python3.12"]])

    def test_python_do_venv(self) -> None:
        raiz = Path("/projeto")
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(instalar.python_do_venv(raiz), raiz / "venv" / "Scripts" / "python.exe")
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(instalar.python_do_venv(raiz), raiz / "venv" / "bin" / "python")


class DistribuicaoTest(BaseTeste):
    """Descobrir a distribuição Linux e o comando que instala o Python 3.12 nela."""

    def test_le_o_id_e_as_familias_do_os_release(self) -> None:
        arquivo = self.pasta / "os-release"
        arquivo.write_text(
            'NAME="Fedora Linux"\nID=fedora\nID_LIKE="rhel centos"\n# comentário\nVERSION_ID=45\n',
            encoding="utf-8",
        )
        self.assertEqual(instalar.ids_da_distribuicao(arquivo), ["fedora", "rhel", "centos"])

    def test_aceita_aspas_e_maiusculas(self) -> None:
        arquivo = self.pasta / "os-release"
        arquivo.write_text('ID="Ubuntu"\nID_LIKE=debian\n', encoding="utf-8")
        self.assertEqual(instalar.ids_da_distribuicao(arquivo), ["ubuntu", "debian"])

    def test_arquivo_ausente_devolve_lista_vazia(self) -> None:
        self.assertEqual(instalar.ids_da_distribuicao(self.pasta / "nao-existe" / "os-release"), [])

    def test_comando_de_instalacao_por_sistema(self) -> None:
        casos: Tuple[Tuple[str, List[str], Optional[str]], ...] = (
            ("linux", ["fedora"], "sudo dnf install python3.12"),
            ("linux", ["rocky", "rhel", "centos", "fedora"], "sudo dnf install python3.12"),
            ("linux", ["ubuntu", "debian"], "sudo apt install python3.12 python3.12-venv"),
            ("linux", ["opensuse-tumbleweed", "suse", "opensuse"], "sudo zypper install python312"),
            ("linux", ["arch"], None),
            ("linux", [], None),
            ("darwin", [], "brew install python@3.12"),
            ("win32", [], None),
        )
        for plataforma, ids, esperado in casos:
            with self.subTest(plataforma=plataforma, ids=ids):
                self.assertEqual(instalar.comando_para_instalar_python(plataforma, ids), esperado)


class MensagemSemPythonTest(unittest.TestCase):
    """Testes para mensagens orientativas quando não há versão compatível do Python."""

    def texto(self, plataforma: str, ids: Sequence[str] = ()) -> str:
        return "\n".join(instalar.mensagem_sem_python_compativel(plataforma, list(ids)))

    def test_windows_manda_para_o_site_e_ao_path(self) -> None:
        texto = self.texto("win32")
        self.assertIn("python.org", texto)
        self.assertIn("Add python.exe to PATH", texto)
        self.assertNotIn("instalar.py", texto)

    def test_linux_mostra_o_comando_da_distribuicao(self) -> None:
        texto = self.texto("linux", ["fedora"])
        self.assertIn("sudo dnf install python3.12", texto)
        self.assertIn("python3.12 instalar.py", texto)
        self.assertNotIn("Add python.exe", texto)

    def test_distribuicao_desconhecida_sugere_uv_e_pyenv(self) -> None:
        texto = self.texto("linux", [])
        self.assertIn("uv", texto)
        self.assertIn("pyenv", texto)
        self.assertIn("python3.12 instalar.py", texto)


class MainTest(BaseTeste):
    """Testes de integração da rotina principal do instalador em ambiente isolado."""

    raiz: Path
    comandos: List[List[str]]
    falhas: Set[str]

    def setUp(self) -> None:
        super().setUp()
        self.raiz = self.pasta
        (self.raiz / "requirements.txt").write_text("pypdf\n", encoding="utf-8")
        patch_raiz = mock.patch.object(instalar, "RAIZ", self.raiz)
        patch_raiz.start()
        self.addCleanup(patch_raiz.stop)
        self.comandos = []
        self.falhas = set()

    def rodar(
        self,
        plataforma: str,
        versoes: Dict[Tuple[str, ...], VersaoPython],
        candidatos: List[List[str]],
        ids: Iterable[str] = (),
    ) -> Tuple[int, str]:
        """Executa `main()` com plataforma, versões, candidatos e distribuição simulados."""
        ids_lista: List[str] = list(ids)

        def falso(comando: List[str], _cwd: Any = None, **_kwargs: Any) -> Any:
            self.comandos.append(comando)
            if comando[-2:] == ["venv", "venv"]:
                alvo = instalar.python_do_venv(self.raiz)
                alvo.parent.mkdir(parents=True, exist_ok=True)
                alvo.write_text("", encoding="utf-8")
            falhou = any(trecho in " ".join(comando) for trecho in self.falhas)
            return mock.Mock(returncode=1 if falhou else 0)

        saida = io.StringIO()
        with (
            mock.patch.object(sys, "platform", plataforma),
            mock.patch.object(instalar, "candidatos", return_value=candidatos),
            mock.patch.object(instalar.subprocess, "run", falso),
            contextlib.redirect_stdout(saida),
        ):
            codigo = instalar.main(lambda c: versoes.get(tuple(c)), lambda: list(ids_lista))
        return codigo, saida.getvalue()

    def comando_com(self, trecho: str) -> List[List[str]]:
        return [c for c in self.comandos if trecho in " ".join(c)]

    def test_sem_requirements_para_com_instrucao(self) -> None:
        (self.raiz / "requirements.txt").unlink()
        codigo, saida = self.rodar("linux", {}, [])
        self.assertEqual(codigo, 1)
        self.assertIn("requirements.txt", saida)
        self.assertEqual(self.comandos, [])

    def test_windows_com_python_novo_usa_o_3_12(self) -> None:
        versoes: Dict[Tuple[str, ...], VersaoPython] = {("atual",): (3, 15), ("py", "-3.12"): (3, 12)}
        codigo, saida = self.rodar("win32", versoes, [["atual"], ["py", "-3.12"]])
        self.assertEqual(codigo, 0)
        self.assertEqual(self.comando_com("-m venv venv"), [["py", "-3.12", "-m", "venv", "venv"]])
        with mock.patch.object(sys, "platform", "win32"):
            venv_python = str(instalar.python_do_venv(self.raiz))
        self.assertTrue(any(c[0] == venv_python and c[-2:] == ["-r", "requirements.txt"] for c in self.comandos))
        self.assertTrue(any(c[:3] == [venv_python, "-m", "rpgassistant.diagnostico"] for c in self.comandos))
        self.assertEqual(self.comando_com("torch"), [])
        self.assertIn(r"venv\Scripts\activate", saida)
        self.assertIn("python main.py", saida)

    def test_nenhum_python_compativel(self) -> None:
        codigo, saida = self.rodar("win32", {("atual",): (3, 15)}, [["atual"], ["py", "-3.12"]])
        self.assertEqual(codigo, 1)
        self.assertIn("python.org", saida)
        self.assertIn("3.12", saida)
        self.assertEqual(self.comandos, [])

    def test_linux_sem_python_compativel_ensina_o_comando_da_distribuicao(self) -> None:
        codigo, saida = self.rodar("linux", {("atual",): (3, 15)}, [["atual"]], ids=["fedora"])
        self.assertEqual(codigo, 1)
        self.assertIn("sudo dnf install python3.12", saida)
        self.assertIn("python3.12 instalar.py", saida)
        self.assertNotIn("Add python.exe", saida)
        self.assertEqual(self.comandos, [])

    def test_linux_de_distribuicao_desconhecida_sugere_uv_e_pyenv(self) -> None:
        codigo, saida = self.rodar("linux", {("atual",): (3, 15)}, [["atual"]], ids=[])
        self.assertEqual(codigo, 1)
        self.assertIn("uv", saida)
        self.assertIn("pyenv", saida)
        self.assertEqual(self.comandos, [])

    def test_linux_tenta_o_pytorch_para_cpu_mas_continua_se_falhar(self) -> None:
        self.falhas = {"torch"}
        codigo, saida = self.rodar("linux", {("atual",): (3, 12)}, [["atual"]])
        self.assertEqual(codigo, 0)
        self.assertTrue(self.comando_com("download.pytorch.org/whl/cpu"))
        self.assertTrue(self.comando_com("-r requirements.txt"))
        self.assertIn("AVISO", saida)
        self.assertIn("source venv/bin/activate", saida)

    def test_falha_nas_bibliotecas_e_fatal_e_orienta(self) -> None:
        self.falhas = {"-r requirements.txt"}
        codigo, saida = self.rodar("linux", {("atual",): (3, 12)}, [["atual"]])
        self.assertEqual(codigo, 1)
        self.assertIn("Solução de problemas", saida)
        self.assertEqual(self.comando_com("rpgassistant.diagnostico"), [])

    def test_venv_incompativel_e_recriado(self) -> None:
        venv_python = instalar.python_do_venv(self.raiz)
        venv_python.parent.mkdir(parents=True)
        venv_python.write_text("", encoding="utf-8")
        (self.raiz / "venv" / "marcador.txt").write_text("antigo", encoding="utf-8")
        versoes: Dict[Tuple[str, ...], VersaoPython] = {("atual",): (3, 12), (str(venv_python),): (3, 15)}
        codigo, saida = self.rodar("linux", versoes, [["atual"]])
        self.assertEqual(codigo, 0)
        self.assertIn("recriá-lo", saida)
        self.assertFalse((self.raiz / "venv" / "marcador.txt").exists())
        self.assertTrue(self.comando_com("-m venv venv"))

    def test_venv_compativel_e_reaproveitado(self) -> None:
        venv_python = instalar.python_do_venv(self.raiz)
        venv_python.parent.mkdir(parents=True)
        venv_python.write_text("", encoding="utf-8")
        versoes: Dict[Tuple[str, ...], VersaoPython] = {("atual",): (3, 12), (str(venv_python),): (3, 12)}
        codigo, _ = self.rodar("linux", versoes, [["atual"]])
        self.assertEqual(codigo, 0)
        self.assertEqual(self.comando_com("-m venv venv"), [])


if __name__ == "__main__":
    unittest.main()