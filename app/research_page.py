"""I/O research lab: controlled buffer-size sweeps, distribution and kernel counters."""
import math
from PyQt6.QtCore import Qt,QThread,pyqtSignal,QPointF,QRectF
from PyQt6.QtGui import QPainter,QPen,QColor,QPainterPath,QFont
from PyQt6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFrame,QLabel,QPushButton,QComboBox,QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QPlainTextEdit,QFileDialog)
from app.research import run_study,parse_study,read_trace,select_buffer,CHUNKS,export_csv,export_markdown
from app.core import save_benchmark,export_json
from app.collector import COLLECTION_LOCK

def label(text,style="muted"):
    w=QLabel(text);w.setObjectName(style);w.setWordWrap(True);w.setTextFormat(Qt.TextFormat.PlainText);return w

def card():
    f=QFrame();f.setObjectName("panel");l=QVBoxLayout(f);l.setContentsMargins(12,10,12,10);l.setSpacing(5);return f,l

def table(headers):
    t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.verticalHeader().hide();t.setShowGrid(False);t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);t.verticalHeader().setDefaultSectionSize(29);return t

def fill(t,rows):
    t.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,value in enumerate(row):t.setItem(i,j,QTableWidgetItem(str(value)))

def chunk_text(c):return f"{c//1024} KiB" if c>=1024 else f"{c} B"

class StudyPlot(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumHeight(163);self.data={};self.choice=None
    def set_data(self,data,choice=None):self.data=data;self.choice=choice;self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h=self.width(),self.height();left,right=70,w-25;top,bottom=12,h-35
        p.setFont(QFont("Segoe UI",9))
        if w<120 or h<85:return
        if not self.data:
            p.setPen(QColor("#91a8c3"));p.drawText(QRectF(0,0,w,h),Qt.AlignmentFlag.AlignCenter,"Run the study to plot measured medians and IQR.");return
        s=[self.data[str(c)]["elapsed_ms"] for c in CHUNKS]
        lo=math.floor(math.log10(min(x["q1"] for x in s)));hi=max(lo+1,math.ceil(math.log10(max(x["q3"] for x in s))))
        def x(i):return left+(right-left)*i/(len(CHUNKS)-1)
        def y(v):return bottom-(math.log10(v)-lo)/(hi-lo)*(bottom-top)
        for n in range(lo,hi+1):
            yy=y(10**n);p.setPen(QPen(QColor("#293c56"),1));p.drawLine(QPointF(left,yy),QPointF(right,yy))
            p.setPen(QColor("#91a8c3"));p.drawText(QRectF(0,yy-9,left-6,18),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,f"{10**n:g} ms")
        path=QPainterPath()
        for i,d in enumerate(s):
            if not i:path.moveTo(x(i),y(d["median"]))
            else:path.lineTo(x(i),y(d["median"]))
        p.setPen(QPen(QColor("#59baff"),2));p.drawPath(path)
        for i,d in enumerate(s):
            xx=x(i);yy=y(d["median"]);color=QColor("#42d8b0" if CHUNKS[i]==self.choice else "#59baff")
            p.setPen(QPen(color,1.5));p.drawLine(QPointF(xx,y(d["q1"])),QPointF(xx,y(d["q3"])))
            for q in ("q1","q3"):p.drawLine(QPointF(xx-4,y(d[q])),QPointF(xx+4,y(d[q])))
            p.setBrush(color);p.drawEllipse(QPointF(xx,yy),4,4)
            p.setPen(QColor("#91a8c3"));p.drawText(QRectF(xx-35,bottom+8,70,17),Qt.AlignmentFlag.AlignCenter,chunk_text(CHUNKS[i]))

class StudyWorker(QThread):
    result=pyqtSignal(object,object,str,str)
    failed=pyqtSignal(str)
    def __init__(self,mode,size,trials):super().__init__();self.mode=mode;self.size=size;self.trials=trials
    def run(self):
        try:
            with COLLECTION_LOCK:raw,trace=run_study(self.mode,self.size,self.trials)
            data=parse_study(raw,self.mode,self.size,self.trials)
            self.result.emit(data,read_trace(trace),raw,trace)
        except Exception as e:self.failed.emit(str(e))

class ResearchPage(QWidget):
    def __init__(self):
        super().__init__();self.setObjectName("workspace");self.worker=None;self.record=None
        l=QVBoxLayout(self);l.setContentsMargins(0,0,0,0);l.setSpacing(9)
        l.addWidget(label("Controlled native I/O study · six buffer sizes · rotated trials · verified equal payloads","subtitle"))
        row=QHBoxLayout()
        self.mode=QComboBox();self.mode.addItem("Cached file I/O","file");self.mode.addItem("Pipe IPC","pipe");row.addWidget(self.mode,1)
        self.bytes=QComboBox()
        for n in (16384,65536,262144):self.bytes.addItem(f"{n//1024} KiB",n)
        self.bytes.setCurrentIndex(1);row.addWidget(self.bytes)
        self.trials=QComboBox();self.trials.addItem("5 trials",5);self.trials.addItem("9 trials",9);row.addWidget(self.trials)
        self.run_button=QPushButton("Run buffer sweep");self.run_button.setObjectName("primary");self.run_button.clicked.connect(self.run);row.addWidget(self.run_button)
        self.export=QPushButton("Export results");self.export.clicked.connect(self.export_result);self.export.setEnabled(False);row.addWidget(self.export);l.addLayout(row)
        row=QHBoxLayout();self.values=[]
        for title in ("FASTEST OBSERVED MEDIAN","10% BUFFER CANDIDATE","WRITE REDUCTION VS 1 B","VERIFIED TRIALS"):
            f,fl=card();fl.addWidget(label(title,"eyebrow"));v=label("—","value");fl.addWidget(v);self.values.append(v);row.addWidget(f,1)
        l.addLayout(row)
        self.status=label("Choose a workload and run the study.","section");l.addWidget(self.status)
        tabs=QTabWidget()
        results=QWidget();rl=QVBoxLayout(results);rl.setContentsMargins(6,6,6,6);rl.setSpacing(6)
        f,fl=card();fl.addWidget(label("Median elapsed time / IQR • log scale","section"))
        self.plot=StudyPlot();fl.addWidget(self.plot);rl.addWidget(f)
        self.results=table(["Buffer","Median ms","Q1 ms","Q3 ms","SD ms","CPU ms","Write attempts","MiB/s"]);rl.addWidget(self.results,1)
        self.note=label("The candidate is the smallest tested buffer within 10% of the fastest observed median.");rl.addWidget(self.note);tabs.addTab(results,"Performance")
        self.profile=table(["Buffer","User CPU ms","System CPU ms","Voluntary CS","Involuntary CS","Minor faults","Major faults","Short writes"])
        tabs.addTab(self.profile,"Kernel profiling")
        self.trace=table(["System call","1 B calls","4 KiB calls","1 B errors","4 KiB errors"]);tabs.addTab(self.trace,"Syscall comparison")
        self.raw=QPlainTextEdit();self.raw.setReadOnly(True);self.raw.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap);tabs.addTab(self.raw,"Raw trials")
        self.trace_raw=QPlainTextEdit();self.trace_raw.setReadOnly(True);tabs.addTab(self.trace_raw,"Raw strace")
        l.addWidget(tabs,1)
        l.addWidget(label("Timing trials are untraced. File I/O is cached (verification outside timing); pipe timing includes reader verification and reaping. Trace comparison is a separate, preselected 1 B vs 4 KiB run."))
    def run(self):
        if self.worker:return
        if not getattr(self,"can_run",lambda:True)():self.status.setText("Wait for the active experiment or cloud request.");return
        self.record=None;self.export.setEnabled(False)
        for ctl in (self.run_button,self.mode,self.bytes,self.trials):ctl.setEnabled(False)
        for t in (self.results,self.profile,self.trace):fill(t,[])
        self.plot.set_data({});self.raw.clear();self.trace_raw.clear()
        for v in self.values:v.setText("—")
        self.status.setText("Waiting for collector lock, then running rotated timing trials and separate strace summaries…")
        self.worker=StudyWorker(self.mode.currentData(),self.bytes.currentData(),self.trials.currentData())
        self.worker.result.connect(self.done);self.worker.failed.connect(lambda msg:self.status.setText("Study failed: "+msg[:500]))
        self.worker.finished.connect(self.finish);self.worker.start()
    def done(self,data,traced,raw,trace):
        fastest,candidate=select_buffer(data);chosen=data[str(candidate)]
        reduction=100*(1-chosen["calls"]/data["1"]["calls"])
        self.values[0].setText(chunk_text(fastest));self.values[1].setText(chunk_text(candidate))
        self.values[2].setText(f"{reduction:.2f}%");self.values[3].setText(str(self.trials.currentData()*len(CHUNKS)))
        self.plot.set_data(data,candidate)
        fill(self.results,[(chunk_text(c),*(f'{data[str(c)]["elapsed_ms"][k]:.4f}' for k in ("median","q1","q3","stdev")),f'{data[str(c)]["cpu_ms"]["median"]:.4f}',f'{data[str(c)]["calls"]:,.0f}',f'{data[str(c)]["mib_s"]:,.1f}') for c in CHUNKS])
        fill(self.profile,[(chunk_text(c),*(f'{data[str(c)][k]["median"]:.3f}' for k in ("user_ms","system_ms")),*(f'{data[str(c)][k]:,.0f}' for k in ("voluntary_cs","involuntary_cs","minor_faults","major_faults","short_writes"))) for c in CHUNKS])
        if traced:
            a,b=traced["1"],traced["4096"];keys=sorted(set(a["syscalls"])|set(b["syscalls"]),key=lambda k:-(a["syscalls"].get(k,[0,0])[0]+b["syscalls"].get(k,[0,0])[0]))
            fill(self.trace,[("TOTAL IN TRACE",a["calls"],b["calls"],a["errors"],b["errors"])]+[(k,a["syscalls"].get(k,[0,0])[0],b["syscalls"].get(k,[0,0])[0],a["syscalls"].get(k,[0,0])[1],b["syscalls"].get(k,[0,0])[1]) for k in keys])
        self.raw.setPlainText(raw);self.trace_raw.setPlainText(trace)
        self.note.setText(f'{chunk_text(candidate)} is the smallest candidate within 10% of the measured fastest median ({data[str(fastest)]["elapsed_ms"]["median"]:.4f} ms). Exploratory selection, not a universal optimum.')
        self.status.setText(f'All {self.trials.currentData()*len(CHUNKS)} trials verified. '+("Kernel summaries available." if traced else "Separate kernel summary unavailable; write attempts are instrumented."))
        payload={"mode":self.mode.currentData(),"bytes":self.bytes.currentData(),"trials":self.trials.currentData(),"results":data,"fastest":fastest,"candidate":candidate,"trace":traced,"raw_trace":trace}
        try:self.record=save_benchmark("io_study",payload)
        except Exception:self.record={"kind":"io_study","payload":payload};self.status.setText(self.status.text()+" Local save failed; export the result.")
        self.export.setEnabled(True)
    def finish(self):
        self.worker.deleteLater();self.worker=None
        for ctl in (self.run_button,self.mode,self.bytes,self.trials):ctl.setEnabled(True)
    def export_result(self):
        if not self.record:return
        path,selected=QFileDialog.getSaveFileName(self,"Export study","io-study.json","JSON (*.json);;CSV (*.csv);;Report Markdown (*.md)")
        if path:
            try:
                if selected.startswith("CSV") or path.lower().endswith(".csv"):export_csv(path,self.record)
                elif selected.startswith("Report") or path.lower().endswith(".md"):export_markdown(path,self.record)
                else:export_json(path,self.record)
            except Exception as exc:self.status.setText("Export failed: "+str(exc))
