"""
Tomo AI: ponto de entrada da aplicação.

Uso:  python main.py
Se algo der errado na instalação:  python -m rpgassistant.diagnostico
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path
from typing import Any, Dict, Optional


def _garantir_pastas_agente(diretorio_base: Path) -> None:
    """Garante os diretórios usados pelo agente para logs de trajetória e rascunhos."""
    (diretorio_base / "logs").mkdir(parents=True, exist_ok=True)
    (diretorio_base / "rascunhos").mkdir(parents=True, exist_ok=True)


def _construir_coordenador_agente(diretorio_base: Path) -> Any:
    """Monta o CoordenadorAgente conectado aos serviços locais de RAG e Ollama."""
    from rpgassistant.core.runtime import criar_coordenador_padrao

    coordenador_ref: Dict[str, Any] = {"instancia": None}

    def _buscador_rag(consulta: str, livro: Optional[str] = None) -> Dict[str, Any]:
        from rpgassistant.services import rag

        coord = coordenador_ref.get("instancia")
        chat_id_ativo = getattr(coord, "chat_id_atual", None) if coord is not None else None

        # Compatível com diferentes assinaturas internas do serviço RAG
        for nome_fn in ("buscar_trechos", "buscar", "consultar"):
            fn = getattr(rag, nome_fn, None)
            if callable(fn):
                try:
                    sig = inspect.signature(fn)
                    if "chat_id" in sig.parameters:
                        resultado = fn(consulta, chat_id=chat_id_ativo)
                    else:
                        resultado = fn(consulta)
                except (TypeError, ValueError):
                    resultado = fn(consulta)
                if isinstance(resultado, dict):
                    return resultado
                return {"trechos": resultado, "fontes": [livro] if livro else []}
        return {"trechos": [], "fontes": []}

    def _gerar_ollama(prompt: str) -> str:
        from rpgassistant.services import llm

        for nome_fn in ("gerar_resposta", "gerar", "chamar_ollama"):
            fn = getattr(llm, nome_fn, None)
            if callable(fn):
                saida = fn(prompt)
                return saida if isinstance(saida, str) else str(saida)
        return '{"resposta": "Serviço LLM indisponível no momento."}'

    provedor: Any = _gerar_ollama
    try:
        from rpgassistant.services.agent_llm import criar_provedor_ollama  # type: ignore[import-not-found]

        provedor = criar_provedor_ollama(_gerar_ollama)
    except ImportError:
        pass

    coordenador = criar_coordenador_padrao(
        buscador=_buscador_rag,
        provedor_decisao=provedor,
        diretorio_base=diretorio_base,
    )
    coordenador_ref["instancia"] = coordenador
    return coordenador


def _criar_controlador(gerenciador: Any, coordenador: Any) -> Any:
    """Instancia ControladorDeChat injetando o coordenador agêntico se suportado."""
    from rpgassistant.core.controller import ControladorDeChat

    params = inspect.signature(ControladorDeChat.__init__).parameters
    if "coordenador" in params:
        return ControladorDeChat(gerenciador, coordenador=coordenador)

    controlador = ControladorDeChat(gerenciador)
    setattr(controlador, "coordenador", coordenador)
    return controlador


def main() -> int:
    from rpgassistant import ambiente, config
    from rpgassistant.logs import configurar_logs

    configurar_logs()

    # Confere o Python e as bibliotecas antes de abrir qualquer coisa, com mensagens que dizem o que fazer.
    problemas = ambiente.verificar_ambiente()
    for problema in problemas:
        print(("ERRO: " if problema.critico else "AVISO: ") + problema.texto, file=sys.stderr)
    if any(p.critico for p in problemas):
        print("\nPara ver o estado completo da instalação:  python -m rpgassistant.diagnostico", file=sys.stderr)
        return 1

    config.settings.garantir_pastas()
    diretorio_dados = Path(getattr(config.settings, "pasta_de_dados", Path("data")))
    _garantir_pastas_agente(diretorio_dados)

    from PySide6.QtWidgets import QApplication, QMessageBox

    from rpgassistant.core.chats import GerenciadorDeChats
    from rpgassistant.errors import BancoDeDadosError, RPGAssistantError
    from rpgassistant.ui.janela import JanelaPrincipal

    app = QApplication(sys.argv)
    app.setApplicationName("Tomo AI")

    try:
        gerenciador = GerenciadorDeChats.abrir()
    except (BancoDeDadosError, RPGAssistantError, OSError, RuntimeError, ValueError) as e:
        print(f"ERRO: {e}", file=sys.stderr)
        QMessageBox.critical(None, "Banco de chats", str(e))
        return 1

    coordenador = _construir_coordenador_agente(diretorio_dados)
    controlador = _criar_controlador(gerenciador, coordenador)

    janela = JanelaPrincipal(controlador)
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())