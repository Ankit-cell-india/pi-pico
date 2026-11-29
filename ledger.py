import json
import os

DB_FILE = "khata_v2.json"
MAX_HISTORY = 15
MAX_TXNS_PER_PARTY = 30


class KhataLedger:
    def __init__(self, db_file=DB_FILE):
        self.db_file = db_file
        self.unlocked = False
        self.undo_stack = []
        self.redo_stack = []
        self.data = {
            "pin": "0000",
            "rev": 0,
            "OUT": {},   # Customers (Lena / Receivable)
            "SUPP": {}   # Suppliers (Dena / Payable)
        }
        self.load()

    def _clone(self, obj):
        return json.loads(json.dumps(obj))

    def _clean_num(self, val):
        val = round(float(val), 2)
        return int(val) if int(val) == val else val

    def load(self):
        try:
            if self.db_file in os.listdir():
                with open(self.db_file, "r") as f:
                    loaded = json.load(f)
                if "OUT" in loaded and "SUPP" in loaded:
                    self.data = loaded
                    if "pin" not in self.data:
                        self.data["pin"] = "0000"
                    if "rev" not in self.data:
                        self.data["rev"] = 0
        except Exception:
            self.save()

    def save(self):
        with open(self.db_file, "w") as f:
            json.dump(self.data, f)

    def _push_undo(self):
        snap = self._clone({
            "OUT": self.data["OUT"],
            "SUPP": self.data["SUPP"],
            "rev": self.data["rev"]
        })
        self.undo_stack.append(snap)
        if len(self.undo_stack) > MAX_HISTORY:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    # --- 4-DIGIT PIN SECURITY (VIEW & PAYMENTS) ---
    def verify_pin(self, pin_str):
        if str(pin_str) == str(self.data.get("pin", "0000")):
            self.unlocked = True
            return True
        return False

    def lock(self):
        self.unlocked = False

    def set_pin(self, old_pin, new_pin):
        new_pin = str(new_pin)
        if len(new_pin) != 4 or not new_pin.isdigit():
            return False
        if str(old_pin) != str(self.data.get("pin", "0000")):
            return False
        self.data["pin"] = new_pin
        self.save()
        return True

    # --- PURE MONEY KHATA OPERATIONS ---
    def _normalize_bucket(self, bucket):
        b = bucket.upper()
        if b in ("OUT", "CUST", "CUSTOMER", "LENA"):
            return "OUT"
        if b in ("SUPP", "SUPPLIER", "DENA"):
            return "SUPP"
        raise ValueError("Invalid bucket")

    def add_party(self, bucket, name):
        b = self._normalize_bucket(bucket)
        key = name.strip().upper()
        if not key:
            return False
        if key not in self.data[b]:
            self._push_undo()
            self.data[b][key] = {"bal": 0, "txns": []}
            self.data["rev"] += 1
            self.save()
        return True

    def record_entry(self, bucket, name, entry_type, amount, date_str):
        """
        entry_type: '+' (credit added) or '-' (payment / cleared)
        Payments ('-') require unlocked=True.
        """
        b = self._normalize_bucket(bucket)
        if entry_type not in ("+", "-"):
            return False, "BAD_TYPE"
        if entry_type == "-" and not self.unlocked:
            return False, "PIN_LOCKED"

        amt = self._clean_num(amount)
        if amt <= 0:
            return False, "BAD_AMT"

        key = name.strip().upper()
        if not key:
            return False, "BAD_NAME"

        self._push_undo()
        if key not in self.data[b]:
            self.data[b][key] = {"bal": 0, "txns": []}

        party = self.data[b][key]
        if entry_type == "+":
            party["bal"] = self._clean_num(party["bal"] + amt)
        else:
            party["bal"] = self._clean_num(party["bal"] - amt)

        party["txns"].append({
            "t": entry_type,
            "a": amt,
            "d": date_str,
            "s": 0  # 0 = pending sync, 1 = synced
        })
        if len(party["txns"]) > MAX_TXNS_PER_PARTY:
            party["txns"].pop(0)

        self.data["rev"] += 1
        self.save()
        return True, party["bal"]

    def get_party(self, bucket, name):
        if not self.unlocked:
            return None, "PIN_LOCKED"
        b = self._normalize_bucket(bucket)
        key = name.strip().upper()
        return self.data[b].get(key), "OK"

    def list_parties(self, bucket):
        if not self.unlocked:
            return [], "PIN_LOCKED"
        b = self._normalize_bucket(bucket)
        names = sorted(self.data[b].keys())
        return [(n, self.data[b][n]["bal"]) for n in names], "OK"

    def bucket_total(self, bucket):
        if not self.unlocked:
            return None, "PIN_LOCKED"
        b = self._normalize_bucket(bucket)
        total = self._clean_num(sum(p["bal"] for p in self.data[b].values()))
        return total, "OK"

    # --- UNDO / REDO HISTORY STACK ---
    def undo(self):
        if not self.undo_stack:
            return False
        cur = self._clone({
            "OUT": self.data["OUT"],
            "SUPP": self.data["SUPP"],
            "rev": self.data["rev"]
        })
        self.redo_stack.append(cur)
        prev = self.undo_stack.pop()
        self.data["OUT"] = prev["OUT"]
        self.data["SUPP"] = prev["SUPP"]
        self.data["rev"] = prev["rev"]
        self.save()
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        cur = self._clone({
            "OUT": self.data["OUT"],
            "SUPP": self.data["SUPP"],
            "rev": self.data["rev"]
        })
        self.undo_stack.append(cur)
        nxt = self.redo_stack.pop()
        self.data["OUT"] = nxt["OUT"]
        self.data["SUPP"] = nxt["SUPP"]
        self.data["rev"] = nxt["rev"]
        self.save()
        return True