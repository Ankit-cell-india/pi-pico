import time

class I2cLcd:
    def __init__(self, i2c, i2c_addr, num_lines, num_columns):
        self.i2c = i2c
        self.i2c_addr = i2c_addr
        self.num_lines = num_lines
        self.num_columns = num_columns
        self.backlight = 0x08
        time.sleep_ms(20)
        self._write_init(0x03)
        time.sleep_ms(5)
        self._write_init(0x03)
        time.sleep_ms(1)
        self._write_init(0x03)
        self._write_init(0x02)
        self._cmd(0x28)
        self._cmd(0x0C)
        self._cmd(0x06)
        self.clear()

    def _write_init(self, nibble):
        byte = (nibble << 4) | self.backlight
        self.i2c.writeto(self.i2c_addr, bytes([byte | 0x04, byte]))

    def _send(self, val, mode):
        hi = mode | (val & 0xF0) | self.backlight
        lo = mode | ((val << 4) & 0xF0) | self.backlight
        self.i2c.writeto(self.i2c_addr, bytes([hi | 0x04, hi, lo | 0x04, lo]))

    def _cmd(self, cmd):
        self._send(cmd, 0)

    def clear(self):
        self._cmd(0x01)
        time.sleep_ms(2)

    def move_to(self, col, row):
        offsets = [0x00, 0x40, 0x14, 0x54]
        self._cmd(0x80 | (col + offsets[row]))

    def putstr(self, string):
        for ch in string:
            self._send(ord(ch), 1)

    def custom_char(self, location, charmap):
        location &= 0x7
        self._cmd(0x40 | (location << 3))
        for i in range(8):
            self._send(charmap[i], 1)     