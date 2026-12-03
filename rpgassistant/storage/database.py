"""
Banco de dados SQLite (Tomo AI)
-------------------------------
Abre (e cria, se preciso) o banco local de chats, aplica as migrações de esquema e oferece
transações seguras. Só usa a biblioteca padrão do Python.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, List, Optional, Sequence, Tuple, Type, Union

from rpgassistant import config
from rpgassistant import errors as _errors_mod
from rpgassistant.errors import RPGAssistantError

logger = logging.getLogger(__name__)

MEMORIA: str = ":memory:"


def _resolver_erro_banco() -> Type[RPGAssistantError]:
    """Usa `BancoDeDadosError` se existir em `rpgassistant.errors`, senão `RPGAssistantError`."""
    erro_cls = getattr(_errors_mod, "BancoDeDadosError", None)
    if isinstance(erro_cls, type) and issubclass(erro_cls, RPGAssistantError):
        return erro_cls
    return RPGAssistantError


BancoDeDadosError: Type[RPGAssistantError] = _resolver_erro_banco()

# Cada migração é uma lista de comandos SQL. A posição na lista é a versão do esquema
# (PRAGMA user_version): para mudar o esquema no futuro, acrescente uma nova migração ao final.
MIGRACOES: List[Tuple[str, ...]] = [
    (
        """
        CREATE TABLE chats (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo        TEXT NOT NULL,
            modo          TEXT,
            estado        TEXT NOT NULL DEFAULT '{}',
            criado_em     TEXT NOT NULL,
            atualizado_em TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE mensagens (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id   INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
            ordem     INTEGER NOT NULL,
            papel     TEXT NOT NULL,
            tipo      TEXT NOT NULL DEFAULT 'fala',
            conteudo  TEXT NOT NULL,
            extras    TEXT NOT NULL DEFAULT '{}',
            criado_em TEXT NOT NULL,
            UNIQUE (chat_id, ordem)
        )
        """,
        "CREATE INDEX idx_chats_atualizado ON chats (atualizado_em DESC)",
    ),
]
VERSAO_ATUAL: int = len(MIGRACOES)


def _normalizar_caminho_banco(caminho: Optional[Union[str, Path]]) -> str:
    """Resolve o caminho do banco SQLite, usando `config.settings` se omitido."""
    if caminho is None:
        cfg = getattr(config, "settings", None)
        if cfg is not None:
            for attr in ("db_path", "database_path", "chats_db_path"):
                valor = getattr(cfg, attr, None)
                if valor:
                    return str(valor)
            data_dir = getattr(cfg, "data_dir", None)
            if data_dir:
                return str(Path(data_dir) / "tomo_ai.db")
        return MEMORIA
    return str(caminho)


class Database:
    """Conexão única e protegida por trava, pensada para uso a partir de uma interface gráfica."""

    def __init__(self, caminho: Optional[Union[str, Path]] = MEMORIA) -> None:
        self.caminho: str = _normalizar_caminho_banco(caminho)
        self._lock = threading.RLock()
        self._profundidade: int = 0
        self._fechado: bool = False
        self._conn: Optional[sqlite3.Connection] = None

        if not self.em_memoria:
            Path(self.caminho).parent.mkdir(parents=True, exist_ok=True)

        conn: Optional[sqlite3.Connection] = None
        try:
            # isolation_level=None: controlamos as transações explicitamente (BEGIN/COMMIT).
            conn = sqlite3.connect(
                self.caminho,
                isolation_level=None,
                check_same_thread=False,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            if not self.em_memoria:
                conn.execute("PRAGMA journal_mode = WAL")

            integridade = conn.execute("PRAGMA quick_check").fetchone()
            status = integridade[0] if integridade is not None else "erro"
            if status != "ok":
                raise BancoDeDadosError(f"O banco de chats parece corrompido ({status}).")

            self._conn = conn
            self._migrar()
        except sqlite3.DatabaseError as exc:
            self._conn = conn
            self.fechar()
            raise BancoDeDadosError(
                f"Não foi possível abrir o banco de chats em {self.caminho}: {exc}. "
                "Se o arquivo estiver danificado, renomeie-o para guardar uma cópia e abra o app de novo."
            ) from exc
        except BancoDeDadosError:
            self._conn = conn
            self.fechar()
            raise

    @property
    def em_memoria(self) -> bool:
        """Indica se a conexão opera em banco volátil (`:memory:`)."""
        return self.caminho == MEMORIA

    def _conexao_ativa(self) -> sqlite3.Connection:
        """Retorna a conexão aberta ou levanta `BancoDeDadosError` se já foi fechada."""
        with self._lock:
            if self._fechado or self._conn is None:
                raise BancoDeDadosError("A conexão com o banco de dados já foi encerrada.")
            return self._conn

    def _migrar(self) -> None:
        conn = self._conexao_ativa()
        linha = conn.execute("PRAGMA user_version").fetchone()
        versao = int(linha[0]) if linha is not None else 0

        if versao > VERSAO_ATUAL:
            raise BancoDeDadosError(
                f"O banco de chats foi criado por uma versão mais nova do app (esquema {versao}, "
                f"esta versão entende até o {VERSAO_ATUAL}). Atualize o app."
            )

        for indice in range(versao, VERSAO_ATUAL):
            logger.info("Aplicando a migração %d do banco de chats", indice + 1)
            with self.transaction():
                for comando in MIGRACOES[indice]:
                    conn.execute(comando)
                conn.execute(f"PRAGMA user_version = {indice + 1}")

    @property
    def versao(self) -> int:
        conn = self._conexao_ativa()
        with self._lock:
            linha = conn.execute("PRAGMA user_version").fetchone()
            return int(linha[0]) if linha is not None else 0

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Agrupa várias operações: ou todas valem, ou nenhuma (desfaz se algo der erro)."""
        conn = self._conexao_ativa()
        with self._lock:
            if self._profundidade > 0:
                self._profundidade += 1
                try:
                    yield
                finally:
                    self._profundidade -= 1
                return

            conn.execute("BEGIN IMMEDIATE")
            self._profundidade = 1
            try:
                yield
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.OperationalError:
                    pass  # o SQLite já tinha desfeito a transação sozinho
                raise
            else:
                conn.execute("COMMIT")
            finally:
                self._profundidade = 0

    def executar(self, sql: str, parametros: Sequence[Any] = ()) -> sqlite3.Cursor:
        conn = self._conexao_ativa()
        with self._lock:
            return conn.execute(sql, tuple(parametros))

    def consultar(self, sql: str, parametros: Sequence[Any] = ()) -> List[sqlite3.Row]:
        conn = self._conexao_ativa()
        with self._lock:
            return conn.execute(sql, tuple(parametros)).fetchall()

    def valor(self, sql: str, parametros: Sequence[Any] = ()) -> Any:
        """Primeiro valor da primeira linha do resultado (ou None)."""
        linhas = self.consultar(sql, parametros)
        return linhas[0][0] if linhas else None

    def fechar(self) -> None:
        with self._lock:
            self._fechado = True
            self._profundidade = 0
            conn = self._conn
            self._conn = None
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *args: Any) -> None:
        self.fechar()