"""Definição, validação e execução segura de ferramentas do agente (Tomo AI)."""

from __future__ import annotations

import copy
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

_DADO_RE = re.compile(r"^\s*(\d+)\s*[dD]\s*(\d+)\s*([+-]\s*\d+)?\s*$")


class ErroValidacaoFerramenta(ValueError):
    """Argumentos inválidos ou fora das regras de segurança."""


class RequerConfirmacaoHumana(Exception):
    """Indica que uma ferramenta com efeito precisa de aprovação antes de rodar."""

    def __init__(self, pendente: "AcaoPendente") -> None:
        super().__init__(pendente.resumo)
        self.pendente = pendente


@dataclass(frozen=True)
class ParametroFerramenta:
    nome: str
    tipo: str  # "str", "int", "bool", "dict"
    descricao: str
    obrigatorio: bool = True
    padrao: Any = None


@dataclass(frozen=True)
class DefinicaoFerramenta:
    nome: str
    descricao: str
    parametros: List[ParametroFerramenta]
    manipulador: Callable[[Dict[str, Any]], Dict[str, Any]]
    requer_confirmacao: bool = False
    descrever_acao: Optional[Callable[[Dict[str, Any]], str]] = None


@dataclass(frozen=True)
class AcaoPendente:
    ferramenta: str
    argumentos: Dict[str, Any]
    resumo: str


@dataclass(frozen=True)
class ResultadoFerramenta:
    ferramenta: str
    sucesso: bool
    dados: Dict[str, Any] = field(default_factory=dict)
    erro: Optional[str] = None


def rolar_dados(expressao: str, rng: Optional[random.Random] = None) -> Dict[str, Any]:
    """Rola dados no formato 'NdM+K' ou 'NdM-K' sem usar eval."""
    if not isinstance(expressao, str) or not expressao.strip():
        raise ErroValidacaoFerramenta("Expressão de dados vazia.")
    match = _DADO_RE.match(expressao)
    if not match:
        raise ErroValidacaoFerramenta(f"Expressão de dados inválida: {expressao!r} (use ex.: '1d20+5').")

    quantidade = int(match.group(1))
    faces = int(match.group(2))
    mod_bruto = (match.group(3) or "0").replace(" ", "")
    modificador = int(mod_bruto)

    if quantidade < 1 or quantidade > 50:
        raise ErroValidacaoFerramenta("Quantidade de dados deve estar entre 1 e 50.")
    if faces < 2 or faces > 1000:
        raise ErroValidacaoFerramenta("Quantidade de faces deve estar entre 2 e 1000.")
    if modificador < -1000 or modificador > 1000:
        raise ErroValidacaoFerramenta("Modificador fora do intervalo permitido (-1000 a 1000).")

    gerador = rng if rng is not None else random.Random()
    rolagens = [gerador.randint(1, faces) for _ in range(quantidade)]
    total = sum(rolagens) + modificador
    return {
        "expressao": expressao.strip(),
        "rolagens": rolagens,
        "modificador": modificador,
        "total": total,
    }


def _checar_tipo(valor: Any, tipo_esperado: str) -> bool:
    if tipo_esperado == "str":
        return isinstance(valor, str)
    if tipo_esperado == "int":
        return isinstance(valor, int) and not isinstance(valor, bool)
    if tipo_esperado == "bool":
        return isinstance(valor, bool)
    if tipo_esperado == "dict":
        return isinstance(valor, dict)
    return False


class RegistroFerramentas:
    """Catálogo e executor com validação estrita e gate de confirmação humana."""

    def __init__(self) -> None:
        self._ferramentas: Dict[str, DefinicaoFerramenta] = {}

    def registrar(self, definicao: DefinicaoFerramenta) -> None:
        if not definicao.nome or not definicao.nome.strip():
            raise ErroValidacaoFerramenta("O nome da ferramenta não pode ser vazio.")
        self._ferramentas[definicao.nome.strip()] = definicao

    def obter(self, nome: str) -> Optional[DefinicaoFerramenta]:
        if not isinstance(nome, str):
            return None
        return self._ferramentas.get(nome.strip())

    def listar_schemas(self) -> List[Dict[str, Any]]:
        return [
            {
                "nome": f.nome,
                "descricao": f.descricao,
                "requer_confirmacao": f.requer_confirmacao,
                "parametros": [
                    {
                        "nome": p.nome,
                        "tipo": p.tipo,
                        "descricao": p.descricao,
                        "obrigatorio": p.obrigatorio,
                        "padrao": copy.deepcopy(p.padrao),
                    }
                    for p in f.parametros
                ],
            }
            for f in self._ferramentas.values()
        ]

    def validar_argumentos(
        self,
        ferramenta: DefinicaoFerramenta,
        argumentos: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if argumentos is not None and not isinstance(argumentos, dict):
            raise ErroValidacaoFerramenta("Argumentos da ferramenta devem ser um dicionário.")
        brutos = dict(argumentos or {})
        nomes_validos = {p.nome for p in ferramenta.parametros}
        desconhecidos = set(brutos.keys()) - nomes_validos
        if desconhecidos:
            raise ErroValidacaoFerramenta(
                f"Parâmetros desconhecidos para {ferramenta.nome}: {sorted(desconhecidos)}"
            )

        validados: Dict[str, Any] = {}
        for param in ferramenta.parametros:
            if param.nome in brutos:
                valor = brutos[param.nome]
            elif not param.obrigatorio:
                valor = copy.deepcopy(param.padrao)
            else:
                raise ErroValidacaoFerramenta(f"Parâmetro obrigatório ausente: {param.nome}")

            if valor is None and not param.obrigatorio:
                validados[param.nome] = None
                continue

            if not _checar_tipo(valor, param.tipo):
                raise ErroValidacaoFerramenta(
                    f"Parâmetro '{param.nome}' de '{ferramenta.nome}' espera '{param.tipo}', "
                    f"recebeu {type(valor).__name__}."
                )
            validados[param.nome] = copy.deepcopy(valor)

        return validados

    def executar(
        self,
        nome: str,
        argumentos: Optional[Dict[str, Any]] = None,
        *,
        confirmado: bool = False,
    ) -> ResultadoFerramenta:
        ferramenta = self.obter(nome)
        if ferramenta is None:
            return ResultadoFerramenta(
                ferramenta=nome,
                sucesso=False,
                erro=f"Ferramenta desconhecida: {nome}",
            )

        try:
            args_validos = self.validar_argumentos(ferramenta, argumentos)
            if ferramenta.requer_confirmacao and not confirmado:
                resumo = (
                    ferramenta.descrever_acao(dict(args_validos))
                    if ferramenta.descrever_acao
                    else f"Executar '{ferramenta.nome}' com {args_validos}"
                )
                raise RequerConfirmacaoHumana(
                    AcaoPendente(
                        ferramenta=ferramenta.nome,
                        argumentos=dict(args_validos),
                        resumo=resumo,
                    )
                )
            saida = ferramenta.manipulador(dict(args_validos))
            if not isinstance(saida, dict):
                saida = {"resultado": saida}
            return ResultadoFerramenta(ferramenta=ferramenta.nome, sucesso=True, dados=saida)
        except RequerConfirmacaoHumana:
            raise
        except Exception as exc:
            return ResultadoFerramenta(ferramenta=ferramenta.nome, sucesso=False, erro=str(exc))


def criar_ferramenta_salvar_rascunho(diretorio_base: Path) -> DefinicaoFerramenta:
    """Ferramenta com efeito em arquivo, restrita ao diretório base e com confirmação humana."""
    base_resolvido = Path(diretorio_base).resolve()

    def _descrever(args: Dict[str, Any]) -> str:
        return f"Salvar arquivo '{args['nome_arquivo']}' em '{base_resolvido.name}/'"

    def _manipulador(args: Dict[str, Any]) -> Dict[str, Any]:
        nome_arq = args["nome_arquivo"].strip()
        if not nome_arq or "/" in nome_arq or "\\" in nome_arq or nome_arq.startswith("."):
            raise ErroValidacaoFerramenta("Nome de arquivo inválido ou inseguro.")
        if not nome_arq.endswith(".md"):
            nome_arq = f"{nome_arq}.md"

        base_resolvido.mkdir(parents=True, exist_ok=True)
        destino = (base_resolvido / nome_arq).resolve()
        if base_resolvido not in destino.parents:
            raise ErroValidacaoFerramenta("Caminho fora do diretório permitido.")

        conteudo = args["conteudo"]
        destino.write_text(conteudo, encoding="utf-8")
        return {"arquivo": str(destino), "bytes": len(conteudo.encode("utf-8"))}

    return DefinicaoFerramenta(
        nome="salvar_rascunho_sessao",
        descricao="Salva um resumo ou rascunho de sessão em arquivo Markdown na pasta de rascunhos.",
        parametros=[
            ParametroFerramenta("nome_arquivo", "str", "Nome do arquivo de saída (ex.: 'sessao_01.md')."),
            ParametroFerramenta("conteudo", "str", "Conteúdo em Markdown a ser gravado."),
        ],
        manipulador=_manipulador,
        requer_confirmacao=True,
        descrever_acao=_descrever,
    )


def criar_ferramenta_buscar_regras(
    buscador: Callable[[str, Optional[str]], Dict[str, Any]],
) -> DefinicaoFerramenta:
    """Ferramenta de consulta (RAG agêntico) chamada apenas quando o agente precisa de regras/lore."""

    def _manipulador(args: Dict[str, Any]) -> Dict[str, Any]:
        consulta = args["consulta"].strip()
        if not consulta:
            raise ErroValidacaoFerramenta("A consulta de busca não pode ser vazia.")
        livro = args.get("livro")
        if isinstance(livro, str):
            livro = livro.strip() or None
        return buscador(consulta, livro)

    return DefinicaoFerramenta(
        nome="buscar_regras_e_lore",
        descricao="Busca regras, condições, magias ou lore nos livros indexados quando necessário.",
        parametros=[
            ParametroFerramenta("consulta", "str", "Pergunta ou termo de regra/lore a pesquisar."),
            ParametroFerramenta(
                "livro",
                "str",
                "Filtro opcional de livro ou fonte específica.",
                obrigatorio=False,
                padrao=None,
            ),
        ],
        manipulador=_manipulador,
        requer_confirmacao=False,
    )


def criar_ferramenta_rolar_dados(rng: Optional[random.Random] = None) -> DefinicaoFerramenta:
    """Ferramenta determinística/segura de rolagem de dados sem uso de eval."""

    def _manipulador(args: Dict[str, Any]) -> Dict[str, Any]:
        return rolar_dados(args["expressao"], rng=rng)

    return DefinicaoFerramenta(
        nome="rolar_dados",
        descricao="Rola dados no formato 'NdM+K' ou 'NdM-K' (ex.: '1d20+5', '2d6-1').",
        parametros=[
            ParametroFerramenta("expressao", "str", "Expressão de dados, ex.: '1d20+4' ou '2d8'."),
        ],
        manipulador=_manipulador,
        requer_confirmacao=False,
    )


def criar_catalogo_padrao(
    buscador: Callable[[str, Optional[str]], Dict[str, Any]],
    diretorio_rascunhos: Path,
    rng: Optional[random.Random] = None,
) -> RegistroFerramentas:
    """Monta o catálogo mínimo de 3 ferramentas (consulta RAG, cálculo de dados e escrita com confirmação)."""
    registro = RegistroFerramentas()
    registro.registrar(criar_ferramenta_buscar_regras(buscador))
    registro.registrar(criar_ferramenta_rolar_dados(rng=rng))
    registro.registrar(criar_ferramenta_salvar_rascunho(diretorio_rascunhos))
    return registro