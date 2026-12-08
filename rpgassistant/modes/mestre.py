"""
Modo Mestre: IA como Mestre de treino (UC04, UC05, UC06 — Tomo AI)
------------------------------------------------------------------
A IA conduz uma aventura solo (One-on-One), processa as ações do jogador, pede testes de
dados com base nas fontes da conversa (RAG) e gerencia combates.

Para o combate ser confiável, o módulo não depende só da memória do modelo:
- Dados: os sorteios dos monstros vêm de uma "bandeja" rolada em Python (rpgassistant/services/dados.py).
- Estado: o Mestre termina as falas de combate com uma linha "[ESTADO] ..." (PV, CA).
  O módulo guarda essa linha e a devolve ao modelo em todos os turnos, mesmo quando o
  histórico antigo já saiu da janela de contexto.
"""

from __future__ import annotations

import inspect
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from rpgassistant import config
from rpgassistant.core.historico import Historico, Mensagem, janela_historico
from rpgassistant.services import llm, rag
from rpgassistant.services.dados import bandeja_de_dados
from rpgassistant.services.prompts import MASTER_PROMPT

# Opções oferecidas ao configurar uma aventura
CENARIOS: List[str] = [
    "Masmorra nas Ruínas de uma Tumba Antiga",
    "Investigação Urbana em uma Taverna Assombrada",
    "Floresta Sombria e Pântano dos Goblins",
    "Covil do Dragão Jovem nas Montanhas Geladas",
]
FICHA_PADRAO = "Guerreiro Humano, Nível 2 (Espada Curta, Escudo, Cota de Malha)"
FICHA_GENERICA = "Guerreiro Humano, Nível 1"  # usada quando o usuário deixa a ficha em branco (UC04, FA01)

# Linha de estado no fim da fala do Mestre, ex.: "[ESTADO] Jogador PV 12/15 | Goblin PV 3/7 CA 15"
_RE_ESTADO = re.compile(
    r"^[ \t]*\[ESTADO\][ \t]*:?[ \t]*(.*?)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
_RE_INICIO_ESTADO = re.compile(r"^[ \t]*\[ESTADO\]", re.IGNORECASE | re.MULTILINE)
_RE_QUEBRAS_MULTIPLAS = re.compile(r"\n{3,}")


def montar_consulta(user_input: str, chat_history: Historico) -> str:
    """
    Monta a consulta ao RAG. Mensagens como "Tirei 16 no dado" não dizem nada sobre o assunto,
    então a ação do jogador vem acompanhada do fim da última fala do Mestre (onde ele pediu o
    teste ou citou o monstro). A ação vai primeiro porque o modelo de embeddings lê só o
    começo do texto.
    """
    ultima_fala_mestre = ""
    for msg in reversed(chat_history):
        if msg.get("role") == "assistant":
            ultima_fala_mestre = str(msg.get("content", ""))[-250:]
            break
    entrada = (user_input or "").strip()
    return f"{entrada}. {ultima_fala_mestre}".strip()


def extrair_estado(resposta: str, estado_anterior: str = "") -> Tuple[str, str]:
    """
    Separa a linha "[ESTADO] ..." do texto da fala do Mestre.
    Retorna (texto sem a linha, novo estado):
    - sem a linha na resposta, o estado anterior continua valendo;
    - "[ESTADO] Sem combate" limpa o estado.
    """
    bruto = resposta or ""
    encontrados = list(_RE_ESTADO.finditer(bruto))
    if not encontrados:
        return bruto.strip(), estado_anterior

    estado = encontrados[-1].group(1).strip()
    texto = _RE_ESTADO.sub("", bruto)
    texto = _RE_QUEBRAS_MULTIPLAS.sub("\n\n", texto).strip()

    if not estado or estado.lower().startswith(("sem combate", "nenhum")):
        estado = ""
    return texto, estado


def ocultar_linha_estado(texto: str) -> str:
    """
    Esconde a linha "[ESTADO] ..." (inclusive pela metade) de um texto que ainda está chegando
    em streaming, para o usuário não ver o marcador surgindo letra por letra.
    """
    atual = texto or ""
    achado = _RE_INICIO_ESTADO.search(atual)
    if achado:
        return atual[: achado.start()].rstrip()

    ultimo = atual.rfind("[")
    if ultimo != -1:
        inicio_linha = atual.rfind("\n", 0, ultimo) + 1
        comeco_de_linha = atual[inicio_linha:ultimo].strip() == ""
        if comeco_de_linha and "[estado]".startswith(atual[ultimo:].lower()):
            return atual[:inicio_linha].rstrip()
    return atual


def _chamar_recuperar_contexto(
    recuperar_fn: Callable[..., Any],
    consulta: str,
    k: int,
    chat_id: Optional[str | int] = None,
) -> Tuple[str, str]:
    """Chama `recuperar_contexto` passando `chat_id` apenas quando informado e suportado."""
    if chat_id is None:
        return recuperar_fn(consulta, k=k)
    try:
        params = inspect.signature(recuperar_fn).parameters
    except (TypeError, ValueError):
        return recuperar_fn(consulta, k=k, chat_id=chat_id)

    aceita_chat_id = "chat_id" in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    if aceita_chat_id:
        return recuperar_fn(consulta, k=k, chat_id=chat_id)
    return recuperar_fn(consulta, k=k)


def _preparar_turno(
    user_input: str,
    scenario: str,
    character: str,
    chat_history: Historico,
    estado: str,
    chat_id: Optional[str | int] = None,
) -> Tuple[List[Mensagem], str]:
    """Busca nas fontes da conversa, sorteia os dados e monta as mensagens do turno. Retorna (mensagens, fontes)."""
    cenario_limpo = (scenario or "").strip() or CENARIOS[0]
    ficha_limpa = (character or "").strip() or FICHA_GENERICA
    entrada_limpa = (user_input or "").strip()

    # 1. Busca nas fontes da conversa usando a ação do jogador + o fim da última fala do Mestre
    contexto, fontes = _chamar_recuperar_contexto(
        rag.recuperar_contexto,
        montar_consulta(entrada_limpa, chat_history),
        k=config.settings.top_k_mestre,
        chat_id=chat_id,
    )

    # 2. Prompt do sistema: sessão, estado de combate, dados sorteados e contexto das fontes
    system_prompt = MASTER_PROMPT.format(
        scenario=cenario_limpo,
        character=ficha_limpa,
        estado=(estado or "").strip() or "Sem combate em andamento.",
        dados=bandeja_de_dados(),
        context=contexto,
    )

    # 3. Mensagens: system + histórico (abertura da cena + mais recentes) + ação atual
    messages: List[Mensagem] = [{"role": "system", "content": system_prompt}]
    for msg in janela_historico(chat_history, config.settings.history_window):
        messages.append({"role": str(msg["role"]), "content": str(msg["content"])})
    messages.append({"role": "user", "content": entrada_limpa})
    return messages, fontes


def run_master_turn_stream(
    user_input: str,
    scenario: str,
    character: str,
    chat_history: Historico,
    estado: str = "",
    chat_id: Optional[str | int] = None,
) -> Tuple[llm.RespostaEmStream, str]:
    """
    Processa um turno do Mestre virtual e devolve (stream, fontes): a fala chega em streaming.

    chat_history: mensagens anteriores, SEM a mensagem atual (user_input).
    estado: estado de combate vigente (a linha [ESTADO] do turno anterior), ou "".
    chat_id: identificador da conversa para consultar apenas as fontes dela.
    Levanta OllamaError se a LLM local estiver indisponível.
    Quando o stream terminar, passe `stream.texto` para extrair_estado() para separar a fala
    do novo estado; durante o streaming, use ocultar_linha_estado() para exibir o texto.
    """
    messages, fontes = _preparar_turno(
        user_input,
        scenario,
        character,
        chat_history,
        estado,
        chat_id=chat_id,
    )
    return llm.chat_llm_stream(messages, temperature=config.settings.temperatura_mestre), fontes


def resumo_sessao_mestre(
    scenario: str,
    character: str,
    estado: str,
    chat_history: Historico,
) -> Dict[str, Any]:
    """Retorna um resumo estruturado da aventura solo para apoio de estado ou rascunhos."""
    estado_limpo = (estado or "").strip()
    return {
        "cenario": (scenario or "").strip() or CENARIOS[0],
        "personagem": (character or "").strip() or FICHA_GENERICA,
        "em_combate": bool(estado_limpo and not estado_limpo.lower().startswith(("sem combate", "nenhum"))),
        "estado_combate": estado_limpo,
        "turnos_registrados": len(chat_history),
    }