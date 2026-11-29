"""Exécute les opérations du port série hors du fil graphique Qt."""

from collections import deque
from time import monotonic

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from communication.serial_link import SerialManager


class SerialWorker(QObject):
    """Possède le port série et le lit dans son propre fil Qt."""

    connection_opened = Signal(int, bool, str)
    command_completed = Signal(int, str, bool)
    lines_received = Signal(list)
    connection_lost = Signal(str)
    port_closed = Signal()

    POLL_INTERVAL_MS = 20
    PORT_CHECK_INTERVAL_SECONDS = 0.5
    MAX_LINES_PER_POLL = 100

    def __init__(self) -> None:
        super().__init__()
        self._serial_manager = SerialManager()
        self._poll_timer: QTimer | None = None
        self._last_port_check = 0.0
        self._loss_reported = False
        self._pending_lines: deque[str] = deque()
        self._line_batch_in_flight = False
        self._pending_loss_reason: str | None = None

    @Slot()
    def start(self) -> None:
        """Démarre la lecture périodique dans le fil du worker."""
        self._poll_timer = QTimer(self)
        self._poll_timer.setTimerType(Qt.PreciseTimer)
        self._poll_timer.setInterval(self.POLL_INTERVAL_MS)
        self._poll_timer.timeout.connect(self._poll_port)
        self._poll_timer.start()

    @Slot(int, str, int)
    def open_port(self, attempt_id: int, port: str, baudrate: int) -> None:
        self._pending_lines.clear()
        self._pending_loss_reason = None
        ok, error = self._serial_manager.connect(port, baudrate)
        self._loss_reported = False
        self._last_port_check = monotonic()
        self.connection_opened.emit(attempt_id, ok, error)

    @Slot(int, str)
    def send_command(self, command_id: int, command: str) -> None:
        ok = self._serial_manager.send_command(command)
        if not ok and self._serial_manager.is_connected():
            self._serial_manager.close()
        self.command_completed.emit(command_id, command, ok)

    @Slot()
    def clear_input_buffer(self) -> None:
        self._serial_manager.clear_input_buffer()

    @Slot()
    def close_port(self) -> None:
        self._serial_manager.close()
        self._pending_lines.clear()
        self._pending_loss_reason = None
        self._loss_reported = False
        self.port_closed.emit()

    @Slot()
    def acknowledge_lines(self) -> None:
        """Autorise l'envoi du prochain lot après traitement côté interface."""
        self._line_batch_in_flight = False
        self._emit_pending_lines()
        self._emit_pending_loss()

    @Slot()
    def _poll_port(self) -> None:
        if not self._serial_manager.is_connected():
            return

        now = monotonic()
        if now - self._last_port_check >= self.PORT_CHECK_INTERVAL_SECONDS:
            self._last_port_check = now
            if not self._serial_manager.port_is_available():
                self._serial_manager.close()
                self._report_connection_lost("Le port série n'est plus disponible.")
                return

        lines: list[str] = []
        loss_reason: str | None = None
        for _ in range(self.MAX_LINES_PER_POLL):
            line = self._serial_manager.read_line()
            if not self._serial_manager.is_connected():
                loss_reason = "La lecture du port série a échoué."
                break
            if line is None:
                break
            lines.append(line)

        if lines:
            self._pending_lines.extend(lines)
            self._emit_pending_lines()
        if loss_reason is not None:
            self._report_connection_lost(loss_reason)

    def _emit_pending_lines(self) -> None:
        if self._line_batch_in_flight or not self._pending_lines:
            return
        batch = [
            self._pending_lines.popleft()
            for _ in range(min(self.MAX_LINES_PER_POLL, len(self._pending_lines)))
        ]
        self._line_batch_in_flight = True
        self.lines_received.emit(batch)

    def _report_connection_lost(self, reason: str) -> None:
        if self._loss_reported:
            return
        self._loss_reported = True
        self._pending_loss_reason = reason
        self._emit_pending_loss()

    def _emit_pending_loss(self) -> None:
        if (
            self._line_batch_in_flight
            or self._pending_lines
            or self._pending_loss_reason is None
        ):
            return
        reason = self._pending_loss_reason
        self._pending_loss_reason = None
        self.connection_lost.emit(reason)
