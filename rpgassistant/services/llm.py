"""
Comunicação com o LLM local (Ollama — Tomo AI)
----------------------------------------------
Todas as chamadas ao modelo passam por aqui: resposta inteira (`chat_llm`) ou em streaming
(`chat_llm_stream`). O modelo e a janela de contexto vêm da configuração, e qualquer falha de
comunicação vira `OllamaError`, para que a interface decida como mostrá-la.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence

from rpgassistant import config
from rpgassistant.errors import OllamaError

logger = logging.getLogger(__name__)

Mensagens = List[Dict[str, str]]


def _normalizar_mensagens(messages: Sequence[Dict[str, Any]]) -> Mensagens:
    """Garante uma lista de mensagens com `role` e `content` em `str`."""
    normalizadas: Mensagens = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user").strip() or "user"
        content = "" if msg.get("content") is None else str(msg.get("content"))
        normalizadas.append({"role": role, "content": content})
    return normalizadas


def _extrair_campo(item: Any, chave: str, padrao: Any = None) -> Any:
    """Lê `chave` de um mapeamento ou atributo de objeto retornado pelo cliente."""
    if isinstance(item, dict):
        return item.get(chave, padrao)
    return getattr(item, chave, padrao)


def _extrair_conteudo_chunk(chunk: Any) -> str:
    """Extrai o texto parcial de um chunk de streaming do Ollama."""
    mensagem = _extrair_campo(chunk, "message")
    if mensagem is None:
        return ""
    conteudo = _extrair_campo(mensagem, "content", "")
    return "" if conteudo is None else str(conteudo)


def _extrair_contagem_tokens(chunk: Any, chave: str) -> int:
    """Extrai com segurança a contagem de tokens de um chunk finalizado."""
    valor = _extrair_campo(chunk, chave, 0)
    if isinstance(valor, bool):
        return 0
    if isinstance(valor, (int, float)):
        return max(0, int(valor))
    return 0


def _ollama_chat(**kwargs: Any) -> Any:
    """Chama o Ollama. A biblioteca só é importada aqui, o que mantém o resto do código testável sem ela."""
    import ollama

    return ollama.chat(**kwargs)


def _erro_ollama(exc: Exception) -> OllamaError:
    """Monta o erro padrão para falhas de comunicação com o Ollama."""
    modelo = config.settings.ollama_model
    return OllamaError(
        f"Não foi possível usar o Ollama: {exc}. Verifique se o serviço está rodando "
        f"('ollama serve') e se o modelo foi baixado ('ollama pull {modelo}')."
    )


def _opcoes(temperature: float, **options: Any) -> Dict[str, Any]:
    """Monta o dicionário de opções do modelo respeitando `config.settings`."""
    opcoes_base: Dict[str, Any] = {
        "num_ctx": config.settings.ollama_num_ctx,
        "temperature": float(temperature),
    }
    opcoes_base.update(options)
    return opcoes_base


def chat_llm(messages: Mensagens, temperature: float, **options: Any) -> Any:
    """
    Faz uma chamada ao Ollama e devolve a resposta inteira.
    Levanta OllamaError se o serviço ou o modelo não estiverem disponíveis.
    """
    payload = _normalizar_mensagens(messages)
    try:
        return _ollama_chat(
            model=config.settings.ollama_model,
            messages=payload,
            options=_opcoes(temperature, **options),
        )
    except OllamaError:
        raise
    except Exception as exc:
        logger.warning("Falha na chamada ao Ollama: %s", exc)
        raise _erro_ollama(exc) from exc


class RespostaEmStream:
    """
    Resposta da LLM que chega aos poucos (streaming). Iterando `tokens()`, cada pedaço de texto
    é entregue assim que o modelo o gera; ao final, `texto` guarda a resposta completa e
    `prompt_tokens`/`completion_tokens` guardam as métricas de uso.
    Falhas durante a geração levantam OllamaError.
    """

    def __init__(self, fonte: Iterable[Any]) -> None:
        self._fonte = fonte
        self.texto: str = ""
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0

    def tokens(self) -> Iterator[str]:
        try:
            for chunk in self._fonte:
                parte = _extrair_conteudo_chunk(chunk)
                if parte:
                    self.texto += parte
                    yield parte
                if bool(_extrair_campo(chunk, "done", False)):
                    self.prompt_tokens = _extrair_contagem_tokens(chunk, "prompt_eval_count")
                    self.completion_tokens = _extrair_contagem_tokens(chunk, "eval_count")
        except OllamaError:
            raise
        except Exception as exc:
            logger.warning("Falha durante o streaming do Ollama: %s", exc)
            raise _erro_ollama(exc) from exc


def chat_llm_stream(messages: Mensagens, temperature: float, **options: Any) -> RespostaEmStream:
    """Como o `chat_llm`, mas devolve a resposta em streaming (ver `RespostaEmStream`)."""
    payload = _normalizar_mensagens(messages)
    try:
        fonte = _ollama_chat(
            model=config.settings.ollama_model,
            messages=payload,
            options=_opcoes(temperature, **options),
            stream=True,
        )
    except OllamaError:
        raise
    except Exception as exc:
        logger.warning("Falha ao abrir o streaming do Ollama: %s", exc)
        raise _erro_ollama(exc) from exc
    return RespostaEmStream(fonte)


def extrair_texto_resposta(resposta: Any) -> str:
    """Extrai o conteúdo textual final de uma resposta completa de `chat_llm`."""
    if isinstance(resposta, str):
        return resposta
    mensagem = _extrair_campo(resposta, "message")
    if mensagem is not None:
        conteudo = _extrair_campo(mensagem, "content", "")
        if conteudo is not None:
            return str(conteudo)
    conteudo_direto = _extrair_campo(resposta, "content", "")
    return "" if conteudo_direto is None else str(conteudo_direto)


def criar_provedor_decisao_ollama(
    temperature: Optional[float] = None,
) -> Any:
    """
    Cria um provedor simples compatível com `AgenteTomo` que consulta o Ollama e devolve
    resposta final textual (`{"tipo": "resposta", "resposta": ...}`) a partir da mensagem e memória.
    """
    temp = float(temperature if temperature is not None else config.settings.temperatura_assistente)

    def _provedor(
        mensagem_usuario: str,
        memoria: List[Dict[str, str]],
        ferramentas: List[Dict[str, Any]],
        estado_sessao: Dict[str, Any],
    ) -> Dict[str, Any]:
        del ferramentas, estado_sessao
        mensagens: Mensagens = _normalizar_mensagens(memoria)
        mensagens.append({"role": "user", "content": mensagem_usuario})
        resposta_bruta = chat_llm(mensagens, temperature=temp)
        return {
            "tipo": "resposta",
            "resposta": extrair_texto_resposta(resposta_bruta).strip(),
        }

    return _provedor