"""
Tomo AI: ponto de entrada da aplicação.

Uso:  python main.py
Se algo der errado na instalação:  python -m rpgassistant.diagnostico
"""

from __future__ import annotations

import inspect
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("rpgassistant.main")


def _garantir_pastas_agente(diretorio_base: Path) -> None:
    """Garante os diretórios usados pelo agente para logs de trajetória e rascunhos."""
    (diretorio_base / "logs").mkdir(parents=True, exist_ok=True)
    (diretorio_base / "rascunhos").mkdir(parents=True, exist_ok=True)


def _extrair_conteudo_resposta(resposta: Any) -> str:
    """Extrai o texto de resposta retornado pelo cliente do Ollama (dict ou objeto)."""
    if isinstance(resposta, str):
        return resposta
    if isinstance(resposta, dict):
        mensagem = resposta.get("message")
        if isinstance(mensagem, dict):
            conteudo = mensagem.get("content", "")
            return conteudo if isinstance(conteudo, str) else str(conteudo)
        if mensagem is not None:
            conteudo = getattr(mensagem, "content", "")
            return conteudo if isinstance(conteudo, str) else str(conteudo)
        conteudo = resposta.get("response", resposta.get("content", ""))
        return conteudo if isinstance(conteudo, str) else str(conteudo)

    mensagem = getattr(resposta, "message", None)
    if mensagem is not None:
        if isinstance(mensagem, dict):
            conteudo = mensagem.get("content", "")
        else:
            conteudo = getattr(mensagem, "content", "")
        return conteudo if isinstance(conteudo, str) else str(conteudo)

    return str(resposta)


def _montar_mensagens_de_contexto(entrada: Any) -> List[Dict[str, str]]:
    """Converte o contexto do AgenteTomo (dict) ou prompt legado (str) em messages."""
    if not isinstance(entrada, dict):
        return [{"role": "user", "content": str(entrada)}]

    mensagens: List[Dict[str, str]] = []
    modo = str(entrada.get("modo") or "assistente")
    ferramentas = entrada.get("ferramentas") or []
    observacoes = entrada.get("observacoes") or []
    exigir_json = bool(entrada.get("exigir_json_valido"))

    instrucoes_sistema = [
        f"Você é o assistente do Tomo AI no modo '{modo}'. Responda em português de forma clara e objetiva."
    ]
    if ferramentas:
        nomes_ferramentas = [
            f.get("nome") or f.get("name") or str(f)
            for f in ferramentas
            if isinstance(f, dict)
        ]
        if nomes_ferramentas:
            instrucoes_sistema.append(
                "Ferramentas disponíveis: " + ", ".join(nomes_ferramentas) + "."
            )
    if exigir_json:
        instrucoes_sistema.append(
            'Se responder diretamente, prefira JSON válido no formato {"resposta": "..."} '
            'ou {"ferramenta": "<nome>", "argumentos": {...}}.'
        )

    mensagens.append({"role": "system", "content": " ".join(instrucoes_sistema)})

    memoria = entrada.get("memoria") or {}
    if isinstance(memoria, dict):
        for item in memoria.get("mensagens") or []:
            if isinstance(item, dict) and "content" in item:
                papel = str(item.get("role") or "user")
                mensagens.append({"role": papel, "content": str(item["content"])})
            elif isinstance(item, str) and item.strip():
                mensagens.append({"role": "user", "content": item.strip()})

    if observacoes:
        mensagens.append(
            {
                "role": "system",
                "content": "Observações anteriores do turno:\n"
                + json.dumps(observacoes, ensure_ascii=False),
            }
        )

    pergunta = str(entrada.get("mensagem_usuario") or "").strip()
    if pergunta:
        mensagens.append({"role": "user", "content": pergunta})

    return mensagens or [{"role": "user", "content": ""}]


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

    def _gerar_ollama(entrada: Any) -> str:
        from rpgassistant.services import llm

        mensagens = _montar_mensagens_de_contexto(entrada)
        prompt_texto = (
            str(entrada.get("mensagem_usuario") or "")
            if isinstance(entrada, dict)
            else str(entrada)
        )

        for nome_fn in ("gerar_resposta", "gerar", "chamar_ollama"):
            fn = getattr(llm, nome_fn, None)
            if callable(fn):
                try:
                    saida = fn(prompt_texto)
                    return saida if isinstance(saida, str) else str(saida)
                except Exception as exc:
                    logger.exception("Falha ao chamar %s em rpgassistant.services.llm", nome_fn)
                    return json.dumps({"erro": str(exc)}, ensure_ascii=False)

        chat_fn = getattr(llm, "chat_llm", None)
        if callable(chat_fn):
            try:
                sig = inspect.signature(chat_fn)
                if "temperature" in sig.parameters:
                    resposta = chat_fn(mensagens, temperature=0)
                else:
                    resposta = chat_fn(mensagens)
            except (TypeError, ValueError):
                resposta = chat_fn(mensagens)
            except Exception as exc:
                logger.exception("Falha ao chamar llm.chat_llm no coordenador do agente")
                return json.dumps({"erro": str(exc)}, ensure_ascii=False)

            return _extrair_conteudo_resposta(resposta).strip()

        logger.error("Nenhuma função compatível encontrada em rpgassistant.services.llm")
        return '{"resposta": "Serviço LLM indisponível no momento."}'

    coordenador = criar_coordenador_padrao(
        buscador=_buscador_rag,
        provedor_decisao=_gerar_ollama,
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
