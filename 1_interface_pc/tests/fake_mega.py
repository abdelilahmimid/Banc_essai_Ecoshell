"""Fausse Mega (firmware 1.4.1 / 1.4.2) pour tester l'interface sans la carte.

Elle publie une trame DATA toutes les 100 ms avec les mêmes clés que trame_data.cpp,
et répond à PING, VERSION, GET_CFG, SET_CFG, SAVE_CFG, START, PAUSE, STOP, RESET,
SET_SPEED et SET_SLOPE comme le firmware.
"""

import math
import time

PARAMETERS = {
    "MASSE_KG": 115, "R_ROUE_M": 0.254, "I_PIGNONS": 8.25, "K_MOTEUR": 0.0604,
    "R_MOTEUR": 0.344, "R_ROULEAU_M": 0.078, "I_COURROIE": 4, "K_FREIN": 3.75,
    "R_BOBINE": 63.6, "U_FREIN": 24, "T_CRITIQUE": 30, "KP": 2.02, "KI": 0.29,
    "RAMPE_CONS": 0.1, "RAMPE_D": 0.055, "V_MAX": 30, "P_MAX": 6, "U_MOT_MAX": 36,
    "I_MOT_MAX": 20, "D_MAX": 0.95, "ALPHA_MAX": 0.95,
}


class FakeSerial:
    """Remplace serial.Serial : même interface que pyserial pour SerialManager."""

    def __init__(self, version: str = "1.4.1") -> None:
        self.is_open = True
        self.version = version
        self.output = b""
        self.start = time.monotonic()
        self.last_frame = self.start
        self.sequence = 0
        self.state = "IDLE"
        self.speed = 0.0
        self.slope = 0.0
        self.regulation_limit = "OFF"
        self.faults = "NONE"
        self.parameters = dict(PARAMETERS)
        self.received: list[str] = []

    @property
    def in_waiting(self) -> int:
        now = time.monotonic()
        while now - self.last_frame >= 0.1:
            self.last_frame += 0.1
            self._publish_frame()
        return len(self.output)

    def _publish_frame(self) -> None:
        elapsed = self.last_frame - self.start
        rpm = self.speed / (2 * math.pi * 0.078 * 3.6 / 60) if self.state == "RUNNING" else 0.0
        torque = 0.88 * self.slope + 0.02 * math.sin(elapsed)
        line = (
            f"DATA;seq={self.sequence};t_ms={int(elapsed * 1000)};torque={torque:.3f};"
            f"speed={rpm:.1f};mech_power={abs(torque) * rpm * 2 * math.pi / 60:.2f};"
            f"temp=22.0;fan_in=0;fan_out=0;fan_mode=AUTO;slope={self.slope:.1f};"
            f"speed_setpoint={self.speed:.1f};v_kmh={self.speed:.2f};v_ramp={self.speed:.2f};"
            "u_ff=0;u_kp=0;u_ki=0;u_cmd=0;duty=0;"
            f"reg_lim={self.regulation_limit};brake_pwm={int(0.156 * self.slope * 255)};"
            f"brake_torque={0.22 * self.slope:.3f};brake_i=0;brake_corr=0;brake_mode=LIN;"
            f"rs485=OK;faults={self.faults};status={self.state}\n"
        )
        self.sequence += 1
        self.output += line.encode()

    def read(self, size: int) -> bytes:
        data, self.output = self.output[:size], self.output[size:]
        return data

    def write(self, payload: bytes) -> int:
        command = payload.decode().strip()
        self.received.append(command)
        reply = "OK"
        if command == "PING":
            reply = "PONG"
        elif command == "VERSION":
            reply = f"VERSION:{self.version}"
        elif command == "GET_CFG":
            reply = "CFG;" + ";".join(f"{k}={v:.4f}" for k, v in self.parameters.items())
        elif command.startswith("SET_CFG:"):
            key, value = command[8:].split("=")
            self.parameters[key] = float(value)
            reply = f"OK:{key}={float(value):.4f}"
        elif command == "SAVE_CFG":
            reply = "OK:SAVED"
        elif command == "START":
            self.state = "RUNNING"
        elif command == "PAUSE":
            self.state = "PAUSED"
        elif command in ("STOP", "RESET"):
            self.state = "STOPPED" if command == "STOP" else "IDLE"
            self.speed = self.slope = 0.0
        elif command.startswith("SET_SPEED:"):
            self.speed = float(command[10:])
        elif command.startswith("SET_SLOPE:"):
            self.slope = float(command[10:])
        self.output += (reply + "\n").encode()
        return len(payload)

    def reset_input_buffer(self) -> None:
        self.output = b""

    def close(self) -> None:
        self.is_open = False


def install(monkeypatch, version: str = "1.4.1") -> dict:
    """Branche la fausse Mega à la place de pyserial ; rend {'port': FakeSerial}."""
    import communication.serial_link as serial_link

    opened: dict = {}

    class FakeSerialModule:
        SerialException = OSError

        @staticmethod
        def Serial(**_kwargs):
            opened["port"] = FakeSerial(version)
            return opened["port"]

    class FakePort:
        device = "COM5"
        description = "Fausse Mega"

    class FakeListPorts:
        @staticmethod
        def comports():
            return [FakePort()]

    monkeypatch.setattr(serial_link, "serial", FakeSerialModule)
    monkeypatch.setattr(serial_link, "list_ports", FakeListPorts)
    return opened
