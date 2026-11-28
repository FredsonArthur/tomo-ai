"""Formatação de mensagens, títulos, selos e resumos para a interface."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional

from rpgassistant.core.models import Chat, MensagemChat
from rpgassistant.core.modos import MODO_ASSISTENTE, MODO_JOGADOR, MODO_MESTRE

ESTILO_USUARIO = "usuario"
ESTILO_ASSISTENTE = "assistente"
ESTILO_AVISO = "aviso"
ESTILO_AJUDA = "ajuda"
ESTILO_FEEDBACK = "feedback"
ESTILO_RECUSA = "recusa"
ESTILO_ERRO = "erro"


@dataclass(frozen=True)
class Bolha:
    estilo: str
    autor: str
    texto: str
    rodape: str = ""


def autor_da_ia(modo: Optional[str], nome_personagem: Optional[str] = None) -> str:
    if modo == MODO_MESTRE:
        return "Mestre"
    if modo == MODO_JOGADOR:
        return nome_personagem.strip() if nome_personagem and nome_personagem.strip() else "Jogador IA"
    return "Assistente"


def titulo_do_chat(chat: Chat) -> str:
    prefixos = {
        None: "·",
        MODO_ASSISTENTE: "A",
        MODO_MESTRE: "M",
        MODO_JOGADOR: "J",
    }
    prefixo = prefixos.get(chat.modo, "·")
    return f"[{prefixo}]  {chat.titulo}"


def selo_do_modo(modo: Optional[str]) -> str:
    rotulos = {
        MODO_ASSISTENTE: "Assistente",
        MODO_MESTRE: "Mestre",
        MODO_JOGADOR: "Jogador",
    }
    return rotulos.get(modo, "Escolha o modo")


def resumo_sessao(chat: Chat, configurar: bool) -> List[str]:
    if chat.modo is None:
        return []
    if chat.modo == MODO_ASSISTENTE:
        return ["Consulta baseada nos livros indexados."]
    estado: Dict = chat.estado or {}
    if chat.modo == MODO_MESTRE:
        linhas: List[str] = []
        if configurar:
            linhas.append("Falta configurar o cenário e a ficha inicial da aventura.")
        if estado.get("cenario"):
            linhas.append(f"Cenário: {estado['cenario']}")
        if estado.get("personagem"):
            linhas.append(f"Personagem: {estado['personagem']}")
        if estado.get("estado_combate"):
            linhas.append(f"Combate: {estado['estado_combate']}")
        return linhas
    if chat.modo == MODO_JOGADOR:
        if configurar:
            return ["Falta definir o personagem e o perfil de jogador da IA."]
        linhas = []
        if estado.get("ficha"):
            linhas.append(f"Ficha: {estado['ficha']}")
        if estado.get("arquetipo"):
            linhas.append(f"Perfil: {estado['arquetipo']}")
        return linhas
    return []


def _montar_rodape(extras: Dict) -> str:
    partes: List[str] = []
    if extras.get("estado"):
        partes.append(f"Estado do combate: {extras['estado']}")
    if extras.get("fontes"):
        partes.append(f"Fontes: {extras['fontes']}")
    if extras.get("metricas"):
        partes.append(str(extras["metricas"]))
    return "\n".join(partes)


def descrever_mensagem(mensagem: MensagemChat, modo: Optional[str], nome_personagem: Optional[str] = None) -> Bolha:
    extras = mensagem.extras or {}
    if mensagem.papel == "user":
        autor = "Você (Mestre)" if modo == MODO_JOGADOR else "Você"
        return Bolha(ESTILO_USUARIO, autor, mensagem.conteudo)

    if mensagem.tipo == "ajuda":
        return Bolha(ESTILO_AJUDA, "", mensagem.conteudo)

    if mensagem.tipo == "feedback":
        return Bolha(ESTILO_FEEDBACK, "Mentor", mensagem.conteudo)

    if mensagem.tipo == "aviso":
        if extras.get("recusada"):
            return Bolha(ESTILO_RECUSA, "", mensagem.conteudo, str(extras.get("metricas", "")))
        if mensagem.papel == "sistema":
            return Bolha(ESTILO_AJUDA, "", mensagem.conteudo)
        autor = "RPG AI Assistant" if modo is None else autor_da_ia(modo, nome_personagem)
        return Bolha(ESTILO_AVISO, autor, mensagem.conteudo)

    autor = autor_da_ia(modo, nome_personagem)
    return Bolha(ESTILO_ASSISTENTE, autor, mensagem.conteudo, _montar_rodape(extras))


def markdown_para_exibir(texto: str) -> str:
    if not texto:
        return texto
    # Preserva quebras de linha simples no Markdown sem afetar quebras duplas entre parágrafos.
    return re.sub(r"(?<!\n)\n(?!\n)", "  \n", texto)


def bolha_de_erro(mensagem: str) -> Bolha:
    return Bolha(ESTILO_ERRO, "", f"Erro: {mensagem}")