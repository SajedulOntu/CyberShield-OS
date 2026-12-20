from __future__ import annotations
import statistics
from collections import deque
from datetime import datetime
from PyQt6.QtCore import Qt, QRectF, QPointF, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QPainterPath, QLinearGradient
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QGridLayout, QStackedWidget, QButtonGroup, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QLineEdit, QPlainTextEdit, QComboBox,
    QSpinBox, QTabWidget, QProgressBar, QMessageBox, QSizePolicy, QScrollArea, QFileDialog,
)
from app.monitor import Monitor
from app.ui_icons import glyph, icon
from app.cloud_page import CloudPage
from app.research_page import ResearchPage
from app.trace_page import TracePage
from app.trace_analysis import parse_trace, summarize
from app.research import stats
from app.algorithms import trace_stats
from app.expanded_pages import MemoryPage, DeadlockPage, CollectorPage
from app.core import run_lab, benchmark_results, schedule, log_event, recent_events, save_benchmark, export_json, BENCH_CONFIG, trace_comparison, DEMOS

ACCENTS = ["#58c7f0", "#42d8b0", "#b5a1fa", "#edba6b"]


def label(text, style="muted"):
    w = QLabel(text); w.setObjectName(style); w.setTextFormat(Qt.TextFormat.PlainText)
    if style == "subtitle": w.setWordWrap(True)
    return w


def card():
    f = QFrame(); f.setObjectName("panel")
    lay = QVBoxLayout(f); lay.setContentsMargins(16,14,16,14); lay.setSpacing(9)
    return f, lay


def table(headers):
    t = QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide(); t.setShowGrid(False); t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().setDefaultSectionSize(32)
    t.horizontalHeader().setMinimumSectionSize(58)
    return t


def fill_table(t, rows):
    t.setUpdatesEnabled(False)
    try:
        t.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                item=QTableWidgetItem(str(value))
                if c>0:
                    try: float(value); item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    except (TypeError, ValueError): pass
                t.setItem(r,c,item)
    finally:
        t.setUpdatesEnabled(True)


def page():
    w=QWidget(); w.setObjectName("workspace")
    l=QVBoxLayout(w); l.setContentsMargins(0,0,0,0); l.setSpacing(14)
    return w,l


def divider():
    f=QFrame();f.setObjectName("line");return f


class Spark(QWidget):
    def __init__(self, color, minimum=42, axes=False):
        super().__init__(); self.color=color; self.data=[]; self.axes=axes
        self.setMinimumHeight(minimum)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)

    def update_values(self, data):
        self.data=list(data); self.update()

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h=self.width(),self.height()
        left=49 if self.axes else 2; right=w-8 if self.axes else w-2
        top=12 if self.axes else 2; bottom=h-24 if self.axes else h-2
        if right<=left+8 or bottom<=top+8:return
        p.setFont(QFont("Segoe UI",9))
        for f in ((0,.25,.5,.75,1) if self.axes else (.25,.5,.75)):
            y=bottom-(bottom-top)*f
            p.setPen(QPen(QColor("#2c4051"),.8))
            p.drawLine(QPointF(left,y),QPointF(right,y))
            if self.axes:
                p.setPen(QColor("#8da4b8"));p.drawText(QRectF(0,y-8,left-7,16),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,f"{int(f*100)}%")
        if self.axes:
            p.setPen(QColor("#8da4b8"))
            p.drawText(QRectF(left,bottom+4,100,17),Qt.AlignmentFlag.AlignLeft,"Older samples")
            p.drawText(QRectF(right-100,bottom+4,100,17),Qt.AlignmentFlag.AlignRight,"Latest")
        if len(self.data)<2:
            if self.axes:
                p.setPen(QColor("#8fa5bb"));p.drawText(QRectF(left,top,right-left,bottom-top),Qt.AlignmentFlag.AlignCenter,"Collecting samples…")
            return
        path=QPainterPath()
        # Latest sample is always aligned to the right, including during warm-up.
        steps=max(59,len(self.data)-1) if self.axes else len(self.data)-1
        for i,v in enumerate(self.data):
            x=right-(len(self.data)-1-i)*(right-left)/steps
            y=bottom-(bottom-top)*max(0,min(100,v))/100
            if i==0:path.moveTo(x,y)
            else:path.lineTo(x,y)
        start=right-(len(self.data)-1)*(right-left)/steps
        fill=QPainterPath(path);fill.lineTo(right,bottom);fill.lineTo(start,bottom);fill.closeSubpath()
        color=QColor(self.color); shade=QColor(color);shade.setAlpha(65)
        fade=QColor(color);fade.setAlpha(2)
        gradient=QLinearGradient(0,top,0,bottom);gradient.setColorAt(0,shade);gradient.setColorAt(1,fade)
        p.fillPath(fill,gradient);p.setPen(QPen(color,2));p.drawPath(path)
        if self.axes:
            p.setBrush(color);p.drawEllipse(QPointF(right,bottom-(bottom-top)*max(0,min(100,self.data[-1]))/100),3,3)


class Metric(QFrame):
    def __init__(self,name,color,icon_name):
        super().__init__(); self.setObjectName("metricPanel")
        l=QVBoxLayout(self); l.setContentsMargins(14,13,14,10);l.setSpacing(5)
        top=QHBoxLayout();title=label(name,"eyebrow");title.setWordWrap(True)
        mark=QLabel();mark.setPixmap(glyph(icon_name,color,21));top.addWidget(title,1);top.addWidget(mark)
        self.value=label("—","metricValue");self.detail=label("Waiting for sample");self.detail.setWordWrap(True)
        self.graph=Spark(color,34);self.graph.setMaximumHeight(48)
        l.addLayout(top);l.addWidget(self.value);l.addWidget(self.detail);l.addWidget(self.graph,1)

    def set_value(self,value,detail,history):
        self.value.setText(value);self.detail.setText(detail);self.graph.update_values(history)


class LabWorker(QThread):
    result=pyqtSignal(str,str)
    failed=pyqtSignal(str)
    def __init__(self,kind,mode):
        super().__init__(); self.kind=kind; self.mode=mode
    def run(self):
        try: self.result.emit(*run_lab(self.kind,self.mode))
        except Exception as e: self.failed.emit(str(e))


class Timeline(QWidget):
    def __init__(self):
        super().__init__(); self.segments=[]; self.setMinimumHeight(100)

    def set_segments(self,s):
        self.segments=s; self.update()

    def paintEvent(self,event):
        if not self.segments: return
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        total=self.segments[-1][2]; w=self.width()-24
        if total<=0 or w<=0: return
        ids=list(dict.fromkeys(a for a,_,_ in self.segments))
        for pid,a,b in self.segments:
            x=12+w*a/total; width=w*(b-a)/total
            color=QColor("#526174" if pid=="Idle" else ACCENTS[ids.index(pid)%4])
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
            p.drawRoundedRect(QRectF(x+1,14,max(1,width-2),44),4,4)
            if width>27:
                p.setPen(QColor("#091524"))
                p.drawText(QRectF(x,14,width,44),Qt.AlignmentFlag.AlignCenter,pid)
            if width>22:
                p.setPen(QColor("#a2b7cb")); p.drawText(QRectF(x-9,63,26,24),Qt.AlignmentFlag.AlignCenter,str(a))
        p.drawText(QRectF(self.width()-33,63,33,24),Qt.AlignmentFlag.AlignCenter,str(total))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CyberShield OS | System performance engineering")
        self.resize(1360,840); self.setMinimumSize(1040,690)
        self.history={k:deque(maxlen=60) for k in ("cpu","ram","disk","proc")}
        self.processes=[]; self.alerts=[]; self.worker=None; self.last={}; self.last_generation=-1; self.bench_record=None
        self.collector_page=CollectorPage()
        self.cloud_page=CloudPage()
        self.research_page=ResearchPage()
        self.research_page.can_run=lambda: not (self.worker or self.collector_page.worker or self.cloud_page.worker)
        self.collector_page.can_run=lambda: not (self.worker or self.research_page.worker or self.cloud_page.worker)
        self.cloud_page.can_run=lambda: not (self.worker or self.collector_page.worker or self.research_page.worker)
        self.stack=QStackedWidget(); self.buttons=[]; self.nav_group=QButtonGroup(self)
        self.nav_group.setExclusive(True)
        root=QWidget(); root.setObjectName("root"); main=QHBoxLayout(root)
        main.setContentsMargins(0,0,0,0); main.setSpacing(0)
        side=QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(236)
        sl=QVBoxLayout(side); sl.setContentsMargins(14,20,14,13); sl.setSpacing(9)
        brand=QHBoxLayout();brand.setSpacing(9)
        logo=QLabel();logo.setPixmap(glyph("shield","#43dac1",35));brand.addWidget(logo)
        bt=QVBoxLayout();bt.setSpacing(0);bt.addWidget(label("CyberShield","brand"));bt.addWidget(label("OS PERFORMANCE LAB","brandSub"))
        brand.addLayout(bt,1);sl.addLayout(brand);sl.addSpacing(5);sl.addWidget(divider())
        pages=[
            ("Overview","overview",self.make_dashboard()),
            ("Process explorer","process",self.make_processes()),
            ("System call analyzer","terminal",self.make_syscalls()),
            ("Optimization lab","optimize",self.make_bench()),
            ("I/O research lab","research",self.research_page),
            ("CPU scheduling","cpu",self.make_scheduler()),
            ("Memory management","memory",MemoryPage()),
            ("Deadlock safety","lock",DeadlockPage()),
            ("Collector profiling","activity",self.collector_page),
            ("Security events","events",self.make_events()),
            ("Cloud sync","cloud",self.cloud_page),
        ]
        self.titles=[t for t,_,_ in pages]
        self.groups=["Monitoring"]*2+["Engineering lab"]*7+["Observability"]*2
        self.nav_icons=[name for _,name,_ in pages]
        nav_scroll=QScrollArea();nav_scroll.setWidgetResizable(True);nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_scroll=nav_scroll
        nav=QWidget();nav.setObjectName("sidebarNav");nl=QVBoxLayout(nav);nl.setContentsMargins(0,0,0,0);nl.setSpacing(3)
        for i,(title,name,widget) in enumerate(pages):
            if i in (0,2,9):
                if i:nl.addSpacing(6)
                nl.addWidget(label(self.groups[i].upper(),"navGroup"))
            b=QPushButton("  "+title);b.setObjectName("nav");b.setCheckable(True);b.setIcon(icon(name));b.setIconSize(QSize(19,19));b.setToolTip(title)
            self.nav_group.addButton(b,i);b.clicked.connect(lambda _,ix=i:self.navigate(ix))
            self.buttons.append(b);nl.addWidget(b)
            scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            scroll.setWidget(widget);self.stack.addWidget(scroll)
        nl.addStretch();nav_scroll.setWidget(nav);sl.addWidget(nav_scroll,1)
        info=QFrame();info.setObjectName("sideInfo");il=QVBoxLayout(info);il.setContentsMargins(11,10,11,10);il.setSpacing(4)
        il.addWidget(label("HYBRID ENVIRONMENT","eyebrow"))
        il.addWidget(label("Windows host  /  Linux lab","footerStrong"))
        il.addWidget(label("WSL2 · Native C · Python","footer"))
        sl.addWidget(info);sl.addWidget(label("v0.5.2  ·  Local-first","footer"))
        main.addWidget(side)
        body=QWidget();body.setObjectName("workspace");bl=QVBoxLayout(body)
        bl.setContentsMargins(24,19,24,12);bl.setSpacing(12)
        top=QHBoxLayout();titles=QVBoxLayout();titles.setSpacing(3)
        self.breadcrumb=label("MONITORING","breadcrumb");self.heading=label("Overview","title")
        titles.addWidget(self.breadcrumb);titles.addWidget(self.heading);top.addLayout(titles,1)
        self.status=label("● INITIALIZING","offline");top.addWidget(self.status,0,Qt.AlignmentFlag.AlignVCenter);bl.addLayout(top)
        bl.addWidget(divider());bl.addWidget(self.stack,1);bl.addWidget(divider())
        foot=QHBoxLayout();self.footer=label("Waiting for first system sample","footer");self.footer.setWordWrap(True);foot.addWidget(self.footer,1)
        self.sample_tag=label("","footerStrong");foot.addWidget(self.sample_tag);bl.addLayout(foot)
        main.addWidget(body,1);self.setCentralWidget(root)
        self.navigate(0)
        self.monitor=Monitor();self.monitor.snapshot.connect(self.on_snapshot)
        self.monitor.error.connect(self.monitor_error)
        self.monitor.start()

    def navigate(self,i):
        self.stack.setCurrentIndex(i);self.heading.setText(self.titles[i]);self.breadcrumb.setText(self.groups[i].upper());self.buttons[i].setChecked(True)
        for j,b in enumerate(self.buttons):b.setIcon(icon(self.nav_icons[j],"#78e7d3" if i==j else "#9cb4c8"))
        self.nav_scroll.ensureWidgetVisible(self.buttons[i],0,4)
        if i==0 and self.last: self.refresh_top()
        if i==1: self.refresh_processes()
        if self.titles[i]=="Security events": self.refresh_events()
        if self.titles[i]=="Cloud sync": self.cloud_page.refresh_local(); self.cloud_page.refresh_controls()

    def make_dashboard(self):
        w,l=page();l.addWidget(label("Live host telemetry","subtitle"))
        grid=QGridLayout();grid.setSpacing(12);self.metrics={}
        for i,(key,name,g) in enumerate([("cpu","CPU UTILIZATION","cpu"),("ram","PHYSICAL MEMORY","memory"),("disk","CURRENT DRIVE","drive"),("proc","VISIBLE PROCESSES","process")]):
            m=Metric(name,ACCENTS[i],g);self.metrics[key]=m;grid.addWidget(m,0,i)
            grid.setColumnStretch(i,1)
        l.addLayout(grid)
        f,fl=card();hl=QHBoxLayout();hl.addWidget(label("CPU activity","section"));hl.addStretch()
        hl.addWidget(label("●  CPU  ·  Last 60 samples","muted"));fl.addLayout(hl)
        self.big_chart=Spark(ACCENTS[0],153,axes=True);fl.addWidget(self.big_chart,1);l.addWidget(f,3)
        lower=QHBoxLayout();lower.setSpacing(12)
        f2,fl2=card(); row=QHBoxLayout();row.addWidget(label("Top resource consumers","section"));row.addStretch()
        view=QPushButton("View processes  ›");view.setObjectName("linkButton");view.clicked.connect(lambda:self.navigate(1));row.addWidget(view);fl2.addLayout(row)
        self.top_table=table(["Process","PID","CPU %","RSS MiB","Threads"]);self.top_table.setMinimumHeight(156)
        self.top_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for j in (1,2,3,4):self.top_table.horizontalHeader().setSectionResizeMode(j,QHeaderView.ResizeMode.ResizeToContents)
        fl2.addWidget(self.top_table,1);lower.addWidget(f2,3)
        f3,fl3=card();fl3.addWidget(label("Resource utilization","section"));self.pressure={}
        for key,name in (("cpu","CPU capacity"),("ram","Memory in use"),("disk","Drive in use")):
            rr=QHBoxLayout();rr.addWidget(label(name));rr.addStretch();value=label("—","footerStrong");rr.addWidget(value);fl3.addLayout(rr)
            bar=QProgressBar();bar.setRange(0,1000);bar.setValue(0);bar.setTextVisible(False)
            if key=="ram":bar.setObjectName("memoryMeter")
            if key=="disk":bar.setObjectName("diskMeter")
            fl3.addWidget(bar);self.pressure[key]=(bar,value)
        fl3.addWidget(divider());self.collector_summary=label("Waiting for process snapshot");self.collector_summary.setWordWrap(True);fl3.addWidget(self.collector_summary)
        fl3.addStretch();lower.addWidget(f3,2);l.addLayout(lower,3)
        return w

    def set_monitor_status(self,text,style):
        self.status.setText(text)
        if self.status.objectName()!=style:
            self.status.setObjectName(style);self.status.style().unpolish(self.status);self.status.style().polish(self.status)

    def monitor_error(self,message):
        self.set_monitor_status("● MONITOR ERROR","warning");self.footer.setText("Monitor error: "+message)

    def refresh_top(self):
        top=sorted(self.processes,key=lambda x:x["cpu"] if x["cpu"] is not None else -1,reverse=True)[:6]
        fill_table(self.top_table,[(p["name"],p["pid"],self.fmt(p["cpu"]),self.fmt(p["rss"]),p["threads"] or "—") for p in top])

    def make_processes(self):
        w,l=page(); l.addWidget(label("Inspect process IDs, parent relationships and resource consumption. Read-only host monitoring.","subtitle"))
        line=QHBoxLayout(); self.search=QLineEdit(); self.search.setPlaceholderText("Filter by process name or PID")
        self.search.textChanged.connect(lambda _:self.refresh_processes())
        line.addWidget(self.search,1); self.sort_combo=QComboBox(); self.sort_combo.addItems(["CPU descending","Memory descending","PID ascending"])
        self.sort_combo.currentIndexChanged.connect(lambda _:self.refresh_processes()); line.addWidget(self.sort_combo)
        l.addLayout(line); self.proc_table=table(["Process","PID","Parent PID","CPU %","RSS MiB","Threads"])
        self.proc_table.itemSelectionChanged.connect(self.process_detail); l.addWidget(self.proc_table,1)
        f,fl=card(); fl.addWidget(label("Selected process / parent relationship","section")); self.detail=label("Select a process to inspect its parent.")
        self.detail.setWordWrap(True); fl.addWidget(self.detail); l.addWidget(f)
        return w

    def make_syscalls(self):
        w,l=page(); l.addWidget(label("Linux / POSIX native C demonstrations • actual traces via WSL2","subtitle"))
        controls=QHBoxLayout(); self.demo_select=QComboBox()
        self.demo_select.addItems(["Process creation / exec / wait","File descriptor I/O","Memory mapping","Anonymous pipe IPC","POSIX semaphore / thread","Controlled process lifecycle","Kernel resource limit / RLIMIT_FSIZE"])
        controls.addWidget(self.demo_select,1); self.demo_button=QPushButton("Run native experiment")
        self.demo_button.setObjectName("primary"); self.demo_button.clicked.connect(self.start_demo); controls.addWidget(self.demo_button); l.addLayout(controls)
        self.demo_info=label("Select an experiment. The C program is compiled with GCC and executed in an isolated temporary directory.")
        self.demo_info.setWordWrap(True); l.addWidget(self.demo_info)
        tabs=QTabWidget(); self.demo_output=QPlainTextEdit(); self.demo_output.setReadOnly(True); self.demo_output.setPlaceholderText("Run an experiment to see the native C program output.")
        self.demo_trace=QPlainTextEdit(); self.demo_trace.setReadOnly(True); self.demo_trace.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap); self.demo_trace.setPlaceholderText("Kernel trace appears after the experiment completes.")
        tabs.addTab(self.demo_output,"Program output"); tabs.addTab(self.demo_trace,"Kernel trace / durations")
        self.syscall_table=table(["System call","Call records","Errno returns","Timed records","Sum ms","Median ms","Max ms"])
        tabs.addTab(self.syscall_table,"Call statistics")
        self.trace_page=TracePage()
        trace_scroll=QScrollArea();trace_scroll.setWidgetResizable(True);trace_scroll.setFrameShape(QFrame.Shape.NoFrame)
        trace_scroll.setWidget(self.trace_page);trace_scroll.setMinimumHeight(275);tabs.addTab(trace_scroll,"Trace analytics")
        l.addWidget(tabs,1)
        notice=label("Program output and full strace are separate native executions; task IDs may differ. POSIX wrapper names can differ from observed kernel calls.")
        notice.setWordWrap(True); l.addWidget(notice)
        return w

    def make_bench(self):
        w,l=page(); l.addWidget(label("Native Linux experiments · isolated C workloads · untraced timing and separate kernel-call summaries.","subtitle"))
        controls=QHBoxLayout(); self.bench_select=QComboBox(); self.bench_select.addItems([mode["title"] for mode in BENCH_CONFIG.values()])
        controls.addWidget(self.bench_select,1); self.bench_button=QPushButton("Run 5 trials per strategy")
        self.bench_button.setObjectName("primary"); self.bench_button.clicked.connect(self.start_bench); controls.addWidget(self.bench_button); self.bench_export=QPushButton("Export JSON"); self.bench_export.setEnabled(False); self.bench_export.clicked.connect(self.export_bench); controls.addWidget(self.bench_export); l.addLayout(controls)
        row=QHBoxLayout(); self.bench_labels=[]; self.bench_card_titles=[]
        for i,name in enumerate(("BASELINE MEDIAN","OPTIMIZED MEDIAN","WRITE CALL REDUCTION")):
            f,fl=card(); heading=label(name,"eyebrow"); fl.addWidget(heading); self.bench_card_titles.append(heading); v=label("—","value"); fl.addWidget(v); self.bench_labels.append(v); row.addWidget(f,1)
            if i==1: v.setStyleSheet("color: #66e2ca;")
        l.addLayout(row)
        f,fl=card(); self.bench_graph_title=label("Measured elapsed time • milliseconds","section"); fl.addWidget(self.bench_graph_title)
        self.bench_bars=[]; self.bench_bar_titles=[]
        for i,name in enumerate(("Baseline","Optimized")):
            barrow=QHBoxLayout(); heading=label(name);self.bench_bar_titles.append(heading);barrow.addWidget(heading); v=label("—"); barrow.addStretch(); barrow.addWidget(v); fl.addLayout(barrow)
            bar=QProgressBar(); bar.setObjectName("optimized" if i else "baseline"); bar.setRange(0,1000); bar.setValue(0); bar.setTextVisible(False); fl.addWidget(bar); self.bench_bars.append((bar,v))
        self.bench_summary=label("Run a workload to compare the results.");self.bench_summary.setWordWrap(True);fl.addWidget(self.bench_summary)
        l.addWidget(f)
        tabs=QTabWidget(); self.bench_output=QPlainTextEdit(); self.bench_output.setReadOnly(True); self.bench_output.setPlaceholderText("Run a benchmark to see all measured trials.")
        self.bench_trace=QPlainTextEdit(); self.bench_trace.setReadOnly(True); self.bench_trace.setPlaceholderText("A separate traced run will display syscall counts.")
        self.bench_calls=table(["System call","Baseline calls","Baseline errors","Optimized calls","Optimized errors"])
        tabs.addTab(self.bench_output,"Raw trials"); tabs.addTab(self.bench_calls,"Syscall comparison"); tabs.addTab(self.bench_trace,"Separate strace summary")
        self.bench_stats=table(["Metric","Strategy","Median","Mean","Min","Max","IQR","Sample SD"]);tabs.addTab(self.bench_stats,"Trial statistics")
        l.addWidget(tabs,1)
        self.bench_note=label("");self.bench_note.setWordWrap(True);l.addWidget(self.bench_note)
        self.bench_select.currentIndexChanged.connect(self.update_bench_mode);self.update_bench_mode()
        return w

    def update_bench_mode(self):
        mode=tuple(BENCH_CONFIG)[self.bench_select.currentIndex()]
        cfg=BENCH_CONFIG[mode]
        self.bench_card_titles[2].setText(cfg["primary"])
        self.bench_card_titles[0].setText("BASELINE CPU MEDIAN" if mode=="sync" else "BASELINE ELAPSED MEDIAN")
        self.bench_card_titles[1].setText("OPTIMIZED CPU MEDIAN" if mode=="sync" else "OPTIMIZED ELAPSED MEDIAN")
        for w,name in zip(self.bench_bar_titles,cfg["labels"]):w.setText(name)
        self.bench_graph_title.setText("Measured CPU time • milliseconds" if mode=="sync" else "Measured elapsed time • milliseconds")
        self.bench_note.setText(f'{cfg["note"]} Timing trials are untraced; separate strace counts include runtime/loader and instrumentation calls within the selected trace scope.')
        self.bench_summary.setText(f'Workload: {cfg["work"]:,} {cfg["unit"]} per trial. Five alternating trials.')
        for v in self.bench_labels:v.setText("—")
        self.bench_labels[2].setStyleSheet("")
        for bar,v in self.bench_bars:bar.setValue(0);v.setText("—")
        self.bench_output.clear();self.bench_trace.clear();fill_table(self.bench_calls,[]);fill_table(self.bench_stats,[])
        self.bench_record=None;self.bench_export.setEnabled(False)

    def make_scheduler(self):
        w,l=page(); l.addWidget(label("Deterministic scheduling simulation • arrival, burst and priority are chosen by you.","subtitle"))
        row=QHBoxLayout(); self.alg=QComboBox(); self.alg.addItems(["FCFS","SJF","Priority","Round Robin"]); row.addWidget(self.alg,1)
        row.addWidget(label("RR quantum")); self.quantum=QSpinBox(); self.quantum.setRange(1,100); self.quantum.setValue(2); row.addWidget(self.quantum)
        run=QPushButton("Simulate"); run.setObjectName("primary"); run.clicked.connect(self.run_schedule); row.addWidget(run); l.addLayout(row)
        l.addWidget(label("One process per line: ID, arrival, burst, priority (lower priority value = higher precedence)"))
        self.jobs=QPlainTextEdit("P1,0,5,2\nP2,1,3,1\nP3,2,8,3\nP4,3,2,2")
        self.jobs.setMaximumHeight(120); l.addWidget(self.jobs)
        f,fl=card(); fl.addWidget(label("Execution timeline","section")); self.timeline=Timeline(); fl.addWidget(self.timeline)
        self.sched_stats=label("Choose an algorithm and run the simulation."); fl.addWidget(self.sched_stats); l.addWidget(f)
        self.sched_table=table(["Process","Completion","Turnaround","Waiting","Response"]); l.addWidget(self.sched_table,1)
        self.run_schedule()
        return w

    def make_events(self):
        w,l=page()
        l.addWidget(label("Local event history • resource warnings are not malware verdicts.","subtitle"))
        f,fl=card(); fl.addWidget(label("Detection policy","section"))
        msg=label("A warning is recorded when one process uses at least 75% of total logical CPU capacity for three consecutive samples. No process is terminated automatically.")
        msg.setWordWrap(True); fl.addWidget(msg); l.addWidget(f)
        refresh=QPushButton("Refresh event history"); refresh.clicked.connect(self.refresh_events); l.addWidget(refresh,0,Qt.AlignmentFlag.AlignLeft)
        self.events_table=table(["Timestamp","Category","Event"]); self.events_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        self.events_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        l.addWidget(self.events_table,1)
        return w

    def on_snapshot(self,s):
        self.last=s; new_generation=s["generation"]!=self.last_generation; self.last_generation=s["generation"]; self.processes=s["processes"]
        self.collector_page.update_live(s)
        for k in ("cpu","ram","disk"): self.history[k].append(s[k])
        # Normalize count chart against its current maximum, not as a utilization metric.
        self.history["proc"].append(len(self.processes)); peak=max(self.history["proc"],default=1) or 1
        self.metrics["cpu"].set_value(f'{s["cpu"]:.1f}%',f'{s["cores"]} logical cores',self.history["cpu"])
        self.metrics["ram"].set_value(f'{s["ram"]:.1f}%',f'{s["mem_used"]/2**30:.1f} / {s["mem_total"]/2**30:.1f} GiB',self.history["ram"])
        self.metrics["disk"].set_value(f'{s["disk"]:.1f}%',f'{s["disk_total"]/2**30:.0f} GiB capacity',self.history["disk"])
        self.metrics["proc"].set_value(str(len(self.processes)),"Visible · relative trend",[100*x/peak for x in self.history["proc"]])
        self.big_chart.update_values(self.history["cpu"])
        self.set_monitor_status("● HOST MONITORING","live")
        for key,(bar,value) in self.pressure.items():
            bar.setValue(round(s[key]*10));value.setText(f"{s[key]:.1f}%")
        proc_ms=s.get("process_ms"); proc_age=s.get("process_age")
        status=f"Process scan {proc_ms:.1f} ms · {proc_age:.1f}s old" if proc_ms is not None else "Waiting for processes"
        if s.get("process_error"):
            status="Process scan error: "+s["process_error"];self.set_monitor_status("● PARTIAL MONITORING","warning")
        self.collector_summary.setText(f"{s.get('backend','Host collector')}\n{status}")
        self.sample_tag.setText(f"Sample {s['sample']:,}")
        self.footer.setText(f'Updated {datetime.now():%H:%M:%S}   |   Host poll {s["sample_ms"]:.1f} ms   |   {status}   |   App RSS {s["self_rss"]:.1f} MiB')
        if self.stack.currentIndex()==0 and (new_generation or self.top_table.rowCount()==0):
            self.refresh_top()
        if self.stack.currentIndex()==1 and new_generation: self.refresh_processes()
        for alert in s["alerts"]: self.record("Resource warning",alert)
        if s["alerts"] and self.titles[self.stack.currentIndex()]=="Security events": self.refresh_events()

    @staticmethod
    def fmt(v): return "—" if v is None else f"{v:.1f}"

    def refresh_processes(self):
        q=self.search.text().casefold(); selected=self.proc_table.currentRow()
        item=self.proc_table.item(selected,1); old=item.text() if item else None
        mode=self.sort_combo.currentIndex()
        rows=[p for p in self.processes if q in p["name"].casefold() or q in str(p["pid"])]
        key=(lambda p:p["cpu"] if p["cpu"] is not None else -1) if mode==0 else (lambda p:p["rss"] if p["rss"] is not None else -1) if mode==1 else lambda p:p["pid"]
        rows.sort(key=key,reverse=mode!=2)
        self.proc_table.blockSignals(True)
        fill_table(self.proc_table,[(p["name"],p["pid"],p["ppid"] if p["ppid"] is not None else "—",self.fmt(p["cpu"]),self.fmt(p["rss"]),p["threads"] or "—") for p in rows])
        self.proc_table.clearSelection()
        if old:
            for i,p in enumerate(rows):
                if str(p["pid"])==old: self.proc_table.selectRow(i); break
        self.proc_table.blockSignals(False); self.process_detail()

    def process_detail(self):
        rows=self.proc_table.selectionModel().selectedRows()
        if not rows: self.detail.setText("Select a process to inspect its parent."); return
        pid=int(self.proc_table.item(rows[0].row(),1).text())
        data={p["pid"]:p for p in self.processes}; p=data.get(pid)
        if not p: self.detail.setText("Process no longer visible."); return
        parent=data.get(p["ppid"],{}).get("name","Not visible")
        children=sum(x["ppid"]==pid for x in self.processes)
        self.detail.setText(f'{parent} (PID {p["ppid"]})  →  {p["name"]} (PID {pid})  |  {children} visible child processes  |  CPU normalized across all cores.')

    def lab_busy(self):
        return bool(self.worker or self.collector_page.worker or self.cloud_page.worker or self.research_page.worker)

    def start_demo(self):
        if self.lab_busy():self.demo_output.setPlainText("Wait for the current experiment or cloud request.");return
        mode=DEMOS[self.demo_select.currentIndex()]
        self.demo_output.setPlainText("Compiling and running native C experiment…")
        self.demo_trace.clear(); fill_table(self.syscall_table,[]); self.trace_page.set_data("",""); self.launch("demo",mode)

    def start_bench(self):
        if self.lab_busy():self.bench_output.setPlainText("Wait for the current experiment or cloud request.");return
        mode=tuple(BENCH_CONFIG)[self.bench_select.currentIndex()]
        self.bench_output.setPlainText("Benchmark running. Five alternating trials per strategy…")
        self.bench_trace.clear(); fill_table(self.bench_calls,[]); fill_table(self.bench_stats,[]);self.bench_record=None; self.bench_export.setEnabled(False)
        for v in self.bench_labels: v.setText("—")
        for bar,v in self.bench_bars: bar.setValue(0); v.setText("—")
        self.launch("bench",mode)

    def launch(self,kind,mode):
        if self.worker is not None: return
        self.demo_button.setEnabled(False); self.bench_button.setEnabled(False)
        self.demo_select.setEnabled(False); self.bench_select.setEnabled(False)
        self.worker=LabWorker(kind,mode)
        self.worker.result.connect(lambda out,trace:self.lab_done(kind,mode,out,trace))
        self.worker.failed.connect(lambda msg:self.lab_error(kind,msg))
        self.worker.finished.connect(self.lab_finished); self.worker.start()

    def lab_done(self,kind,mode,out,trace):
        if kind=="demo":
            self.demo_output.setPlainText(out); self.demo_trace.setPlainText(trace)
            fmt=lambda x:"—" if x is None else f"{x:.3f}"
            fill_table(self.syscall_table,[(r["name"],r["calls"],r["errors"],r["timed"],fmt(r["total_ms"]) if r["timed"] else "—",fmt(r["median_ms"]),fmt(r["max_ms"])) for r in summarize(parse_trace(trace)["calls"])])
            self.trace_page.set_data(out,trace)
            if mode=="limit":self.record("Resource policy test","Controlled child file limit verified; kernel rejected excess write.")
            self.record("Native lab",f"{mode} completed; inspect trace availability")
        else:
            self.bench_output.setPlainText(out); self.bench_trace.setPlainText(trace)
            try:
                cfg=BENCH_CONFIG[mode];b=benchmark_results(out,mode);a,o=(b[k] for k in cfg["keys"])
                m="cpu_ms" if mode=="sync" else "ms"
                denom=a["cpu_ms"] if mode=="sync" else a["calls"]
                numer=o["cpu_ms"] if mode=="sync" else o["calls"]
                reduction=100*(1-numer/denom) if denom>0 else None
                self.bench_card_titles[0].setText("BASELINE CPU MEDIAN" if mode=="sync" else "BASELINE ELAPSED MEDIAN")
                self.bench_card_titles[1].setText("OPTIMIZED CPU MEDIAN" if mode=="sync" else "OPTIMIZED ELAPSED MEDIAN")
                self.bench_labels[0].setText(f'{a[m]:.3f} ms')
                self.bench_labels[1].setText(f'{o[m]:.3f} ms')
                self.bench_labels[2].setText(f'{reduction:.2f}%' if reduction is not None else "—")
                self.bench_labels[2].setStyleSheet("color: #66e2ca;" if reduction is not None and reduction>=0 else "color: #ffc77b;" if reduction is not None else "")
                peak=max(a[m],o[m],0.000001)
                for (bar,v),item in zip(self.bench_bars,(a,o)):
                    bar.setValue(round(1000*item[m]/peak));v.setText(f'{item[m]:.3f} ms · {int(item["calls"]):,} {cfg["counter"]}')
                speed=a["ms"]/o["ms"] if o["ms"]>0 else None
                speedtext=f" · elapsed ratio {speed:.2f}×" if speed is not None else ""
                self.bench_summary.setText(f'Elapsed: {a["ms"]:.3f} → {o["ms"]:.3f} ms{speedtext}  |  CPU: {a["cpu_ms"]:.3f} → {o["cpu_ms"]:.3f} ms')
                comparison=trace_comparison(trace,mode)
                if comparison:
                    totals=("TOTAL IN TRACE",*(sum(r[i] for r in comparison) for i in range(1,5)))
                    fill_table(self.bench_calls,[totals]+comparison)
                self.record("Benchmark",f'{mode}: elapsed median {a["ms"]:.3f} → {o["ms"]:.3f} ms; CPU median {a["cpu_ms"]:.3f} → {o["cpu_ms"]:.3f} ms')
                distribution={}
                stat_rows=[]
                for name,key in zip(cfg["labels"],cfg["keys"]):
                    distribution[key]={}
                    for label_,field in (("Elapsed ms","elapsed_ms"),("CPU ms","cpu_ms"),("API attempts","calls")):
                        d=stats([r[field] for r in b[key]["runs"]]);distribution[key][field]=d
                        stat_rows.append((label_,name,*(f'{d[x]:.4f}' for x in ("median","mean","min","max","iqr","stdev"))))
                fill_table(self.bench_stats,stat_rows)
                payload={"untraced":b,"trace_summary":trace,"trace_call_comparison":comparison,"workload":cfg,"distribution":distribution}
                try:self.bench_record=save_benchmark(mode,payload)
                except Exception as exc:self.bench_record={"kind":mode,"payload":payload}; self.bench_output.appendPlainText(f"Local save failed: {exc}")
                self.bench_export.setEnabled(True)
            except Exception as exc:
                self.bench_output.appendPlainText(f"\nParsing error: {exc}")

    def export_bench(self):
        if self.bench_record:
            path,_=QFileDialog.getSaveFileName(self,"Export benchmark","native-benchmark.json","JSON (*.json)")
            if path:
                try:export_json(path,self.bench_record)
                except Exception as exc:self.bench_output.appendPlainText(f"Export error: {exc}")

    def lab_error(self,kind,msg):
        (self.demo_output if kind=="demo" else self.bench_output).setPlainText("Experiment failed:\n"+msg+"\nCheck WSL2, GCC and strace installation.")
        self.record("Lab error",msg[:350])

    def lab_finished(self):
        self.demo_button.setEnabled(True); self.bench_button.setEnabled(True)
        self.demo_select.setEnabled(True); self.bench_select.setEnabled(True)
        self.worker.deleteLater(); self.worker=None

    def record(self,cat,msg):
        try: log_event(cat,msg)
        except Exception as e: self.footer.setText("Local event log error: "+str(e))

    def refresh_events(self):
        try: fill_table(self.events_table,recent_events())
        except Exception as e: self.footer.setText("Event history unavailable: "+str(e))

    def run_schedule(self):
        try:
            jobs=[]
            for line in self.jobs.toPlainText().strip().splitlines():
                if not line.strip(): continue
                p,a,b,pr=(x.strip() for x in line.split(","))
                if not p or len(p)>15: raise ValueError("Use short, non-empty process IDs.")
                jobs.append((p,int(a),int(b),int(pr)))
            timeline,rows=schedule(jobs,self.alg.currentText(),self.quantum.value())
            self.timeline.set_segments(timeline); fill_table(self.sched_table,rows)
            self.sched_stats.setText(f"Average waiting {statistics.mean(r[3] for r in rows):.2f}  |  Turnaround {statistics.mean(r[2] for r in rows):.2f}  |  Response {statistics.mean(r[4] for r in rows):.2f} time units")
        except Exception as e:
            self.timeline.set_segments([]); fill_table(self.sched_table,[]); self.sched_stats.setText("Input error: "+str(e))

    def closeEvent(self,event):
        if self.worker is not None or self.collector_page.worker is not None or self.cloud_page.worker is not None or self.research_page.worker is not None:
            QMessageBox.information(self,"Experiment in progress","Wait for the current experiment or cloud request to finish before closing."); event.ignore(); return
        self.monitor.stop()
        if not self.monitor.wait(5000):
            event.ignore(); self.footer.setText("Collector stopping; close again in a moment."); return
        event.accept()
