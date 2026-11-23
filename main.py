import machine
import time
import os
import json
import sys
import select
from pico_i2c_lcd import I2cLcd

# ==========================================
# 1. HARDWARE & 3-TIER DISPLAY ENGINE
# ==========================================
i2c = machine.I2C(0, sda=machine.Pin(0), scl=machine.Pin(1), freq=400000)
RTC_ADDR = 0x68
LCD_ADDR = 0x27

devices = i2c.scan()
lcd = I2cLcd(i2c, LCD_ADDR, 4, 20) if LCD_ADDR in devices else None
has_rtc = RTC_ADDR in devices

# ==========================================
# 1B. DYNAMIC CGRAM SETS (3-ROW & DIAGONAL-SLASH 2-ROW)
# ==========================================
GLYPHS_3R = [
    [0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00, 0x00, 0x00], # 0: Top bar
    [0x00, 0x00, 0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F], # 1: Bottom bar
    [0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x1F, 0x1F, 0x1F], # 2: Top + Bottom bar
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F], # 3: Full solid block
    [0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x00, 0x00], # 4: Middle bar
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00], # 5: Top + Middle bar
    [0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F], # 6: Middle + Bottom bar
    [0x00, 0x00, 0x00, 0x00, 0x00, 0x0E, 0x0E, 0x0E]  # 7: Decimal dot
]

# Exact 8 CGRAM blocks (char_0 .. char_7) from your diagonal-slash template
GLYPHS_2R = [
    [0x1F, 0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00, 0x00], # 0: Top-half block (char_0)
    [0x00, 0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x1F], # 1: Bottom-half block (char_1)
    [0x1F, 0x1F, 0x1D, 0x1B, 0x17, 0x0F, 0x1F, 0x1F], # 2: Diagonal slash top-right->bottom-left (char_2)
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1B, 0x1F, 0x1F], # 3: Bottom-left single-dot notch (char_3)
    [0x1F, 0x1F, 0x1B, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F], # 4: Top-right single-dot notch (char_4)
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1D, 0x1B, 0x17, 0x0F], # 5: Diagonal slash shifted low (char_5)
    [0x1F, 0x1D, 0x1B, 0x17, 0x0F, 0x1F, 0x1F, 0x1F], # 6: Diagonal slash shifted high (char_6)
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1D, 0x1F]  # 7: Bottom-center single-dot notch (char_7)
]

active_font_tier = None

def set_font_tier(tier):
    """Safely updates LCD CGRAM only when switching between 3-row and 2-row tiers"""
    global active_font_tier
    if active_font_tier == tier or not lcd:
        return
    glyphs = GLYPHS_3R if tier == 3 else GLYPHS_2R
    for idx, g in enumerate(glyphs):
        lcd.custom_char(idx, g)
    active_font_tier = tier

set_font_tier(3)

BIG_FONT_3R = {
    "0": ["\x03\x00\x03", "\x03 \x03", "\x03\x01\x03"],
    "1": ["\x00\x03 ", " \x03 ", "\x01\x03\x01"],
    "2": ["\x00\x00\x03", "\x06\x04\x05", "\x03\x01\x01"],
    "3": ["\x00\x00\x03", " \x04\x03", "\x01\x01\x03"],
    "4": ["\x03 \x03", "\x03\x04\x03", "  \x03"],
    "5": ["\x03\x00\x00", "\x05\x04\x06", "\x01\x01\x03"],
    "6": ["\x03\x00\x00", "\x03\x04\x06", "\x03\x01\x03"],
    "7": ["\x00\x00\x03", "  \x03", "  \x03"],
    "8": ["\x03\x00\x03", "\x03\x04\x03", "\x03\x01\x03"],
    "9": ["\x03\x00\x03", "\x05\x04\x03", "\x01\x01\x03"],
    "-": ["   ", "\x04\x04\x04", "   "],
    ".": [" ", " ", "\x07"]
}

# Clean, unmistakable 2-row digits (5 = open lower-left waist, 6 = closed solid bottom)
MED_FONT_2R = {
    "0": ["\xFF\xFF", "\x03\xFF"],  # Solid loop with bottom-left notch
    "1": [" \x02", " \xFF"],        # Diagonal top-right + solid stem
    "2": ["\x00\x02", "\x05\x01"],  # Top-right cut + bottom-left step
    "3": ["\x00\x02", "\x01\x02"],  # Open left + two right diagonal cuts
    "4": ["\x06\x01", " \xFF"],     # Diagonal left arm + solid right stem
    "5": ["\xFF\x00", "\x01\xFF"],  # Open lower-left gap (\x01) -> clear 5!
    "6": ["\xFF\x00", "\xFF\xFF"],  # Closed solid lower box -> clear 6!
    "7": ["\x00\xFF", " \x05"],     # Top bar + solid top-right + diagonal leg
    "8": ["\xFF\x02", "\x02\xFF"],  # Two diagonal cuts + closed loops
    "9": ["\xFF\x02", "\x01\xFF"],  # Top diagonal cut + open lower-left
    "-": ["\x01\x01", "  "],
    ".": [" ", "."]
}

def render_calc_number(num_str, op_char=" ", enable_tier2=True):
    """
    1-4 chars  -> Giant 3-row digits
    5-6 chars  -> Medium 2-row digits (if enabled)
    7-60 chars -> Wraps upward across Row 3 -> Row 2 -> Row 1 (oldest >60 scroll off)
    """
    length = len(num_str)

    # TIER 1: 1 to 4 characters -> Bold 3-Row Digits
    if length <= 4:
        set_font_tier(3)
        r1, r2, r3 = "", "", ""
        for i, ch in enumerate(num_str):
            g = BIG_FONT_3R.get(ch, ["   ", "   ", "   "])
            sep = " " if i < length - 1 else ""
            r1 += g[0] + sep
            r2 += g[1] + sep
            r3 += g[2] + sep
        pad = " " * max(0, 18 - len(r1))
        return [
            (op_char + " " + pad + r1)[:20],
            ("  " + pad + r2)[:20],
            ("  " + pad + r3)[:20]
        ]

    # TIER 2: 5 to 6 characters -> Medium 2-Row Digits
    elif enable_tier2 and length <= 6:
        set_font_tier(2)
        r2, r3 = "", ""
        for i, ch in enumerate(num_str):
            g = MED_FONT_2R.get(ch, ["  ", "  "])
            sep = " " if i < length - 1 else ""
            r2 += g[0] + sep
            r3 += g[1] + sep
        pad = " " * max(0, 18 - len(r2))
        return [
            f"{op_char:<20}"[:20],
            ("  " + pad + r2)[:20],
            ("  " + pad + r3)[:20]
        ]

    # TIER 3: 7 to 60+ characters -> Wraps upward across all 3 lower rows (20 chars/line)
    else:
        # Keep latest 60 chars; anything beyond 60 disappears off the top
        visible = num_str[-60:]
        if op_char != " " and len(visible) < 60:
            visible = op_char + " " + visible

        if len(visible) <= 20:
            return [
                " " * 20,
                " " * 20,
                f"{visible:>20}"
            ]
        elif len(visible) <= 40:
            top_part = visible[:-20]
            bot_part = visible[-20:]
            return [
                " " * 20,
                f"{top_part:>20}",
                bot_part
            ]
        else:
            row1_part = visible[:-40]
            row2_part = visible[-40:-20]
            row3_part = visible[-20:]
            return [
                f"{row1_part:>20}",
                row2_part,
                row3_part
            ]# ==========================================
# 2. ATOMIC STORAGE ENGINE (POWER-LOSS SAFE)
# ==========================================
DATA_FILE = "ledger_data.json"
TEMP_FILE = "ledger_temp.json"

def load_data():
    try:
        with open(DATA_FILE, "r") as f:
            data = json.load(f)
            if "profiles" in data:
                return data
    except Exception:
        pass
    return {"profiles": {}}

def save_data(data):
    try:
        with open(TEMP_FILE, "w") as f:
            json.dump(data, f)
        os.rename(TEMP_FILE, DATA_FILE)
    except Exception as e:
        print("Storage Warning:", e)
# ==========================================
# 3. OFFLINE RTC & 35-DAY CREDIT CYCLE
# ==========================================
def bcd_to_dec(bcd):
    return ((bcd >> 4) * 10) + (bcd & 0x0F)

DAYS_SHORT = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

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

def days_between(d1, d2):
    t1 = time.mktime((d1[0], d1[1], d1[2], 0, 0, 0, 0, 0, 0))
    t2 = time.mktime((d2[0], d2[1], d2[2], 0, 0, 0, 0, 0, 0))
    return int((t2 - t1) // 86400)

def assess_profile_billing(name):
    profile = state["profiles"].get(name)
    if not profile or profile["balance"] <= 0:
        return "CLEAR", 0
    today = get_offline_date()
    target_action = "OUT" if profile["type"] == "CUST" else "IN"
    for entry in profile["entries"]:
        if entry["action"] == target_action and entry.get("remaining", 0) > 0:
            elapsed = days_between(tuple(entry["date"]), today)
            if elapsed > 35: return "OVERDUE", elapsed
            if elapsed > 30: return "WARNING", elapsed
            return "OK", elapsed
    return "OK", 0
def get_offline_time():
    if has_rtc:
        try:
            raw = i2c.readfrom_mem(0x68, 0x00, 3)
            sec = bcd_to_dec(raw[0] & 0x7F)
            minute = bcd_to_dec(raw[1] & 0x7F)
            hr_reg = raw[2]
            if hr_reg & 0x40:  # 12-hour mode on DS3231
                hr = bcd_to_dec(hr_reg & 0x1F)
                ampm = "PM" if (hr_reg & 0x20) else "AM"
            else:              # 24-hour mode on DS3231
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
# 4. LEDGER & FIFO SETTLEMENT LOGIC
# ==========================================
def commit_transaction(name, amount, action_key):
    name = name.upper().strip()
    if not name or amount <= 0:
        return "NEED NAME & AMT"
    today = list(get_offline_date())

    if name not in state["profiles"]:
        cust_count = sum(1 for p in state["profiles"].values() if p["type"] == "CUST")
        sell_count = sum(1 for p in state["profiles"].values() if p["type"] == "SELL")
        new_type = "CUST" if action_key == "OUT" else "SELL"
        if (new_type == "CUST" and cust_count >= 50) or (new_type == "SELL" and sell_count >= 50):
            return "50 LIMIT FULL"
        state["profiles"][name] = {
            "type": new_type,
            "balance": 0.0,
            "entries": []
        }

    profile = state["profiles"][name]
    p_type = profile["type"]
    is_debt = (p_type == "CUST" and action_key == "OUT") or (p_type == "SELL" and action_key == "IN")

    if is_debt:
        profile["balance"] += amount
        profile["entries"].append({"date": today, "amount": amount, "remaining": amount, "action": action_key})
    else:
        profile["balance"] = max(0.0, profile["balance"] - amount)
        rem_pay = amount
        debt_act = "OUT" if p_type == "CUST" else "IN"
        for e in profile["entries"]:
            if e["action"] == debt_act and e.get("remaining", 0) > 0:
                if rem_pay >= e["remaining"]:
                    rem_pay -= e["remaining"]
                    e["remaining"] = 0.0
                else:
                    e["remaining"] -= rem_pay
                    rem_pay = 0.0
                    break
        profile["entries"].append({"date": today, "amount": amount, "remaining": 0.0, "action": action_key})

    if len(profile["entries"]) > 60:
        profile["entries"] = profile["entries"][-60:]
    save_data(state)
    return "SAVED!"

def export_csv():
    with open("udhaar_backup.csv", "w") as f:
        f.write("Name,Type,Net_Balance,Date,Action,Amount,Unpaid_Rem\n")
        for name, p in state["profiles"].items():
            for e in p["entries"]:
                d = f"{e['date'][0]}-{e['date'][1]:02d}-{e['date'][2]:02d}"
                f.write(f"{name},{p['type']},{p['balance']},{d},{e['action']},{e['amount']},{e.get('remaining',0)}\n")
    return "EXPORTED CSV!"

# ==========================================
# 5. UI STATE & SCREEN RENDERER
# ==========================================
ui = {
    "mode": "CALC",
    "enable_tier2": True,   # True = 3R -> 2R -> 1R | False = 3R -> 1R (Toggle with '^')
    "name_buf": "",
    "num_buf": "",
    "accumulator": 0.0,
    "pending_op": None,
    "status_msg": "",
    "hist_idx": 0,
    "suggest_idx": 0
}

def get_suggestions(prefix):
    if not prefix:
        return []
    return [n for n in sorted(state["profiles"].keys()) if n.startswith(prefix)]

def get_active_name():
    matches = get_suggestions(ui["name_buf"])
    if matches:
        return matches[ui["suggest_idx"] % len(matches)]
    return ui["name_buf"]


DAYS_SHORT = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
def get_view_names(cat):
    names = []
    for name in sorted(state["profiles"].keys()):
        entries = state["profiles"][name].get("entries", [])
        if any(e.get("action") == cat for e in entries):
            names.append(name)
    return names
def render_screen():
    date_str = get_day_date_str()
    active_name = get_active_name()
    if ui["mode"] == "VIEW_TYPE":
        sel = ui.get("view_type_idx", 0)
        c0 = ">" if sel == 0 else " "
        c1 = ">" if sel == 1 else " "
        lines = [
            "VIEW LEDGER         ",
            f"{c0} OUT (GIVEN/SALE)  ",
            f"{c1} IN  (RECEIVED)    ",
            "UP/DN  ENTER  \\:BACK"
        ]

    elif ui["mode"] == "VIEW_LIST":
        cat = ui.get("view_cat", "OUT")
        names = get_view_names(cat)
        hdr = f"{cat} LIST ({len(names)})"[:20]
        if not names:
            lines = [hdr, "NO NAMES FOUND", "", "PRESS \\ TO GO BACK"]
        else:
            idx = ui.get("view_idx", 0) % len(names)
            start = max(0, idx - 2)
            lines = [hdr]
            for i in range(start, min(start + 3, len(names))):
                n = names[i]
                bal = int(state["profiles"][n]["balance"])
                cur = ">" if i == idx else " "
                lines.append(f"{cur}{n[:10]:<10} Rs.{bal}"[:20])
            while len(lines) < 4:
                lines.append("")

    elif ui["mode"] == "VIEW_STMT":
        name = ui.get("view_name", "")
        p = state["profiles"].get(name)
        if not p or not p["entries"]:
            lines = [f"{name[:12]:<12} NO DATA"[:20], "NO ENTRIES YET", "", "PRESS \\ TO GO BACK"]
        else:
            status, _ = assess_profile_billing(name)
            hdr = f"{name[:11]:<11} {status[:8]:>8}"[:20]
            entries = list(reversed(p["entries"]))
            max_top = max(0, len(entries) - 3)
            top = min(max(0, ui.get("hist_idx", 0)), max_top)
            ui["hist_idx"] = top
            lines = [hdr]
            for e in entries[top:top + 3]:
                sign = "-" if e["action"] != ui.get("view_cat", "OUT") else "+"
                amt = f"{sign}Rs.{int(e['amount'])}"
                dd = f"{e['date'][2]:02d}/{e['date'][1]:02d}"
                lines.append(f"{amt:<10} {e['action']:<3} {dd}"[:20])
            while len(lines) < 4:
                lines.append("")
            
    elif ui["mode"] == "VIEW_PAY":
        name = ui.get("view_name", "")
        p = state["profiles"].get(name)
        bal = int(p["balance"]) if p else 0
        amt_str = ui.get("pay_buf", "")
        lines = [
            f"CLEAR: {name[:13]}"[:20],
            f"BAL: Rs.{bal}"[:20],
            f"MINUS: -{amt_str}"[:20],
            "ENTER:OK   \\:CANCEL"
        ]
    elif ui["mode"] == "CALC" and not ui["name_buf"]:
    
        default_hdr = get_offline_time()
        top_msg = ui["status_msg"] if ui["status_msg"] else default_hdr
        l0 = f"{top_msg:<10} {date_str}"[:20]
        val_str = ui["num_buf"] if ui["num_buf"] else f"{ui['accumulator']:g}"
        op_char = ui["pending_op"] if ui["pending_op"] else " "
        lines = [l0] + render_calc_number(val_str, op_char, ui["enable_tier2"])

    else:
        l0 = f"N:{active_name:<8} {date_str}"[:20]
        if active_name in state["profiles"]:
            p = state["profiles"][active_name]
            status, _ = assess_profile_billing(active_name)
            tag = "C" if p["type"] == "CUST" else "S"
            l1 = f"[{tag}] Rs.{int(p['balance'])} {status}"[:20]
        else:
            l1 = "NEW PROFILE (= ADD)"
        op_str = ui["pending_op"] if ui["pending_op"] else " "
        val_str = ui["num_buf"] if ui["num_buf"] else f"{ui['accumulator']:g}"
        l2 = f"{op_str} {val_str:>18}"[:20]
        l3 = f"{ui['status_msg']:<20}"[:20]
        lines = [l0, l1, l2, l3]

    if lcd:
        for r_idx, text in enumerate(lines):
            lcd.move_to(0, r_idx)
            lcd.putstr(f"{text:<20}")

def process_key(key):
    global state, ui
    ui["status_msg"] = ""

    if key == "TOGGLE_T2":
        ui["enable_tier2"] = not ui["enable_tier2"]
        ui["status_msg"] = "2-ROW: ON" if ui["enable_tier2"] else "2-ROW: OFF"
        return

    if key == "VIEW":
        ui["mode"] = "VIEW_TYPE"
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
        elif ui["mode"] == "VIEW_TYPE":
            ui["mode"] = "LEDGER" if ui["name_buf"] else "CALC"
        else:
            ui["mode"] = "LEDGER" if ui["name_buf"] else "CALC"
        return
    if ui["mode"] == "VIEW_TYPE":
        if key in ("UP", "DOWN"):
            ui["view_type_idx"] = 1 - ui.get("view_type_idx", 0)
        elif key == "OUT":
            ui["view_cat"] = "OUT"
            ui["view_idx"] = 0
            ui["mode"] = "VIEW_LIST"
        elif key == "IN":
            ui["view_cat"] = "IN"
            ui["view_idx"] = 0
            ui["mode"] = "VIEW_LIST"
        elif key == "=":
            ui["view_cat"] = "OUT" if ui.get("view_type_idx", 0) == 0 else "IN"
            ui["view_idx"] = 0
            ui["mode"] = "VIEW_LIST"
        return

    if ui["mode"] == "VIEW_LIST":
        names = get_view_names(ui.get("view_cat", "OUT"))
        if not names:
            return
        if key == "UP":
            ui["view_idx"] = (ui.get("view_idx", 0) - 1) % len(names)
        elif key == "DOWN":
            ui["view_idx"] = (ui.get("view_idx", 0) + 1) % len(names)
        elif key == "=":
            ui["view_name"] = names[ui.get("view_idx", 0) % len(names)]
            ui["hist_idx"] = 0
            ui["mode"] = "VIEW_STMT"
        elif key == "-":
            ui["view_name"] = names[ui.get("view_idx", 0) % len(names)]
            ui["pay_buf"] = ""
            ui["mode"] = "VIEW_PAY"
        return

    if ui["mode"] == "VIEW_STMT":
        p = state["profiles"].get(ui.get("view_name", ""))
        total = len(p["entries"]) if p else 0
        max_top = max(0, total - 3)
        if key == "UP":
            ui["hist_idx"] = max(0, ui.get("hist_idx", 0) - 1)
        elif key == "DOWN":
            ui["hist_idx"] = min(max_top, ui.get("hist_idx", 0) + 1)
        elif key == "-":
            ui["pay_buf"] = ""
            ui["mode"] = "VIEW_PAY"
        return

    if ui["mode"] == "VIEW_PAY":
        if key.isdigit() or (key == "." and "." not in ui.get("pay_buf", "")):
            if len(ui.get("pay_buf", "")) < 9:
                ui["pay_buf"] = ui.get("pay_buf", "") + key
        elif key == "BKSP":
            ui["pay_buf"] = ui.get("pay_buf", "")[:-1]
        elif key == "AC":
            ui["pay_buf"] = ""
        elif key == "=":
            if ui.get("pay_buf"):
                amt = float(ui["pay_buf"])
                if amt > 0:
                    name = ui.get("view_name", "")
                    pay_act = "IN" if ui.get("view_cat", "OUT") == "OUT" else "OUT"
                    ui["status_msg"] = commit_transaction(name, amt, pay_act)
            ui["pay_buf"] = ""
            ui["hist_idx"] = 0
            ui["mode"] = "VIEW_STMT"
        return
    if key == "UP":
        if ui["mode"] == "VIEW":
            ui["hist_idx"] = max(0, ui["hist_idx"] - 1)
        elif ui["name_buf"]:
            ui["suggest_idx"] = max(0, ui["suggest_idx"] - 1)
        return

    if key == "DOWN":
        if ui["mode"] == "VIEW":
            ui["hist_idx"] += 1
        elif ui["name_buf"]:
            ui["suggest_idx"] += 1
        return

    if key == "AC":
        ui["mode"] = "CALC"
        ui["name_buf"] = ""
        ui["num_buf"] = ""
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

    elif key in ["OUT", "IN"]:
        target_name = get_active_name()
        amt = float(ui["num_buf"]) if ui["num_buf"] else ui["accumulator"]
        res = commit_transaction(target_name, amt, key)
        ui["status_msg"] = res
        if res == "SAVED!":
            ui["num_buf"] = ""
            ui["accumulator"] = 0.0
            ui["pending_op"] = None
            ui["name_buf"] = ""
            ui["mode"] = "CALC"

    elif key == "EXPORT":
        ui["status_msg"] = export_csv()

    elif len(key) == 1 and key.isalpha():
        ui["mode"] = "LEDGER"
        if len(ui["name_buf"]) < 9:
            ui["name_buf"] += key.upper()
            ui["suggest_idx"] = 0

# ==========================================
# 6. COMBINED LAPTOP KEYBOARD + 4x4 KEYPAD
# ==========================================
R_PINS = [machine.Pin(p, machine.Pin.OUT) for p in [2, 3, 4, 5]]
C_PINS = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_DOWN) for p in [6, 7, 8, 9]]

PAD_MAP = [
    ["1", "2", "3", "OUT"],
    ["4", "5", "6", "IN"],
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

state = load_data()
render_screen()

poll = select.poll()
poll.register(sys.stdin, select.POLLIN)
last_clock_ms = time.ticks_ms()
while True:
    pad_key = read_pad()
    if pad_key:
        if pad_key == "RAMESH":
            for ch in "RAMESH":
                process_key(ch)
        else:
            process_key(pad_key)
        render_screen()

    if poll.poll(15):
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
        elif ch == ";":
            process_key("OUT")
        elif ch == "'":
            process_key("IN")
        elif ch == "\\":
         process_key("BACK" if ui["mode"].startswith("VIEW") else "VIEW")
        elif ch == "~":
            process_key("EXPORT")
        elif ch == "^":
            process_key("TOGGLE_T2")
        else:
            up = ch.upper()
            if up.isalpha() or up.isdigit() or up in "+-*/=.":
                  process_key(up)
        render_screen()
    if time.ticks_diff(time.ticks_ms(), last_clock_ms) >= 1000:
        last_clock_ms = time.ticks_ms()
        render_screen()
