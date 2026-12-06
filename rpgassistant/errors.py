"""
Exceções de domínio do Tomo AI
------------------------------
Hierarquia de erros da aplicação para separar falhas esperadas de domínio
(base vazia, modo já definido, chat não encontrado, ação pendente/cancelada,
erro de ferramenta) de falhas de infraestrutura (Ollama, busca vetorial).
"""

from __future__ import annotations

from typing import Optional


class RPGAssistantError(Exception):
    """Erro base de domínio do Tomo AI."""

    def __init__(self, mensagem: str = "Ocorreu um erro no Tomo AI.", *, codigo: str = "erro_dominio") -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.codigo = codigo


class BancoDeDadosError(RPGAssistantError):
    """Falha ao abrir, inicializar ou acessar o banco de dados de chats."""

    def __init__(
        self,
        mensagem: str = "Não foi possível abrir ou acessar o banco de dados de chats.",
    ) -> None:
        super().__init__(mensagem, codigo="banco_de_dados")


class BaseVaziaError(RPGAssistantError):
    """A base de livros ainda não foi indexada ou não contém trechos."""

    def __init__(
        self,
        mensagem: str = "A base de livros está vazia. Rode a indexação antes de consultar os livros.",
    ) -> None:
        super().__init__(mensagem, codigo="base_vazia")


class BuscaNosLivrosError(RPGAssistantError):
    """Falha técnica ao consultar a base vetorial ou carregar embeddings."""

    def __init__(
        self,
        mensagem: str = "Não foi possível consultar a base vetorial de livros.",
    ) -> None:
        super().__init__(mensagem, codigo="busca_livros")


class ModoJaDefinidoError(RPGAssistantError):
    """Tentativa de alterar ou redefinir o modo de um chat já configurado."""

    def __init__(
        self,
        mensagem: str = "Este chat já possui um modo definido. Abra um novo chat para usar outro modo.",
    ) -> None:
        super().__init__(mensagem, codigo="modo_ja_definido")


class ChatNaoEncontrado(RPGAssistantError):
    """O chat solicitado não existe ou já foi removido do banco."""

    def __init__(self, chat_id: Optional[int] = None, mensagem: Optional[str] = None) -> None:
        texto = mensagem or (
            f"Chat {chat_id} não encontrado." if chat_id is not None else "Chat não encontrado."
        )
        super().__init__(texto, codigo="chat_nao_encontrado")
        self.chat_id = chat_id


class OllamaError(RPGAssistantError):
    """Falha de comunicação, resposta vazia ou erro retornado pelo serviço Ollama."""

    def __init__(
        self,
        mensagem: str = "O serviço Ollama não respondeu conforme esperado.",
    ) -> None:
        super().__init__(mensagem, codigo="ollama_erro")


class ErroFerramentaAgente(RPGAssistantError):
    """Falha de validação ou execução durante a chamada de uma ferramenta pelo agente."""

    def __init__(
        self,
        mensagem: str = "Falha ao executar ferramenta do agente.",
        *,
        ferramenta: Optional[str] = None,
    ) -> None:
        super().__init__(mensagem, codigo="erro_ferramenta")
        self.ferramenta = ferramenta


class ConfirmacaoHumanaPendenteError(RPGAssistantError):
    """Indica que uma ação com efeito aguarda decisão explícita do usuário."""

    def __init__(
        self,
        mensagem: str = "Ação aguarda confirmação humana antes de ser executada.",
        *,
        ferramenta: Optional[str] = None,
    ) -> None:
        super().__init__(mensagem, codigo="confirmacao_pendente")
        self.ferramenta = ferramenta


class LimiteIteracoesAgenteError(RPGAssistantError):
    """O laço do agente atingiu o número máximo de passos sem concluir."""

    def __init__(
        self,
        max_iteracoes: int,
        mensagem: Optional[str] = None,
    ) -> None:
        texto = mensagem or f"O agente atingiu o limite de {max_iteracoes} iterações."
        super().__init__(texto, codigo="limite_iteracoes")
        self.max_iteracoes = max_iteracoes