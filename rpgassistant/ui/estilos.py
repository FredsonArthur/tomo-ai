"""Tema escuro da janela (QSS, o CSS do Qt)."""

TEMA_ESCURO = """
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