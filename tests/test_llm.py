from __future__ import annotations

import unittest
from dataclasses import replace
from typing import Any, Dict, Iterator, List, Tuple
from unittest import mock

from rpgassistant import config
from rpgassistant.errors import OllamaError
from rpgassistant.services import llm
from tests.helpers import BaseTeste, OllamaFalso, pedacos

Mensagem = Dict[str, str]
MSG: Tuple[Mensagem, ...] = ({"role": "user", "content": "oi"},)
MODELO_PADRAO = "qwen2.5:3b"


class ChatLlmTest(BaseTeste):
    """Testes unitários para chamadas síncronas em `rpgassistant.services.llm.chat_llm`."""

    def test_envia_modelo_mensagens_e_opcoes_da_configuracao(self) -> None:
        falso = self.usar_ollama(OllamaFalso("resposta"))
        mensagens = list(MSG)
        resp = llm.chat_llm(mensagens, temperature=0.3)

        self.assertEqual(resp["message"]["content"], "resposta")
        chamada = falso.chamadas[0]
        self.assertEqual(chamada["model"], MODELO_PADRAO)
        self.assertEqual(chamada["messages"], mensagens)
        self.assertEqual(chamada["options"], {"num_ctx": 8192, "temperature": 0.3})

    def test_opcoes_extras(self) -> None:
        falso = self.usar_ollama(OllamaFalso())
        llm.chat_llm(list(MSG), temperature=0, num_predict=100)
        self.assertEqual(falso.chamadas[0]["options"]["num_predict"], 100)

    def test_usa_a_configuracao_atual(self) -> None:
        novo = replace(self.cfg, ollama_model="llama3.1", ollama_num_ctx=4096)
        falso = self.usar_ollama(OllamaFalso())
        with mock.patch.object(config, "settings", novo):
            llm.chat_llm(list(MSG), temperature=0.5)
        self.assertEqual(
            (falso.chamadas[0]["model"], falso.chamadas[0]["options"]["num_ctx"]),
            ("llama3.1", 4096),
        )

    def test_falha_vira_ollama_error_com_instrucao(self) -> None:
        self.usar_ollama(OllamaFalso(falha=ConnectionError("fora do ar")))
        with self.assertRaises(OllamaError) as ctx:
            llm.chat_llm(list(MSG), temperature=0.3)
        self.assertIn("fora do ar", str(ctx.exception))
        self.assertIn(f"ollama pull {MODELO_PADRAO}", str(ctx.exception))


class StreamTest(BaseTeste):
    """Testes unitários para `llm.chat_llm_stream` e `llm.RespostaEmStream`."""

    def test_pedacos_texto_final_e_metricas(self) -> None:
        falso = self.usar_ollama(OllamaFalso(chunks=["Olá", ", ", "mundo"]))
        stream = llm.chat_llm_stream(list(MSG), temperature=0.3)

        self.assertEqual(list(stream.tokens()), ["Olá", ", ", "mundo"])
        self.assertEqual(stream.texto, "Olá, mundo")
        self.assertEqual((stream.prompt_tokens, stream.completion_tokens), (11, 5))
        self.assertTrue(falso.chamadas[0]["stream"])

    def test_erro_ao_abrir_o_stream(self) -> None:
        self.usar_ollama(OllamaFalso(falha=ConnectionError("fora do ar")))
        with self.assertRaises(OllamaError):
            llm.chat_llm_stream(list(MSG), temperature=0.3)

    def test_erro_no_meio_da_geracao_preserva_o_texto_parcial(self) -> None:
        def gerar(_kwargs: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
            yield {"message": {"content": "par"}}
            raise ConnectionError("caiu")

        self.usar_ollama(OllamaFalso(responder=gerar))
        stream = llm.chat_llm_stream(list(MSG), temperature=0.3)
        recebido: List[str] = []
        with self.assertRaises(OllamaError):
            for parte in stream.tokens():
                recebido.append(parte)
        self.assertEqual(recebido, ["par"])
        self.assertEqual(stream.texto, "par")

    def test_pedacos_vazios_sao_ignorados(self) -> None:
        stream = llm.RespostaEmStream(pedacos(["a", "", "b"]))
        self.assertEqual(list(stream.tokens()), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
