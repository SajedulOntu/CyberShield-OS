"""CyberShield's shared desktop design system."""
STYLE = """
* { font-family: 'Segoe UI'; font-size: 13px; color: #d9e4ef; }
QMainWindow, QWidget#root, QWidget#workspace, QStackedWidget { background: #0b111b; }
QFrame#sidebar { background: #101925; border-right: 1px solid #263444; }
QWidget#sidebarNav { background: #101925; }
QScrollArea { background: transparent; border: 0; }
QLabel { background: transparent; }
QLabel#brand { font-size: 21px; font-weight: 700; color: #f2f6fc; }
QLabel#brandSub { font-size: 10px; font-weight: 600; color: #7e93a9; }
QLabel#navGroup { color: #8196ad; font-size: 10px; font-weight: 700; padding: 4px 6px; }
QLabel#eyebrow { color: #91a6bc; font-size: 11px; font-weight: 600; }
QLabel#breadcrumb { color: #91a6bc; font-size: 11px; font-weight: 600; }
QLabel#title { color: #f2f7fc; font-size: 29px; font-weight: 700; }
QLabel#subtitle { color: #a5b7c9; font-size: 13px; }
QLabel#muted { color: #8fa5bb; }
QLabel#value { font-size: 30px; font-weight: 700; color: #f0f6fd; }
QLabel#metricValue { font-size: 32px; font-weight: 700; color: #f0f6fd; }
QLabel#section { font-size: 16px; font-weight: 600; color: #e8f0fa; }
QLabel#live, QLabel#offline, QLabel#warning { font-size: 11px; font-weight: 600; padding: 8px 12px; border-radius: 7px; }
QLabel#live { color: #64dfb8; background: #102c2b; border: 1px solid #24504d; }
QLabel#offline { color: #a7b6c5; background: #1a2533; border: 1px solid #344257; }
QLabel#warning { color: #ffc77b; background: #2e251d; border: 1px solid #634b33; }
QFrame#panel, QFrame#metricPanel { background: #131e2c; border: 1px solid #29394b; border-radius: 10px; }
QFrame#sideInfo { background: #152231; border: 1px solid #2a3a4b; border-radius: 9px; }
QFrame#line { background: #273646; max-height: 1px; min-height: 1px; border: 0; }
QLabel#footer { color: #8298ae; font-size: 11px; }
QLabel#footerStrong { color: #c9e0ef; font-size: 11px; }
QPushButton { background: #1c2b3c; border: 1px solid #35495e; border-radius: 7px; padding: 8px 13px; text-align: center; color: #dce9f7; font-weight: 600; min-height: 20px; }
QPushButton:hover { background: #273d51; border-color: #4b657b; }
QPushButton:pressed { background: #182d3d; }
QPushButton:focus { border-color: #72cbdc; }
QPushButton:disabled { color: #708195; background: #16212d; border-color: #273545; }
QPushButton#primary { background: #39d4bc; color: #0d2626; border: 1px solid #59e1ca; font-weight: 700; }
QPushButton#primary:hover { background: #70e5d0; border-color: #a0f1e2; }
QPushButton#primary:pressed { background: #28bca5; }
QPushButton#primary:disabled { color: #7a92a0; background: #1b3239; border-color: #2c454c; }
QPushButton#nav { text-align: left; padding: 8px 9px; background: transparent; border: 1px solid transparent; border-left: 3px solid transparent; border-radius: 7px; color: #a2b3c6; font-weight: 500; min-height: 20px; }
QPushButton#nav:hover { background: #1a2a3b; color: #f0f6fc; }
QPushButton#nav:checked { background: #173839; border: 1px solid #285154; border-left: 3px solid #47d9c0; color: #9af2df; font-weight: 600; }
QPushButton#nav:focus { border-color: #4c888b; }
QPushButton#linkButton { background: transparent; border: 1px solid transparent; color: #65ddcb; padding: 3px 7px; }
QPushButton#linkButton:hover { background: #1b393e; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit { background: #0e1723; border: 1px solid #304356; border-radius: 7px; padding: 8px 10px; selection-background-color: #285d67; selection-color: #ffffff; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus { border-color: #4eaeae; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { color: #8292a4; background: #15202c; }
QPlainTextEdit { font-family: 'Consolas', 'DejaVu Sans Mono'; font-size: 12px; padding: 10px; }
QComboBox QAbstractItemView { background: #182737; border: 1px solid #3a5064; selection-background-color: #265051; outline: 0; }
QTableWidget { background: #101b29; alternate-background-color: #142130; border: 1px solid #283b4e; border-radius: 7px; gridline-color: #293c4e; selection-background-color: #215252; selection-color: #eafbf9; }
QTableWidget::item { padding: 3px 7px; border-bottom: 1px solid #1e2e3f; }
QHeaderView::section { background: #1a2a3a; color: #a7bed3; padding: 8px 6px; border: 0; border-bottom: 1px solid #33495c; font-size: 12px; font-weight: 600; }
QTableCornerButton::section { background: #1a2a3a; border: 0; }
QScrollBar:vertical { background: #101925; width: 10px; margin: 2px; }
QScrollBar:horizontal { background: #101925; height: 10px; margin: 2px; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: #40546a; min-height: 25px; min-width: 25px; border-radius: 4px; }
QScrollBar::handle:hover { background: #617a91; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0px; width: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QTabWidget::pane { border: 1px solid #304356; border-radius: 7px; background: #101b29; top: -1px; }
QTabBar::tab { background: #142230; border: 1px solid #26394b; border-bottom: 2px solid transparent; padding: 9px 12px; color: #9cafc3; margin-right: 3px; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:hover { color: #e0f6f4; background: #203641; }
QTabBar::tab:selected { background: #1b343c; color: #84eddb; border-bottom: 2px solid #49d6c0; }
QProgressBar { border: 0; border-radius: 5px; background: #26394b; text-align: center; min-height: 9px; max-height: 12px; }
QProgressBar::chunk { background: #49c0ef; border-radius: 5px; }
QProgressBar#optimized::chunk, QProgressBar#memoryMeter::chunk { background: #42d8b0; }
QProgressBar#diskMeter::chunk { background: #b5a1fa; }
QCheckBox { spacing: 7px; color: #b7c8d8; }
QCheckBox::indicator { width: 15px; height: 15px; }
QCheckBox:disabled { color: #71869b; }
QToolTip { background: #1c2c3c; color: #e6f0f9; border: 1px solid #455e70; padding: 5px; }
"""
