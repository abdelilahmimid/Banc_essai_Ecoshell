"""Port série vers l'Arduino : ouverture, envoi de commandes, lecture non bloquante."""

from typing import Any

try:
    import serial
    from serial.tools import list_ports
except ModuleNotFoundError:
    serial = None
    list_ports = None

SerialException = serial.SerialException if serial is not None else OSError
SERIAL_ENCODING = "utf-8"
SERIAL_READ_TIMEOUT_SECONDS = 0
SERIAL_WRITE_TIMEOUT_SECONDS = 2.0


class SerialManager:
    """Port série Arduino, utilisé par le worker pour isoler les délais d'E/S."""

    ARDUINO_STARTUP_DELAY_SECONDS = 2.2
    PING_RETRY_INTERVAL_SECONDS = 0.45
    PING_TIMEOUT_SECONDS = 6.0

    # Taille max du buffer sans fin de ligne ; au-delà, on garde la fin récente.
    MAX_BUFFER_BYTES = 16384

    def __init__(self) -> None:
        self.serial_port: Any | None = None
        self.buffer = ""
        self.port_name: str | None = None

    @staticmethod
    def pyserial_available() -> bool:
        """Indique si la bibliothèque pyserial est installée."""
        return list_ports is not None

    def list_ports(self) -> list[tuple[str, str]]:
        """Retourne les ports COM disponibles."""
        if list_ports is None:
            return []

        return [
            (port.device, port.description or "Périphérique série")
            for port in list_ports.comports()
        ]

    def connect(self, port: str, baudrate: int) -> tuple[bool, str]:
        """Ouvre le port ; le worker attend le reset avant le premier PING."""
        self.close()

        if serial is None:
            return False, "pyserial n'est pas installé."

        try:
            self.serial_port = serial.Serial(
                port=port,
                baudrate=baudrate,
                timeout=SERIAL_READ_TIMEOUT_SECONDS,
                write_timeout=SERIAL_WRITE_TIMEOUT_SECONDS,
            )
            self.port_name = port
        except (OSError, SerialException, ValueError) as exception:
            self.serial_port = None
            return False, f"Impossible d'ouvrir {port} : {exception}"

        self.buffer = ""
        return True, ""

    def is_connected(self) -> bool:
        """Indique si le port série est ouvert."""
        return self.serial_port is not None and self.serial_port.is_open

    def port_is_available(self) -> bool:
        """Vérifie que le port COM connecté existe encore côté Windows."""
        if not self.is_connected():
            return False

        if list_ports is None or self.port_name is None:
            return True

        available_ports = {
            port.device.upper()
            for port in list_ports.comports()
        }
        return self.port_name.upper() in available_ports

    def send_command(self, command: str) -> bool:
        """Envoie une commande texte à l'Arduino."""
        if not self.is_connected():
            return False

        if not command.endswith("\n"):
            command += "\n"

        try:
            payload = command.encode(SERIAL_ENCODING)
            written = self.serial_port.write(payload)
        except (OSError, SerialException):
            return False

        return written == len(payload)

    def clear_input_buffer(self) -> None:
        """Vide les anciennes trames en attente avant une reprise d'acquisition."""
        self.buffer = ""

        if not self.is_connected():
            return

        try:
            self.serial_port.reset_input_buffer()
        except (OSError, SerialException):
            self.close()

    def read_line(self) -> str | None:
        """Lit une ligne disponible sans bloquer l'interface."""
        if not self.is_connected():
            return None

        # Lignes déjà reçues d'abord : le tampon ne grossit pas plus vite qu'on ne le vide.
        if "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            return line.strip()

        try:
            waiting_bytes = self.serial_port.in_waiting
            if waiting_bytes > 0:
                raw_data = self.serial_port.read(min(waiting_bytes, self.MAX_BUFFER_BYTES))
                # « replace » : un octet corrompu fait échouer le nombre au lieu d'en changer la valeur.
                self.buffer += raw_data.decode(SERIAL_ENCODING, errors="replace")
        except (OSError, SerialException):
            self.close()
            return None

        if "\n" not in self.buffer:
            # Pas de fin de ligne (mauvais débit ?) : on borne le buffer.
            self._trim_buffer_if_needed()
            return None

        line, self.buffer = self.buffer.split("\n", 1)
        return line.strip()

    def _trim_buffer_if_needed(self) -> None:
        """Tronque le buffer à MAX_BUFFER_BYTES en gardant la fin récente."""
        if len(self.buffer) > self.MAX_BUFFER_BYTES:
            self.buffer = self.buffer[-self.MAX_BUFFER_BYTES:]

    def close(self) -> None:
        """Ferme le port série et remet l'état à zéro."""
        try:
            if self.serial_port is not None and self.serial_port.is_open:
                self.serial_port.close()
        except (OSError, SerialException):
            # Un câble débranché peut aussi faire échouer close().
            pass
        finally:
            self.serial_port = None
            self.buffer = ""
            self.port_name = None
