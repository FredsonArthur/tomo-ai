from __future__ import annotations

import socket
import threading
import time
import unittest
from typing import Any, List, Tuple
from unittest import mock

from rpgassistant.services import ollama_service as svc


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        endereco: Tuple[str, int] = s.getsockname()
        return endereco[1]


class OllamaServiceTest(unittest.TestCase):
    """Testes unitários e de integração para detecção e inicialização do serviço Ollama."""

    def test_porta_aberta_e_fechada(self) -> None:
        servidor = socket.socket()
        self.addCleanup(servidor.close)
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(5)
        endereco: Tuple[str, int] = servidor.getsockname()
        self.assertTrue(svc.ollama_ativo("127.0.0.1", endereco[1]))
        self.assertFalse(svc.ollama_ativo("127.0.0.1", porta_livre()))

    def test_ja_ativo_nao_inicia_nada(self) -> None:
        servidor = socket.socket()
        self.addCleanup(servidor.close)
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(5)
        endereco: Tuple[str, int] = servidor.getsockname()
        with mock.patch.object(svc.subprocess, "Popen") as popen:
            self.assertTrue(svc.iniciar_ollama(1, "127.0.0.1", endereco[1]))
        popen.assert_not_called()

    def test_desiste_depois_do_prazo(self) -> None:
        with mock.patch.object(svc.subprocess, "Popen") as popen:
            inicio = time.monotonic()
            self.assertFalse(svc.iniciar_ollama(0.8, "127.0.0.1", porta_livre()))
        assert popen.call_args is not None
        self.assertEqual(popen.call_args[0][0], ["ollama", "serve"])
        self.assertGreaterEqual(time.monotonic() - inicio, 0.7)

    def test_espera_o_servico_subir(self) -> None:
        porta = porta_livre()
        abertos: List[socket.socket] = []

        def fechar_sockets() -> None:
            for s in abertos:
                s.close()

        self.addCleanup(fechar_sockets)

        def subir_depois(_cmd: Any, **_kwargs: Any) -> Any:
            def abrir() -> None:
                time.sleep(0.5)
                s = socket.socket()
                s.bind(("127.0.0.1", porta))
                s.listen(5)
                abertos.append(s)

            threading.Thread(target=abrir, daemon=True).start()
            return mock.MagicMock()

        with mock.patch.object(svc.subprocess, "Popen", subir_depois):
            self.assertTrue(svc.iniciar_ollama(5, "127.0.0.1", porta))

    def test_processo_destacado_no_linux_e_no_windows(self) -> None:
        with mock.patch.object(svc.sys, "platform", "linux"):
            self.assertEqual(svc._opcoes_do_processo(), {"start_new_session": True})
        with mock.patch.object(svc.sys, "platform", "win32"):
            opcoes = svc._opcoes_do_processo()
        self.assertEqual(list(opcoes), ["creationflags"])
        self.assertEqual(opcoes["creationflags"] & 0x08000000, 0x08000000)  # sem janela de console

    def test_popen_recebe_as_opcoes_do_sistema(self) -> None:
        with (
            mock.patch.object(svc.subprocess, "Popen") as popen,
            mock.patch.object(svc.sys, "platform", "win32"),
        ):
            svc.iniciar_ollama(0.1, "127.0.0.1", porta_livre())
        assert popen.call_args is not None
        self.assertIn("creationflags", popen.call_args.kwargs)
        self.assertNotIn("start_new_session", popen.call_args.kwargs)

    def test_ollama_nao_instalado(self) -> None:
        with mock.patch.object(
            svc.subprocess, "Popen", side_effect=FileNotFoundError("ollama")
        ):
            self.assertFalse(svc.iniciar_ollama(1, "127.0.0.1", porta_livre()))


if __name__ == "__main__":
    unittest.main()