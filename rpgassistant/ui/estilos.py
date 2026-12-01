"""Tema escuro da janela do Tomo AI (QSS, o CSS do Qt)."""

from __future__ import annotations

from typing import Dict

PALETA_TOMO_AI: Dict[str, str] = {
    "fundo_base": "#121419",
    "fundo_superficie": "#171a21",
    "fundo_elevado": "#1c2029",
    "fundo_selo": "#1e232e",
    "fundo_divisor": "#20242e",
    "borda_sutil": "#232834",
    "borda_padrao": "#2b3140",
    "borda_foco": "#4c6ef5",
    "texto_principal": "#e4e7ec",
    "texto_destaque": "#f0f2f5",
    "texto_secundario": "#a3aec4",
    "texto_apagado": "#7c8599",
    "texto_desabilitado": "#5c6375",
    "autor_destaque": "#96a7d6",
    "acento_primario": "#364fc7",
    "acento_hover": "#4263eb",
    "selecao_fundo": "#252d42",
    "bolha_usuario_bg": "#243354",
    "bolha_usuario_borda": "#354a78",
    "bolha_assistente_bg": "#1b1f29",
    "bolha_assistente_borda": "#282e3c",
    "bolha_aviso_bg": "#171a22",
    "bolha_aviso_borda": "#2e3545",
    "bolha_ajuda_bg": "#182330",
    "bolha_ajuda_borda": "#293e57",
    "bolha_feedback_bg": "#211e33",
    "bolha_feedback_borda": "#453c78",
    "bolha_recusa_bg": "#261d22",
    "bolha_recusa_borda": "#54323e",
    "bolha_erro_bg": "#2b191c",
    "bolha_erro_borda": "#782e36",
}

TEMA_ESCURO: str = """
/* Base e divisores — Tomo AI */
QWidget {
    background-color: #121419;
    color: #e4e7ec;
    font-size: 14px;
}
QMainWindow, QSplitter {
    background-color: #121419;
}
QSplitter::handle {
    background-color: #20242e;
    width: 1px;
}

/* Cabeçalhos e selos */
QLabel#secao {
    color: #7c8599;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.4px;
    padding: 8px 6px 4px 6px;
}
QLabel#titulo {
    color: #f0f2f5;
    font-size: 17px;
    font-weight: 600;
}
QLabel#selo {
    background-color: #1e232e;
    color: #a3aec4;
    border: 1px solid #2b3140;
    border-radius: 9px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

/* Lista lateral de conversas */
QListWidget {
    background-color: #171a21;
    border: none;
    outline: none;
    padding: 4px;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
    margin: 2px 2px;
    color: #cfd5e2;
}
QListWidget::item:selected {
    background-color: #252d42;
    color: #f5f7fa;
}
QListWidget::item:hover:!selected {
    background-color: #1d212b;
}

/* Botões */
QPushButton {
    background-color: #222734;
    color: #e4e7ec;
    border: 1px solid #2f3647;
    border-radius: 6px;
    padding: 7px 13px;
}
QPushButton:hover {
    background-color: #2b3142;
    border-color: #3d465c;
}
QPushButton:disabled {
    background-color: #191c24;
    color: #5c6375;
    border-color: #222630;
}

QPushButton#novo {
    background-color: #364fc7;
    color: #ffffff;
    border: none;
    font-weight: 600;
    margin: 6px;
    padding: 8px 14px;
}
QPushButton#novo:hover {
    background-color: #4263eb;
}

QPushButton#enviar {
    background-color: #364fc7;
    color: #ffffff;
    border: none;
    font-weight: 600;
    padding: 9px 16px;
}
QPushButton#enviar:hover {
    background-color: #4263eb;
}

/* Painéis e campos de entrada */
QFrame#painel {
    background-color: #171a21;
    border: 1px solid #232834;
    border-radius: 8px;
}

QPlainTextEdit, QLineEdit, QComboBox {
    background-color: #1c2029;
    color: #e4e7ec;
    border: 1px solid #2b3140;
    border-radius: 6px;
    padding: 7px 9px;
    selection-background-color: #364fc7;
    selection-color: #ffffff;
}
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus {
    border: 1px solid #4c6ef5;
}
QComboBox QAbstractItemView {
    background-color: #1c2029;
    color: #e4e7ec;
    border: 1px solid #2b3140;
    selection-background-color: #252d42;
    selection-color: #ffffff;
}

/* Área de rolagem e barra vertical */
QScrollArea {
    background-color: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2a303d;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #384052;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

/* Bolhas de mensagem por estilo */
QFrame#bolha {
    border-radius: 10px;
}
QFrame#bolha[estilo="usuario"] {
    background-color: #243354;
    border: 1px solid #354a78;
}
QFrame#bolha[estilo="assistente"] {
    background-color: #1b1f29;
    border: 1px solid #282e3c;
}
QFrame#bolha[estilo="aviso"] {
    background-color: #171a22;
    border: 1px dashed #2e3545;
}
QFrame#bolha[estilo="ajuda"] {
    background-color: #182330;
    border: 1px solid #293e57;
}
QFrame#bolha[estilo="feedback"] {
    background-color: #211e33;
    border: 1px solid #453c78;
}
QFrame#bolha[estilo="recusa"] {
    background-color: #261d22;
    border: 1px solid #54323e;
}
QFrame#bolha[estilo="erro"] {
    background-color: #2b191c;
    border: 1px solid #782e36;
}

/* Conteúdo interno das bolhas */
QLabel#autor {
    color: #96a7d6;
    font-weight: 600;
    font-size: 12px;
    background: transparent;
}
QLabel#texto {
    color: #e4e7ec;
    background: transparent;
}
QLabel#rodape {
    color: #7c8599;
    font-size: 11px;
    background: transparent;
}

/* Menus e barra de status */
QMenu {
    background-color: #1c2029;
    color: #e4e7ec;
    border: 1px solid #2b3140;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 16px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #252d42;
    color: #ffffff;
}

QStatusBar {
    background-color: #0f1116;
    color: #7c8599;
    font-size: 12px;
    border-top: 1px solid #1d212b;
}
"""


def obter_tema(nome: str = "escuro") -> str:
    """Retorna a folha de estilos QSS correspondente ao tema solicitado."""
    chave = (nome or "escuro").strip().lower()
    if chave in {"escuro", "dark", "tomo_ai"}:
        return TEMA_ESCURO
    return TEMA_ESCURO