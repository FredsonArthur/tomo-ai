from __future__ import annotations

import os
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Dict, Tuple
from unittest import mock

from rpgassistant import config
from tests.helpers import BaseTeste

MODELO_PADRAO = "qwen2.5:3b"


class ConfigTest(BaseTeste):
    """Testes unitários para `rpgassistant.config.Config` e suas regras de validação."""

    def test_caminhos_derivam_da_pasta_de_dados(self) -> None:
        self.assertEqual(self.cfg.rulebooks_dir, self.pasta / "rulebooks")
        self.assertEqual(self.cfg.vectordb_dir, self.pasta / "vectordb")
        self.assertEqual(self.cfg.chats_db, self.pasta / "chats.db")

    def test_valores_padrao(self) -> None:
        padrao = config.Config()
        self.assertEqual((padrao.ollama_model, padrao.ollama_num_ctx), (MODELO_PADRAO, 8192))
        self.assertEqual(
            (padrao.top_k_assistente, padrao.top_k_mestre, padrao.history_window),
            (8, 3, 10),
        )
        self.assertEqual(padrao.data_dir, config.BASE_DIR / "data")

    def test_variaveis_de_ambiente(self) -> None:
        env: Dict[str, str] = {
            "OLLAMA_MODEL": "llama3.1",
            "OLLAMA_NUM_CTX": "4096",
            "RPG_DATA_DIR": str(self.pasta),
        }
        with mock.patch.dict(os.environ, env):
            cfg = config.Config.from_env()
        self.assertEqual((cfg.ollama_model, cfg.ollama_num_ctx, cfg.data_dir), ("llama3.1", 4096, self.pasta))

    def test_sem_variaveis_usa_o_padrao(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = config.Config.from_env()
        self.assertEqual((cfg.ollama_model, cfg.ollama_num_ctx), (MODELO_PADRAO, 8192))

    def test_numero_invalido_explica_o_problema(self) -> None:
        with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": "muito"}):
            with self.assertRaisesRegex(ValueError, "OLLAMA_NUM_CTX"):
                config.Config.from_env()

    def test_relevancia_minima(self) -> None:
        self.assertEqual(config.Config().relevancia_minima, 0.30)
        casos_validos: Tuple[Tuple[str, float], ...] = (
            ("0.45", 0.45),
            ("0,5", 0.5),
            ("0", 0.0),
            ("1", 1.0),
        )
        for texto, esperado in casos_validos:
            with (
                self.subTest(texto=texto),
                mock.patch.dict(os.environ, {"RPG_RELEVANCIA_MINIMA": texto}),
            ):
                self.assertEqual(config.Config.from_env().relevancia_minima, esperado)

    def test_relevancia_minima_invalida(self) -> None:
        for texto in ("alto", "1.5", "-0.1"):
            with (
                self.subTest(texto=texto),
                mock.patch.dict(os.environ, {"RPG_RELEVANCIA_MINIMA": texto}),
            ):
                with self.assertRaisesRegex(ValueError, "RPG_RELEVANCIA_MINIMA"):
                    config.Config.from_env()

    def test_temperatura_por_arquetipo(self) -> None:
        self.assertEqual(self.cfg.temperatura_do_arquetipo("Tático"), 0.3)
        self.assertEqual(self.cfg.temperatura_do_arquetipo("Roleplay"), 0.8)
        self.assertEqual(
            self.cfg.temperatura_do_arquetipo("Inexistente"),
            self.cfg.temperatura_arquetipo_padrao,
        )

    def test_configuracao_e_imutavel(self) -> None:
        with self.assertRaises(Exception):
            self.cfg.ollama_model = "outro"  # type: ignore[misc]
        self.assertEqual(replace(self.cfg, ollama_model="outro").ollama_model, "outro")

    def test_garantir_pastas_cria_a_pasta_dos_livros(self) -> None:
        self.assertFalse(self.cfg.rulebooks_dir.exists())
        self.cfg.garantir_pastas()
        self.assertTrue(self.cfg.rulebooks_dir.is_dir())

    def test_importar_o_modulo_nao_cria_pastas(self) -> None:
        self.assertFalse(Path(self.pasta / "vectordb").exists())


if __name__ == "__main__":
    unittest.main()
