"""Coordenação de turno do agente, confirmação humana e log de rastreabilidade (Tomo AI)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from rpgassistant import config
from rpgassistant.core.agent import AgenteTomo, ProvedorDecisao, ResultadoAgente, TrajetoriaExecucao
from rpgassistant.core.models import MensagemChat
from rpgassistant.core.tools import AcaoPendente, RegistroFerramentas, criar_catalogo_padrao
from rpgassistant.core.trace_log import (
    RegistradorTrajetoria,
    formatar_trajetoria,
    montar_pedido_confirmacao,
)

logger = logging.getLogger(__name__)

_MSG_RESPOSTA_VAZIA = (
    "Não foi possível obter uma resposta válida do modelo para este turno. "
    "Verifique se o Ollama e o modelo configurado estão ativos."
)


@dataclass(frozen=True)
class RespostaTurnoUI:
    """Estrutura pronta para exibir na interface após um turno ou confirmação."""

    texto_principal: str
    texto_trajetoria: str
    aguardando_confirmacao: bool
    texto_confirmacao: Optional[str]
    acao_pendente: Optional[AcaoPendente]
    trajetoria: TrajetoriaExecucao


class CoordenadorAgente:
    """Orquestra AgenteTomo + RegistradorTrajetoria para uma sessão/chat."""

    def __init__(
        self,
        agente: AgenteTomo,
        registrador: Optional[RegistradorTrajetoria] = None,
        *,
        incluir_trajetoria_no_texto: bool = True,
    ) -> None:
        self.agente = agente
        self.registrador = registrador
        self.incluir_trajetoria_no_texto = incluir_trajetoria_no_texto
        self._chat_id_atual: Optional[int] = None

    @property
    def chat_id_atual(self) -> Optional[int]:
        """Retorna o chat_id ativo durante o turno ou confirmação em execução."""
        return self._chat_id_atual

    def rodar_turno(
        self,
        mensagem_usuario: str,
        historico: List[MensagemChat],
        *,
        estado_sessao: Optional[Dict[str, Any]] = None,
        chat_id: Optional[int] = None,
        modo: Optional[str] = None,
    ) -> RespostaTurnoUI:
        anterior = self._chat_id_atual
        self._chat_id_atual = chat_id
        try:
            resultado = self.agente.executar(
                mensagem_usuario=mensagem_usuario,
                historico=historico,
                estado_sessao=estado_sessao,
                modo=modo,
            )
            return self._finalizar_resposta(resultado, chat_id=chat_id, modo=modo)
        finally:
            self._chat_id_atual = anterior

    def confirmar_acao(
        self,
        pendente: AcaoPendente,
        confirmado: bool,
        mensagem_usuario: str,
        historico: List[MensagemChat],
        *,
        estado_sessao: Optional[Dict[str, Any]] = None,
        trajetoria_anterior: Optional[TrajetoriaExecucao] = None,
        chat_id: Optional[int] = None,
        modo: Optional[str] = None,
    ) -> RespostaTurnoUI:
        anterior = self._chat_id_atual
        self._chat_id_atual = chat_id
        try:
            resultado = self.agente.resolver_confirmacao(
                pendente=pendente,
                confirmado=confirmado,
                mensagem_usuario=mensagem_usuario,
                historico=historico,
                estado_sessao=estado_sessao,
                trajetoria_anterior=trajetoria_anterior,
                modo=modo,
            )
            return self._finalizar_resposta(resultado, chat_id=chat_id, modo=modo)
        finally:
            self._chat_id_atual = anterior

    def _finalizar_resposta(
        self,
        resultado: ResultadoAgente,
        *,
        chat_id: Optional[int],
        modo: Optional[str],
    ) -> RespostaTurnoUI:
        if self.registrador is not None:
            try:
                self.registrador.registrar(resultado, chat_id=chat_id, modo=modo)
            except Exception as exc:
                logger.warning("Falha ao registrar trajetória do agente: %s", exc, exc_info=True)

        texto_traj = formatar_trajetoria(resultado)
        texto_conf = (
            montar_pedido_confirmacao(resultado.acao_pendente)
            if resultado.acao_pendente is not None
            else None
        )

        if resultado.aguardando_confirmacao and texto_conf:
            base = texto_conf
        else:
            resposta_limpa = (resultado.resposta or "").strip()
            base = resposta_limpa or _MSG_RESPOSTA_VAZIA

        if self.incluir_trajetoria_no_texto and base:
            texto_final = f"{base}\n\n---\n{texto_traj}" if texto_traj else base
        elif self.incluir_trajetoria_no_texto:
            texto_final = texto_traj
        else:
            texto_final = base

        return RespostaTurnoUI(
            texto_principal=texto_final,
            texto_trajetoria=texto_traj,
            aguardando_confirmacao=resultado.aguardando_confirmacao,
            texto_confirmacao=texto_conf,
            acao_pendente=resultado.acao_pendente,
            trajetoria=resultado.trajetoria,
        )


def criar_coordenador_padrao(
    buscador: Callable[[str, Optional[str]], Dict[str, Any]],
    provedor_decisao: ProvedorDecisao,
    diretorio_base: Optional[Path] = None,
    *,
    max_iteracoes: Optional[int] = None,
    max_mensagens_memoria: Optional[int] = None,
    incluir_trajetoria_no_texto: bool = True,
) -> CoordenadorAgente:
    """Atalho de montagem com catálogo padrão, log JSONL em logs/ e rascunhos em rascunhos/."""
    cfg = config.settings
    base = Path(diretorio_base) if diretorio_base is not None else cfg.data_dir
    iteracoes = max_iteracoes if max_iteracoes is not None else cfg.max_iteracoes_agente
    janela_memoria = (
        max_mensagens_memoria
        if max_mensagens_memoria is not None
        else cfg.memoria_janela_agente
    )

    catalogo: RegistroFerramentas = criar_catalogo_padrao(
        buscador=buscador,
        diretorio_rascunhos=base / "rascunhos",
    )
    agente = AgenteTomo(
        catalogo=catalogo,
        provedor_decisao=provedor_decisao,
        max_iteracoes=iteracoes,
        max_mensagens_memoria=janela_memoria,
    )
    registrador = RegistradorTrajetoria(base / "logs" / "trajetoria.jsonl")
    return CoordenadorAgente(
        agente=agente,
        registrador=registrador,
        incluir_trajetoria_no_texto=incluir_trajetoria_no_texto,
    )
