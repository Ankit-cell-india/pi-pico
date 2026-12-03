# ==========================================
# 1B. DYNAMIC CGRAM SETS (3-ROW & DIAGONAL-SLASH 2-ROW)
# ==========================================


GLYPHS_3R = [
    [0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00, 0x00, 0x00],  # 0: Top bar
    [0x00, 0x00, 0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F],  # 1: Bottom bar
    [0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x1F, 0x1F, 0x1F],  # 2: Top + Bottom bar
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F],  # 3: Full solid block
    [0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x00, 0x00],  # 4: Middle bar
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00],  # 5: Top + Middle bar
    [0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F],  # 6: Middle + Bottom bar
    [0x00, 0x00, 0x00, 0x00, 0x00, 0x0E, 0x0E, 0x0E]   # 7: Decimal dot
]

GLYPHS_2R = [
    [0x1F, 0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00, 0x00],  # 0: Top-half block (char_0)
    [0x00, 0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x1F],  # 1: Bottom-half block (char_1)
    [0x1F, 0x1F, 0x1D, 0x1B, 0x17, 0x0F, 0x1F, 0x1F],  # 2: Diagonal slash top-right->bottom-left (char_2)
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1B, 0x1F, 0x1F],  # 3: Bottom-left single-dot notch (char_3)
    [0x1F, 0x1F, 0x1B, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F],  # 4: Top-right single-dot notch (char_4)
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1D, 0x1B, 0x17, 0x0F],  # 5: Diagonal slash shifted low (char_5)
    [0x1F, 0x1D, 0x1B, 0x17, 0x0F, 0x1F, 0x1F, 0x1F],  # 6: Diagonal slash shifted high (char_6)
    [0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1D, 0x1F]   # 7: Bottom-center single-dot notch (char_7)
]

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

MED_FONT_2R = {
    "0": ["\xFF\xFF", "\x03\xFF"],
    "1": [" \x02", " \xFF"],
    "2": ["\x00\x02", "\x05\x01"],
    "3": ["\x00\x02", "\x01\x02"],
    "4": ["\x06\x01", " \xFF"],
    "5": ["\xFF\x00", "\x01\xFF"],
    "6": ["\xFF\x00", "\xFF\xFF"],
    "7": ["\x00\xFF", " \x05"],
    "8": ["\xFF\x02", "\x02\xFF"],
    "9": ["\xFF\x02", "\x01\xFF"],
    "-": ["\x01\x01", "  "],
    ".": [" ", "."]
}


class DisplayUI:
    def __init__(self, lcd):
    
        self.lcd = lcd
        self.active_font_tier = None
        self.last_lines = ["", "", "", ""]
        self.set_font_tier(3)
    def _marquee(self, text, width, tick):
        if len(text) <= width:
            return f"{text:<{width}}"
        padded = text + "   "
        offset = tick % len(padded)
        doubled = padded + padded
        return doubled[offset:offset + width]   
        

    def set_font_tier(self, tier):
        if self.active_font_tier == tier or not self.lcd:
            return
        glyphs = GLYPHS_3R if tier == 3 else GLYPHS_2R
        for idx, g in enumerate(glyphs):
            self.lcd.custom_char(idx, g)
        self.active_font_tier = tier

    def render_calc_number(self, num_str, op_char=" ", enable_tier2=True):
        length = len(num_str)

        if length <= 4:
            self.set_font_tier(3)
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

        elif enable_tier2 and length <= 6:
            self.set_font_tier(2)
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

        else:
            visible = num_str[-60:]
            if op_char != " " and len(visible) < 60:
                visible = op_char + " " + visible

            if len(visible) <= 20:
                return [" " * 20, " " * 20, f"{visible:>20}"]
            elif len(visible) <= 40:
                return [" " * 20, f"{visible[:-20]:>20}", visible[-20:]]
            else:
                return [f"{visible[:-40]:>20}", visible[-40:-20], visible[-20:]]

    def render(self, ui, ledger, active_name, time_str, date_str, now_ts=0):
        mode = ui["mode"]

        if mode == "PIN_ENTRY":
            entered = len(ui.get("pin_buf", ""))
            stars = ("*" * entered) + ("_" * (4 - entered))
            msg = ui["status_msg"] if ui["status_msg"] else "ENTER 4-DIGIT PIN"
            lines = [
                "SECURITY PIN LOCK   ",
                f"PIN: [ {stars} ]      ",
                f"{msg:<20}"[:20],
                "4 DIGITS   <:CANCEL "
            ]

        elif mode == "PIN_CHANGE":
            entered = len(ui.get("pin_buf", ""))
            stars = ("*" * entered) + ("_" * (4 - entered))
            msg = ui["status_msg"] if ui["status_msg"] else "TYPE NEW 4-DIGIT PIN"
            lines = [
                "SET NEW SECURITY PIN",
                f"NEW: [ {stars} ]      ",
                f"{msg:<20}"[:20],
                "4 DIGITS   \\:CANCEL "
            ]

        elif mode == "VIEW_TYPE":
         sel = ui.get("view_type_idx", 0)
         c0 = ">" if sel == 0 else " "
         c1 = ">" if sel == 1 else " "
         tot_out, _ = ledger.bucket_total("OUT")
         tot_supp, _ = ledger.bucket_total("SUPP")
         lines = [
             "KHATA LEDGER        ",
             f"{c0} CUST  Rs.{tot_out}"[:20],
             f"{c1} SUPP  Rs.{tot_supp}"[:20],
             "UP/DN  ENTER  <:BACK"
         ]

        elif mode == "VIEW_LIST":
         cat = ui.get("view_cat", "OUT")
         cat_lbl = "CUST" if cat == "OUT" else "SUPP"
         hdr = f"{cat_lbl} KHATA ({len(parties)})"[:20]
         tick = ui.get("scroll_tick", 0)
         if not parties:
             lines = [hdr, "NO PARTIES YET", "", "PRESS < TO GO BACK"]
         else:
             idx = ui.get("view_idx", 0) % len(parties)
             start = max(0, idx - 2)
             lines = [hdr]
             for i in range(start, min(start + 3, len(parties))):
                 n, bal, overdue = parties[i]
                 cur = ">" if i == idx else ("!" if overdue else " ")
                 disp_n = self._marquee(n, 10, tick) if i == idx else f"{n[:10]:<10}"
                 lines.append(f"{cur}{disp_n} Rs.{bal}"[:20])
             while len(lines) < 4:
                 lines.append("")

        elif mode == "VIEW_STMT":
         cat = ui.get("view_cat", "OUT")
         name = ui.get("view_name", "")
         party, _ = ledger.get_party(cat, name)
         tick = ui.get("scroll_tick", 0)
         if not party:
             lines = [name[:20], "NO RECORDS FOUND", "", "PRESS < TO GO BACK"]
         else:
             bal_str = f"Rs.{party['bal']}"
             name_w = max(6, 19 - len(bal_str))
             disp_name = self._marquee(name, name_w, tick)
             hdr = f"{disp_name} {bal_str}"[:20]
             txns = list(reversed(party["txns"]))
             if not txns:
                 lines = [hdr, "NO TRANSACTIONS", "", "-:PAY  <:BACK"]
             else:
                 h_idx = ui.get("hist_idx", 0) % len(txns)
                 start = max(0, h_idx - 1)
                 lines = [hdr]
                 for i in range(start, min(start + 2, len(txns))):
                     tx = txns[i]
                     cur = ">" if i == h_idx else " "
                     amt_s = f"{tx['t']}Rs.{tx['a']}"
                     lines.append(f"{cur}{amt_s:<12} {tx['d']}"[:20])
                 while len(lines) < 3:
                     lines.append("")
                 lines.append("-:PAY  <:BACK")

        elif mode == "VIEW_PAY":
         name = ui.get("view_name", "")
         cat = ui.get("view_cat", "OUT")
         party, _ = ledger.get_party(cat, name)
         bal = party["bal"] if party else 0
         pay_s = ui.get("pay_buf", "") or "0"
         disp_name = self._marquee(name, 11, ui.get("scroll_tick", 0))
         lines = [
             f"PAY/CLR: {disp_name}"[:20],
             f"BAL: Rs.{bal}"[:20],
             f"MINUS: -{pay_s}"[:20],
             "ENTER:OK   <:CANCEL"
         ]
        elif mode == "CALC" and not ui["name_buf"]:
            top_msg = ui["status_msg"] if ui["status_msg"] else time_str
            l0 = f"{top_msg:<10} {date_str}"[:20]
            val_str = ui["num_buf"] if ui["num_buf"] else f"{ui['accumulator']:g}"
            op_char = ui["pending_op"] if ui["pending_op"] else " "
            lines = [l0] + self.render_calc_number(val_str, op_char, ui["enable_tier2"])

        else:
            shown_name = active_name[-8:]
            l0 = f"N:{shown_name:<8} {date_str}"[:20]
            if ledger.unlocked and active_name in ledger.data["OUT"]:
                l1 = f"[CUST] Rs.{ledger.data['OUT'][active_name]['bal']}"[:20]
            elif ledger.unlocked and active_name in ledger.data["SUPP"]:
                l1 = f"[SUPP] Rs.{ledger.data['SUPP'][active_name]['bal']}"[:20]
            elif active_name in ledger.data["OUT"] or active_name in ledger.data["SUPP"]:
                l1 = "LOCKED (< TO VIEW)"
            else:
                l1 = "CUST. +    SUPP +   "
            op_str = ui["pending_op"] if ui["pending_op"] else " "
            val_str = ui["num_buf"] if ui["num_buf"] else f"{ui['accumulator']:g}"
            l2 = f"{op_str} {val_str:>18}"[:20]
            l3 = f"{ui['status_msg']:<20}"[:20]
            lines = [l0, l1, l2, l3]

        if self.lcd:
            for r_idx, text in enumerate(lines):
                padded = f"{text:<20}"[:20]
                if padded != self.last_lines[r_idx]:
                    self.lcd.move_to(0, r_idx)
                    self.lcd.putstr(padded)
                    self.last_lines[r_idx] = padded