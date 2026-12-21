"""Laço de decisão, rastreabilidade e pausa para confirmação humana do Tomo AI."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from rpgassistant.core.memory import MemoriaCurtoPrazo, montar_memoria_curto_prazo
from rpgassistant.core.models import MensagemChat
from rpgassistant.core.tools import (
    AcaoPendente,
    RegistroFerramentas,
    RequerConfirmacaoHumana,
    ResultadoFerramenta,
)

_BLOCO_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class PassoTrajetoria:
    """Registro de um passo do laço de decisão e execução de ferramenta."""

    passo: int
    ferramenta: str
    argumentos: Dict[str, Any]
    status: str  # "ok", "erro", "aguardando_confirmacao", "cancelado"
    resumo_resultado: str
    resultado: Optional[Dict[str, Any]] = None


@dataclass
class TrajetoriaExecucao:
    """Histórico completo da execução de um turno do agente."""

    max_iteracoes: int
    passos: List[PassoTrajetoria] = field(default_factory=list)
    atingiu_limite: bool = False

    @property
    def total_passos(self) -> int:
        return len(self.passos)

    def clonar(self) -> "TrajetoriaExecucao":
        """Retorna uma cópia independente para evitar mutações colaterais em pausas/retomadas."""
        return TrajetoriaExecucao(
            max_iteracoes=self.max_iteracoes,
            passos=list(self.passos),
            atingiu_limite=self.atingiu_limite,
        )

    def para_dict(self) -> Dict[str, Any]:
        return {
            "max_iteracoes": self.max_iteracoes,
            "total_passos": self.total_passos,
            "atingiu_limite": self.atingiu_limite,
            "passos": [
                {
                    "passo": p.passo,
                    "ferramenta": p.ferramenta,
                    "argumentos": copy.deepcopy(p.argumentos),
                    "status": p.status,
                    "resumo_resultado": p.resumo_resultado,
                    "resultado": copy.deepcopy(p.resultado),
                }
                for p in self.passos
            ],
        }


@dataclass(frozen=True)
class ResultadoAgente:
    """Saída de um turno do agente: resposta final ou ação pendente de confirmação."""

    resposta: str
    trajetoria: TrajetoriaExecucao
    memoria: MemoriaCurtoPrazo
    acao_pendente: Optional[AcaoPendente] = None

    @property
    def aguardando_confirmacao(self) -> bool:
        return self.acao_pendente is not None


ProvedorDecisao = Callable[[Dict[str, Any]], Any]


def _extrair_json_dict(texto: str) -> Optional[Dict[str, Any]]:
    """Tenta decodificar um objeto JSON diretamente ou a partir do primeiro bloco `{...}`."""
    limpo = texto.strip()
    if limpo.startswith("```"):
        linhas = [ln for ln in limpo.splitlines() if not ln.strip().startswith("```")]
        limpo = "\n".join(linhas).strip()

    candidatos = [limpo]
    match = _BLOCO_JSON_RE.search(limpo)
    if match and match.group(0) != limpo:
        candidatos.append(match.group(0))

    for candidato in candidatos:
        try:
            dados = json.loads(candidato)
        except json.JSONDecodeError:
            continue
        if isinstance(dados, dict):
            return dados
    return None


def _interpretar_decisao(bruta: Any) -> Dict[str, Any]:
    """Normaliza a decisão do modelo para {'tipo': 'ferramenta'|'resposta', ...}."""
    if isinstance(bruta, dict):
        dados: Optional[Dict[str, Any]] = bruta
    elif isinstance(bruta, str):
        dados = _extrair_json_dict(bruta)
        if dados is None:
            return {"tipo": "resposta", "conteudo": bruta.strip()}
    elif bruta is None:
        return {"tipo": "resposta", "conteudo": ""}
    else:
        return {"tipo": "resposta", "conteudo": str(bruta).strip()}

    ferramenta = dados.get("ferramenta")
    if isinstance(ferramenta, str) and ferramenta.strip():
        args = dados.get("argumentos")
        return {
            "tipo": "ferramenta",
            "ferramenta": ferramenta.strip(),
            "argumentos": dict(args) if isinstance(args, dict) else {},
        }

    conteudo = dados.get("resposta") if "resposta" in dados else dados.get("conteudo", "")
    if conteudo is None:
        conteudo = ""
    return {"tipo": "resposta", "conteudo": str(conteudo).strip()}


def _resumir_resultado(res: ResultadoFerramenta) -> str:
    if not res.sucesso:
        return f"Erro: {res.erro or 'falha na ferramenta'}"
    partes = [f"{k}={v}" for k, v in res.dados.items()]
    resumo = ", ".join(partes)
    return resumo[:240] + ("..." if len(resumo) > 240 else "")


def _reconstruir_observacoes_anteriores(trajetoria: TrajetoriaExecucao) -> List[Dict[str, Any]]:
    """Reconstrói observações de passos já concluídos antes de uma pausa de confirmação."""
    observacoes: List[Dict[str, Any]] = []
    for passo in trajetoria.passos:
        if passo.status in {"ok", "erro", "cancelado"}:
            observacoes.append(
                {
                    "ferramenta": passo.ferramenta,
                    "argumentos": copy.deepcopy(passo.argumentos),
                    "resultado": copy.deepcopy(passo.resultado)
                    if passo.resultado is not None
                    else {"resumo": passo.resumo_resultado},
                }
            )
    return observacoes


class AgenteTomo:
    """Executa o ciclo pensar -> chamar ferramenta/responder -> observar com limites e rastreio."""

    def __init__(
        self,
        catalogo: RegistroFerramentas,
        provedor_decisao: ProvedorDecisao,
        *,
        max_iteracoes: int = 5,
        max_mensagens_memoria: int = 12,
        max_tentativas_vazio: int = 2,
    ) -> None:
        if max_iteracoes < 1:
            raise ValueError("max_iteracoes deve ser maior ou igual a 1.")
        if max_tentativas_vazio < 1:
            raise ValueError("max_tentativas_vazio deve ser maior ou igual a 1.")
        self.catalogo = catalogo
        self.provedor_decisao = provedor_decisao
        self.max_iteracoes = max_iteracoes
        self.max_mensagens_memoria = max_mensagens_memoria
        self.max_tentativas_vazio = max_tentativas_vazio

    def executar(
        self,
        mensagem_usuario: str,
        historico: List[MensagemChat],
        estado_sessao: Optional[Dict[str, Any]] = None,
        *,
        modo: Optional[str] = None,
    ) -> ResultadoAgente:
        memoria = montar_memoria_curto_prazo(
            historico,
            estado_sessao=estado_sessao,
            max_mensagens=self.max_mensagens_memoria,
        )
        trajetoria = TrajetoriaExecucao(max_iteracoes=self.max_iteracoes)
        return self._rodar_laco(
            mensagem_usuario=mensagem_usuario,
            memoria=memoria,
            trajetoria=trajetoria,
            observacoes=[],
            modo=modo,
        )

    def resolver_confirmacao(
        self,
        pendente: AcaoPendente,
        confirmado: bool,
        mensagem_usuario: str,
        historico: List[MensagemChat],
        estado_sessao: Optional[Dict[str, Any]] = None,
        trajetoria_anterior: Optional[TrajetoriaExecucao] = None,
        *,
        modo: Optional[str] = None,
    ) -> ResultadoAgente:
        """Continua o turno após aprovação ou cancelamento humano de uma ação com efeito."""
        memoria = montar_memoria_curto_prazo(
            historico,
            estado_sessao=estado_sessao,
            max_mensagens=self.max_mensagens_memoria,
        )
        trajetoria = (
            trajetoria_anterior.clonar()
            if trajetoria_anterior is not None
            else TrajetoriaExecucao(max_iteracoes=self.max_iteracoes)
        )
        observacoes = _reconstruir_observacoes_anteriores(trajetoria)

        indice_passo = len(trajetoria.passos) + 1
        if trajetoria.passos and trajetoria.passos[-1].status == "aguardando_confirmacao":
            indice_passo = trajetoria.passos[-1].passo
            trajetoria.passos.pop()

        if not confirmado:
            dados_obs: Dict[str, Any] = {"cancelado": True, "motivo": "Recusado pelo usuário"}
            trajetoria.passos.append(
                PassoTrajetoria(
                    passo=indice_passo,
                    ferramenta=pendente.ferramenta,
                    argumentos=dict(pendente.argumentos),
                    status="cancelado",
                    resumo_resultado="Ação cancelada pelo usuário.",
                    resultado={"cancelado": True},
                )
            )
        else:
            res = self.catalogo.executar(pendente.ferramenta, pendente.argumentos, confirmado=True)
            dados_obs = res.dados if res.sucesso else {"erro": res.erro}
            trajetoria.passos.append(
                PassoTrajetoria(
                    passo=indice_passo,
                    ferramenta=pendente.ferramenta,
                    argumentos=dict(pendente.argumentos),
                    status="ok" if res.sucesso else "erro",
                    resumo_resultado=_resumir_resultado(res),
                    resultado=dados_obs,
                )
            )

        observacoes.append(
            {
                "ferramenta": pendente.ferramenta,
                "argumentos": dict(pendente.argumentos),
                "resultado": dados_obs,
            }
        )

        return self._rodar_laco(
            mensagem_usuario=mensagem_usuario,
            memoria=memoria,
            trajetoria=trajetoria,
            observacoes=observacoes,
            modo=modo,
        )

    def _rodar_laco(
        self,
        mensagem_usuario: str,
        memoria: MemoriaCurtoPrazo,
        trajetoria: TrajetoriaExecucao,
        observacoes: List[Dict[str, Any]],
        *,
        modo: Optional[str] = None,
    ) -> ResultadoAgente:
        schemas = self.catalogo.listar_schemas()
        tentativas_vazio = 0

        while trajetoria.total_passos < self.max_iteracoes:
            contexto: Dict[str, Any] = {
                "mensagem_usuario": mensagem_usuario,
                "modo": modo,
                "memoria": {
                    "estrategia": memoria.estrategia,
                    "mensagens": [m.conteudo for m in memoria.mensagens_selecionadas],
                    "estado_sessao": memoria.estado_sessao,
                },
                "ferramentas": schemas,
                "observacoes": observacoes,
                "passo_atual": trajetoria.total_passos + 1,
                "max_iteracoes": self.max_iteracoes,
                "exigir_json_valido": tentativas_vazio > 0,
            }
            decisao = _interpretar_decisao(self.provedor_decisao(contexto))

            if decisao["tipo"] == "resposta":
                conteudo = decisao["conteudo"]
                if not conteudo and tentativas_vazio < self.max_tentativas_vazio:
                    tentativas_vazio += 1
                    observacoes.append(
                        {
                            "ferramenta": "_sistema",
                            "argumentos": {"motivo": "resposta_vazia"},
                            "resultado": {
                                "aviso": "A decisão anterior veio vazia. Responda com JSON válido ou chame uma ferramenta."
                            },
                        }
                    )
                    continue
                if not conteudo:
                    conteudo = (
                        "Não foi possível obter uma resposta válida do modelo para este turno. "
                        "Verifique se o Ollama e o modelo configurado estão disponíveis."
                    )
                return ResultadoAgente(
                    resposta=conteudo,
                    trajetoria=trajetoria,
                    memoria=memoria,
                    acao_pendente=None,
                )

            tentativas_vazio = 0
            nome_ferramenta = decisao["ferramenta"]
            args_ferramenta = decisao["argumentos"]
            numero_passo = trajetoria.total_passos + 1

            try:
                res = self.catalogo.executar(nome_ferramenta, args_ferramenta, confirmado=False)
            except RequerConfirmacaoHumana as exc:
                pendente = exc.pendente
                trajetoria.passos.append(
                    PassoTrajetoria(
                        passo=numero_passo,
                        ferramenta=pendente.ferramenta,
                        argumentos=dict(pendente.argumentos),
                        status="aguardando_confirmacao",
                        resumo_resultado=f"Aguardando confirmação: {pendente.resumo}",
                    )
                )
                return ResultadoAgente(
                    resposta="",
                    trajetoria=trajetoria,
                    memoria=memoria,
                    acao_pendente=pendente,
                )

            dados_passo = res.dados if res.sucesso else {"erro": res.erro}
            trajetoria.passos.append(
                PassoTrajetoria(
                    passo=numero_passo,
                    ferramenta=nome_ferramenta,
                    argumentos=dict(args_ferramenta) if isinstance(args_ferramenta, dict) else {},
                    status="ok" if res.sucesso else "erro",
                    resumo_resultado=_resumir_resultado(res),
                    resultado=dados_passo,
                )
            )
            observacoes.append(
                {
                    "ferramenta": nome_ferramenta,
                    "argumentos": args_ferramenta,
                    "resultado": dados_passo,
                }
            )

        trajetoria.atingiu_limite = True
        return ResultadoAgente(
            resposta=(
                f"Limite de {self.max_iteracoes} passos atingido antes de concluir a resposta. "
                "Reformule o pedido ou divida em etapas menores."
            ),
            trajetoria=trajetoria,
            memoria=memoria,
            acao_pendente=None,
        )
