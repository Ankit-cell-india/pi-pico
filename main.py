import machine
import time
import sys
import select
from pico_i2c_lcd import I2cLcd
from ledger import KhataLedger
from sync import KhataSync
from ui import DisplayUI

# ==========================================
# 1. HARDWARE, RTC & MODULES INIT
# ==========================================
i2c = machine.I2C(0, sda=machine.Pin(0), scl=machine.Pin(1), freq=400000)
RTC_ADDR = 0x68
LCD_ADDR = 0x27

devices = i2c.scan()
lcd = I2cLcd(i2c, LCD_ADDR, 4, 20) if LCD_ADDR in devices else None
has_rtc = RTC_ADDR in devices

ledger = KhataLedger()
sync = KhataSync(ledger, use_ble_uart=False)
display = DisplayUI(lcd)

# ==========================================
# 2. OFFLINE RTC HELPERS
# ==========================================
DAYS_SHORT = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def bcd_to_dec(bcd):
    return ((bcd >> 4) * 10) + (bcd & 0x0F)


def get_offline_date():
    if has_rtc:
        try:
            raw = i2c.readfrom_mem(0x68, 0x04, 3)
            day = bcd_to_dec(raw[0] & 0x3F)
            month = bcd_to_dec(raw[1] & 0x1F)
            year = 2000 + bcd_to_dec(raw[2])
            return (year, month, day)
        except Exception:
            pass
    t = time.localtime()
    return (t[0], t[1], t[2])


def get_day_date_str():
    y, m, d = get_offline_date()
    dow = time.localtime(time.mktime((y, m, d, 12, 0, 0, 0, 0)))[6]
    return f"{DAYS_SHORT[dow]} {d:02d}/{m:02d}"


def get_short_ddmm():
    _, m, d = get_offline_date()
    return f"{d:02d}/{m:02d}"

def get_now_ts():
    y, m, d = get_offline_date()
    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0)))

def get_offline_time():
    if has_rtc:
        try:
            raw = i2c.readfrom_mem(0x68, 0x00, 3)
            minute = bcd_to_dec(raw[1] & 0x7F)
            hr_reg = raw[2]
            if hr_reg & 0x40:
                hr = bcd_to_dec(hr_reg & 0x1F)
                ampm = "PM" if (hr_reg & 0x20) else "AM"
            else:
                hr24 = bcd_to_dec(hr_reg & 0x3F)
                ampm = "PM" if hr24 >= 12 else "AM"
                hr = hr24 % 12 or 12
            return f"{hr:02d}:{minute:02d} {ampm}"
        except Exception:
            pass
    t = time.localtime()
    hr24, minute = t[3], t[4]
    ampm = "PM" if hr24 >= 12 else "AM"
    hr = hr24 % 12 or 12
    return f"{hr:02d}:{minute:02d} {ampm}"


# ==========================================
# 3. UI STATE & KEY CONTROLLER
# ==========================================
ui = {
    "mode": "CALC",
    "enable_tier2": True,
    "name_buf": "",
    "num_buf": "",
    "pay_buf": "",
    "pin_buf": "",
    "pin_next": "VIEW_TYPE",
    "accumulator": 0.0,
    "pending_op": None,
    "status_msg": "",
    "hist_idx": 0,
    "suggest_idx": 0,
    "view_type_idx": 0,
    "view_cat": "OUT",
    "view_idx": 0,
    "view_name": ""
}


def get_suggestions(prefix):
    if not prefix:
        return []
    all_names = set(ledger.data["OUT"].keys()) | set(ledger.data["SUPP"].keys())
    return [n for n in sorted(all_names) if n.startswith(prefix)]


def get_active_name():
    matches = get_suggestions(ui["name_buf"])
    if matches:
        return matches[ui["suggest_idx"] % len(matches)]
    return ui["name_buf"]


def refresh_screen():
    display.render(ui, ledger, get_active_name(), get_offline_time(), get_day_date_str(), get_now_ts())


def require_pin(next_mode):
    if ledger.unlocked:
        ui["mode"] = next_mode
    else:
        ui["pin_buf"] = ""
        ui["pin_next"] = next_mode
        ui["mode"] = "PIN_ENTRY"


def process_key(key):
    was_in_view = ui["mode"].startswith("VIEW")
    ui["status_msg"] = ""
    if key in ("UP", "DOWN", "=", "BACK", "VIEW"):
        ui["scroll_tick"] = 0
    
    # Global Undo / Redo
    if key == "UNDO":
        if ledger.undo():
            sync.sync_all()
            ui["status_msg"] = "UNDONE!"
        else:
            ui["status_msg"] = "NO UNDO"
        return

    if key == "REDO":
        if ledger.redo():
            sync.sync_all()
            ui["status_msg"] = "REDONE!"
        else:
            ui["status_msg"] = "NO REDO"
        return

    if key == "CHANGE_PIN":
        if not ledger.unlocked:
            require_pin("PIN_CHANGE")
        else:
            ui["pin_buf"] = ""
            ui["mode"] = "PIN_CHANGE"
        return

    if key == "SYNC":
        sync.sync_all()
        ui["status_msg"] = "SYNCED!"
        return

    if key == "TOGGLE_T2":
        ui["enable_tier2"] = not ui["enable_tier2"]
        ui["status_msg"] = "2-ROW: ON" if ui["enable_tier2"] else "2-ROW: OFF"
        return

    # --- PIN ENTRY SCREEN ---
    if ui["mode"] == "PIN_ENTRY":
        if key == "BACK" or key == "AC":
            ui["pin_buf"] = ""
            ui["mode"] = "LEDGER" if ui["name_buf"] else "CALC"
        elif key == "BKSP":
            ui["pin_buf"] = ui["pin_buf"][:-1]
        elif key.isdigit() and len(ui["pin_buf"]) < 4:
            ui["pin_buf"] += key
            if len(ui["pin_buf"]) == 4:
                if ledger.verify_pin(ui["pin_buf"]):
                    ui["pin_buf"] = ""
                    ui["mode"] = ui["pin_next"]
                    if ui["mode"] == "VIEW_TYPE":
                        ui["view_type_idx"] = 0
                else:
                    ui["pin_buf"] = ""
                    ui["status_msg"] = "WRONG PIN!"
        return

    # --- SET NEW PIN SCREEN ---
    if ui["mode"] == "PIN_CHANGE":
        if key == "BACK" or key == "AC":
            ui["pin_buf"] = ""
            ui["mode"] = "VIEW_TYPE"
        elif key == "BKSP":
            ui["pin_buf"] = ui["pin_buf"][:-1]
        elif key.isdigit() and len(ui["pin_buf"]) < 4:
            ui["pin_buf"] += key
            if len(ui["pin_buf"]) == 4:
                old_p = ledger.data.get("pin", "0000")
                if ledger.set_pin(old_p, ui["pin_buf"]):
                    ui["pin_buf"] = ""
                    ui["mode"] = "VIEW_TYPE"
                    ui["status_msg"] = "PIN SAVED!"
                else:
                    ui["pin_buf"] = ""
                    ui["status_msg"] = "PIN ERROR"
        return

    if key == "VIEW":
        require_pin("VIEW_TYPE")
        if ui["mode"] == "VIEW_TYPE":
            ui["view_type_idx"] = 0
        return

    if key == "BACK":
        if ui["mode"] == "VIEW_PAY":
            ui["pay_buf"] = ""
            ui["mode"] = "VIEW_STMT"
        elif ui["mode"] == "VIEW_STMT":
            ui["mode"] = "VIEW_LIST"
        elif ui["mode"] == "VIEW_LIST":
            ui["mode"] = "VIEW_TYPE"
        else:
            ledger.lock()
            ui["pin_buf"] = ""
            ui["mode"] = "LEDGER" if ui["name_buf"] else "CALC"
        return

    # --- VIEW KHATA MENUS ---
    if ui["mode"] == "VIEW_TYPE":
        if key in ("UP", "DOWN"):
            ui["view_type_idx"] = 1 - ui.get("view_type_idx", 0)
        elif key == "OUT":
            ui["view_cat"] = "OUT"
            ui["view_idx"] = 0
            ui["mode"] = "VIEW_LIST"
        elif key == "SUPP":
            ui["view_cat"] = "SUPP"
            ui["view_idx"] = 0
            ui["mode"] = "VIEW_LIST"
        elif key == "=":
            ui["view_cat"] = "OUT" if ui.get("view_type_idx", 0) == 0 else "SUPP"
            ui["view_idx"] = 0
            ui["mode"] = "VIEW_LIST"
        return

    if ui["mode"] == "VIEW_LIST":
        parties, _ = ledger.list_parties(ui.get("view_cat", "OUT"), get_now_ts())
        if not parties:
            return
        if key == "UP":
            ui["view_idx"] = (ui.get("view_idx", 0) - 1) % len(parties)
        elif key == "DOWN":
            ui["view_idx"] = (ui.get("view_idx", 0) + 1) % len(parties)
        elif key == "=":
            ui["view_name"] = parties[ui.get("view_idx", 0) % len(parties)][0]
            ui["hist_idx"] = 0
            ui["mode"] = "VIEW_STMT"
        elif key == "-":
            ui["view_name"] = parties[ui.get("view_idx", 0) % len(parties)][0]
            ui["pay_buf"] = ""
            require_pin("VIEW_PAY")
        return

    if ui["mode"] == "VIEW_STMT":
        party, _ = ledger.get_party(ui.get("view_cat", "OUT"), ui.get("view_name", ""))
        total = len(party["txns"]) if party else 0
        max_top = max(0, total - 3)
        if key == "UP":
            ui["hist_idx"] = max(0, ui.get("hist_idx", 0) - 1)
        elif key == "DOWN":
            ui["hist_idx"] = min(max_top, ui.get("hist_idx", 0) + 1)
        elif key == "-":
            ui["pay_buf"] = ""
            require_pin("VIEW_PAY")
        return

    if ui["mode"] == "VIEW_PAY":
        if key.isdigit() or (key == "." and "." not in ui.get("pay_buf", "")):
            if len(ui.get("pay_buf", "")) < 9:
                ui["pay_buf"] += key
        elif key == "BKSP":
            ui["pay_buf"] = ui["pay_buf"][:-1]
        elif key == "AC":
            ui["pay_buf"] = ""
        elif key == "=":
            pay_text = ui.get("pay_buf", "")
            if pay_text:
                pay_amt = float(pay_text)
                if pay_amt > 0:
                    ok, result = ledger.record_entry(
                        ui.get("view_cat", "OUT"),
                        ui.get("view_name", ""),
                        "-",
                        pay_amt,
                        get_short_ddmm(),
                        get_now_ts()
                    )
                    if ok:
                        sync.sync_all()
                        ui["status_msg"] = "PAID SAVED!"
                    else:
                        ui["status_msg"] = str(result)
            ui["pay_buf"] = ""
            ui["hist_idx"] = 0
            ui["mode"] = "VIEW_STMT"
        return

    # --- CALCULATOR & QUICK ENTRY ---
    if key == "UP":
        if ui["name_buf"]:
            ui["suggest_idx"] = max(0, ui["suggest_idx"] - 1)
        return

    if key == "DOWN":
        if ui["name_buf"]:
            ui["suggest_idx"] += 1
        return

    if key == "AC":
        ledger.lock()
        ui["mode"] = "CALC"
        ui["name_buf"] = ""
        ui["num_buf"] = ""
        ui["pay_buf"] = ""
        ui["pin_buf"] = ""
        ui["accumulator"] = 0.0
        ui["pending_op"] = None
        ui["suggest_idx"] = 0
        return

    if key == "BKSP":
        if ui["num_buf"]:
            ui["num_buf"] = ui["num_buf"][:-1]
        elif ui["name_buf"]:
            ui["name_buf"] = ui["name_buf"][:-1]
            ui["suggest_idx"] = 0
            if not ui["name_buf"]:
                ui["mode"] = "CALC"
        return

    if key in "0123456789.":
        if key == "." and "." in ui["num_buf"]:
            return
        ui["num_buf"] += key

    elif key in ["+", "-", "*", "/"]:
        if ui["num_buf"]:
            val = float(ui["num_buf"])
            if ui["pending_op"] == "+": ui["accumulator"] += val
            elif ui["pending_op"] == "-": ui["accumulator"] -= val
            elif ui["pending_op"] == "*": ui["accumulator"] *= val
            elif ui["pending_op"] == "/": ui["accumulator"] = ui["accumulator"] / val if val != 0 else 0
            else: ui["accumulator"] = val
            ui["num_buf"] = ""
        ui["pending_op"] = key

    elif key == "=":
        if ui["num_buf"] and ui["pending_op"]:
            val = float(ui["num_buf"])
            if ui["pending_op"] == "+": ui["accumulator"] += val
            elif ui["pending_op"] == "-": ui["accumulator"] -= val
            elif ui["pending_op"] == "*": ui["accumulator"] *= val
            elif ui["pending_op"] == "/": ui["accumulator"] = ui["accumulator"] / val if val != 0 else 0
            ui["num_buf"] = ""
            ui["pending_op"] = None
        elif ui["num_buf"]:
            ui["accumulator"] = float(ui["num_buf"])
            ui["num_buf"] = ""

    elif key in ["OUT", "SUPP"]:
        target_name = get_active_name()
        amt = float(ui["num_buf"]) if ui["num_buf"] else ui["accumulator"]
        if not target_name or amt <= 0:
            ui["status_msg"] = "NEED NAME & AMT"
            return
        ok, res = ledger.record_entry(key, target_name, "+", amt, get_short_ddmm(), get_now_ts())
        if ok:
            sync.sync_all()
            ui["status_msg"] = "SAVED!"
            ui["num_buf"] = ""
            ui["accumulator"] = 0.0
            ui["pending_op"] = None
            ui["name_buf"] = ""
            ui["mode"] = "CALC"
        else:
            ui["status_msg"] = str(res)

    elif (len(key) == 1 and key.isalpha()) or (key == " " and ui["name_buf"] and not ui["name_buf"].endswith(" ")):
        ui["mode"] = "LEDGER"
        if len(ui["name_buf"]) < 24:
            ui["name_buf"] += key.upper()
            ui["suggest_idx"] = 0
        if was_in_view and not ui["mode"].startswith("VIEW"):
         ledger.lock()


# ==========================================
# 4. COMBINED LAPTOP KEYBOARD + 4x4 KEYPAD
# ==========================================
R_PINS = [machine.Pin(p, machine.Pin.OUT) for p in [2, 3, 4, 5]]
C_PINS = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_DOWN) for p in [6, 7, 8, 9]]

PAD_MAP = [
    ["1", "2", "3", "OUT"],
    ["4", "5", "6", "SUPP"],
    ["7", "8", "9", "+"],
    ["AC", "0", "=", "RAMESH"]
]


def read_pad():
    for r_i, r in enumerate(R_PINS):
        r.value(1)
        for c_i, c in enumerate(C_PINS):
            if c.value() == 1:
                time.sleep_ms(25)
                if c.value() == 1:
                    while c.value() == 1:
                        time.sleep_ms(10)
                    r.value(0)
                    return PAD_MAP[r_i][c_i]
        r.value(0)
    return None


refresh_screen()

last_shown_time = get_offline_time()
refresh_screen()

poll = select.poll()
poll.register(sys.stdin, select.POLLIN)
last_scroll_ms = time.ticks_ms()

while True:
    pad_key = read_pad()
    if pad_key:
        process_key(pad_key)
        refresh_screen()

    if sync.poll_ble():
        ui["status_msg"] = "BLE SYNCED!"
        refresh_screen()

    if poll.poll(50):
        ch = sys.stdin.read(1)
        if not ch:
            continue
        code = ord(ch)

        if code == 27:
            if poll.poll(15):
                seq1 = sys.stdin.read(1)
                if seq1 == "[" and poll.poll(15):
                    seq2 = sys.stdin.read(1)
                    if seq2 == "A": process_key("UP")
                    elif seq2 == "B": process_key("DOWN")
                    elif seq2 == "5":
                        if poll.poll(15): sys.stdin.read(1)
                        process_key("UP")
                    elif seq2 == "6":
                        if poll.poll(15): sys.stdin.read(1)
                        process_key("DOWN")
            else:
                process_key("AC")
        elif code in (10, 13):
            process_key("=")
        elif code in (8, 127):
            process_key("BKSP")
        elif code == 26 or ch == "[":
            process_key("UNDO")
        elif code == 25 or ch == "]":
            process_key("REDO")
        elif ch == ";":
            process_key("OUT")
        elif ch == "'":
            process_key("SUPP")
        elif ch == "\\":
            process_key("BACK" if ui["mode"].startswith("VIEW") or ui["mode"].startswith("PIN_") else "VIEW")
        elif ch == "@":
            process_key("CHANGE_PIN")
        elif ch == "~":
            process_key("SYNC")
        elif ch == "^":
            process_key("TOGGLE_T2")
        else:
            up = ch.upper()
            if up.isalpha() or up.isdigit() or up in "+-*/=. ":
                process_key(up)
        refresh_screen()

    cur_time = get_offline_time()
    if cur_time != last_shown_time:
        last_shown_time = cur_time
        refresh_screen()

    if ui["mode"] in ("VIEW_LIST", "VIEW_STMT", "VIEW_PAY"):
        now_ms = time.ticks_ms()
        if time.ticks_diff(now_ms, last_scroll_ms) >= 400:
            last_scroll_ms = now_ms
            ui["scroll_tick"] = ui.get("scroll_tick", 0) + 1
            refresh_screen()

    cur_time = get_offline_time()
    if cur_time != last_shown_time:
        last_shown_time = cur_time
        refresh_screen()