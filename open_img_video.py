import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, QPoint
from PySide6.QtGui import (
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QPixmap,
    QShortcut,
    QMouseEvent,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
)


IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp",
    ".webp", ".tif", ".tiff",
}

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".avi",
    ".webm", ".m4v", ".wmv", ".mpeg", ".mpg",
}


class MediaViewer(QMainWindow):
    DROP_PAGE = 0
    IMAGE_PAGE = 1
    VIDEO_PAGE = 2

    SMALL_WIDTH = 150
    SMALL_HEIGHT = 150

    def __init__(self):
        super().__init__()

        self.current_pixmap = None
        self.current_media_type = None
        self.small_window_position = None
        self.drag_position = QPoint()

        self.setWindowTitle("Media Viewer")
        self.setAcceptDrops(True)

        # Luôn nằm trên các cửa sổ khác và bỏ thanh tiêu đề.
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )

        self.setFixedSize(
            self.SMALL_WIDTH,
            self.SMALL_HEIGHT,
        )

        self.setStyleSheet("""
            QMainWindow {
                background-color: #101010;
                border: 1px solid #555555;
                border-radius: 12px;
            }

            QLabel#dropLabel {
                color: #eeeeee;
                background-color: #181818;
                border: 2px dashed #777777;
                border-radius: 12px;
                font-size: 12px;
                font-weight: 600;
                padding: 8px;
            }

            QLabel#dropLabel:hover {
                background-color: #222222;
                border-color: #aaaaaa;
            }

            QLabel#imageLabel {
                background-color: black;
            }
        """)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.create_drop_page()
        self.create_image_page()
        self.create_video_page()
        self.create_shortcuts()

        self.stack.setCurrentIndex(self.DROP_PAGE)

    def create_drop_page(self):
        self.drop_label = QLabel(
            "THẢ ẢNH\nHOẶC VIDEO\n\n"
            "ESC: thoát"
        )

        self.drop_label.setObjectName("dropLabel")
        self.drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_label.setWordWrap(True)

        self.stack.addWidget(self.drop_label)

    def create_image_page(self):
        self.image_label = QLabel()
        self.image_label.setObjectName("imageLabel")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(1, 1)

        self.stack.addWidget(self.image_label)

    def create_video_page(self):
        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet(
            "background-color: black;"
        )

        self.video_widget.setAspectRatioMode(
            Qt.AspectRatioMode.KeepAspectRatio
        )

        self.audio_output = QAudioOutput()
        self.audio_output.setVolume(1.0)

        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)

        self.player.errorOccurred.connect(
            self.on_media_error
        )

        self.stack.addWidget(self.video_widget)

    def create_shortcuts(self):
        escape_shortcut = QShortcut(
            QKeySequence(Qt.Key.Key_Escape),
            self,
        )
        escape_shortcut.setContext(
            Qt.ShortcutContext.ApplicationShortcut
        )
        escape_shortcut.activated.connect(
            self.handle_escape
        )

        space_shortcut = QShortcut(
            QKeySequence(Qt.Key.Key_Space),
            self,
        )
        space_shortcut.setContext(
            Qt.ShortcutContext.ApplicationShortcut
        )
        space_shortcut.activated.connect(
            self.restart_video
        )

    # ---------------------------------------------------------
    # Đặt cửa sổ nhỏ ở góc trên bên phải
    # ---------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)

        if (
            self.current_media_type is None
            and self.small_window_position is None
        ):
            self.move_to_top_right()

        self.raise_()

    def move_to_top_right(self):
        screen = QApplication.primaryScreen()

        if screen is None:
            return

        available = screen.availableGeometry()

        x = (
            available.x()
            + available.width()
            - self.SMALL_WIDTH
            - 20
        )

        y = available.y() + 20

        self.move(x, y)
        self.small_window_position = QPoint(x, y)

    # ---------------------------------------------------------
    # Cho phép kéo cửa sổ nhỏ bằng chuột
    # ---------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.current_media_type is None
        ):
            self.drag_position = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )

            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and self.current_media_type is None
        ):
            new_position = (
                event.globalPosition().toPoint()
                - self.drag_position
            )

            self.move(new_position)
            self.small_window_position = new_position

            event.accept()
            return

        super().mouseMoveEvent(event)

    # ---------------------------------------------------------
    # Kéo thả file
    # ---------------------------------------------------------

    def dragEnterEvent(self, event: QDragEnterEvent):
        if self.event_contains_supported_file(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self.event_contains_supported_file(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue

            file_path = Path(url.toLocalFile())

            if self.is_supported_file(file_path):
                self.open_media(file_path)
                event.acceptProposedAction()
                return

        event.ignore()

    @staticmethod
    def event_contains_supported_file(event):
        mime_data = event.mimeData()

        if not mime_data.hasUrls():
            return False

        for url in mime_data.urls():
            if not url.isLocalFile():
                continue

            file_path = Path(url.toLocalFile())

            if MediaViewer.is_supported_file(file_path):
                return True

        return False

    @staticmethod
    def is_supported_file(file_path: Path):
        extension = file_path.suffix.lower()

        return (
            extension in IMAGE_EXTENSIONS
            or extension in VIDEO_EXTENSIONS
        )

    # ---------------------------------------------------------
    # Mở ảnh hoặc video
    # ---------------------------------------------------------

    def open_media(self, file_path: Path):
        if not file_path.exists() or not file_path.is_file():
            self.show_error(
                f"Không tìm thấy file:\n{file_path}"
            )
            return

        extension = file_path.suffix.lower()

        if extension in IMAGE_EXTENSIONS:
            self.open_image(file_path)
        elif extension in VIDEO_EXTENSIONS:
            self.open_video(file_path)

    def prepare_fullscreen(self):
        self.small_window_position = self.pos()

        # Gỡ giới hạn 150x150 trước khi mở toàn màn hình.
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)

        self.showFullScreen()
        self.raise_()
        self.activateWindow()

    def open_image(self, file_path: Path):
        self.player.stop()
        self.player.setSource(QUrl())

        pixmap = QPixmap(str(file_path))

        if pixmap.isNull():
            self.show_error(
                f"Không thể mở ảnh:\n{file_path}"
            )
            return

        self.current_pixmap = pixmap
        self.current_media_type = "image"

        self.stack.setCurrentIndex(self.IMAGE_PAGE)
        self.prepare_fullscreen()
        self.update_scaled_image()

    def open_video(self, file_path: Path):
        self.player.stop()

        self.current_pixmap = None
        self.current_media_type = "video"

        self.stack.setCurrentIndex(self.VIDEO_PAGE)

        self.player.setSource(
            QUrl.fromLocalFile(
                str(file_path.resolve())
            )
        )

        self.prepare_fullscreen()
        # self.player.play()

    # ---------------------------------------------------------
    # Phím điều khiển
    # ---------------------------------------------------------

    def restart_video(self):
        if self.current_media_type != "video":
            return

        self.player.setPosition(0)
        self.player.play()

    def handle_escape(self):
        # Đang xem media: quay lại ô 150x150.
        if self.current_media_type is not None:
            self.exit_fullscreen_media()
            return

        # Đang ở ô kéo thả: thoát ứng dụng.
        self.close()

    def exit_fullscreen_media(self):
        self.player.stop()
        self.player.setSource(QUrl())

        self.current_pixmap = None
        self.current_media_type = None

        self.image_label.clear()
        self.stack.setCurrentIndex(self.DROP_PAGE)

        self.showNormal()

        self.setFixedSize(
            self.SMALL_WIDTH,
            self.SMALL_HEIGHT,
        )

        if self.small_window_position is not None:
            self.move(self.small_window_position)
        else:
            self.move_to_top_right()

        self.raise_()
        self.activateWindow()

    # ---------------------------------------------------------
    # Co giãn ảnh
    # ---------------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)

        if self.current_media_type == "image":
            self.update_scaled_image()

    def update_scaled_image(self):
        if self.current_pixmap is None:
            return

        available_size = self.image_label.size()

        if (
            available_size.width() <= 0
            or available_size.height() <= 0
        ):
            return

        scaled_pixmap = self.current_pixmap.scaled(
            available_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        self.image_label.setPixmap(scaled_pixmap)

    # ---------------------------------------------------------
    # Xử lý lỗi
    # ---------------------------------------------------------

    def on_media_error(self, error, error_string):
        if error == QMediaPlayer.Error.NoError:
            return

        message = error_string or "Không thể phát video."

        self.show_error(
            f"Lỗi phát video:\n{message}"
        )

    def show_error(self, message):
        QMessageBox.critical(
            self,
            "Lỗi",
            message,
        )


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Media Viewer")

    viewer = MediaViewer()
    viewer.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()