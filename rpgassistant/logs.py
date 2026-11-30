"""
Configuração de logs do Tomo AI
-------------------------------
Centraliza a formatação e o nível de log da aplicação para evitar handlers duplicados,
manter a saída limpa no terminal e gravar logs de execução quando solicitado.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable, Optional, Union

from rpgassistant import config

FORMATO_PADRAO = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
FORMATO_DATA = "%Y-%m-%d %H:%M:%S"

_LOGGERS_SILENCIADOS: tuple[str, ...] = (
    "chromadb",
    "httpx",
    "httpcore",
    "urllib3",
    "sentence_transformers",
)

_MARCA_HANDLER = "_tomo_ai_handler"


def _resolver_nivel(nivel: Optional[Union[int, str]]) -> int:
    """Converte nome ou código numérico de nível de log para inteiro válido do módulo `logging`."""
    if isinstance(nivel, int) and not isinstance(nivel, bool):
        return nivel
    if isinstance(nivel, str) and nivel.strip():
        candidato = logging.getLevelName(nivel.strip().upper())
        if isinstance(candidato, int):
            return candidato
    return logging.INFO


def _silenciar_bibliotecas(loggers_externos: Iterable[str] = _LOGGERS_SILENCIADOS) -> None:
    """Reduz o ruído de logs de dependências de terceiros durante execução e testes."""
    for nome in loggers_externos:
        logger_ext = logging.getLogger(nome)
        logger_ext.setLevel(logging.WARNING)


def configurar_logs(
    nivel: Optional[Union[int, str]] = None,
    *,
    arquivo_log: Optional[Union[str, Path]] = None,
    formato: str = FORMATO_PADRAO,
    forcar_reconfiguracao: bool = False,
) -> logging.Logger:
    """
    Configura o logger raiz da aplicação de forma idempotente.

    - Se `arquivo_log` for informado, adiciona também um `FileHandler` em UTF-8.
    - Retorna o logger principal do pacote (`rpgassistant`).
    """
    nivel_resolvido = _resolver_nivel(nivel)
    logger_raiz = logging.getLogger()
    logger_pacote = logging.getLogger("rpgassistant")

    if forcar_reconfiguracao:
        for handler in list(logger_raiz.handlers):
            if getattr(handler, _MARCA_HANDLER, False):
                logger_raiz.removeHandler(handler)
                handler.close()

    ja_configurado = any(getattr(h, _MARCA_HANDLER, False) for h in logger_raiz.handlers)
    formatador = logging.Formatter(fmt=formato, datefmt=FORMATO_DATA)

    if not ja_configurado:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(nivel_resolvido)
        console_handler.setFormatter(formatador)
        setattr(console_handler, _MARCA_HANDLER, True)
        logger_raiz.addHandler(console_handler)

    logger_raiz.setLevel(nivel_resolvido)
    logger_pacote.setLevel(nivel_resolvido)

    if arquivo_log is not None:
        caminho_log = Path(arquivo_log)
        caminho_log.parent.mkdir(parents=True, exist_ok=True)
        caminho_resolvido = str(caminho_log.resolve())

        ja_tem_arquivo = any(
            isinstance(h, logging.FileHandler)
            and getattr(h, _MARCA_HANDLER, False)
            and getattr(h, "baseFilename", None) == caminho_resolvido
            for h in logger_raiz.handlers
        )
        if not ja_tem_arquivo:
            file_handler = logging.FileHandler(caminho_log, encoding="utf-8")
            file_handler.setLevel(nivel_resolvido)
            file_handler.setFormatter(formatador)
            setattr(file_handler, _MARCA_HANDLER, True)
            logger_raiz.addHandler(file_handler)

    _silenciar_bibliotecas()
    return logger_pacote


def caminho_log_padrao(nome_arquivo: str = "tomo_ai.log") -> Path:
    """Retorna o caminho padrão de log dentro do diretório de dados configurado."""
    return Path(config.settings.data_dir) / "logs" / nome_arquivo


def obter_logger(nome: Optional[str] = None) -> logging.Logger:
    """Retorna um logger nomeado no escopo do Tomo AI."""
    if not nome:
        return logging.getLogger("rpgassistant")
    if nome.startswith("rpgassistant.") or nome == "rpgassistant":
        return logging.getLogger(nome)
    return logging.getLogger(f"rpgassistant.{nome}")