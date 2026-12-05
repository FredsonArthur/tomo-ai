"""
Diagnostico da instalacao do Tomo AI
------------------------------------
Mostra, em texto simples, tudo que costuma dar errado em uma instalacao nova ou ambiente de execucao:
versao do Python, bibliotecas, fontes por chat, indices vetoriais, banco de chats, pastas do agente e Ollama.
Util para pedir ajuda: copie a saida.

Uso:  python -m rpgassistant.diagnostico
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from rpgassistant import ambiente, config
from rpgassistant.logs import configurar_logs
from rpgassistant.services import ollama_service

EXTENSOES_FONTES = (".md", ".pdf", ".png", ".jpg", ".jpeg", ".webp")


@dataclass
class Diagnostico:
    python: str
    executavel: str
    sistema: str
    dependencias: List[Tuple[str, Optional[str]]]       # (pacote, versao ou None se nao instalado)
    livros: Dict[str, int]                              # quantidade de arquivos por pasta legada/opcional
    base_vetorial: bool                                 # True se existe ao menos um indice (por chat ou legado)
    chats: Optional[int]                                # None se o banco ainda nao existe
    ollama_ativo: bool
    modelo: str
    modelos_instalados: Optional[List[str]]             # None se nao deu para consultar o Ollama
    configuracao: Dict[str, object] = field(default_factory=dict)
    erro_banco: str = ""
    rascunhos: int = 0
    log_trajetoria: bool = False
    fontes_por_chat: int = 0
    chats_indexados: int = 0


def _listar_modelos() -> Optional[List[str]]:
    """Nomes dos modelos baixados no Ollama (aceita os formatos antigo e novo da biblioteca)."""
    try:
        import ollama
        resposta = ollama.list()
    except Exception:
        return None
    modelos = getattr(resposta, "models", None)
    if modelos is None and isinstance(resposta, dict):
        modelos = resposta.get("models")
    nomes: List[str] = []
    for modelo in modelos or []:
        nome = getattr(modelo, "model", None)
        if nome is None and isinstance(modelo, dict):
            nome = modelo.get("model") or modelo.get("name")
        if nome:
            nomes.append(str(nome))
    return nomes


def modelo_instalado(modelo: str, instalados: List[str]) -> bool:
    """"llama3" conta como instalado se existir "llama3" ou "llama3:latest" (ou outra variante)."""
    return any(nome == modelo or nome.startswith(modelo + ":") for nome in instalados)


def _contar_livros() -> Dict[str, int]:
    """Conta arquivos na pasta legada/opcional de livros, sem exigir que exista."""
    base = config.settings.rulebooks_dir
    contagem: Dict[str, int] = {}
    for subpasta in ("core", "suplements"):
        pasta = base / subpasta
        contagem[subpasta] = (
            sum(1 for p in pasta.rglob("*") if p.suffix.lower() in (".md", ".pdf"))
            if pasta.is_dir()
            else 0
        )
    return contagem


def _contar_fontes_e_indices_por_chat() -> Tuple[int, int]:
    """Retorna (total_de_fontes_nos_chats, quantidade_de_chats_com_indice_vetorial)."""
    chats_dir = config.settings.chats_dir
    if not chats_dir.is_dir():
        return 0, 0

    total_fontes = 0
    chats_indexados = 0

    for pasta_chat in chats_dir.iterdir():
        if not pasta_chat.is_dir():
            continue
        fontes_dir = pasta_chat / "fontes"
        if fontes_dir.is_dir():
            total_fontes += sum(
                1 for p in fontes_dir.rglob("*") if p.is_file() and p.suffix.lower() in EXTENSOES_FONTES
            )
        vectordb_dir = pasta_chat / "vectordb"
        if vectordb_dir.is_dir() and any(vectordb_dir.iterdir()):
            chats_indexados += 1

    return total_fontes, chats_indexados


def _contar_rascunhos() -> int:
    pasta = config.settings.rascunhos_dir
    if not pasta.is_dir():
        return 0
    return sum(1 for p in pasta.rglob("*") if p.is_file())


def _contar_chats() -> Tuple[Optional[int], str]:
    caminho = config.settings.chats_db
    if not caminho.exists():
        return None, ""
    try:
        from rpgassistant.storage.database import Database
        with Database(caminho) as db:
            return db.valor("SELECT COUNT(*) FROM chats"), ""
    except Exception as e:
        return None, str(e)


def coletar(versao_do_pacote: Callable[[str], Optional[str]] = ambiente.versao_instalada,
            ollama_ativo: Callable[[], bool] = ollama_service.ollama_ativo,
            listar_modelos: Callable[[], Optional[List[str]]] = _listar_modelos) -> Diagnostico:
    cfg = config.settings
    ativo = ollama_ativo()
    chats, erro_banco = _contar_chats()
    fontes_por_chat, chats_indexados = _contar_fontes_e_indices_por_chat()
    pasta_vetorial = cfg.vectordb_dir
    tem_base_legada = pasta_vetorial.is_dir() and any(pasta_vetorial.iterdir())
    return Diagnostico(
        python=platform.python_version(),
        executavel=sys.executable,
        sistema=f"{platform.system()} {platform.release()}",
        dependencias=[(pacote, versao_do_pacote(pacote)) for _, pacote in ambiente.DEPENDENCIAS],
        livros=_contar_livros(),
        base_vetorial=chats_indexados > 0 or tem_base_legada,
        chats=chats,
        erro_banco=erro_banco,
        ollama_ativo=ativo,
        modelo=cfg.ollama_model,
        modelos_instalados=listar_modelos() if ativo else None,
        configuracao={
            "relevancia_minima": cfg.relevancia_minima,
            "ollama_num_ctx": cfg.ollama_num_ctx,
            "max_iteracoes_agente": cfg.max_iteracoes_agente,
            "memoria_janela_agente": cfg.memoria_janela_agente,
            "pasta_de_dados": str(cfg.data_dir),
        },
        rascunhos=_contar_rascunhos(),
        log_trajetoria=cfg.trace_log_path.is_file(),
        fontes_por_chat=fontes_por_chat,
        chats_indexados=chats_indexados,
    )


def problemas(d: Diagnostico) -> List[str]:
    """O que precisa de atencao real no ambiente/servico (sem exigir base global pre-populada)."""
    versao = tuple(int(n) for n in d.python.split(".")[:3])
    achados = [p.texto for p in ambiente.verificar_python(versao)]
    ausentes = [pacote for pacote, v in d.dependencias if v is None]
    if ausentes:
        achados.append(f"Bibliotecas nao instaladas neste Python: {', '.join(ausentes)}. Rode: {ambiente.COMANDO_INSTALAR}")
    if d.erro_banco:
        achados.append(f"O banco de chats nao abriu: {d.erro_banco}")
    if not d.ollama_ativo:
        achados.append("O Ollama nao esta respondendo. Inicie-o com: ollama serve")
    elif d.modelos_instalados is not None and not modelo_instalado(d.modelo, d.modelos_instalados):
        achados.append(f"O modelo {d.modelo} nao esta baixado. Rode: ollama pull {d.modelo}")
    return achados


def formatar(d: Diagnostico) -> str:
    def marca(ok: bool) -> str:
        return "[ok]" if ok else "[!!]"

    livros_legados = sum(d.livros.values())
    linhas = [
        "DIAGNOSTICO DO TOMO AI",
        "",
        f"Python:    {d.python}  ({d.executavel})",
        f"Sistema:   {d.sistema}",
        "",
        "Bibliotecas:",
    ]
    linhas += [f"  {marca(v is not None)} {pacote} {v or 'NAO INSTALADO'}" for pacote, v in d.dependencias]
    linhas += [
        "",
        "Dados:",
        f"  [ok] Fontes por chat: {d.fontes_por_chat} arquivo(s), {d.chats_indexados} chat(s) indexado(s)",
        f"  [ok] Acervo global opcional: core={d.livros.get('core', 0)}, suplements={d.livros.get('suplements', 0)}"
        + (" (sem base global: fontes isoladas por chat)" if livros_legados == 0 and not d.base_vetorial else ""),
        f"  {marca(not d.erro_banco)} Banco de chats: "
        + (d.erro_banco if d.erro_banco else ("ainda nao criado" if d.chats is None else f"{d.chats} chat(s)")),
        f"  [ok] Agente: rascunhos={d.rascunhos}, log_trajetoria={'ativo' if d.log_trajetoria else 'nao criado'}",
        "",
        "Ollama:",
        f"  {marca(d.ollama_ativo)} Servico: {'respondendo' if d.ollama_ativo else 'NAO esta respondendo'}",
    ]
    if d.modelos_instalados is not None:
        linhas.append(f"  {marca(modelo_instalado(d.modelo, d.modelos_instalados))} Modelo {d.modelo}: "
                      f"{'baixado' if modelo_instalado(d.modelo, d.modelos_instalados) else 'NAO baixado'}"
                      f"  (instalados: {', '.join(d.modelos_instalados) or 'nenhum'})")
    linhas += ["", "Configuracao: " + ", ".join(f"{k}={v}" for k, v in d.configuracao.items()), ""]

    achados = problemas(d)
    if achados:
        linhas.append("O QUE PRECISA DE ATENCAO:")
        linhas += [f"  - {a}" for a in achados]
    else:
        linhas.append("Tudo certo: nenhum problema encontrado.")
    return "\n".join(linhas)


def main() -> int:
    configurar_logs()
    print(formatar(coletar()))
    return 0


if __name__ == "__main__":
    sys.exit(main())