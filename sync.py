import json
import sys
import machine


class KhataSync:
    def __init__(self, ledger, use_ble_uart=False, uart_id=1, tx_pin=8, rx_pin=9, baud=9600):
        self.ledger = ledger
        self.uart = None
        self._buf = ""
        if use_ble_uart:
            try:
                self.uart = machine.UART(
                    uart_id,
                    baudrate=baud,
                    tx=machine.Pin(tx_pin),
                    rx=machine.Pin(rx_pin)
                )
            except Exception:
                self.uart = None

    def build_packet(self):
        payload = {
            "app": "SETHMAN_KHATA",
            "rev": self.ledger.data.get("rev", 0),
            "OUT": self.ledger.data.get("OUT", {}),
            "SUPP": self.ledger.data.get("SUPP", {})
        }
        return "@@SYNC:" + json.dumps(payload) + "@@\n"

    def push_usb(self):
        sys.stdout.write(self.build_packet())

    def push_ble(self):
        if self.uart:
            self.uart.write(self.build_packet())

    def sync_all(self):
        pkt = self.build_packet()
        sys.stdout.write(pkt)
        if self.uart:
            self.uart.write(pkt)

    def mark_synced(self):
        for bucket in ("OUT", "SUPP"):
            for party in self.ledger.data[bucket].values():
                for txn in party.get("txns", []):
                    txn["s"] = 1
        self.ledger.save()

    def poll_ble(self):
        """Non-blocking listener for mobile app SYNC_REQ / SYNC_ACK over Bluetooth."""
        if not self.uart or not self.uart.any():
            return None
        try:
            chunk = self.uart.read().decode("utf-8", "ignore")
            self._buf += chunk
            if "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                cmd = line.strip()
                if cmd == "SYNC_REQ":
                    self.push_ble()
                    return "PUSHED"
                if cmd == "SYNC_ACK":
                    self.mark_synced()
                    return "ACKED"
        except Exception:
            self._buf = ""
        return None