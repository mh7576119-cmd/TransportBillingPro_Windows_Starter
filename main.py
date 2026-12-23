
import os
import sys
import csv
import shutil
import sqlite3
import subprocess
import platform
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP = "Transport Billing Tracker"

# ---------------- CONFIGURATION ----------------

NAVY = "#17365D"
BLUE = "#2866A8"
LIGHT_BLUE = "#EAF2FC"
BG = "#F4F7FB"
WHITE = "#FFFFFF"
GREEN = "#168653"
RED = "#D64545"
ORANGE = "#E58A19"
TEXT = "#243247"
MUTED = "#718096"


def dec(value):
    return Decimal(str(value or 0)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def rs(value):
    return f"₹{dec(value):,.2f}"


def app_path():
    folder = os.path.dirname(
        sys.executable if getattr(sys, "frozen", False)
        else os.path.abspath(__file__)
    )
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    os.makedirs(os.path.join(folder, "Bill_PDFs"), exist_ok=True)
    return folder


ROOT = app_path()
DB_PATH = os.path.join(ROOT, "data", "transport_tracker.db")
PDF_DIR = os.path.join(ROOT, "Bill_PDFs")


# ---------------- DATABASE ----------------

class Database:

    def __init__(self):
        self.setup()

    def db(self):
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def setup(self):
        with self.db() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS parties(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                gstin TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                address TEXT DEFAULT '',
                opening REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS bills(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT NOT NULL UNIQUE,
                bill_date TEXT NOT NULL,
                party_id INTEGER NOT NULL,
                tanker TEXT DEFAULT '',
                route TEXT DEFAULT '',
                amount REAL NOT NULL,
                due_date TEXT DEFAULT '',
                pdf_path TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                FOREIGN KEY(party_id) REFERENCES parties(id)
            );

            CREATE TABLE IF NOT EXISTS payments(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt TEXT NOT NULL UNIQUE,
                pay_date TEXT NOT NULL,
                party_id INTEGER NOT NULL,
                bill_id INTEGER,
                amount REAL NOT NULL,
                mode TEXT DEFAULT 'Bank',
                reference TEXT DEFAULT '',
                FOREIGN KEY(party_id) REFERENCES parties(id),
                FOREIGN KEY(bill_id) REFERENCES bills(id)
            );
            """)

    def all(self, sql, args=()):
        with self.db() as con:
            return con.execute(sql, args).fetchall()

    def run(self, sql, args=()):
        with self.db() as con:
            cur = con.execute(sql, args)
            return cur.lastrowid


DB = Database()


def get_paid(bill_id):
    row = DB.all(
        "SELECT COALESCE(SUM(amount),0) total "
        "FROM payments WHERE bill_id=?", (bill_id,)
    )[0]
    return dec(row["total"])


def get_status(bill, paid=None):
    paid = get_paid(bill["id"]) if paid is None else dec(paid)
    balance = max(Decimal("0"), dec(bill["amount"]) - paid)

    if balance <= 0:
        return "PAID", balance
    if paid > 0:
        return "PART PAID", balance
    if bill["due_date"] and bill["due_date"] < date.today().isoformat():
        return "OVERDUE", balance

    return "UNPAID", balance


# ---------------- MAIN APPLICATION ----------------

class App(tk.Tk):

    def __init__(self):
        super().__init__()

        self.title(APP)
        self.geometry("1370x820")
        self.minsize(1100, 680)
        self.configure(bg=BG)

        self.party_map = {}
        self.selected_bill = None
        self.selected_party = None

        self.setup_style()
        self.build_ui()
        self.refresh_all()

    # ---------------- STYLE ----------------

    def setup_style(self):

        style = ttk.Style(self)

        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Treeview",
            background=WHITE,
            fieldbackground=WHITE,
            foreground=TEXT,
            rowheight=31,
            font=("Segoe UI", 9)
        )

        style.configure(
            "Treeview.Heading",
            background=LIGHT_BLUE,
            foreground=NAVY,
            font=("Segoe UI", 9, "bold"),
            padding=8
        )

        style.map(
            "Treeview",
            background=[("selected", "#DCEBFA")],
            foreground=[("selected", NAVY)]
        )

        style.configure(
            "TButton",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 7)
        )

        style.configure(
            "TNotebook.Tab",
            font=("Segoe UI", 9, "bold"),
            padding=(15, 10)
        )

        style.configure(
            "TEntry",
            padding=6
        )

        style.configure(
            "TCombobox",
            padding=5
        )

    # ---------------- HEADER ----------------

    def build_ui(self):

        header = tk.Frame(self, bg=NAVY, height=95)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="TRANSPORT BILLING TRACKER",
            font=("Segoe UI", 22, "bold"),
            bg=NAVY,
            fg=WHITE
        ).pack(anchor="w", padx=25, pady=(15, 2))

        tk.Label(
            header,
            text="Existing Bill Management  |  Payment Tracking  |  Party Outstanding",
            font=("Segoe UI", 10),
            bg=NAVY,
            fg="#DCE8F7"
        ).pack(anchor="w", padx=27)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=15, pady=12)

        self.tabs = {}

        pages = [
            "Dashboard",
            "Bill Register",
            "Payment Entry",
            "Party Master",
            "Party Ledger",
            "Reports & Backup"
        ]

        for name in pages:
            frame = tk.Frame(self.nb, bg=BG)
            self.nb.add(frame, text=name)
            self.tabs[name] = frame

        self.dashboard_ui()
        self.bill_ui()
        self.payment_ui()
        self.party_ui()
        self.ledger_ui()
        self.report_ui()

        tk.Label(
            self,
            text="Transport Billing Tracker  |  Local Database",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 8)
        ).pack(anchor="w", padx=18, pady=(0, 5))

    # ---------------- COMMON FUNCTIONS ----------------

    def section_title(self, parent, title, subtitle=""):

        tk.Label(
            parent,
            text=title,
            bg=BG,
            fg=NAVY,
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")

        if subtitle:
            tk.Label(
                parent,
                text=subtitle,
                bg=BG,
                fg=MUTED,
                font=("Segoe UI", 9)
            ).pack(anchor="w", pady=(3, 10))

    def make_tree(self, parent, columns, headings, widths=None):

        wrap = tk.Frame(parent, bg=WHITE)
        wrap.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            wrap,
            columns=columns,
            show="headings"
        )

        for col, heading in zip(columns, headings):

            tree.heading(col, text=heading)

            tree.column(
                col,
                width=(widths or {}).get(col, 120),
                minwidth=70,
                anchor="w"
            )

        sy = ttk.Scrollbar(
            wrap, orient="vertical", command=tree.yview
        )

        sx = ttk.Scrollbar(
            wrap, orient="horizontal", command=tree.xview
        )

        tree.configure(
            yscrollcommand=sy.set,
            xscrollcommand=sx.set
        )

        tree.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")

        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

        return tree

    def make_form(self, parent, fields, columns=4):

        box = tk.LabelFrame(
            parent,
            text="  Details  ",
            bg=BG,
            fg=NAVY,
            font=("Segoe UI", 10, "bold"),
            padx=10,
            pady=8
        )

        box.pack(fill="x", pady=(0, 10))

        variables = {}

        for index, (key, label, default) in enumerate(fields):

            row, col = divmod(index, columns)

            cell = tk.Frame(box, bg=BG)
            cell.grid(
                row=row,
                column=col,
                sticky="ew",
                padx=5,
                pady=5
            )

            tk.Label(
                cell,
                text=label,
                bg=BG,
                fg=TEXT,
                font=("Segoe UI", 9)
            ).pack(anchor="w")

            var = tk.StringVar(value=default)

            ttk.Entry(
                cell,
                textvariable=var
            ).pack(fill="x", pady=(3, 0))

            variables[key] = var

        for col in range(columns):
            box.columnconfigure(col, weight=1)

        return variables

    def button(self, parent, text, command, color=BLUE):

        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=color,
            fg=WHITE,
            activebackground=NAVY,
            activeforeground=WHITE,
            relief="flat",
            padx=12,
            pady=7,
            cursor="hand2",
            font=("Segoe UI", 9, "bold")
        )

    # ---------------- DASHBOARD ----------------

    def dashboard_ui(self):

        f = self.tabs["Dashboard"]

        self.section_title(
            f,
            "Business Overview",
            "Complete party-wise billing and payment summary"
        )

        cards = tk.Frame(f, bg=BG)
        cards.pack(fill="x", pady=8)

        self.kpis = {}

        card_data = [
            ("bills", "TOTAL BILLS", "0", BLUE),
            ("billed", "TOTAL BILLED", "₹0.00", NAVY),
            ("paid", "PAYMENT RECEIVED", "₹0.00", GREEN),
            ("due", "OUTSTANDING", "₹0.00", RED),
            ("overdue", "OVERDUE AMOUNT", "₹0.00", ORANGE)
        ]

        for key, label, default, color in card_data:

            card = tk.Frame(
                cards,
                bg=WHITE,
                highlightbackground="#DCE4EF",
                highlightthickness=1
            )

            card.pack(
                side="left",
                fill="both",
                expand=True,
                padx=5
            )

            tk.Label(
                card,
                text=label,
                bg=WHITE,
                fg=MUTED,
                font=("Segoe UI", 9, "bold")
            ).pack(anchor="w", padx=13, pady=(13, 5))

            var = tk.StringVar(value=default)

            tk.Label(
                card,
                textvariable=var,
                bg=WHITE,
                fg=color,
                font=("Segoe UI", 16, "bold")
            ).pack(anchor="w", padx=13, pady=(0, 14))

            self.kpis[key] = var

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=(17, 8))

        tk.Label(
            bar,
            text="Party-wise Outstanding",
            bg=BG,
            fg=NAVY,
            font=("Segoe UI", 12, "bold")
        ).pack(side="left")

        self.button(
            bar, "↻ Refresh", self.refresh_all
        ).pack(side="right")

        self.dashboard_tree = self.make_tree(
            f,
            ("party", "bills", "billed", "received", "due", "status"),
            ("Party Name", "Bills", "Total Billed",
             "Received", "Outstanding", "Status"),
            {
                "party": 240,
                "bills": 70,
                "billed": 150,
                "received": 150,
                "due": 150,
                "status": 130
            }
        )

        self.dashboard_tree.bind(
            "<Double-1>", self.dashboard_ledger
        )

    # ---------------- BILL REGISTER ----------------

    def bill_ui(self):

        f = self.tabs["Bill Register"]

        self.section_title(
            f,
            "Existing Bill Register",
            "Record already generated bills. This application does not create invoices."
        )

        self.bv = self.make_form(
            f,
            [
                ("number", "Existing Bill Number", ""),
                ("date", "Bill Date YYYY-MM-DD", date.today().isoformat()),
                ("party", "Party Name", ""),
                ("amount", "Bill Amount ₹", "0"),
                ("due", "Due Date YYYY-MM-DD", ""),
                ("tanker", "Tanker Number", ""),
                ("route", "Route / From-To", "")
            ]
        )

        self.bill_party = self.replace_entry(
            f, "Party Name", self.bv["party"]
        )

        pdfbox = tk.Frame(f, bg=BG)
        pdfbox.pack(fill="x", pady=(0, 7))

        tk.Label(
            pdfbox,
            text="Original Bill PDF:",
            bg=BG,
            fg=TEXT
        ).pack(side="left")

        self.pdf_var = tk.StringVar()

        ttk.Entry(
            pdfbox,
            textvariable=self.pdf_var
        ).pack(side="left", fill="x", expand=True, padx=7)

        self.button(
            pdfbox, "Browse PDF", self.choose_pdf
        ).pack(side="left")

        actions = tk.Frame(f, bg=BG)
        actions.pack(fill="x", pady=7)

        self.button(
            actions, "＋ Save Existing Bill", self.save_bill, GREEN
        ).pack(side="left", padx=3)

        self.button(
            actions, "Update Selected", self.update_bill
        ).pack(side="left", padx=3)

        self.button(
            actions, "Open PDF", self.open_pdf
        ).pack(side="left", padx=3)

        self.button(
            actions, "Clear", self.clear_bill
        ).pack(side="left", padx=3)

        self.button(
            actions, "Import Excel", self.import_excel, GREEN
        ).pack(side="right", padx=3)

        self.button(
            actions, "Export Bills", self.export_bills
        ).pack(side="right", padx=3)

        searchbox = tk.Frame(f, bg=WHITE, padx=8, pady=8)
        searchbox.pack(fill="x", pady=(8, 7))

        tk.Label(
            searchbox,
            text="Search:",
            bg=WHITE
        ).pack(side="left")

        self.bill_search = tk.StringVar()

        search = ttk.Entry(
            searchbox,
            textvariable=self.bill_search,
            width=30
        )

        search.pack(side="left", padx=6)

        search.bind(
            "<KeyRelease>", lambda e: self.refresh_bills()
        )

        tk.Label(
            searchbox,
            text="Status:",
            bg=WHITE
        ).pack(side="left", padx=(15, 4))

        self.bill_filter = tk.StringVar(value="ALL")

        cb = ttk.Combobox(
            searchbox,
            textvariable=self.bill_filter,
            values=["ALL", "PAID", "UNPAID", "PART PAID", "OVERDUE"],
            state="readonly",
            width=15
        )

        cb.pack(side="left")
        cb.bind(
            "<<ComboboxSelected>>",
            lambda e: self.refresh_bills()
        )

        self.bill_tree = self.make_tree(
            f,
            ("number", "date", "party", "tanker",
             "amount", "paid", "due_amount", "due_date", "status", "pdf"),
            ("Bill No.", "Bill Date", "Party", "Tanker",
             "Bill Amount", "Received", "Balance", "Due Date", "Status", "PDF"),
            {
                "number": 110,
                "date": 95,
                "party": 180,
                "tanker": 100,
                "amount": 120,
                "paid": 120,
                "due_amount": 120,
                "due_date": 95,
                "status": 105,
                "pdf": 65
            }
        )

        self.bill_tree.bind(
            "<<TreeviewSelect>>", self.select_bill
        )

    def replace_entry(self, parent, label, var):

        for child in parent.winfo_children():

            if isinstance(child, tk.LabelFrame):

                for cell in child.winfo_children():

                    widgets = cell.winfo_children()

                    if (
                        len(widgets) >= 2
                        and isinstance(widgets[0], tk.Label)
                        and widgets[0].cget("text") == label
                    ):

                        widgets[1].destroy()

                        combo = ttk.Combobox(
                            cell,
                            textvariable=var,
                            state="readonly"
                        )

                        combo.pack(fill="x", pady=(3, 0))
                        return combo

        return None

    def choose_pdf(self):

        path = filedialog.askopenfilename(
            filetypes=[("PDF Files", "*.pdf")]
        )

        if path:
            self.pdf_var.set(path)

    def copy_pdf(self, source, bill_no):

        if not source:
            return ""

        if not os.path.isfile(source):
            raise ValueError("PDF file nahi mil rahi.")

        safe = "".join(
            x if x.isalnum() or x in "-_." else "_"
            for x in bill_no
        )

        target = os.path.join(
            PDF_DIR,
            safe + "_" + os.path.basename(source)
        )

        if os.path.abspath(source) != os.path.abspath(target):
            shutil.copy2(source, target)

        return target

    def validate_bill(self, v):

        if not v["number"]:
            raise ValueError("Bill number enter karein.")

        if v["party"] not in self.party_map:
            raise ValueError("Party select karein.")

        datetime.strptime(v["date"], "%Y-%m-%d")

        if v["due"]:
            datetime.strptime(v["due"], "%Y-%m-%d")

        amount = dec(v["amount"])

        if amount <= 0:
            raise ValueError("Bill amount zero se zyada hona chahiye.")

        return amount

    def save_bill(self):

        v = {k: x.get().strip() for k, x in self.bv.items()}

        try:

            amount = self.validate_bill(v)

            pdf = self.copy_pdf(
                self.pdf_var.get().strip(), v["number"]
            )

            DB.run("""
                INSERT INTO bills
                (number,bill_date,party_id,tanker,route,
                 amount,due_date,pdf_path)
                VALUES(?,?,?,?,?,?,?,?)
            """, (
                v["number"],
                v["date"],
                self.party_map[v["party"]],
                v["tanker"],
                v["route"],
                float(amount),
                v["due"],
                pdf
            ))

            self.clear_bill()
            self.refresh_all()

            messagebox.showinfo(
                "Success",
                "Existing bill record save ho gaya."
            )

        except sqlite3.IntegrityError:
            messagebox.showerror(
                "Duplicate", "Bill number already exists."
            )

        except Exception as e:
            messagebox.showerror("Invalid Entry", str(e))

    def update_bill(self):

        if not self.selected_bill:
            return messagebox.showwarning(
                "Select", "Bill select karein."
            )

        v = {k: x.get().strip() for k, x in self.bv.items()}

        try:

            amount = self.validate_bill(v)

            old = DB.all(
                "SELECT pdf_path FROM bills WHERE id=?",
                (self.selected_bill,)
            )[0]

            pdf = old["pdf_path"]

            if self.pdf_var.get().strip():
                pdf = self.copy_pdf(
                    self.pdf_var.get().strip(), v["number"]
                )

            DB.run("""
                UPDATE bills SET
                number=?,bill_date=?,party_id=?,tanker=?,
                route=?,amount=?,due_date=?,pdf_path=?
                WHERE id=?
            """, (
                v["number"],
                v["date"],
                self.party_map[v["party"]],
                v["tanker"],
                v["route"],
                float(amount),
                v["due"],
                pdf,
                self.selected_bill
            ))

            self.refresh_all()
            messagebox.showinfo("Updated", "Bill update ho gaya.")

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def select_bill(self, _=None):

        selection = self.bill_tree.selection()

        if not selection:
            return

        self.selected_bill = int(selection[0])

        b = DB.all("""
            SELECT b.*,p.name party
            FROM bills b
            JOIN parties p ON p.id=b.party_id
            WHERE b.id=?
        """, (self.selected_bill,))[0]

        values = {
            "number": b["number"],
            "date": b["bill_date"],
            "party": b["party"],
            "amount": b["amount"],
            "due": b["due_date"],
            "tanker": b["tanker"],
            "route": b["route"]
        }

        for k, value in values.items():
            self.bv[k].set(str(value or ""))

        self.pdf_var.set(b["pdf_path"] or "")

    def clear_bill(self):

        self.selected_bill = None

        defaults = {
            "number": "",
            "date": date.today().isoformat(),
            "party": "",
            "amount": "0",
            "due": "",
            "tanker": "",
            "route": ""
        }

        for k, v in defaults.items():
            self.bv[k].set(v)

        self.pdf_var.set("")

    def open_pdf(self):

        selection = self.bill_tree.selection()

        if selection:
            bill_id = int(selection[0])
        else:
            bill_id = self.selected_bill

        if not bill_id:
            return messagebox.showwarning(
                "Select", "Bill select karein."
            )

        row = DB.all(
            "SELECT pdf_path FROM bills WHERE id=?",
            (bill_id,)
        )[0]

        path = row["pdf_path"]

        if not path or not os.path.isfile(path):
            return messagebox.showinfo(
                "PDF Missing", "Is bill ki PDF attached nahi hai."
            )

        self.open_file(path)

    # ---------------- EXCEL IMPORT ----------------

    def import_excel(self):

        path = filedialog.askopenfilename(
            filetypes=[("Excel Workbook", "*.xlsx")]
        )

        if not path:
            return

        try:
            from openpyxl import load_workbook
        except ImportError:
            return messagebox.showerror(
                "Missing Package",
                "Command run karein: pip install openpyxl"
            )

        try:

            wb = load_workbook(path, data_only=True)
            ws = wb.active

            headers = [
                str(c.value or "").strip().lower().replace(" ", "_")
                for c in ws[1]
            ]

            aliases = {
                "number": ["bill_no", "bill_number", "invoice_no", "number"],
                "date": ["bill_date", "date", "invoice_date"],
                "party": ["party", "party_name", "customer"],
                "amount": ["amount", "bill_amount", "total", "grand_total"],
                "due": ["due_date"],
                "tanker": ["tanker", "tanker_no", "vehicle_no"],
                "route": ["route", "from_to"]
            }

            mapping = {}

            for key, options in aliases.items():

                for option in options:

                    if option in headers:
                        mapping[key] = headers.index(option)
                        break

            required = ["number", "date", "party", "amount"]

            missing = [x for x in required if x not in mapping]

            if missing:
                raise ValueError(
                    "Required Excel columns missing: "
                    + ", ".join(missing)
                )

            imported = 0
            skipped = 0
            errors = []

            for row_no, row in enumerate(
                ws.iter_rows(min_row=2, values_only=True), start=2
            ):

                if not any(x is not None for x in row):
                    continue

                def value(key):
                    index = mapping.get(key)
                    if index is None or index >= len(row):
                        return ""
                    return row[index] if row[index] is not None else ""

                try:

                    number = str(value("number")).strip()
                    party = str(value("party")).strip()
                    raw_date = value("date")

                    if isinstance(raw_date, datetime):
                        bill_date = raw_date.date().isoformat()
                    elif hasattr(raw_date, "isoformat"):
                        bill_date = raw_date.isoformat()
                    else:
                        bill_date = str(raw_date).strip()

                    datetime.strptime(bill_date, "%Y-%m-%d")

                    raw_due = value("due")

                    if isinstance(raw_due, datetime):
                        due = raw_due.date().isoformat()
                    elif hasattr(raw_due, "isoformat"):
                        due = raw_due.isoformat()
                    else:
                        due = str(raw_due).strip()

                    if due:
                        datetime.strptime(due, "%Y-%m-%d")

                    amount = dec(value("amount"))

                    if not number or not party or amount <= 0:
                        raise ValueError("Bill details invalid")

                    if party not in self.party_map:

                        DB.run(
                            "INSERT INTO parties(name) VALUES(?)",
                            (party,)
                        )

                        self.party_map[party] = DB.all(
                            "SELECT id FROM parties WHERE name=?",
                            (party,)
                        )[0]["id"]

                    DB.run("""
                        INSERT INTO bills
                        (number,bill_date,party_id,tanker,route,amount,due_date)
                        VALUES(?,?,?,?,?,?,?)
                    """, (
                        number,
                        bill_date,
                        self.party_map[party],
                        str(value("tanker")).strip(),
                        str(value("route")).strip(),
                        float(amount),
                        due
                    ))

                    imported += 1

                except sqlite3.IntegrityError:
                    skipped += 1

                except Exception as e:
                    errors.append(f"Row {row_no}: {e}")

            wb.close()
            self.refresh_all()

            messagebox.showinfo(
                "Excel Import Complete",
                f"Imported: {imported}\n"
                f"Duplicate skipped: {skipped}\n"
                f"Errors: {len(errors)}\n\n"
                + "\n".join(errors[:8])
            )

        except Exception as e:
            messagebox.showerror("Import Error", str(e))

    # ---------------- PAYMENT ENTRY ----------------

    def payment_ui(self):

        f = self.tabs["Payment Entry"]

        self.section_title(
            f,
            "Payment Management",
            "Record payments received from your transport parties"
        )

        self.pv = self.make_form(
            f,
            [
                ("receipt", "Receipt Number (blank = auto)", ""),
                ("date", "Payment Date YYYY-MM-DD", date.today().isoformat()),
                ("party", "Party Name", ""),
                ("bill", "Bill Number (optional)", ""),
                ("amount", "Received Amount ₹", "0"),
                ("mode", "Payment Mode", "Bank"),
                ("reference", "UTR / Cheque Reference", "")
            ]
        )

        self.pay_party = self.replace_entry(
            f, "Party Name", self.pv["party"]
        )

        self.pay_bill = self.replace_entry(
            f, "Bill Number (optional)", self.pv["bill"]
        )

        mode_cell = None

        for child in f.winfo_children():
            if isinstance(child, tk.LabelFrame):
                for cell in child.winfo_children():
                    kids = cell.winfo_children()
                    if len(kids) >= 2 and isinstance(kids[0], tk.Label):
                        if kids[0].cget("text") == "Payment Mode":
                            kids[1].destroy()
                            mode_cell = cell

        if mode_cell:
            ttk.Combobox(
                mode_cell,
                textvariable=self.pv["mode"],
                values=["Bank", "Cash", "UPI", "Cheque", "NEFT", "RTGS"],
                state="readonly"
            ).pack(fill="x", pady=(3, 0))

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=7)

        self.button(
            bar, "＋ Save Payment", self.save_payment, GREEN
        ).pack(side="left", padx=3)

        self.button(
            bar, "Clear", self.clear_payment
        ).pack(side="left", padx=3)

        self.button(
            bar, "Export Payments", self.export_payments
        ).pack(side="right", padx=3)

        self.payment_tree = self.make_tree(
            f,
            ("receipt", "date", "party", "bill", "amount", "mode", "reference"),
            ("Receipt", "Date", "Party", "Bill No.",
             "Received Amount", "Mode", "Reference"),
            {
                "receipt": 130,
                "date": 100,
                "party": 200,
                "bill": 120,
                "amount": 140,
                "mode": 90,
                "reference": 180
            }
        )

    def save_payment(self):

        v = {k: x.get().strip() for k, x in self.pv.items()}

        try:

            if v["party"] not in self.party_map:
                raise ValueError("Party select karein.")

            datetime.strptime(v["date"], "%Y-%m-%d")

            amount = dec(v["amount"])

            if amount <= 0:
                raise ValueError("Payment amount valid enter karein.")

            bill_id = None

            if v["bill"]:

                rows = DB.all(
                    "SELECT * FROM bills WHERE number=?",
                    (v["bill"],)
                )

                if not rows:
                    raise ValueError("Bill number nahi mila.")

                b = rows[0]

                if b["party_id"] != self.party_map[v["party"]]:
                    raise ValueError("Party aur bill match nahi karte.")

                _, balance = get_status(b)

                if amount > balance:
                    raise ValueError(
                        f"Remaining bill amount: {rs(balance)}"
                    )

                bill_id = b["id"]

            receipt = v["receipt"] or (
                "RCP-" + datetime.now().strftime("%y%m%d%H%M%S%f")
            )

            DB.run("""
                INSERT INTO payments
                (receipt,pay_date,party_id,bill_id,amount,mode,reference)
                VALUES(?,?,?,?,?,?,?)
            """, (
                receipt,
                v["date"],
                self.party_map[v["party"]],
                bill_id,
                float(amount),
                v["mode"],
                v["reference"]
            ))

            self.clear_payment()
            self.refresh_all()

            messagebox.showinfo(
                "Payment Saved",
                f"Receipt: {receipt}\nAmount: {rs(amount)}"
            )

        except sqlite3.IntegrityError:
            messagebox.showerror(
                "Duplicate", "Receipt number already exists."
            )

        except Exception as e:
            messagebox.showerror("Payment Error", str(e))

    def clear_payment(self):

        defaults = {
            "receipt": "",
            "date": date.today().isoformat(),
            "party": "",
            "bill": "",
            "amount": "0",
            "mode": "Bank",
            "reference": ""
        }

        for k, value in defaults.items():
            self.pv[k].set(value)

    # ---------------- PARTY MASTER ----------------

    def party_ui(self):

        f = self.tabs["Party Master"]

        self.section_title(
            f,
            "Party Master",
            "Manage all customer and transport party details"
        )

        self.party_vars = self.make_form(
            f,
            [
                ("name", "Party Name", ""),
                ("gstin", "GSTIN", ""),
                ("phone", "Mobile Number", ""),
                ("opening", "Opening Outstanding ₹", "0"),
                ("address", "Address", "")
            ],
            3
        )

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=7)

        self.button(
            bar, "＋ Save Party", self.save_party, GREEN
        ).pack(side="left", padx=3)

        self.button(
            bar, "Update Party", self.update_party
        ).pack(side="left", padx=3)

        self.button(
            bar, "Clear", self.clear_party
        ).pack(side="left", padx=3)

        self.party_tree = self.make_tree(
            f,
            ("id", "name", "gstin", "phone", "opening"),
            ("ID", "Party Name", "GSTIN", "Contact", "Opening Balance"),
            {
                "id": 60,
                "name": 250,
                "gstin": 170,
                "phone": 140,
                "opening": 170
            }
        )

        self.party_tree.bind(
            "<<TreeviewSelect>>", self.select_party
        )

    def save_party(self):

        v = {k: x.get().strip() for k, x in self.party_vars.items()}

        if not v["name"]:
            return messagebox.showerror(
                "Required", "Party name zaroori hai."
            )

        try:

            DB.run("""
                INSERT INTO parties(name,gstin,phone,address,opening)
                VALUES(?,?,?,?,?)
            """, (
                v["name"],
                v["gstin"],
                v["phone"],
                v["address"],
                float(dec(v["opening"]))
            ))

            self.clear_party()
            self.refresh_all()

            messagebox.showinfo("Saved", "Party save ho gayi.")

        except sqlite3.IntegrityError:
            messagebox.showerror(
                "Duplicate", "Party already exists."
            )

    def update_party(self):

        if not self.selected_party:
            return messagebox.showwarning(
                "Select", "Party select karein."
            )

        v = {k: x.get().strip() for k, x in self.party_vars.items()}

        try:

            DB.run("""
                UPDATE parties
                SET name=?,gstin=?,phone=?,address=?,opening=?
                WHERE id=?
            """, (
                v["name"],
                v["gstin"],
                v["phone"],
                v["address"],
                float(dec(v["opening"])),
                self.selected_party
            ))

            self.refresh_all()
            messagebox.showinfo("Updated", "Party update ho gayi.")

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def select_party(self, _=None):

        sel = self.party_tree.selection()

        if not sel:
            return

        self.selected_party = int(sel[0])

        p = DB.all(
            "SELECT * FROM parties WHERE id=?",
            (self.selected_party,)
        )[0]

        for key in self.party_vars:
            self.party_vars[key].set(
                str(p[key] or "")
            )

    def clear_party(self):

        self.selected_party = None

        for key, var in self.party_vars.items():
            var.set("0" if key == "opening" else "")

    # ---------------- PARTY LEDGER ----------------

    def ledger_ui(self):

        f = self.tabs["Party Ledger"]

        self.section_title(
            f,
            "Party Ledger",
            "Complete bill and payment transaction history"
        )

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=8)

        tk.Label(
            bar,
            text="Select Party:",
            bg=BG
        ).pack(side="left")

        self.ledger_party = tk.StringVar()

        self.ledger_combo = ttk.Combobox(
            bar,
            textvariable=self.ledger_party,
            state="readonly",
            width=32
        )

        self.ledger_combo.pack(side="left", padx=7)

        self.button(
            bar, "View Ledger", self.show_ledger
        ).pack(side="left", padx=3)

        self.button(
            bar, "Export Ledger", self.export_ledger
        ).pack(side="left", padx=3)

        self.ledger_summary = tk.StringVar(
            value="Select party to view ledger."
        )

        tk.Label(
            f,
            textvariable=self.ledger_summary,
            bg=BG,
            fg=BLUE,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=10)

        self.ledger_tree = self.make_tree(
            f,
            ("date", "type", "reference", "bill", "debit", "credit", "balance"),
            ("Date", "Type", "Reference", "Bill No.",
             "Debit", "Credit", "Balance"),
            {
                "date": 105,
                "type": 100,
                "reference": 140,
                "bill": 130,
                "debit": 140,
                "credit": 140,
                "balance": 150
            }
        )

    def show_ledger(self):

        name = self.ledger_party.get()

        if name not in self.party_map:
            return messagebox.showwarning(
                "Select Party", "Party select karein."
            )

        pid = self.party_map[name]

        p = DB.all(
            "SELECT opening FROM parties WHERE id=?", (pid,)
        )[0]

        events = []

        for b in DB.all(
            "SELECT * FROM bills WHERE party_id=?", (pid,)
        ):
            events.append((
                b["bill_date"], 0, "BILL",
                b["number"], b["number"],
                dec(b["amount"]), Decimal("0")
            ))

        for x in DB.all(
            "SELECT x.*,b.number bill FROM payments x "
            "LEFT JOIN bills b ON b.id=x.bill_id "
            "WHERE x.party_id=?", (pid,)
        ):
            events.append((
                x["pay_date"], 1, "PAYMENT",
                x["receipt"], x["bill"] or "On Account",
                Decimal("0"), dec(x["amount"])
            ))

        events.sort(key=lambda x: (x[0], x[1]))

        balance = dec(p["opening"])

        self.ledger_tree.delete(
            *self.ledger_tree.get_children()
        )

        for dt, _, typ, ref, bill, debit, credit in events:

            balance += debit - credit

            self.ledger_tree.insert(
                "", "end",
                values=(
                    dt, typ, ref, bill,
                    rs(debit), rs(credit), rs(balance)
                )
            )

        self.ledger_summary.set(
            f"{name}  |  Closing Outstanding: {rs(balance)}"
        )

    def dashboard_ledger(self, _=None):

        sel = self.dashboard_tree.selection()

        if not sel:
            return

        p = DB.all(
            "SELECT name FROM parties WHERE id=?",
            (int(sel[0]),)
        )[0]

        self.ledger_party.set(p["name"])
        self.nb.select(self.tabs["Party Ledger"])
        self.show_ledger()

    # ---------------- REFRESH ----------------

    def refresh_all(self):

        parties = DB.all(
            "SELECT * FROM parties ORDER BY name"
        )

        self.party_map = {
            p["name"]: p["id"] for p in parties
        }

        names = list(self.party_map)

        for widget in [
            getattr(self, "bill_party", None),
            getattr(self, "pay_party", None),
            getattr(self, "ledger_combo", None)
        ]:
            if widget:
                widget["values"] = names

        self.refresh_party_tree()
        self.refresh_bills()
        self.refresh_payments()
        self.refresh_dashboard()

    def refresh_party_tree(self):

        self.party_tree.delete(
            *self.party_tree.get_children()
        )

        for p in DB.all("SELECT * FROM parties ORDER BY name"):

            self.party_tree.insert(
                "", "end",
                iid=str(p["id"]),
                values=(
                    p["id"],
                    p["name"],
                    p["gstin"],
                    p["phone"],
                    rs(p["opening"])
                )
            )

    def refresh_bills(self):

        if not hasattr(self, "bill_tree"):
            return

        self.bill_tree.delete(
            *self.bill_tree.get_children()
        )

        search = self.bill_search.get().lower().strip()
        selected_status = self.bill_filter.get()

        rows = DB.all("""
            SELECT b.*,p.name party
            FROM bills b
            JOIN parties p ON p.id=b.party_id
            ORDER BY b.bill_date DESC,b.id DESC
        """)

        for b in rows:

            paid = get_paid(b["id"])
            status, balance = get_status(b, paid)

            search_text = (
                b["number"] + " " + b["party"] + " " +
                b["tanker"] + " " + b["route"]
            ).lower()

            if search and search not in search_text:
                continue

            if selected_status != "ALL" and selected_status != status:
                continue

            self.bill_tree.insert(
                "", "end",
                iid=str(b["id"]),
                values=(
                    b["number"],
                    b["bill_date"],
                    b["party"],
                    b["tanker"],
                    rs(b["amount"]),
                    rs(paid),
                    rs(balance),
                    b["due_date"],
                    status,
                    "YES" if b["pdf_path"] else "NO"
                )
            )

    def refresh_payments(self):

        self.payment_tree.delete(
            *self.payment_tree.get_children()
        )

        rows = DB.all("""
            SELECT x.*,p.name party,b.number bill
            FROM payments x
            JOIN parties p ON p.id=x.party_id
            LEFT JOIN bills b ON b.id=x.bill_id
            ORDER BY x.id DESC
        """)

        for p in rows:

            self.payment_tree.insert(
                "", "end",
                values=(
                    p["receipt"],
                    p["pay_date"],
                    p["party"],
                    p["bill"] or "On Account",
                    rs(p["amount"]),
                    p["mode"],
                    p["reference"]
                )
            )

    def refresh_dashboard(self):

        bills = DB.all("SELECT * FROM bills")

        total_billed = sum(
            (dec(x["amount"]) for x in bills),
            Decimal("0")
        )

        total_paid = sum(
            (dec(x["amount"]) for x in DB.all(
                "SELECT amount FROM payments"
            )),
            Decimal("0")
        )

        outstanding = Decimal("0")
        overdue = Decimal("0")

        for b in bills:

            _, balance = get_status(b)

            outstanding += balance

            if (
                balance > 0
                and b["due_date"]
                and b["due_date"] < date.today().isoformat()
            ):
                overdue += balance

        self.kpis["bills"].set(str(len(bills)))
        self.kpis["billed"].set(rs(total_billed))
        self.kpis["paid"].set(rs(total_paid))
        self.kpis["due"].set(rs(outstanding))
        self.kpis["overdue"].set(rs(overdue))

        self.dashboard_tree.delete(
            *self.dashboard_tree.get_children()
        )

        for p in DB.all("SELECT * FROM parties ORDER BY name"):

            pbills = DB.all(
                "SELECT * FROM bills WHERE party_id=?",
                (p["id"],)
            )

            billed = sum(
                (dec(b["amount"]) for b in pbills),
                Decimal("0")
            )

            received = sum(
                (dec(x["amount"]) for x in DB.all(
                    "SELECT amount FROM payments WHERE party_id=?",
                    (p["id"],)
                )),
                Decimal("0")
            )

            due = sum(
                (get_status(b)[1] for b in pbills),
                Decimal("0")
            ) + dec(p["opening"])

            status = (
                "NO BILL" if not pbills and due <= 0
                else "ALL PAID" if due <= 0
                else "PAYMENT DUE"
            )

            self.dashboard_tree.insert(
                "", "end",
                iid=str(p["id"]),
                values=(
                    p["name"],
                    len(pbills),
                    rs(billed),
                    rs(received),
                    rs(due),
                    status
                )
            )

    # ---------------- REPORTS ----------------

    def report_ui(self):

        f = self.tabs["Reports & Backup"]

        self.section_title(
            f,
            "Reports & Backup",
            "Export billing records and protect your application data"
        )

        box = tk.LabelFrame(
            f,
            text="  Export Reports  ",
            bg=BG,
            fg=NAVY,
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=15
        )

        box.pack(fill="x", pady=10)

        for title, fn in [
            ("Bills CSV", self.export_bills),
            ("Payments CSV", self.export_payments),
            ("Outstanding CSV", self.export_due),
            ("Party Summary CSV", self.export_party_summary)
        ]:
            self.button(box, title, fn).pack(
                side="left", padx=5
            )

        backupbox = tk.LabelFrame(
            f,
            text="  Database & PDF Files  ",
            bg=BG,
            fg=NAVY,
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=15
        )

        backupbox.pack(fill="x", pady=10)

        self.button(
            backupbox, "Backup Database", self.backup, GREEN
        ).pack(side="left", padx=5)

        self.button(
            backupbox,
            "Open PDF Folder",
            lambda: self.open_file(PDF_DIR)
        ).pack(side="left", padx=5)

        self.button(
            backupbox,
            "Open Data Folder",
            lambda: self.open_file(os.path.dirname(DB_PATH))
        ).pack(side="left", padx=5)

        tk.Label(
            f,
            text="Important: Database aur Bill_PDFs folder ka backup regular rakhein.",
            bg=BG,
            fg=ORANGE,
            font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=15)

    def export_csv(self, filename, headers, rows):

        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile=filename,
            filetypes=[("CSV Files", "*.csv")]
        )

        if not path:
            return

        with open(
            path, "w", newline="", encoding="utf-8-sig"
        ) as f:

            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)

        messagebox.showinfo(
            "Export Complete",
            f"Report saved:\n{path}"
        )

    def export_bills(self):

        rows = []

        for b in DB.all("""
            SELECT b.*,p.name party
            FROM bills b JOIN parties p ON p.id=b.party_id
        """):

            paid = get_paid(b["id"])
            status, balance = get_status(b, paid)

            rows.append([
                b["number"], b["bill_date"], b["party"],
                b["tanker"], b["route"], b["amount"],
                float(paid), float(balance),
                b["due_date"], status, b["pdf_path"]
            ])

        self.export_csv(
            "Bill_Register.csv",
            ["Bill No", "Date", "Party", "Tanker", "Route",
             "Amount", "Paid", "Balance", "Due Date", "Status", "PDF"],
            rows
        )

    def export_payments(self):

        rows = DB.all("""
            SELECT x.*,p.name party,b.number bill
            FROM payments x
            JOIN parties p ON p.id=x.party_id
            LEFT JOIN bills b ON b.id=x.bill_id
        """)

        self.export_csv(
            "Payment_Register.csv",
            ["Receipt", "Date", "Party", "Bill", "Amount", "Mode", "Reference"],
            [[x["receipt"], x["pay_date"], x["party"],
              x["bill"] or "On Account", x["amount"],
              x["mode"], x["reference"]] for x in rows]
        )

    def export_due(self):

        rows = []

        for b in DB.all("""
            SELECT b.*,p.name party
            FROM bills b JOIN parties p ON p.id=b.party_id
        """):

            paid = get_paid(b["id"])
            status, balance = get_status(b, paid)

            if balance > 0:
                rows.append([
                    b["number"], b["bill_date"], b["party"],
                    b["amount"], float(paid), float(balance),
                    b["due_date"], status
                ])

        self.export_csv(
            "Outstanding_Report.csv",
            ["Bill No", "Date", "Party", "Bill Amount",
             "Paid", "Outstanding", "Due Date", "Status"],
            rows
        )

    def export_party_summary(self):

        rows = []

        for p in DB.all("SELECT * FROM parties"):

            bills = DB.all(
                "SELECT * FROM bills WHERE party_id=?",
                (p["id"],)
            )

            billed = sum(
                (dec(b["amount"]) for b in bills),
                Decimal("0")
            )

            paid = sum(
                (dec(x["amount"]) for x in DB.all(
                    "SELECT amount FROM payments WHERE party_id=?",
                    (p["id"],)
                )),
                Decimal("0")
            )

            due = sum(
                (get_status(b)[1] for b in bills),
                Decimal("0")
            ) + dec(p["opening"])

            rows.append([
                p["name"], len(bills),
                float(billed), float(paid), float(due)
            ])

        self.export_csv(
            "Party_Summary.csv",
            ["Party", "Bills", "Billed", "Received", "Outstanding"],
            rows
        )

    def export_ledger(self):

        rows = [
            self.ledger_tree.item(x, "values")
            for x in self.ledger_tree.get_children()
        ]

        if not rows:
            return messagebox.showwarning(
                "No Data", "Pehle ledger display karein."
            )

        self.export_csv(
            "Party_Ledger.csv",
            ["Date", "Type", "Reference", "Bill",
             "Debit", "Credit", "Balance"],
            rows
        )

    def backup(self):

        path = filedialog.asksaveasfilename(
            defaultextension=".db",
            initialfile="TransportTrackerBackup.db",
            filetypes=[("SQLite Database", "*.db")]
        )

        if path:
            shutil.copy2(DB_PATH, path)
            messagebox.showinfo(
                "Backup Complete",
                f"Database backup saved:\n{path}"
            )

    def open_file(self, path):

        try:

            if platform.system() == "Windows":
                os.startfile(path)

            elif platform.system() == "Darwin":
                subprocess.Popen(["open", path])

            else:
                subprocess.Popen(["xdg-open", path])

        except Exception as e:
            messagebox.showerror("Open Error", str(e))


# ---------------- RUN ----------------

if __name__ == "__main__":
    App().mainloop()
