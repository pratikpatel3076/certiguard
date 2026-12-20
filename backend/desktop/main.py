"""CertiGuard desktop UI (PyQt6). Temporary, until the React frontend replaces it.

Run from the backend folder:  python -m desktop.main
"""
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QPropertyAnimation, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel,
    QPushButton, QFileDialog, QFrame, QHBoxLayout,
    QProgressBar, QGraphicsOpacityEffect
)

from app.services.verifier import verify_certificate


class VerifyWorker(QThread):
    """Runs the pipeline off the UI thread so the window never freezes."""
    finished_with_result = pyqtSignal(str, str)   # result_text, status

    def __init__(self, file_path):
        super().__init__()
        self.file_path = file_path

    def run(self):
        try:
            text, status = verify_certificate(self.file_path)
        except Exception as e:  # never let the worker die silently
            text, status = f"\nSTATUS: ERROR\nUnexpected error: {e}\n", "ERROR"
        self.finished_with_result.emit(text, status)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CertiGuard")
        self.resize(1000, 720)
        self.file_path = None

        self.setStyleSheet("""
            QWidget {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #141E30,
                    stop:1 #243B55
                );
                color: white;
                font-family: Segoe UI;
            }

            QPushButton {
                background-color: #3A7AFE;
                border-radius: 12px;
                padding: 14px;
                font-size: 15px;
            }

            QPushButton:hover {
                background-color: #5A8CFF;
            }

            QFrame {
                background-color: rgba(255,255,255,0.08);
                border-radius: 18px;
                padding: 25px;
            }

            QProgressBar {
                border-radius: 8px;
                background-color: #222;
            }

            QProgressBar::chunk {
                background-color: #3A7AFE;
                border-radius: 8px;
            }
        """)

        main_layout = QVBoxLayout()

        # Title
        title = QLabel("🛡 CertiGuard")
        title.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title)

        subtitle = QLabel("AI + Blockchain Certificate Verification")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(subtitle)

        # Buttons
        button_layout = QHBoxLayout()

        self.upload_btn = QPushButton("Upload Certificate")
        self.upload_btn.clicked.connect(self.upload_file)

        self.verify_btn = QPushButton("Verify Now")
        self.verify_btn.clicked.connect(self.verify)
        self.verify_btn.setEnabled(False)

        button_layout.addWidget(self.upload_btn)
        button_layout.addWidget(self.verify_btn)

        main_layout.addLayout(button_layout)

        # Selected file
        self.file_label = QLabel("No file selected")
        self.file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.file_label)

        # Loading bar (busy indicator while the pipeline runs)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        main_layout.addWidget(self.progress)

        # Result Card
        self.result_card = QFrame()
        self.result_card.setVisible(False)

        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Segoe UI", 16))
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card_layout = QVBoxLayout()
        card_layout.addWidget(self.status_label)
        self.result_card.setLayout(card_layout)

        # windowOpacity only works on top-level windows; child widgets
        # need an opacity effect for the fade-in to be visible.
        self.card_opacity = QGraphicsOpacityEffect(self.result_card)
        self.result_card.setGraphicsEffect(self.card_opacity)
        self.worker = None

        main_layout.addWidget(self.result_card)

        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

    def upload_file(self):
        file, _ = QFileDialog.getOpenFileName(
            self, "Select Certificate", "",
            "Certificates (*.png *.jpg *.jpeg *.pdf);;Images (*.png *.jpg *.jpeg);;PDF (*.pdf)"
        )
        if file:
            self.file_path = file
            self.file_label.setText(f"Selected: {Path(file).name}")
            self.verify_btn.setEnabled(True)
            self.result_card.setVisible(False)

    def verify(self):
        if not self.file_path or (self.worker and self.worker.isRunning()):
            return
        self.upload_btn.setEnabled(False)
        self.verify_btn.setEnabled(False)
        self.verify_btn.setText("Verifying…")
        self.progress.setVisible(True)

        self.worker = VerifyWorker(self.file_path)
        self.worker.finished_with_result.connect(self.show_result)
        self.worker.start()

    def show_result(self, result_text, status):
        self.progress.setVisible(False)
        self.upload_btn.setEnabled(True)
        self.verify_btn.setEnabled(True)
        self.verify_btn.setText("Verify Now")

        # Status Color Badge
        if status == "GENUINE":
            color = "#2ECC71"
        elif status in ("TAMPERED", "REVOKED", "NOT_FOUND", "INCONSISTENT"):
            color = "#E74C3C"
        else:
            color = "#F39C12"

        self.status_label.setStyleSheet(f"""
            font-size:18px;
            padding:20px;
            border:3px solid {color};
            border-radius:15px;
        """)

        self.status_label.setText(result_text)
        self.result_card.setVisible(True)

        # Fade-in Animation
        self.animation = QPropertyAnimation(self.card_opacity, b"opacity")
        self.animation.setDuration(500)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.start()


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
