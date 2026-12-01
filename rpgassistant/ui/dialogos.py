"""Janelas de configuração: nova aventura (Mestre) e novo personagem (Jogador — Tomo AI)."""

from __future__ import annotations

from typing import Optional, Tuple

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QWidget,
)

from rpgassistant.modes import jogador, mestre

_MARGENS_FORMULARIO = (20, 18, 20, 18)
_LARGURA_MINIMA_DIALOGO = 540
_NOME_PADRAO_PERSONAGEM_IA = "Lia"


class DialogoMestre(QDialog):
    """Cenário e ficha do jogador para uma nova aventura solo."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nova aventura solo — Tomo AI")
        self.setMinimumWidth(_LARGURA_MINIMA_DIALOGO)

        self.cenario = QComboBox(self)
        if mestre.CENARIOS:
            self.cenario.addItems(list(mestre.CENARIOS))

        self.cenario_livre = QLineEdit(self)
        self.cenario_livre.setPlaceholderText("Opcional: escreva um cenário personalizado")

        self.ficha = QLineEdit(mestre.FICHA_PADRAO, self)
        self.ficha.setPlaceholderText("Resumo do personagem, nível e equipamentos principais")

        formulario = QFormLayout(self)
        formulario.setContentsMargins(*_MARGENS_FORMULARIO)
        formulario.setSpacing(10)
        formulario.addRow("Cenário:", self.cenario)
        formulario.addRow("Cenário livre:", self.cenario_livre)
        formulario.addRow("Sua ficha:", self.ficha)

        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        formulario.addRow(botoes)

    def valores(self) -> Tuple[str, str]:
        """Retorna `(cenário, ficha)`. O cenário escrito à mão tem prioridade sobre a lista."""
        cenario_digitado = self.cenario_livre.text().strip()
        cenario_selecionado = self.cenario.currentText().strip()
        cenario_final = cenario_digitado or cenario_selecionado
        ficha_final = self.ficha.text().strip()
        return (cenario_final, ficha_final)


class DialogoJogador(QDialog):
    """Personagem que a IA vai interpretar e o perfil de jogador."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Novo personagem da IA — Tomo AI")
        self.setMinimumWidth(_LARGURA_MINIMA_DIALOGO)

        self.nome = QLineEdit(_NOME_PADRAO_PERSONAGEM_IA, self)
        self.nome.setPlaceholderText("Nome do personagem")

        self.ficha = QLineEdit(jogador.FICHA_PADRAO, self)
        self.ficha.setPlaceholderText("Raça, classe, nível, atributos e traços")

        self.perfil = QComboBox(self)
        perfis = list(jogador.ARQUETIPOS_DISPONIVEIS) if jogador.ARQUETIPOS_DISPONIVEIS else ["Personalizado"]
        self.perfil.addItems(perfis)

        self.perfil_texto = QLineEdit(self)
        self.perfil_texto.setPlaceholderText(
            "Apenas para o perfil Personalizado (ex.: cauteloso e observador)"
        )
        self.perfil_texto.setEnabled(self.perfil.currentText() == "Personalizado")
        self.perfil.currentTextChanged.connect(self._ao_alterar_perfil)

        formulario = QFormLayout(self)
        formulario.setContentsMargins(*_MARGENS_FORMULARIO)
        formulario.setSpacing(10)
        formulario.addRow("Nome:", self.nome)
        formulario.addRow("Ficha e personalidade:", self.ficha)
        formulario.addRow("Perfil de jogador:", self.perfil)
        formulario.addRow("Descrição do perfil:", self.perfil_texto)

        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        formulario.addRow(botoes)

    def _ao_alterar_perfil(self, texto: str) -> None:
        """Habilita o campo de descrição livre apenas quando o perfil `Personalizado` está ativo."""
        self.perfil_texto.setEnabled(texto == "Personalizado")

    def valores(self) -> Tuple[str, str, str, str]:
        """Retorna `(nome, ficha, perfil, texto do perfil personalizado)`."""
        return (
            self.nome.text().strip(),
            self.ficha.text().strip(),
            self.perfil.currentText().strip(),
            self.perfil_texto.text().strip(),
        )