"""Evidence-backed views of native strace records and observed process states."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QLineEdit,QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView
from app.trace_analysis import parse_trace,summarize,lifecycle_observations,CATEGORY_ORDER

def label(text,style="muted"):
    w=QLabel(text);w.setObjectName(style);w.setWordWrap(True);w.setTextFormat(Qt.TextFormat.PlainText);return w

def table(headers):
    t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.verticalHeader().hide()
    t.setShowGrid(False);t.setAlternatingRowColors(True);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);t.verticalHeader().setDefaultSectionSize(30);return t

def fill(t,rows):
    t.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,value in enumerate(row):t.setItem(i,j,QTableWidgetItem(str(value)))

class TracePage(QWidget):
    def __init__(self):
        super().__init__();self.rows=[]
        l=QVBoxLayout(self);l.setContentsMargins(8,8,8,8);l.setSpacing(8)
        self.info=label("Run a native experiment to analyze its kernel trace.","section");l.addWidget(self.info)
        tabs=QTabWidget()
        self.categories=table(["Category","Call records","Errno returns","Timed records","Sum ms","Median ms","Max ms"])
        tabs.addTab(self.categories,"Categories")
        timeline=QWidget();tl=QVBoxLayout(timeline);tl.setContentsMargins(6,6,6,6)
        row=QHBoxLayout()
        self.filter=QComboBox();self.filter.addItems(["All categories",*CATEGORY_ORDER]);self.filter.currentIndexChanged.connect(self.refresh_timeline)
        self.search=QLineEdit();self.search.setPlaceholderText("Filter syscall, PID or result");self.search.textChanged.connect(self.refresh_timeline)
        row.addWidget(self.filter);row.addWidget(self.search,1);tl.addLayout(row)
        self.timeline=table(["Start (relative ms)","Task ID","Category","Syscall","Duration ms","Result","Evidence"])
        self.timeline.horizontalHeader().setSectionResizeMode(5,QHeaderView.ResizeMode.Stretch)
        tl.addWidget(self.timeline,1);tabs.addTab(timeline,"Trace timeline")
        lifecycle=QWidget();ll=QVBoxLayout(lifecycle);ll.setContentsMargins(6,6,6,6);ll.addWidget(label("Process creation, exec, wait and exit evidence","section"))
        self.lifecycle=table(["Relative ms","Task ID","Observed event","Evidence"]);ll.addWidget(self.lifecycle,1)
        ll.addWidget(label("Native lifecycle state observations (available with Controlled process lifecycle)","section"))
        self.state=table(["Child PID","/proc state","Verified observation"]);ll.addWidget(self.state,1)
        tabs.addTab(lifecycle,"Process lifecycle")
        l.addWidget(tabs,1)
        l.addWidget(label("Durations are strace-reported elapsed times, may overlap across threads, and are not kernel CPU time. Errno returns can be expected probes. A missing start is labelled, not invented."))
    def set_data(self,output,trace):
        parsed=parse_trace(trace);self.rows=parsed["calls"]
        tasks={r["pid"] for r in self.rows if r["pid"]!="?"}
        errors=sum(bool(r["errno"]) for r in self.rows)
        if self.rows:
            self.info.setText(f'{len(self.rows)} call records · {len(tasks)} observed task IDs · {errors} errno returns · {parsed["pending"]} unresolved starts · {parsed["orphaned"]} unmatched records')
        elif output:self.info.setText("No parsed kernel records. Native observations remain visible if available.")
        else:self.info.setText("Run a native experiment to analyze its kernel trace.")
        fmt=lambda x:"—" if x is None else f"{x:.3f}"
        fill(self.categories,[(r["name"],r["calls"],r["errors"],r["timed"],fmt(r["total_ms"]) if r["timed"] else "—",fmt(r["median_ms"]),fmt(r["max_ms"])) for r in summarize(self.rows,"category")])
        fill(self.lifecycle,[(f'{x["t_ms"]:.3f}',x["pid"],x["event"],x["detail"]) for x in parsed["lifecycle"]])
        fill(self.state,lifecycle_observations(output))
        self.refresh_timeline()
    def refresh_timeline(self,*args):
        if not hasattr(self,"timeline"):return
        q=self.search.text().casefold();cat=self.filter.currentText()
        rows=[r for r in self.rows if (cat=="All categories" or r["category"]==cat) and q in f'{r["name"]} {r["pid"]} {r["result"]}'.casefold()]
        fill(self.timeline,[(f'{r["t_ms"]:.3f}' if not r["missing_start"] else "—",r["pid"],r["category"],r["name"],"—" if r["duration_ms"] is None else f'{r["duration_ms"]:.3f}',r["result"],
                              "Start missing" if r["missing_start"] else "Paired resume" if r["paired"] else "Trace record") for r in rows])
