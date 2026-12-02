"""PokeVault - scan Pokemon cards with your webcam and build a library sorted by element.

Free stack: PySide6 + OpenCV + RapidOCR + SQLite + the pokemontcg.io API (no key needed).

Usage:
    pip install -r requirements.txt
    python app.py

Optional environment variables:
    POKEMONTCG_API_KEY   raises the pokemontcg.io rate limit (not required)
"""
import os, re, sys, json, sqlite3, urllib.parse, urllib.request
from pathlib import Path
import cv2
from PySide6.QtCore import Qt, QTimer, QThread, Signal, QSize
from PySide6.QtGui import QImage, QPixmap, QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QTabWidget, QLabel, QPushButton,
                               QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QListWidget,
                               QListWidgetItem, QListView, QFrame)

CAM_INDEX = 0
HOME = Path.home() / ".pokevault"
IMG = HOME / "images"
IMG.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("POKEMONTCG_API_KEY", "")  # optional, raises rate limits

TYPES = {"Fire": "#F08030", "Water": "#4F9DF7", "Grass": "#5DBE5A", "Lightning": "#F8C830",
         "Psychic": "#F85888", "Fighting": "#C03028", "Darkness": "#6A5A8C", "Metal": "#9AA0B8",
         "Dragon": "#7B4CF8", "Fairy": "#EE99AC", "Colorless": "#B0B09A",
         "Trainer": "#2FB5A8", "Energy": "#8A8FA3"}

QSS = """
* { font-family: 'Trebuchet MS','Segoe UI',sans-serif; color: #EEF1FF; font-size: 14px; }
QMainWindow, QWidget#root { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0E1230, stop:1 #251046); }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #1B2050; padding: 10px 28px; margin-right: 6px; border-radius: 14px;
  font-weight: bold; font-size: 15px; }
QTabBar::tab:selected { background: #FFCB05; color: #14183A; }
QFrame#panel { background: rgba(255,255,255,0.06); border: 2px solid #3B4398; border-radius: 18px; }
QLabel#title { font-size: 26px; font-weight: 900; color: #FFCB05; }
QLabel#cam { background: #070A1E; border: 3px solid #FFCB05; border-radius: 16px; }
QLabel#name { font-size: 22px; font-weight: bold; }
QLabel#muted { color: #A9B0E0; }
QPushButton { background: #2A3190; border: 2px solid #4452C8; border-radius: 12px; padding: 9px 18px; font-weight: bold; }
QPushButton:hover { background: #3943B5; }
QPushButton#primary { background: #E3350D; border: 2px solid #FF6A47; font-size: 16px; padding: 12px 24px; }
QPushButton#primary:hover { background: #FF4A22; }
QPushButton#chip { border-radius: 15px; padding: 6px 14px; }
QPushButton#chip:checked { border: 3px solid white; }
QLineEdit, QComboBox { background: #12163C; border: 2px solid #3B4398; border-radius: 10px; padding: 8px; }
QListWidget { background: transparent; border: none; outline: none; }
QListWidget::item { background: rgba(255,255,255,0.05); border: 2px solid transparent; border-radius: 12px; padding: 6px; }
QListWidget::item:selected { background: rgba(255,203,5,0.18); border: 2px solid #FFCB05; }
"""


# ---------- data layer ----------
def api(query):
    url = "https://api.pokemontcg.io/v2/cards?pageSize=8&q=" + urllib.parse.quote(query)
    headers = {"User-Agent": "PokeVault/1.0"}
    if API_KEY:
        headers["X-Api-Key"] = API_KEY
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=25) as r:
        return json.load(r)["data"]


def fetch_image(card):
    path = IMG / f"{card['id']}.png"
    if not path.exists():
        req = urllib.request.Request(card["images"]["small"], headers={"User-Agent": "PokeVault/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            path.write_bytes(r.read())
    return str(path)


def market_price(card):
    for v in ((card.get("tcgplayer") or {}).get("prices") or {}).values():
        if v.get("market"):
            return v["market"]
    return None


def simplify(card):
    return dict(id=card["id"], name=card["name"],
                element=(card.get("types") or [card.get("supertype", "Colorless")])[0],
                set_name=card["set"]["name"], number=card["number"], rarity=card.get("rarity", "-"),
                price=market_price(card), img=fetch_image(card))


_ocr = None


def read_text(img):
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    result, _ = _ocr(img)
    return result or []


def identify(frame):
    """OCR the card, then look it up by name + collector number."""
    h = frame.shape[0]
    number, names = None, []
    for box, text, _score in read_text(frame):
        top = min(p[1] for p in box)
        height = max(p[1] for p in box) - top
        m = re.search(r"(\d{1,3})\s*/\s*\d{2,3}", text)
        if m and top > h * 0.6:
            number = m.group(1).lstrip("0") or "0"
        elif top < h * 0.25:
            clean = re.sub(r"^(Basic|Stage ?[12]|BASIC)\s+", "", text).strip()
            clean = re.sub(r"[^A-Za-z' .:\-]", "", clean).strip()
            if len(clean) >= 3 and not re.fullmatch(r"(HP|Basic)\s*", clean):
                names.append((height, clean))
    names = [n for _, n in sorted(names, reverse=True)][:3]
    for name in names:
        q = f'name:"{name}"' + (f" number:{number}" if number else "")
        data = api(q)
        if data:
            return [simplify(c) for c in data]
    raise RuntimeError("No match. Hold the card flat inside the frame with less glare, or search by name.")


def search_name(text):
    data = api(f'name:"{text.strip()}*"')
    if not data:
        raise RuntimeError(f"Nothing found for '{text}'.")
    return [simplify(c) for c in data]


class Job(QThread):
    ok, err = Signal(object), Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.ok.emit(self.fn())
        except Exception as e:
            self.err.emit(str(e))


# ---------- UI ----------
def panel():
    f = QFrame()
    f.setObjectName("panel")
    return f


def chip_style(color):
    return f"QPushButton#chip {{ background: {color}; border: 2px solid transparent; color: #101428; }}"


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PokeVault")
        self.resize(1180, 760)
        self.db = sqlite3.connect(HOME / "library.db")
        self.db.execute("""CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, name TEXT, element TEXT,
            set_name TEXT, number TEXT, rarity TEXT, price REAL, img TEXT, qty INTEGER DEFAULT 1)""")
        self.matches, self.frame, self.filter, self.job = [], None, None, None

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(24, 18, 24, 18)
        title = QLabel("PokeVault")
        title.setObjectName("title")
        tabs = QTabWidget()
        tabs.addTab(self.build_scanner(), "Scanner")
        tabs.addTab(self.build_library(), "Library")
        tabs.currentChanged.connect(lambda i: self.refresh() if i == 1 else None)
        lay.addWidget(title)
        lay.addWidget(tabs)

        self.cap = cv2.VideoCapture(CAM_INDEX)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)
        QShortcut(QKeySequence("Space"), self, self.scan)
        self.refresh()

    # scanner tab
    def build_scanner(self):
        w = QWidget()
        row = QHBoxLayout(w)
        row.setSpacing(18)
        left = QVBoxLayout()
        self.cam = QLabel("Starting camera...")
        self.cam.setObjectName("cam")
        self.cam.setMinimumSize(640, 480)
        self.cam.setAlignment(Qt.AlignCenter)
        scan = QPushButton("Scan card  (Space)")
        scan.setObjectName("primary")
        scan.clicked.connect(self.scan)
        left.addWidget(self.cam, 1)
        left.addWidget(scan)
        row.addLayout(left, 3)

        side = panel()
        s = QVBoxLayout(side)
        s.setContentsMargins(18, 18, 18, 18)
        sr = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Or type a card name...")
        self.q.returnPressed.connect(self.search)
        go = QPushButton("Search")
        go.clicked.connect(self.search)
        sr.addWidget(self.q)
        sr.addWidget(go)
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self.show_match)
        self.art = QLabel()
        self.art.setAlignment(Qt.AlignCenter)
        self.art.setMinimumHeight(330)
        self.cname = QLabel("Hold a card inside the frame")
        self.cname.setObjectName("name")
        self.cname.setWordWrap(True)
        self.celement = QLabel()
        self.cmeta = QLabel()
        self.cmeta.setObjectName("muted")
        self.add = QPushButton("Add to library")
        self.add.setObjectName("primary")
        self.add.clicked.connect(self.add_card)
        self.add.setEnabled(False)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        for x in (self.combo, self.art, self.cname, self.celement, self.cmeta, self.add, self.status):
            s.addWidget(x)
        s.insertLayout(0, sr)
        s.addStretch()
        row.addWidget(side, 2)
        return w

    def tick(self):
        ok, frame = self.cap.read()
        if not ok:
            return
        self.frame = frame
        h, w = frame.shape[:2]
        ch = int(h * 0.92)
        cw = int(ch * 63 / 88)
        x0, y0 = (w - cw) // 2, (h - ch) // 2
        self.crop = frame[y0:y0 + ch, x0:x0 + cw].copy()
        view = frame.copy()
        cv2.rectangle(view, (x0, y0), (x0 + cw, y0 + ch), (5, 203, 255), 3)
        rgb = cv2.cvtColor(view, cv2.COLOR_BGR2RGB)
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888)
        self.cam.setPixmap(QPixmap.fromImage(img).scaled(self.cam.size() - QSize(8, 8), Qt.KeepAspectRatio,
                                                         Qt.SmoothTransformation))

    def run_job(self, fn, msg):
        if self.job and self.job.isRunning():
            return
        self.status.setText(msg)
        self.job = Job(fn)
        self.job.ok.connect(self.got_matches)
        self.job.err.connect(lambda e: self.status.setText(e))
        self.job.start()

    def scan(self):
        if self.frame is None:
            return
        crop = cv2.resize(self.crop, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
        self.run_job(lambda: identify(crop), "Reading card...")

    def search(self):
        if self.q.text().strip():
            t = self.q.text()
            self.run_job(lambda: search_name(t), "Searching...")

    def got_matches(self, cards):
        self.matches = cards
        self.combo.blockSignals(True)
        self.combo.clear()
        for c in cards:
            self.combo.addItem(f"{c['name']}  -  {c['set_name']} #{c['number']}")
        self.combo.blockSignals(False)
        self.status.setText(f"{len(cards)} match(es). Pick the right print, then add it.")
        self.show_match(0)

    def show_match(self, i):
        if not (0 <= i < len(self.matches)):
            return
        c = self.matches[i]
        self.art.setPixmap(QPixmap(c["img"]).scaledToHeight(330, Qt.SmoothTransformation))
        self.cname.setText(c["name"])
        self.celement.setText(c["element"])
        self.celement.setStyleSheet(f"background:{TYPES.get(c['element'], '#888')}; color:#101428; "
                                    "font-weight:bold; border-radius:12px; padding:4px 14px;")
        self.celement.setMaximumWidth(150)
        p = f"  |  ${c['price']:.2f}" if c["price"] else ""
        self.cmeta.setText(f"{c['set_name']} #{c['number']}  |  {c['rarity']}{p}")
        self.add.setEnabled(True)

    def add_card(self):
        c = self.matches[self.combo.currentIndex()]
        self.db.execute("""INSERT INTO cards(id,name,element,set_name,number,rarity,price,img)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET qty = qty + 1""",
                        (c["id"], c["name"], c["element"], c["set_name"], c["number"], c["rarity"], c["price"], c["img"]))
        self.db.commit()
        self.status.setText(f"Added {c['name']} to your library.")

    # library tab
    def build_library(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.chips = QHBoxLayout()
        v.addLayout(self.chips)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(QSize(150, 210))
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setSpacing(10)
        self.grid.setWordWrap(True)
        v.addWidget(self.grid)
        foot = QHBoxLayout()
        self.total = QLabel()
        self.total.setObjectName("muted")
        rm = QPushButton("Remove one")
        rm.clicked.connect(self.remove)
        foot.addWidget(self.total)
        foot.addStretch()
        foot.addWidget(rm)
        v.addLayout(foot)
        return w

    def refresh(self):
        counts = dict(self.db.execute("SELECT element, SUM(qty) FROM cards GROUP BY element"))
        while self.chips.count():
            self.chips.takeAt(0).widget().deleteLater()
        for name in [None] + [t for t in TYPES if t in counts]:
            n = sum(counts.values()) if name is None else counts[name]
            b = QPushButton(f"{name or 'All'}  {n}")
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(name == self.filter)
            b.setStyleSheet(chip_style(TYPES.get(name, "#FFCB05")))
            b.clicked.connect(lambda _=False, t=name: self.set_filter(t))
            self.chips.addWidget(b)
        self.chips.addStretch()
        sql = "SELECT id,name,element,qty,img,price FROM cards"
        args = ()
        if self.filter:
            sql += " WHERE element=?"
            args = (self.filter,)
        self.grid.clear()
        value = 0
        for cid, name, el, qty, img, price in self.db.execute(sql + " ORDER BY element, name", args):
            it = QListWidgetItem(QIcon(img), f"{name}  x{qty}")
            it.setData(Qt.UserRole, cid)
            it.setSizeHint(QSize(170, 260))
            self.grid.addItem(it)
            value += (price or 0) * qty
        if not self.grid.count():
            self.total.setText("Nothing here yet. Scan a card to start your collection.")
        else:
            self.total.setText(f"{sum(counts.values())} cards  |  est. value ${value:,.2f}")

    def set_filter(self, t):
        self.filter = t
        self.refresh()

    def remove(self):
        it = self.grid.currentItem()
        if it:
            cid = it.data(Qt.UserRole)
            self.db.execute("UPDATE cards SET qty = qty - 1 WHERE id=?", (cid,))
            self.db.execute("DELETE FROM cards WHERE qty <= 0")
            self.db.commit()
            self.refresh()

    def closeEvent(self, e):
        self.cap.release()
        super().closeEvent(e)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    win = App()
    win.show()
    sys.exit(app.exec())