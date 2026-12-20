"""Resource management laboratory widgets."""
import json
import os
import statistics
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QLineEdit,QPlainTextEdit,QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QSpinBox,QFrame,QFileDialog,QSlider
from app.algorithms import allocate,page_replace,safety
from app.collector import collector_benchmark
from app.core import save_benchmark, export_json

def label(text,style="muted"):
    q=QLabel(text);q.setObjectName(style);q.setWordWrap(True);return q

def root_widget():
    w=QWidget();w.setObjectName("workspace");l=QVBoxLayout(w);l.setContentsMargins(12,12,12,12);l.setSpacing(12);return w,l

def table(headers):
    t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.verticalHeader().hide();t.setShowGrid(False)
    t.setAlternatingRowColors(True);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().setDefaultSectionSize(32);return t

def fill(t,rows):
    t.setRowCount(len(rows))
    for i,r in enumerate(rows):
        for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))

def ints(text):
    return [int(v.strip()) for v in text.replace(","," ").split()]

def primary(text,slot,layout):
    b=QPushButton(text);b.setObjectName("primary");b.clicked.connect(slot);layout.addWidget(b);return b

class MemoryPage(QWidget):
    def __init__(self):
        super().__init__(); l=QVBoxLayout(self);l.setContentsMargins(0,0,0,0)
        l.addWidget(label("Compare placement strategies and page replacement with identical workloads. Simulation only."))
        tabs=QTabWidget();l.addWidget(tabs,1)
        a,al=root_widget()
        al.addWidget(label("Variable-partition allocation","section"))
        al.addWidget(label("Initial free holes (KiB), comma-separated"));self.holes=QLineEdit("100, 500, 200, 300, 600");al.addWidget(self.holes)
        al.addWidget(label("Process requests (KiB)"));self.reqs=QLineEdit("212, 417, 112, 426");al.addWidget(self.reqs)
        bar=QHBoxLayout();self.strategy=QComboBox();self.strategy.addItems(["First Fit","Best Fit","Worst Fit"]);bar.addWidget(self.strategy,1);primary("Allocate",self.run_alloc,bar);al.addLayout(bar)
        self.alloc_stats=label("—","section");al.addWidget(self.alloc_stats)
        self.alloc_table=table(["Process","Requested KiB","Hole","Remaining in hole KiB"]);al.addWidget(self.alloc_table,1)
        self.compare=table(["Strategy","Allocated","Free KiB","Largest hole KiB"]);self.compare.setMinimumHeight(130);al.addWidget(self.compare)
        tabs.addTab(a,"Contiguous allocation")
        p,pl=root_widget();pl.addWidget(label("Page replacement","section"))
        pl.addWidget(label("Reference string (page numbers)"));self.refs=QLineEdit("7,0,1,2,0,3,0,4,2,3,0,3,2");pl.addWidget(self.refs)
        bar=QHBoxLayout();self.frames=QSpinBox();self.frames.setRange(1,12);self.frames.setValue(3);bar.addWidget(label("Frames"));bar.addWidget(self.frames)
        self.policy=QComboBox();self.policy.addItems(["FIFO","LRU","Optimal"]);bar.addWidget(self.policy,1);primary("Simulate",self.run_pages,bar);pl.addLayout(bar)
        self.page_stats=label("—","section");pl.addWidget(self.page_stats)
        stepper=QHBoxLayout();self.step_label=label("Reference step");stepper.addWidget(self.step_label)
        self.step=QSlider(Qt.Orientation.Horizontal);self.step.setRange(1,1);self.step.valueChanged.connect(self.show_step);stepper.addWidget(self.step,1);pl.addLayout(stepper)
        self.frame_detail=label("Frame state —","section");pl.addWidget(self.frame_detail);self.page_events=[]
        self.page_table=table(["Step","Page","Frames after access","Result","Evicted"]);pl.addWidget(self.page_table,1)
        self.page_compare=table(["Policy","Faults","Hit rate"]);self.page_compare.setMinimumHeight(130);pl.addWidget(self.page_compare)
        tabs.addTab(p,"Paging");self.run_alloc();self.run_pages()
    def run_alloc(self):
        try:
            h,r=ints(self.holes.text()),ints(self.reqs.text());out,free=allocate(h,r,self.strategy.currentText())
            fill(self.alloc_table,[(p,n,k if k else "Unallocated",v if v is not None else "—") for p,n,k,v in out])
            self.alloc_stats.setText(f"{sum(x[2] is not None for x in out)}/{len(r)} allocated  ·  {sum(free)} KiB free  ·  Largest free hole {max(free)} KiB")
            comp=[]
            for kind in ("First Fit","Best Fit","Worst Fit"):
                res,f=allocate(h,r,kind);comp.append((kind,sum(x[2] is not None for x in res),sum(f),max(f)))
            fill(self.compare,comp)
        except Exception as e:self.alloc_stats.setText("Input error: "+str(e));fill(self.alloc_table,[]);fill(self.compare,[])
    def run_pages(self):
        try:
            refs=ints(self.refs.text());f=self.frames.value()
            events,faults=page_replace(refs,f,self.policy.currentText())
            self.page_stats.setText(f"{faults} page faults · {len(refs)-faults} hits · {(len(refs)-faults)/len(refs)*100:.1f}% hit rate")
            fill(self.page_table,[(i,p,"  ".join(map(str,mem)),res,v if v is not None else "—") for i,p,mem,res,v in events])
            compare=[]
            for kind in ("FIFO","LRU","Optimal"):
                _,n=page_replace(refs,f,kind);compare.append((kind,n,f"{100*(len(refs)-n)/len(refs):.1f}%"))
            fill(self.page_compare,compare)
        except Exception as e:self.page_stats.setText("Input error: "+str(e));fill(self.page_table,[]);fill(self.page_compare,[]);self.page_events=[];self.frame_detail.setText("Frame state —")
    def show_step(self,value):
        if not getattr(self,"page_events",[]) or not 1<=value<=len(self.page_events):return
        i,p,mem,result,evicted=self.page_events[value-1]
        self.step_label.setText(f"Reference {i}/{len(self.page_events)}")
        frames=list(mem)+["empty"]*(self.simulated_frames-len(mem))
        self.frame_detail.setText(f"Page {p} · {result} · Evicted: {evicted if evicted is not None else '—'}   |   Frames: "+"  |  ".join(str(x) for x in frames))
        self.page_table.selectRow(value-1)

class DeadlockPage(QWidget):
    def __init__(self):
        super().__init__();l=QVBoxLayout(self);l.setContentsMargins(0,0,0,0);l.setSpacing(12)
        l.addWidget(label("Banker's safety algorithm · an unsafe state is not necessarily an existing deadlock."))
        l.addWidget(label("Allocation, maximum claim and available resources (JSON arrays)"))
        self.data=QPlainTextEdit('{\n  "allocation": [[0,1,0],[2,0,0],[3,0,2],[2,1,1],[0,0,2]],\n  "maximum": [[7,5,3],[3,2,2],[9,0,2],[2,2,2],[4,3,3]],\n  "available": [3,3,2]\n}')
        self.data.setMaximumHeight(125);l.addWidget(self.data)
        row=QHBoxLayout();primary("Evaluate safety",self.run,row);row.addStretch();l.addLayout(row)
        self.summary=label("—","section");l.addWidget(self.summary)
        self.need=table(["Process","Allocation","Maximum","Need"]);l.addWidget(self.need,1)
        l.addWidget(label("Resource release sequence","section"))
        self.steps=table(["Process completes","Work before","Need","Work after"]);l.addWidget(self.steps,1);self.run()
    def run(self):
        try:
            d=json.loads(self.data.toPlainText());a,m,v=d["allocation"],d["maximum"],d["available"]
            safe,steps,remaining,need=safety(a,m,v)
            seq=" → ".join("P"+str(s[0]) for s in steps)
            self.summary.setText(("SAFE · "+seq) if safe else "UNSAFE · No full safe sequence; remaining "+", ".join("P"+str(i) for i in remaining))
            self.summary.setStyleSheet("color:#42d8b0" if safe else "color:#f5b75e")
            fill(self.need,[(f"P{i}",a[i],m[i],need[i]) for i in range(len(a))])
            fill(self.steps,[(f"P{i}",b,n,c) for i,b,n,c in steps])
        except Exception as e:self.summary.setText("Input error: "+str(e));fill(self.need,[]);fill(self.steps,[])

class CollectorWorker(QThread):
    result=pyqtSignal(dict); failed=pyqtSignal(str); progress=pyqtSignal(str)
    def run(self):
        try:self.result.emit(collector_benchmark(self.progress.emit))
        except Exception as e:self.failed.emit(str(e))

class CollectorPage(QWidget):
    def __init__(self):
        super().__init__();self.worker=None;self.saved=None
        l=QVBoxLayout(self);l.setContentsMargins(0,0,0,0);l.setSpacing(12)
        l.addWidget(label("Host process enumeration · same requested fields, three collection strategies on Windows."))
        self.live=label("Waiting for telemetry…","section");l.addWidget(self.live)
        self.backend=label("Collector backend: initializing");l.addWidget(self.backend)
        l.addWidget(label("Native mode uses a Tool Help process snapshot and one limited-query handle per accessible PID. Missing metrics remain unavailable. Background process scanning is paused while profiling."))
        buttons=QHBoxLayout()
        self.button=primary("Compare process-query strategies",self.run,buttons)
        self.export=QPushButton("Export JSON");self.export.setEnabled(False);self.export.clicked.connect(self.export_result);buttons.addWidget(self.export)
        l.addLayout(buttons)
        self.summary=label("Five rotated trials. Timings and complete/visible field coverage are measured independently.","section");l.addWidget(self.summary)
        self.results=table(["Trial","Direct ms","Batched ms","Win32 ms","Direct coverage","Batched coverage","Win32 coverage"]);l.addWidget(self.results,1)
        l.addWidget(label("Native Windows results require Windows. Coverage = complete records / visible processes; complete requires all six fields. Counts can vary because processes start, exit, or deny access. No speedup is guaranteed."))
    def update_live(self,s):
        ms=s.get("process_ms");age=s.get("process_age")
        self.live.setText(f'Fast host poll: {s["sample_ms"]:.2f} ms  |  Process snapshot: {ms:.2f} ms  |  Age: {age:.1f} s  |  App CPU: {s["self_cpu"]:.2f}%  |  RSS: {s["self_rss"]:.1f} MiB' if ms is not None else f'Fast host poll: {s["sample_ms"]:.2f} ms  |  Waiting for first process snapshot')
        text="Collector backend: "+s.get("backend","Unknown")
        if s.get("fallback"):text+=" · "+s["fallback"]
        self.backend.setText(text)
    def run(self):
        if self.worker:return
        if not getattr(self,"can_run",lambda:True)():self.summary.setText("Wait for the running lab or cloud request to complete.");return
        self.button.setEnabled(False);self.export.setEnabled(False);self.saved=None;fill(self.results,[])
        self.summary.setText("Waiting for any in-progress background process scan…")
        self.worker=CollectorWorker();self.worker.progress.connect(self.summary.setText);self.worker.result.connect(self.done);self.worker.failed.connect(self.summary.setText);self.worker.finished.connect(self.finish);self.worker.start()
    def done(self,d):
        direct=d["direct"];batch=d["batched"];native=d.get("native",[])
        a=statistics.median(x["ms"] for x in direct);b=statistics.median(x["ms"] for x in batch)
        result=f"Median: direct {a:.2f} ms · batched {b:.2f} ms · {a/b:.2f}×" if b>0 else f"Median: direct {a:.2f} ms · batched {b:.2f} ms"
        if len(native)==5:
            n=statistics.median(x["ms"] for x in native)
            result+=f" · native {n:.2f} ms · {a/n:.2f}× vs direct" if n>0 else f" · native {n:.2f} ms"
        else:result+=" · native unavailable" + (": "+d["native_error"] if d.get("native_error") else "")
        self.summary.setText(result)
        cov=lambda x:f'{x["complete"]}/{x["visible"]}' if x else "—"
        rows=[]
        for i,(x,y) in enumerate(zip(direct,batch)):
            z=native[i] if i<len(native) else None
            rows.append((i+1,f'{x["ms"]:.3f}',f'{y["ms"]:.3f}',f'{z["ms"]:.3f}' if z else "—",cov(x),cov(y),cov(z)))
        fill(self.results,rows)
        try:self.saved=save_benchmark("collector",d)
        except Exception as e:self.summary.setText(result+" · local save failed: "+str(e));self.saved={"kind":"collector","payload":d}
        self.export.setEnabled(True)
    def export_result(self):
        if self.saved:
            path,_=QFileDialog.getSaveFileName(self,"Export benchmark","collector-benchmark.json","JSON (*.json)")
            if path:
                try:export_json(path,self.saved)
                except Exception as e:self.summary.setText("Export error: "+str(e))
    def finish(self):
        self.button.setEnabled(True);self.worker.deleteLater();self.worker=None
