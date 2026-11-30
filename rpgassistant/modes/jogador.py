"""
Modo Jogador: IA como Jogador de treino (UC07, UC08, UC09 — Tomo AI)
--------------------------------------------------------------------
O usuário é o Mestre e a IA interpreta um personagem jogador.

- UC07: perfil (arquétipo) do jogador: Iniciante, Tático, Roleplay ou Personalizado.
  Cada perfil muda o trecho do prompt e a temperatura, e pode ser trocado no meio da sessão.
- UC08: a IA responde como o personagem, no formato [Ação]/[Fala], sem metagame. Por isso este
  modo NÃO consulta os livros: o personagem só pode saber o que o Mestre descreveu.
- UC09: feedback pedagógico pós-sessão, em que a IA sai do personagem e vira mentora do Mestre.

A fala do jogador (`run_player_simulator_turn_stream`) e o feedback (`iniciar_feedback_stream`) chegam em
streaming, como nos outros modos, para o botão Parar poder interromper a resposta.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List

from rpgassistant import config
from rpgassistant.core.historico import Historico, Mensagem, janela_historico
from rpgassistant.services import llm
from rpgassistant.services.dados import bandeja_de_dados
from rpgassistant.services.prompts import ARCHETYPES, FEEDBACK_PROMPT, PLAYER_PROMPT

# Perfis oferecidos ao usuário (os três prontos + um texto livre)
ARQUETIPOS_DISPONIVEIS: List[str] = list(ARCHETYPES) + ["Personalizado"]

FICHA_PADRAO = "Maga Elfa, Nível 1, PV 8, Inteligência +3, Destreza +2. Curiosa, gentil e um pouco medrosa."
PERFIL_NEUTRO = "Jogue de forma equilibrada, de acordo com a personalidade descrita na ficha."

# O feedback precisa de pelo menos esta quantidade de falas do Mestre (usuário) para ser útil
MIN_FALAS_MESTRE = 2
AVISO_HISTORICO_CURTO = (
    "A sessão ainda está muito curta para uma avaliação. Continue jogando mais algumas "
    "rodadas e peça o feedback de novo, assim eu consigo analisar melhor a sua condução."
)
# Limite do histórico enviado ao feedback (em caracteres), para caber na janela de contexto
LIMITE_HISTORICO_FEEDBACK = 12000

_RE_ACAO = re.compile(r"\[A[çc][ãa]o\]\s*:", re.IGNORECASE)
_RE_FALA = re.compile(r"\[Fala\]\s*:", re.IGNORECASE)

LEMBRETE_FORMATO = (
    "Sua resposta não seguiu o formato. Responda de novo ao Mestre, em 2 a 4 frases, "
    "exatamente neste formato:\n"
    "[Ação]: o que o personagem faz, em terceira pessoa.\n"
    "[Fala]: \"o que o personagem diz, em primeira pessoa.\""
)

_SAUDACOES: Dict[str, str] = {
    "Iniciante": "Pronto, Mestre! Já estou com a ficha de {nome} aberta aqui. Pode descrever onde meu personagem está e como começamos? Se eu me atrapalhar com alguma regra, me avisa!",
    "Tático": "Pronto, Mestre. {nome} está preparado. Descreva a cena e a posição de todos.",
    "Roleplay": "Pronto, Mestre! {nome} está pronto para entrar na história. Pode descrever a cena e eu faço o resto!",
    "Personalizado": "Pronto, Mestre! Já estou com a ficha de {nome} aberta aqui. Pode descrever onde meu personagem está e como começamos!",
}


def saudacao_inicial(nome: str, arquetipo: str) -> str:
    """Primeira fala do jogador virtual, no tom do perfil escolhido (UC07)."""
    nome_limpo = (nome or "").strip() or "meu personagem"
    return _SAUDACOES.get(arquetipo, _SAUDACOES["Personalizado"]).format(nome=nome_limpo)


def bloco_arquetipo(arquetipo: str, personalizado: str = "") -> str:
    """Texto do perfil de jogador que entra no prompt (UC07, incluindo o perfil livre)."""
    if arquetipo == "Personalizado":
        return (personalizado or "").strip() or PERFIL_NEUTRO
    return ARCHETYPES.get(arquetipo, PERFIL_NEUTRO)


def formato_valido(resposta: str) -> bool:
    """A resposta do jogador precisa ter as duas partes: [Ação]: e [Fala]:."""
    texto = resposta or ""
    return bool(_RE_ACAO.search(texto)) and bool(_RE_FALA.search(texto))


def _montar_mensagens(
    user_input: str,
    character: str,
    chat_history: Historico,
    arquetipo: str,
    arquetipo_personalizado: str,
) -> List[Mensagem]:
    """
    Monta as mensagens de um turno do jogador: o prompt do sistema (ficha, perfil e dados sorteados), o
    histórico recente (preservando a abertura da cena) e, por último, a fala do Mestre.
    """
    ficha = (character or "").strip() or FICHA_PADRAO
    system_prompt = PLAYER_PROMPT.format(
        character=ficha,
        archetype=bloco_arquetipo(arquetipo, arquetipo_personalizado),
        dados=bandeja_de_dados(),
    )

    mensagens: List[Mensagem] = [{"role": "system", "content": system_prompt}]
    for msg in janela_historico(chat_history, config.settings.history_window):
        mensagens.append({"role": str(msg["role"]), "content": str(msg["content"])})
    mensagens.append({"role": "user", "content": (user_input or "").strip()})
    return mensagens


class RespostaDoJogadorEmStream:
    """
    Fala do jogador virtual chegando em streaming, com a conferência do formato [Ação]/[Fala] no fim.

    Itere `tokens()` para receber os pedaços. `texto` guarda sempre a fala que vale NO MOMENTO:
    - durante a geração, é o que já chegou da tentativa em curso;
    - se a primeira tentativa vier fora do formato, `tokens()` entrega um pedaço vazio ("") para avisar
      que a tela deve ser limpa, `texto` volta a ficar vazio e a segunda tentativa é transmitida;
    - se a segunda também vier fora do formato, `texto` volta a ser a primeira fala.
    Por isso, quem consome este objeto deve ler `texto`, e não somar os pedaços recebidos.
    Falhas de comunicação com o Ollama levantam OllamaError durante a iteração.
    """

    def __init__(self, mensagens: List[Mensagem], temperatura: float) -> None:
        self._mensagens = mensagens
        self._temperatura = temperatura
        self.texto = ""

    def tokens(self) -> Iterator[str]:
        """Entrega a fala aos poucos. Nada é enviado ao modelo antes de começar a iterar."""
        primeira = llm.chat_llm_stream(self._mensagens, temperature=self._temperatura)
        for parte in primeira.tokens():
            self.texto = primeira.texto
            yield parte
        if formato_valido(primeira.texto):
            return

        self.texto = ""
        yield ""
        refazer = self._mensagens + [
            {"role": "assistant", "content": primeira.texto.strip()},
            {"role": "user", "content": LEMBRETE_FORMATO},
        ]
        segunda = llm.chat_llm_stream(refazer, temperature=min(self._temperatura, 0.4))
        for parte in segunda.tokens():
            self.texto = segunda.texto
            yield parte
        if not formato_valido(segunda.texto):
            self.texto = primeira.texto


def run_player_simulator_turn_stream(
    user_input: str,
    character: str,
    chat_history: Historico,
    arquetipo: str = "Iniciante",
    arquetipo_personalizado: str = "",
) -> RespostaDoJogadorEmStream:
    """
    Processa um turno do jogador virtual, respondendo à narração do Mestre (user_input). A fala chega em
    streaming (veja RespostaDoJogadorEmStream), o que permite interrompê-la no meio (botão Parar).
    """
    mensagens = _montar_mensagens(
        user_input,
        character,
        chat_history,
        arquetipo,
        arquetipo_personalizado,
    )
    return RespostaDoJogadorEmStream(mensagens, config.settings.temperatura_do_arquetipo(arquetipo))


def historico_suficiente(chat_history: Historico) -> bool:
    """Indica se já há falas do Mestre suficientes para gerar o feedback (UC09, FA01)."""
    return sum(1 for msg in chat_history if msg.get("role") == "user") >= MIN_FALAS_MESTRE


def formatar_historico(chat_history: Historico, limite: int = LIMITE_HISTORICO_FEEDBACK) -> str:
    """Transforma o histórico em texto para o prompt de feedback, mantendo o trecho mais recente."""
    linhas: List[str] = []
    for msg in chat_history:
        autor = "Mestre (usuário)" if msg.get("role") == "user" else "Jogador (IA)"
        linhas.append(f"{autor}: {msg.get('content', '')}")
    texto = "\n\n".join(linhas)
    limite_seguro = max(0, int(limite))
    if limite_seguro and len(texto) > limite_seguro:
        texto = "[início da sessão omitido]\n" + texto[-limite_seguro:]
    return texto


def iniciar_feedback_stream(chat_history: Historico) -> llm.RespostaEmStream:
    """
    UC09: a IA sai do personagem e analisa a condução do Mestre (o usuário). O feedback chega em
    streaming, para a interface mostrá-lo enquanto é escrito e permitir interromper (botão Parar).
    """
    mensagens: List[Mensagem] = [
        {"role": "system", "content": FEEDBACK_PROMPT.format(history=formatar_historico(chat_history))},
        {"role": "user", "content": "Gere o feedback da sessão, seguindo as 3 partes."},
    ]
    return llm.chat_llm_stream(mensagens, temperature=config.settings.temperatura_feedback)


def resumo_sessao_jogador(chat_history: Historico, character: str, arquetipo: str) -> Dict[str, Any]:
    """Retorna um resumo estruturado da sessão do modo Jogador para diagnóstico ou rascunhos."""
    falas_mestre = sum(1 for m in chat_history if m.get("role") == "user")
    falas_jogador = sum(1 for m in chat_history if m.get("role") == "assistant")
    return {
        "personagem": (character or "").strip() or FICHA_PADRAO,
        "arquetipo": arquetipo,
        "falas_mestre": falas_mestre,
        "falas_jogador": falas_jogador,
        "pronto_para_feedback": historico_suficiente(chat_history),
    }