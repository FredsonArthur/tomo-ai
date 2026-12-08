"""
Threads da interface (Tomo AI)
------------------------------
O modelo e a indexação vetorial levam tempo, então tudo que bloqueia roda fora da thread da
janela. Os resultados voltam por sinais do Qt, que entregam sempre na thread da janela.

Threads disponíveis:
- TurnoThread: executa um turno do ControladorDeChat (uma pergunta, uma configuração ou um feedback)
  e avisa a janela, pelos sinais, de cada etapa: mensagens salvas, texto chegando, conclusão, falha
  ou cancelamento.
- IndexacaoThread: copia/valida fontes da conversa e reconstrói a base vetorial isolada daquele chat.
- OllamaThread: garante que o servidor do Ollama esteja no ar, sem travar a abertura do app.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Union

from PySide6.QtCore import QObject, QThread, Signal

from rpgassistant import config
from rpgassistant.core.controller import Turno
from rpgassistant.errors import RPGAssistantError
from rpgassistant.services import rag
from rpgassistant.services.ollama_service import iniciar_ollama

logger = logging.getLogger(__name__)


class TurnoThread(QThread):
    """
    Executa um turno do controlador fora da thread da janela.

    Ordem dos sinais em um turno normal:
        salvas -> pedaco (várias vezes) -> concluido
    Em caso de problema, no lugar de `concluido` sai um destes:
        falhou     (houve um erro; o sinal leva a mensagem para mostrar ao usuário)
        cancelado  (o usuário interrompeu a resposta)

    Depois de qualquer um dos três finais, o sinal `finished` do próprio QThread também é emitido.
    """

    # (mensagens que o controlador já gravou no banco, o turno ainda vai chamar o modelo?)
    salvas = Signal(object, bool)
    # Texto acumulado até agora, já pronto para exibir (sem a sentinela nem a linha [ESTADO]).
    pedaco = Signal(str)
    # A resposta final já gravada (MensagemChat), ou None se o turno não usou o modelo.
    concluido = Signal(object)
    # Mensagem de erro escrita para o usuário final.
    falhou = Signal(str)
    # O usuário interrompeu a resposta; a pergunta foi desfeita pelo controlador.
    cancelado = Signal()

    def __init__(self, acao: Callable[[], Turno], parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._acao: Callable[[], Turno] = acao
        self._parar: bool = False

    @property
    def interrompido(self) -> bool:
        """Indica se foi solicitada a interrupção deste turno."""
        return self._parar

    def parar(self) -> None:
        """Pede para interromper; vale a partir do próximo pedaço de texto."""
        self._parar = True

    def run(self) -> None:
        """Corpo da thread: roda o turno e traduz cada desfecho em um sinal para a janela."""
        try:
            turno = self._acao()
            self.salvas.emit(turno.salvas, turno.precisa_modelo)

            iterador = turno.tokens()
            try:
                for _ in iterador:
                    if self._parar:
                        break
                    self.pedaco.emit(turno.texto_visivel())
            finally:
                close_fn = getattr(iterador, "close", None)
                if callable(close_fn):
                    close_fn()

            if self._parar:
                turno.cancelar()
                self.cancelado.emit()
                return
            self.concluido.emit(turno.concluir())

        except RPGAssistantError as exc:
            self.falhou.emit(str(exc))
        except ImportError as exc:
            dependencia = exc.name or str(exc)
            self.falhou.emit(
                f"Falta instalar uma biblioteca ({dependencia}). Rode: pip install -r requirements.txt"
            )
        except Exception as exc:
            logger.exception("Erro inesperado ao processar o turno no Tomo AI")
            self.falhou.emit(f"Erro inesperado: {exc}")


class IndexacaoThread(QThread):
    """
    Copia arquivos enviados pelo usuário para `data/chats/{chat_id}/fontes/`,
    reconstrói o índice vetorial exclusivo daquele `chat_id` e limpa o cache em memória.
    """

    # (quantidade de arquivos adicionados, quantidade de documentos/trechos indexados, caminho vectordb)
    concluido = Signal(int, int, str)
    falhou = Signal(str)

    def __init__(
        self,
        chat_id: Union[str, int],
        arquivos_origem: Sequence[Union[str, Path]],
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.chat_id = chat_id
        self.arquivos_origem: List[Path] = [Path(p) for p in arquivos_origem]

    def run(self) -> None:
        try:
            pasta_fontes, pasta_vectordb = config.settings.garantir_pastas_do_chat(self.chat_id)
            copiados = 0

            for origem in self.arquivos_origem:
                if not origem.exists() or not origem.is_file():
                    continue
                destino = pasta_fontes / origem.name
                shutil.copy2(origem, destino)
                copiados += 1

            store = rag.build_vector_store(chat_id=self.chat_id)
            rag.limpar_cache_rag(self.chat_id)

            total_docs = 0
            if store is not None and hasattr(store, "_collection"):
                try:
                    total_docs = int(store._collection.count())
                except Exception:
                    total_docs = 0

            self.concluido.emit(copiados, total_docs, str(pasta_vectordb))
        except RPGAssistantError as exc:
            self.falhou.emit(str(exc))
        except Exception as exc:
            logger.exception("Erro ao indexar fontes do chat %s", self.chat_id)
            self.falhou.emit(f"Falha ao indexar fontes da conversa: {exc}")


class OllamaThread(QThread):
    """Garante, em segundo plano, que o Ollama esteja no ar (inicia o servidor se for preciso)."""

    pronto = Signal(bool)

    def __init__(self, parent: Optional[QObject] = None, aguardar: float = 15.0) -> None:
        super().__init__(parent)
        self._aguardar: float = float(aguardar)

    def run(self) -> None:
        try:
            ativo = bool(iniciar_ollama(aguardar=self._aguardar))
        except Exception as exc:
            logger.warning("Falha ao verificar/iniciar o Ollama em segundo plano: %s", exc)
            ativo = False
        self.pronto.emit(ativo)