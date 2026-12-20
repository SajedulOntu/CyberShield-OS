import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPalette, QColor
from app.window import MainWindow
from app.theme import STYLE

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("CyberShield OS")
    palette = QPalette()
    for role, color in {
        "Window":"#0b111b", "WindowText":"#d9e4ef", "Base":"#0e1723",
        "AlternateBase":"#142130", "Text":"#d9e4ef", "Button":"#1c2b3c",
        "ButtonText":"#d9e4ef", "Highlight":"#285d67", "HighlightedText":"#ffffff",
        "ToolTipBase":"#1c2c3c", "ToolTipText":"#e6f0f9",
        "PlaceholderText":"#8196ac"
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
