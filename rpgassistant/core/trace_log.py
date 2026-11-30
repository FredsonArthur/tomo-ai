"""Rastreabilidade em arquivo (JSONL) e formatação da trajetória do Tomo AI."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from rpgassistant.core.agent import ResultadoAgente
from rpgassistant.core.tools import AcaoPendente


class RegistradorTrajetoria:
    """Grava e consulta execuções do agente em arquivo JSON Lines para rastreabilidade (R3)."""

    def __init__(self, caminho_arquivo: Path) -> None:
        self.caminho_arquivo = Path(caminho_arquivo)

    def registrar(
        self,
        resultado: ResultadoAgente,
        *,
        chat_id: Optional[int] = None,
        modo: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.caminho_arquivo.parent.mkdir(parents=True, exist_ok=True)
        pendente = resultado.acao_pendente
        evento: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "chat_id": chat_id,
            "modo": modo,
            "memoria": {
                "estrategia": resultado.memoria.estrategia,
                "max_mensagens": resultado.memoria.max_mensagens,
                "total_historico": resultado.memoria.total_historico,
                "mensagens_na_janela": len(resultado.memoria.mensagens_selecionadas),
            },
            "trajetoria": resultado.trajetoria.para_dict(),
            "aguardando_confirmacao": resultado.aguardando_confirmacao,
            "acao_pendente": (
                {
                    "ferramenta": pendente.ferramenta,
                    "argumentos": copy.deepcopy(pendente.argumentos),
                    "resumo": pendente.resumo,
                }
                if pendente is not None
                else None
            ),
        }
        with self.caminho_arquivo.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(evento, ensure_ascii=False, default=str) + "\n")
        return evento

    def ler_eventos(self, *, chat_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Lê os eventos registrados no arquivo JSONL, filtrando opcionalmente por `chat_id`."""
        if not self.caminho_arquivo.is_file():
            return []

        eventos: List[Dict[str, Any]] = []
        with self.caminho_arquivo.open("r", encoding="utf-8") as fp:
            for linha in fp:
                bruta = linha.strip()
                if not bruta:
                    continue
                try:
                    item = json.loads(bruta)
                except json.JSONDecodeError:
                    continue
                if not isinstance(item, dict):
                    continue
                if chat_id is not None and item.get("chat_id") != chat_id:
                    continue
                eventos.append(item)
        return eventos

    def ultimos_eventos(
        self,
        limite: int = 10,
        *,
        chat_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Retorna os últimos `limite` eventos gravados."""
        if limite <= 0:
            return []
        return self.ler_eventos(chat_id=chat_id)[-limite:]


def formatar_trajetoria(resultado: ResultadoAgente) -> str:
    """Formata os passos da trajetória para exibição na interface ou rodapé técnico."""
    passos = resultado.trajetoria.passos
    linhas = [
        f"Passos: {resultado.trajetoria.total_passos}/{resultado.trajetoria.max_iteracoes} "
        f"| Memória: {resultado.memoria.estrategia}"
    ]
    for p in passos:
        linhas.append(f"  {p.passo}. {p.ferramenta} [{p.status}] -> {p.resumo_resultado}")
    if resultado.trajetoria.atingiu_limite:
        linhas.append("  Aviso: limite de iterações atingido.")
    return "\n".join(linhas)


def montar_pedido_confirmacao(pendente: AcaoPendente) -> str:
    """Monta o texto claro de confirmação humana antes de executar ação com efeito."""
    args_formatados = ", ".join(f"{k}={v!r}" for k, v in pendente.argumentos.items())
    return (
        f"Confirmação necessária para ação com efeito:\n"
        f"- Ferramenta: {pendente.ferramenta}\n"
        f"- Ação: {pendente.resumo}\n"
        f"- Argumentos: {args_formatados or 'nenhum'}"
    )