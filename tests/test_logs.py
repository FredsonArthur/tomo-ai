from __future__ import annotations

import logging
import unittest
from pathlib import Path

from rpgassistant import config, logs
from tests.helpers import BaseTeste


class LogsTest(BaseTeste):
    """Testes unitários para configuração e utilitários de log em `rpgassistant.logs`."""

    def _limpar_handlers(self) -> None:
        raiz = logging.getLogger()
        for handler in list(raiz.handlers):
            if getattr(handler, "_tomo_ai_handler", False):
                raiz.removeHandler(handler)
                handler.close()

    def setUp(self) -> None:
        super().setUp()
        logging.disable(logging.NOTSET)
        self._limpar_handlers()
        self.addCleanup(self._limpar_handlers)

    def test_configurar_logs_e_idempotente_e_retorna_logger_do_pacote(self) -> None:
        logger1 = logs.configurar_logs("DEBUG", forcar_reconfiguracao=True)
        logger2 = logs.configurar_logs("DEBUG", forcar_reconfiguracao=False)

        self.assertIs(logger1, logger2)
        self.assertEqual(logger1.name, "rpgassistant")
        self.assertEqual(logger1.level, logging.DEBUG)

        marcados = [h for h in logging.getLogger().handlers if getattr(h, "_tomo_ai_handler", False)]
        self.assertEqual(len(marcados), 1)

    def test_arquivo_log_grava_em_utf8_com_acentos_e_emojis(self) -> None:
        destino = self.pasta / "logs" / "app.log"
        logger = logs.configurar_logs("INFO", arquivo_log=destino, forcar_reconfiguracao=True)
        logger.propagate = True
        logger.info("Atenção: 🎲 ação")

        for handler in list(logging.getLogger().handlers):
            handler.flush()
            if getattr(handler, "_tomo_ai_handler", False):
                handler.close()

        conteudo = destino.read_text(encoding="utf-8")
        self.assertIn("Atenção: 🎲 ação", conteudo)

    def test_obter_logger_e_caminho_log_padrao(self) -> None:
        self.assertEqual(logs.obter_logger("ui.janela").name, "rpgassistant.ui.janela")
        self.assertEqual(logs.obter_logger("rpgassistant.core").name, "rpgassistant.core")
        self.assertEqual(
            logs.caminho_log_padrao("teste.log"),
            Path(config.settings.data_dir) / "logs" / "teste.log",
        )


if __name__ == "__main__":
    unittest.main()