"""
Serviço do Ollama (Tomo AI)
---------------------------
Verifica se o servidor local do Ollama está no ar e, se não estiver, tenta iniciá-lo
em segundo plano aguardando a abertura da porta configurada.
"""

from __future__ import annotations

import logging
import socket
import subprocess
import sys
import time
from typing import Any, Dict, Optional

from rpgassistant import config

logger = logging.getLogger(__name__)

HOST: str = "127.0.0.1"
PORTA: int = 11434  # porta padrão do Ollama


def _resolver_host_porta(
    host: Optional[str] = None,
    porta: Optional[int] = None,
) -> tuple[str, int]:
    """Resolve host e porta explícitos ou provenientes de `config.settings`."""
    cfg = getattr(config, "settings", None)
    host_cfg = getattr(cfg, "ollama_host", HOST) if cfg is not None else HOST
    porta_cfg = getattr(cfg, "ollama_port", PORTA) if cfg is not None else PORTA

    host_final = (host if host is not None else host_cfg) or HOST
    host_limpo = str(host_final).strip() or HOST

    porta_bruta = porta if porta is not None else porta_cfg
    if isinstance(porta_bruta, bool) or not isinstance(porta_bruta, int):
        raise ValueError(f"Porta inválida para o serviço Ollama: {porta_bruta!r}")
    if porta_bruta < 1 or porta_bruta > 65535:
        raise ValueError(f"Porta fora do intervalo válido (1-65535): {porta_bruta}")

    return host_limpo, porta_bruta


def _opcoes_do_processo() -> Dict[str, Any]:
    """Faz o 'ollama serve' continuar rodando independente do app (e sem abrir console no Windows)."""
    if sys.platform == "win32":
        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
        return {"creationflags": 0x00000008 | 0x00000200 | 0x08000000}
    return {"start_new_session": True}


def ollama_ativo(
    host: Optional[str] = None,
    porta: Optional[int] = None,
    timeout: float = 0.5,
) -> bool:
    """Indica se há algo aceitando conexões na porta do Ollama."""
    alvo_host, alvo_porta = _resolver_host_porta(host, porta)
    limite_timeout = max(0.05, float(timeout))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(limite_timeout)
        return sock.connect_ex((alvo_host, alvo_porta)) == 0


def iniciar_ollama(
    aguardar: float = 15.0,
    host: Optional[str] = None,
    porta: Optional[int] = None,
    *,
    intervalo_sondagem: float = 0.3,
) -> bool:
    """
    Garante que o Ollama esteja no ar. Se não estiver, executa 'ollama serve' em segundo plano
    e espera (até `aguardar` segundos) a porta abrir. Retorna True se o serviço ficou disponível.
    """
    alvo_host, alvo_porta = _resolver_host_porta(host, porta)
    if ollama_ativo(alvo_host, alvo_porta):
        return True

    try:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **_opcoes_do_processo(),
        )
    except Exception as exc:  # ex.: Ollama não instalado
        logger.warning("Não foi possível iniciar o Ollama automaticamente: %s", exc)
        return False

    espera_maxima = max(0.0, float(aguardar))
    passo = max(0.05, float(intervalo_sondagem))
    limite = time.monotonic() + espera_maxima
    while time.monotonic() < limite:
        if ollama_ativo(alvo_host, alvo_porta):
            return True
        time.sleep(min(passo, max(0.0, limite - time.monotonic())))
    return ollama_ativo(alvo_host, alvo_porta)