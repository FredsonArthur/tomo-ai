"""
Dados de verdade (Tomo AI)
--------------------------
Modelos de linguagem não sorteiam números: eles escolhem um valor que "parece" aleatório.
Para o Mestre e o Jogador virtuais, o sorteio é feito aqui, em Python, e o resultado é
entregue ao modelo numa "bandeja de dados" que ele precisa usar em vez de inventar rolagens.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence, Tuple

# Quantos valores de cada dado a bandeja traz por turno: (faces, quantidade)
_BANDEJA: Tuple[Tuple[int, int], ...] = (
    (20, 4),
    (12, 2),
    (10, 2),
    (8, 3),
    (6, 4),
    (4, 2),
)


def gerar_bandeja_estruturada(
    rng: Optional[random.Random] = None,
    configuracao: Sequence[Tuple[int, int]] = _BANDEJA,
) -> Dict[str, List[int]]:
    """
    Sorteia uma bandeja estruturada de dados (ex.: `{"d20": [14, 3, 19, 8], ...}`).
    Valida `faces >= 2` e `quantidade >= 1` para evitar intervalos inválidos.
    """
    gerador = rng if rng is not None else random
    bandeja: Dict[str, List[int]] = {}
    for faces, quantidade in configuracao:
        if faces < 2:
            raise ValueError(f"Quantidade de faces inválida para dado: {faces}")
        if quantidade < 1:
            raise ValueError(f"Quantidade de rolagens inválida para d{faces}: {quantidade}")
        bandeja[f"d{faces}"] = [gerador.randint(1, faces) for _ in range(quantidade)]
    return bandeja


def formatar_bandeja(bandeja: Dict[str, Sequence[int]]) -> str:
    """Formata um mapa `{"d20": [14, 3, ...], ...}` na linha compacta enviada ao prompt."""
    partes = [
        f"{dado}: {', '.join(str(valor) for valor in valores)}"
        for dado, valores in bandeja.items()
    ]
    return " | ".join(partes)


def bandeja_de_dados(rng: Optional[random.Random] = None) -> str:
    """
    Sorteia uma bandeja nova de dados para o turno.
    Ex.: "d20: 14, 3, 19, 8 | d12: 5, 11 | d10: 2, 7 | d8: 6, 1, 4 | d6: 3, 5, 2, 6 | d4: 1, 4"
    """
    return formatar_bandeja(gerar_bandeja_estruturada(rng=rng))