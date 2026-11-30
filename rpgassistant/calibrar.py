"""
Calibração do limiar de relevância do Tomo AI
---------------------------------------------
Compara as melhores similaridades obtidas para perguntas sobre os livros indexados
("dentro do escopo") e perguntas fora dos livros ("fora do escopo"), sugerindo um
valor equilibrado para `RPG_RELEVANCIA_MINIMA`.

Uso:
  python -m rpgassistant.calibrar
  python -m rpgassistant.calibrar --dataset caminho/calibracao.json
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rpgassistant import config
from rpgassistant.logs import configurar_logs

ResultadoBusca = Dict[str, Any]
FuncaoBusca = Callable[[str, int], List[ResultadoBusca]]

PERGUNTAS_DENTRO_PADRAO: Tuple[str, ...] = (
    "Como funciona a iniciativa em combate?",
    "Quais são as regras para testes de resistência e dificuldade?",
    "Como funciona a recuperação de pontos de vida e descanso?",
    "Quais ações um personagem pode realizar no seu turno?",
    "Como funciona a conjuração de magias e componentes?",
)

PERGUNTAS_FORA_PADRAO: Tuple[str, ...] = (
    "Qual é a receita tradicional de bolo de cenoura com chocolate?",
    "Como configurar um servidor Nginx com certificado SSL no Linux?",
    "Quem ganhou a Copa do Mundo de futebol de 1998?",
    "Qual a fórmula química da fotossíntese nas plantas?",
    "Como calcular juros compostos em uma planilha financeira?",
)


@dataclass(frozen=True)
class AmostraCalibracao:
    """Resultado individual de uma pergunta avaliada na calibração."""

    pergunta: str
    dentro_escopo: bool
    melhor_similaridade: float


@dataclass(frozen=True)
class RelatorioCalibracao:
    """Resumo estatístico da calibração e sugestão de `RPG_RELEVANCIA_MINIMA`."""

    limiar_atual: float
    limiar_sugerido: float
    min_dentro: float
    media_dentro: float
    max_fora: float
    media_fora: float
    margem_separacao: float
    falsos_negativos: int
    falsos_positivos: int
    amostras: List[AmostraCalibracao] = field(default_factory=list)

    def formatar_texto(self) -> str:
        linhas = [
            "CALIBRAÇÃO DE RELEVÂNCIA — TOMO AI",
            "",
            f"Limiar atual (config):    {self.limiar_atual:.2f}",
            f"Limiar sugerido:          {self.limiar_sugerido:.2f}",
            f"Dentro do escopo:         mín={self.min_dentro:.3f} | média={self.media_dentro:.3f}",
            f"Fora do escopo:           máx={self.max_fora:.3f} | média={self.media_fora:.3f}",
            f"Margem de separação:      {self.margem_separacao:+.3f}",
            f"Com limiar sugerido:      falsos_negativos={self.falsos_negativos}, "
            f"falsos_positivos={self.falsos_positivos}",
            "",
            f"Para aplicar, defina: RPG_RELEVANCIA_MINIMA={self.limiar_sugerido:.2f}",
        ]
        if self.amostras:
            linhas.append("")
            linhas.append("Amostras:")
            for item in self.amostras:
                grupo = "DENTRO" if item.dentro_escopo else "FORA  "
                passou = item.melhor_similaridade >= self.limiar_sugerido
                marca = "aceita" if passou else "recusa"
                linhas.append(
                    f"  [{grupo}] sim={item.melhor_similaridade:.3f} ({marca}) | {item.pergunta}"
                )
        return "\n".join(linhas)


def _extrair_similaridade(item: ResultadoBusca) -> float:
    for chave in ("similaridade", "score", "relevancia"):
        valor = item.get(chave)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            return max(0.0, min(1.0, float(valor)))
    distancia = item.get("distancia")
    if isinstance(distancia, (int, float)) and not isinstance(distancia, bool):
        return max(0.0, min(1.0, 1.0 - float(distancia)))
    return 0.0


def _buscar_padrao(consulta: str, top_k: int) -> List[ResultadoBusca]:
    try:
        from rpgassistant.services import rag_service  # type: ignore[attr-defined]
    except ImportError as exc:
        raise RuntimeError(
            "Serviço de RAG não encontrado em 'rpgassistant.services'. "
            "Forneça uma função `buscar` explícita ou verifique a indexação."
        ) from exc

    if hasattr(rag_service, "buscar_trechos"):
        return rag_service.buscar_trechos(consulta=consulta, top_k=top_k)
    if hasattr(rag_service, "buscar"):
        return rag_service.buscar(consulta, top_k=top_k)
    raise RuntimeError("Nenhuma função de busca compatível encontrada em 'rpgassistant.services.rag_service'.")


def carregar_dataset_calibracao(caminho: Path) -> Tuple[List[str], List[str]]:
    """
    Carrega um JSON no formato:
      {"dentro": ["pergunta 1", ...], "fora": ["pergunta 2", ...]}
    """
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not isinstance(dados, dict):
        raise ValueError("O arquivo de calibração deve ser um objeto JSON com chaves 'dentro' e 'fora'.")

    dentro_raw = dados.get("dentro") or dados.get("relevantes") or []
    fora_raw = dados.get("fora") or dados.get("irrelevantes") or []
    if not isinstance(dentro_raw, list) or not isinstance(fora_raw, list):
        raise ValueError("As chaves 'dentro' e 'fora' precisam ser listas de perguntas.")

    dentro = [str(p).strip() for p in dentro_raw if str(p).strip()]
    fora = [str(p).strip() for p in fora_raw if str(p).strip()]
    if not dentro or not fora:
        raise ValueError("Informe ao menos uma pergunta em 'dentro' e uma em 'fora'.")
    return dentro, fora


def _melhor_score_consulta(pergunta: str, buscar: FuncaoBusca, top_k: int) -> float:
    resultados = list(buscar(pergunta, top_k) or [])[:top_k]
    if not resultados:
        return 0.0
    return max(_extrair_similaridade(item) for item in resultados)


def _escolher_melhor_limiar(scores_dentro: Sequence[float], scores_fora: Sequence[float]) -> float:
    """
    Busca o limiar em [0.05, 0.95] que minimiza erros totais (falsos negativos + falsos positivos),
    desempatando pelo ponto médio entre a maior similaridade fora e a menor dentro.
    """
    min_dentro = min(scores_dentro)
    max_fora = max(scores_fora)
    ponto_medio = round(max(0.05, min(0.95, (min_dentro + max_fora) / 2.0)), 2)

    melhor_limiar = ponto_medio
    menor_erro = len(scores_dentro) + len(scores_fora) + 1
    menor_distancia_centro = float("inf")

    for centesimos in range(5, 96):
        candidato = centesimos / 100.0
        fn = sum(1 for s in scores_dentro if s < candidato)
        fp = sum(1 for s in scores_fora if s >= candidato)
        erros = fn + fp
        dist_centro = abs(candidato - ponto_medio)

        if erros < menor_erro or (erros == menor_erro and dist_centro < menor_distancia_centro):
            menor_erro = erros
            menor_distancia_centro = dist_centro
            melhor_limiar = round(candidato, 2)

    return melhor_limiar


def calibrar_relevancia(
    perguntas_dentro: Iterable[str] = PERGUNTAS_DENTRO_PADRAO,
    perguntas_fora: Iterable[str] = PERGUNTAS_FORA_PADRAO,
    *,
    buscar: FuncaoBusca = _buscar_padrao,
    top_k: Optional[int] = None,
    limiar_atual: Optional[float] = None,
) -> RelatorioCalibracao:
    """Executa as perguntas de calibração e calcula o limiar de relevância recomendado."""
    cfg = config.settings
    k = max(1, int(top_k if top_k is not None else cfg.top_k_assistente))
    atual = float(limiar_atual if limiar_atual is not None else cfg.relevancia_minima)

    lista_dentro = [p.strip() for p in perguntas_dentro if p and p.strip()]
    lista_fora = [p.strip() for p in perguntas_fora if p and p.strip()]
    if not lista_dentro or not lista_fora:
        raise ValueError("São necessárias perguntas dentro e fora do escopo para calibrar.")

    amostras: List[AmostraCalibracao] = []
    scores_dentro: List[float] = []
    scores_fora: List[float] = []

    for pergunta in lista_dentro:
        score = _melhor_score_consulta(pergunta, buscar, k)
        scores_dentro.append(score)
        amostras.append(AmostraCalibracao(pergunta=pergunta, dentro_escopo=True, melhor_similaridade=score))

    for pergunta in lista_fora:
        score = _melhor_score_consulta(pergunta, buscar, k)
        scores_fora.append(score)
        amostras.append(AmostraCalibracao(pergunta=pergunta, dentro_escopo=False, melhor_similaridade=score))

    sugerido = _escolher_melhor_limiar(scores_dentro, scores_fora)
    min_dentro = min(scores_dentro)
    max_fora = max(scores_fora)
    fn = sum(1 for s in scores_dentro if s < sugerido)
    fp = sum(1 for s in scores_fora if s >= sugerido)

    return RelatorioCalibracao(
        limiar_atual=atual,
        limiar_sugerido=sugerido,
        min_dentro=min_dentro,
        media_dentro=sum(scores_dentro) / len(scores_dentro),
        max_fora=max_fora,
        media_fora=sum(scores_fora) / len(scores_fora),
        margem_separacao=min_dentro - max_fora,
        falsos_negativos=fn,
        falsos_positivos=fp,
        amostras=amostras,
    )


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Calibra o limiar de relevância do Tomo AI.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Arquivo JSON opcional com chaves 'dentro' e 'fora'.",
    )
    parser.add_argument(
        "--k",
        type=int,
        default=None,
        help="Quantidade de trechos recuperados por consulta (padrão: top_k_assistente).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    configurar_logs()
    args = _construir_parser().parse_args(argv)

    if args.dataset is not None:
        dentro, fora = carregar_dataset_calibracao(args.dataset)
    else:
        dentro, fora = list(PERGUNTAS_DENTRO_PADRAO), list(PERGUNTAS_FORA_PADRAO)

    relatorio = calibrar_relevancia(dentro, fora, top_k=args.k)
    print(relatorio.formatar_texto())
    return 0


if __name__ == "__main__":
    sys.exit(main())