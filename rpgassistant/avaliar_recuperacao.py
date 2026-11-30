"""
Avaliação de recuperação vetorial do Tomo AI
--------------------------------------------
Executa um conjunto de consultas de teste contra a base vetorial e calcula métricas
de recuperação (Hit@k, Recall@k e MRR) para apoiar ajustes de `chunk_size`,
`chunk_overlap`, `top_k` e `relevancia_minima`.

Uso:
  python -m rpgassistant.avaliar_recuperacao
  python -m rpgassistant.avaliar_recuperacao --dataset caminho/consultas.json --k 5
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

CasoConsulta = Tuple[str, Sequence[str]]  # (consulta, fontes/trechos esperados)
ResultadoRecuperado = Dict[str, Any]
FuncaoBusca = Callable[[str, int, Optional[str]], List[ResultadoRecuperado]]


@dataclass(frozen=True)
class AvaliacaoConsulta:
    """Resultado da avaliação de uma única consulta."""

    consulta: str
    esperados: Tuple[str, ...]
    recuperados: Tuple[str, ...]
    similaridades: Tuple[float, ...]
    acertou_top_k: bool
    reciprocal_rank: float

    @property
    def melhor_similaridade(self) -> Optional[float]:
        return max(self.similaridades) if self.similaridades else None


@dataclass(frozen=True)
class RelatorioRecuperacao:
    """Resumo agregado da avaliação de recuperação."""

    total_consultas: int
    top_k: int
    limiar_relevancia: float
    hit_rate: float
    mrr: float
    media_melhor_similaridade: float
    abaixo_do_limiar: int
    detalhes: List[AvaliacaoConsulta] = field(default_factory=list)

    def formatar_texto(self) -> str:
        linhas = [
            "AVALIAÇÃO DE RECUPERAÇÃO — TOMO AI",
            "",
            f"Consultas avaliadas:      {self.total_consultas}",
            f"Top-K:                    {self.top_k}",
            f"Limiar relevância:        {self.limiar_relevancia:.2f}",
            f"Hit@K (acerto no top-K):  {self.hit_rate:.2%}",
            f"MRR:                      {self.mrr:.4f}",
            f"Média melhor similaridade:{self.media_melhor_similaridade:.4f}",
            f"Abaixo do limiar:         {self.abaixo_do_limiar}",
        ]
        if self.detalhes:
            linhas.append("")
            linhas.append("Detalhes por consulta:")
            for idx, item in enumerate(self.detalhes, start=1):
                melhor = (
                    f"{item.melhor_similaridade:.2f}"
                    if item.melhor_similaridade is not None
                    else "n/a"
                )
                status = "OK" if item.acertou_top_k else "MISS"
                linhas.append(
                    f"  {idx}. [{status}] RR={item.reciprocal_rank:.2f} | sim={melhor} | {item.consulta}"
                )
        return "\n".join(linhas)


def _normalizar_rotulo(texto: str) -> str:
    return (texto or "").strip().lower()


def _extrair_identificador(item: ResultadoRecuperado) -> str:
    for chave in ("fonte", "origem", "livro", "documento", "id", "trecho"):
        valor = item.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    return ""


def _extrair_similaridade(item: ResultadoRecuperado) -> float:
    for chave in ("similaridade", "score", "relevancia"):
        valor = item.get(chave)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            return max(0.0, min(1.0, float(valor)))
    distancia = item.get("distancia")
    if isinstance(distancia, (int, float)) and not isinstance(distancia, bool):
        return max(0.0, min(1.0, 1.0 - float(distancia)))
    return 0.0


def _corresponde_esperado(candidato: str, esperados: Sequence[str]) -> bool:
    cand_norm = _normalizar_rotulo(candidato)
    if not cand_norm:
        return False
    for esp in esperados:
        esp_norm = _normalizar_rotulo(esp)
        if esp_norm and (esp_norm in cand_norm or cand_norm in esp_norm):
            return True
    return False


def carregar_casos_json(caminho: Path) -> List[CasoConsulta]:
    """Carrega casos de avaliação de um arquivo JSON no formato [{'consulta': ..., 'esperados': [...]}]."""
    bruto = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not isinstance(bruto, list):
        raise ValueError("O arquivo de dataset deve conter uma lista JSON de casos.")

    casos: List[CasoConsulta] = []
    for i, entrada in enumerate(bruto, start=1):
        if not isinstance(entrada, dict):
            raise ValueError(f"Item {i} do dataset inválido: esperado objeto JSON.")
        consulta = str(entrada.get("consulta") or entrada.get("pergunta") or "").strip()
        if not consulta:
            raise ValueError(f"Item {i} do dataset não possui 'consulta'.")
        esperados_raw = entrada.get("esperados") or entrada.get("fontes_esperadas") or []
        if not isinstance(esperados_raw, list):
            raise ValueError(f"Item {i} do dataset possui 'esperados' inválido.")
        esperados = tuple(str(x).strip() for x in esperados_raw if str(x).strip())
        casos.append((consulta, esperados))
    return casos


def _buscar_padrao(consulta: str, top_k: int, livro: Optional[str] = None) -> List[ResultadoRecuperado]:
    """Busca padrão usando o serviço de busca do projeto quando disponível."""
    try:
        from rpgassistant.services import rag_service  # type: ignore[attr-defined]
    except ImportError as exc:
        raise RuntimeError(
            "Serviço de RAG não encontrado em 'rpgassistant.services'. "
            "Forneça uma função `buscar` explícita ou verifique a estrutura do projeto."
        ) from exc

    if hasattr(rag_service, "buscar_trechos"):
        return rag_service.buscar_trechos(consulta=consulta, top_k=top_k, livro=livro)
    if hasattr(rag_service, "buscar"):
        return rag_service.buscar(consulta, top_k=top_k, livro=livro)
    raise RuntimeError("Nenhuma função de busca compatível encontrada em 'rpgassistant.services.rag_service'.")


def avaliar_recuperacao(
    casos: Iterable[CasoConsulta],
    *,
    buscar: FuncaoBusca = _buscar_padrao,
    top_k: Optional[int] = None,
    limiar_relevancia: Optional[float] = None,
    livro: Optional[str] = None,
) -> RelatorioRecuperacao:
    """Avalia uma coleção de consultas e retorna um `RelatorioRecuperacao`."""
    cfg = config.settings
    k = max(1, int(top_k if top_k is not None else cfg.top_k_assistente))
    limiar = float(limiar_relevancia if limiar_relevancia is not None else cfg.relevancia_minima)

    lista_casos = list(casos)
    if not lista_casos:
        return RelatorioRecuperacao(
            total_consultas=0,
            top_k=k,
            limiar_relevancia=limiar,
            hit_rate=0.0,
            mrr=0.0,
            media_melhor_similaridade=0.0,
            abaixo_do_limiar=0,
            detalhes=[],
        )

    detalhes: List[AvaliacaoConsulta] = []
    acertos = 0
    soma_rr = 0.0
    melhores_sim: List[float] = []
    abaixo_limiar = 0

    for consulta, esperados_seq in lista_casos:
        esperados = tuple(esperados_seq)
        resultados = list(buscar(consulta, k, livro) or [])[:k]

        ids_rec = tuple(_extrair_identificador(r) for r in resultados)
        sims_rec = tuple(_extrair_similaridade(r) for r in resultados)

        melhor_sim = max(sims_rec) if sims_rec else None
        if melhor_sim is not None:
            melhores_sim.append(melhor_sim)
            if melhor_sim < limiar:
                abaixo_limiar += 1
        else:
            abaixo_limiar += 1

        rr = 0.0
        for rank, identificador in enumerate(ids_rec, start=1):
            if esperados and _corresponde_esperado(identificador, esperados):
                rr = 1.0 / rank
                break

        acertou = rr > 0.0
        if acertou:
            acertos += 1
        soma_rr += rr

        detalhes.append(
            AvaliacaoConsulta(
                consulta=consulta,
                esperados=esperados,
                recuperados=ids_rec,
                similaridades=sims_rec,
                acertou_top_k=acertou,
                reciprocal_rank=rr,
            )
        )

    total = len(detalhes)
    return RelatorioRecuperacao(
        total_consultas=total,
        top_k=k,
        limiar_relevancia=limiar,
        hit_rate=acertos / total,
        mrr=soma_rr / total,
        media_melhor_similaridade=(sum(melhores_sim) / len(melhores_sim)) if melhores_sim else 0.0,
        abaixo_do_limiar=abaixo_limiar,
        detalhes=detalhes,
    )


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Avalia a recuperação vetorial do Tomo AI.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Caminho para arquivo JSON com consultas e fontes esperadas.",
    )
    parser.add_argument(
        "--k",
        type=int,
        default=None,
        help="Quantidade de resultados (top-K) avaliados por consulta.",
    )
    parser.add_argument(
        "--limiar",
        type=float,
        default=None,
        help="Limiar mínimo de similaridade para contagem de relevância.",
    )
    parser.add_argument(
        "--livro",
        type=str,
        default=None,
        help="Filtro opcional de livro ou fonte.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    configurar_logs()
    args = _construir_parser().parse_args(argv)

    if args.dataset is None:
        print(
            "Nenhum --dataset informado. Crie um arquivo JSON com "
            "[{\"consulta\": \"...\", \"esperados\": [\"livro.md\"]}] e passe via --dataset."
        )
        return 1

    casos = carregar_casos_json(args.dataset)
    relatorio = avaliar_recuperacao(
        casos,
        top_k=args.k,
        limiar_relevancia=args.limiar,
        livro=args.livro,
    )
    print(relatorio.formatar_texto())
    return 0


if __name__ == "__main__":
    sys.exit(main())