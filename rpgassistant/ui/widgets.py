"""Widgets da janela do Tomo AI: bolha de mensagem, área de conversa e caixa de entrada."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from rpgassistant.ui.apresentacao import (
    ESTILO_ASSISTENTE,
    ESTILO_FEEDBACK,
    ESTILO_RECUSA,
    ESTILO_USUARIO,
    Bolha,
    markdown_para_exibir,
)

_ESTILOS_ALINHADOS_ESQUERDA = (
    ESTILO_ASSISTENTE,
    ESTILO_RECUSA,
    ESTILO_FEEDBACK,
)
_ALTURA_MAXIMA_ENTRADA = 124


class BolhaMensagem(QFrame):
    """Uma mensagem: autor, texto em Markdown e um rodapé pequeno (fontes, métricas, estado de combate)."""

    def __init__(self, bolha: Bolha, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("bolha")
        self.setProperty("estilo", bolha.estilo)  # o tema escolhe a cor por este valor

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)

        self._autor = QLabel(bolha.autor, self)
        self._autor.setObjectName("autor")

        self._texto = QLabel(self)
        self._texto.setObjectName("texto")
        self._texto.setTextFormat(Qt.TextFormat.MarkdownText)
        self._texto.setWordWrap(True)
        self._texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._rodape = QLabel(bolha.rodape, self)
        self._rodape.setObjectName("rodape")
        self._rodape.setWordWrap(True)
        self._rodape.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout.addWidget(self._autor)
        layout.addWidget(self._texto)
        layout.addWidget(self._rodape)

        self._autor.setVisible(bool(bolha.autor))
        self.definir_rodape(bolha.rodape)
        self.definir_texto(bolha.texto)

    def definir_texto(self, texto: str) -> None:
        """Atualiza o conteúdo principal da bolha formatado para exibição."""
        self._texto.setText(markdown_para_exibir(texto))

    def definir_rodape(self, rodape: str) -> None:
        """Atualiza o texto do rodapé e alterna sua visibilidade conforme o conteúdo."""
        texto_rodape = rodape or ""
        self._rodape.setText(texto_rodape)
        self._rodape.setVisible(bool(texto_rodape))


class AreaConversa(QScrollArea):
    """Lista rolável de bolhas. Mensagens do usuário ficam à direita, as da IA à esquerda e os avisos ocupam a largura toda."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        conteudo = QWidget(self)
        self._layout = QVBoxLayout(conteudo)
        self._layout.setContentsMargins(20, 14, 20, 14)
        self._layout.setSpacing(12)
        self._layout.addStretch(1)  # empurra as bolhas para o topo
        self.setWidget(conteudo)

        self._linhas: List[QWidget] = []
        self._bolhas: List[BolhaMensagem] = []

    @property
    def quantidade(self) -> int:
        """Quantidade de linhas/bolhas atualmente exibidas."""
        return len(self._linhas)

    @property
    def bolhas(self) -> List[BolhaMensagem]:
        """Cópia rasa da lista de bolhas exibidas na conversa."""
        return list(self._bolhas)

    def limpar(self) -> None:
        """Remove todas as bolhas da área de conversa."""
        for linha in self._linhas:
            self._layout.removeWidget(linha)
            linha.deleteLater()
        self._linhas = []
        self._bolhas = []

    def adicionar(self, bolha: Bolha) -> BolhaMensagem:
        """Insere uma nova bolha na conversa de acordo com o seu estilo visual."""
        linha = QWidget(self.widget())
        widget = BolhaMensagem(bolha, linha)
        disposicao = QHBoxLayout(linha)
        disposicao.setContentsMargins(0, 0, 0, 0)

        if bolha.estilo == ESTILO_USUARIO:
            disposicao.addStretch(1)
            disposicao.addWidget(widget, 4)
        elif bolha.estilo in _ESTILOS_ALINHADOS_ESQUERDA:
            disposicao.addWidget(widget, 4)
            disposicao.addStretch(1)
        else:
            disposicao.addWidget(widget)

        indice_insercao = max(0, self._layout.count() - 1)
        self._layout.insertWidget(indice_insercao, linha)  # antes do espaço flexível do final
        self._linhas.append(linha)
        self._bolhas.append(widget)
        return widget

    def rolar_para_o_fim(self) -> None:
        """Agenda a rolagem para o fim após o Qt recalcular a geometria das bolhas."""
        barra = self.verticalScrollBar()
        QTimer.singleShot(0, lambda: barra.setValue(barra.maximum()))


class CaixaDeEntrada(QPlainTextEdit):
    """Caixa de texto em que Enter envia e Shift+Enter quebra a linha."""

    enviar = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText("Escreva aqui (Enter envia, Shift+Enter quebra a linha)")
        self.setMaximumHeight(_ALTURA_MAXIMA_ENTRADA)

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        """Emite `enviar` ao pressionar Enter sem Shift; caso contrário, mantém o comportamento padrão."""
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            evento.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.enviar.emit()
            return
        super().keyPressEvent(evento)