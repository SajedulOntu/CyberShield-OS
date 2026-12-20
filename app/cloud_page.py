"""Private cloud sync UI: explicit selection, background transfer, retry-safe outbox."""
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QCheckBox, QMessageBox, QTabWidget)
from app import cloud

def label(text, style="muted"):
    w = QLabel(text); w.setObjectName(style); w.setWordWrap(True)
    w.setTextFormat(Qt.TextFormat.PlainText); return w

def card():
    f=QFrame(); f.setObjectName("panel")
    l=QVBoxLayout(f); l.setContentsMargins(15,12,15,12); l.setSpacing(8)
    return f,l

def table(headers):
    t=QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide(); t.setAlternatingRowColors(True); t.setShowGrid(False)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().setDefaultSectionSize(32)
    return t

def fill(t,rows):
    t.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,value in enumerate(row):t.setItem(i,j,QTableWidgetItem(str(value)))

class CloudWorker(QThread):
    result=pyqtSignal(object)
    failed=pyqtSignal(str)
    session_updated=pyqtSignal(object)
    def __init__(self, client, action, session=None, credentials=None):
        super().__init__(); self.client=client; self.action=action; self.session=session; self.credentials=credentials

    def run(self):
        try:
            if self.action=="login":
                session=self.client.sign_in(*self.credentials)
                self.result.emit(("login",session)); return
            session=self.client.refresh_if_needed(self.session)
            self.session_updated.emit(session)
            if self.action=="sync":
                rows=cloud.pending(self.client.url,session["owner"])
                if rows:
                    self.client.upload(rows,session)
                    cloud.mark_sent(self.client.url,session["owner"],rows)
                self.result.emit(("sync",len(rows)))
            elif self.action=="history":
                self.result.emit(("history",self.client.recent(session)))
        except cloud.CloudError as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit("Local database or cloud operation failed. Queued records have not been discarded.")
        finally:
            self.credentials=None

class CloudPage(QWidget):
    def __init__(self):
        super().__init__(); self.setObjectName("workspace")
        self.worker=None; self.client=None; self.session=None; self.records=[]
        l=QVBoxLayout(self); l.setContentsMargins(0,0,0,0); l.setSpacing(11)
        l.addWidget(label("Private cloud archive · explicit selection · local-first durable outbox","subtitle"))
        metrics=QHBoxLayout()
        self.values=[]
        for title in ("CONNECTION","QUEUED","UPLOADED"):
            f,fl=card(); fl.addWidget(label(title,"eyebrow")); v=label("—","value");fl.addWidget(v);metrics.addWidget(f,1);self.values.append(v)
        l.addLayout(metrics)
        f,fl=card()
        fl.addWidget(label("Supabase account","section"))
        g=QGridLayout()
        self.url=QLineEdit();self.url.setPlaceholderText("https://your-project.supabase.co")
        self.key=QLineEdit();self.key.setPlaceholderText("sb_publishable_…")
        self.email=QLineEdit();self.email.setPlaceholderText("Confirmed project auth user")
        self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password);self.password.setPlaceholderText("Auth user password")
        for r,(a,b,c,d) in enumerate([("Project URL",self.url,"Publishable key",self.key),("Email",self.email,"Password",self.password)]):
            g.addWidget(label(a),r,0);g.addWidget(b,r,1);g.addWidget(label(c),r,2);g.addWidget(d,r,3)
        g.setColumnStretch(1,1);g.setColumnStretch(3,1);fl.addLayout(g)
        actions=QHBoxLayout()
        self.login=QPushButton("Sign in");self.login.setObjectName("primary");self.login.clicked.connect(self.sign_in);actions.addWidget(self.login)
        self.logout=QPushButton("Disconnect");self.logout.clicked.connect(self.sign_out);actions.addWidget(self.logout)
        self.auto=QCheckBox("Auto-retry queued uploads"); self.auto.setChecked(False);actions.addWidget(self.auto);actions.addStretch()
        fl.addLayout(actions)
        self.status=label("Offline. Nothing leaves this device unless you select and queue it.");fl.addWidget(self.status)
        l.addWidget(f)
        tabs=QTabWidget()
        local=QWidget();ll=QVBoxLayout(local);ll.setContentsMargins(10,10,10,10);ll.setSpacing(8)
        self.local=table(["Experiment","Created (UTC)","Record ID"]);ll.addWidget(self.local,1)
        buttonrow=QHBoxLayout()
        self.reload=QPushButton("Refresh local");self.reload.clicked.connect(self.refresh_local);buttonrow.addWidget(self.reload)
        self.queue=QPushButton("Queue selected");self.queue.setObjectName("primary");self.queue.clicked.connect(self.queue_selected);buttonrow.addWidget(self.queue)
        self.events=QPushButton("Queue event counts");self.events.clicked.connect(self.queue_events);buttonrow.addWidget(self.events)
        ll.addLayout(buttonrow)
        tabs.addTab(local,"Local measurements")
        remote=QWidget();rl=QVBoxLayout(remote);rl.setContentsMargins(10,10,10,10)
        self.remote=table(["Kind","Created (UTC)","Received (UTC)","Record ID"]);rl.addWidget(self.remote,1)
        self.fetch=QPushButton("Refresh cloud history");self.fetch.clicked.connect(lambda:self.start("history"));rl.addWidget(self.fetch)
        tabs.addTab(remote,"Cloud archive")
        l.addWidget(tabs,1)
        row=QHBoxLayout()
        self.sync=QPushButton("Sync queued records");self.sync.setObjectName("primary");self.sync.clicked.connect(lambda:self.start("sync"));row.addWidget(self.sync,1)
        self.clear=QPushButton("Discard pending uploads");self.clear.clicked.connect(self.discard);row.addWidget(self.clear)
        l.addLayout(row)
        l.addWidget(label("Uploads contain numeric benchmark summaries or category counts only. Passwords, tokens, raw traces, PIDs, process names and paths remain off the cloud archive."))
        self.timer=QTimer(self);self.timer.setInterval(30000);self.timer.timeout.connect(self.retry);self.timer.start()
        self.refresh_local(); self.refresh_controls()

    def refresh_local(self):
        try:
            self.records=cloud.local_records()
            fill(self.local,[(r["kind"],r["created_at"],r["record_id"]) for r in self.records])
        except Exception:
            self.status.setText("Local records unavailable; retry Refresh local.")

    def refresh_controls(self):
        signed=self.session is not None
        busy=self.worker is not None
        self.values[0].setText("Signed in" if signed else "Offline")
        self.values[0].setStyleSheet("color: #63dfbd;" if signed else "color: #a6b9cb;")
        for x in (self.url,self.key,self.email,self.password,self.login):x.setEnabled(not signed and not busy)
        for x in (self.logout,self.auto,self.queue,self.events,self.sync,self.fetch,self.clear):x.setEnabled(signed and not busy)
        if signed:
            try:
                stats=cloud.stats(self.client.url,self.session["owner"])
                self.values[1].setText(str(stats.get("pending",0)));self.values[2].setText(str(stats.get("sent",0)))
            except Exception: self.values[1].setText("—");self.values[2].setText("—")
        else:
            self.values[1].setText("—");self.values[2].setText("—")

    def sign_in(self):
        if self.worker:return
        if not getattr(self,"can_run",lambda:True)():self.status.setText("Wait for the running lab to complete.");return
        try:
            self.client=cloud.Client(self.url.text(),self.key.text())
            email=self.email.text().strip(); password=self.password.text()
            if not email or not password:raise cloud.CloudError("Enter the confirmed auth user's email and password.")
        except cloud.CloudError as e:self.status.setText(str(e));return
        self.password.clear()
        self.start("login",(email,password))

    def sign_out(self):
        if self.worker:return
        self.session=None; self.client=None; self.auto.setChecked(False);self.password.clear();self.key.clear()
        fill(self.remote,[]);self.status.setText("Disconnected locally. Pending records remain scoped to this account and project.")
        self.refresh_controls()

    def start(self, action, credentials=None):
        if self.worker or not self.client or (action!="login" and not self.session):return
        if not getattr(self,"can_run",lambda:True)():self.status.setText("Wait for the running lab to complete before connecting or syncing.");return
        self.worker=CloudWorker(self.client,action,self.session,credentials)
        self.worker.result.connect(self.done); self.worker.session_updated.connect(self.set_session)
        self.worker.failed.connect(self.on_error);self.worker.finished.connect(self.finish)
        self.status.setText({"login":"Authenticating…","sync":"Sending one bounded batch…","history":"Fetching private archive…"}[action])
        self.refresh_controls(); self.worker.start()

    def set_session(self,s): self.session=s
    def done(self,result):
        action,data=result
        if action=="login":
            self.session=data;self.status.setText("Signed in. Select records and queue them; nothing has been uploaded.")
        elif action=="sync":
            self.status.setText(f"Cloud accepted {data} queued record(s) (duplicates safely ignored)." if data else "No pending records.")
        else:
            fill(self.remote,[(r.get("kind",""),r.get("created_at",""),r.get("received_at",""),r.get("record_id","")) for r in data])
            self.status.setText(f"Loaded {len(data)} private cloud record(s).")

    def on_error(self,msg):
        self.status.setText(msg)
        if msg.startswith(("HTTP 400:","HTTP 401:","HTTP 403:","HTTP 404:")): self.auto.setChecked(False)
        if msg.startswith("HTTP 401:"):
            self.session=None;self.auto.setChecked(False);fill(self.remote,[])

    def finish(self):
        self.worker.deleteLater();self.worker=None;self.refresh_controls()

    def queue_selected(self):
        if not self.session or self.worker:return
        indexes=self.local.selectionModel().selectedRows()
        rows=[self.records[i.row()] for i in indexes if i.row()<len(self.records)]
        if not rows:self.status.setText("Select one or more local measurement rows.");return
        if QMessageBox.question(self,"Confirm cloud queue",f"Queue {len(rows)} selected numeric measurement summaries for this account? Raw traces and process details are excluded.")!=QMessageBox.StandardButton.Yes:return
        self.queue_rows(rows)

    def queue_events(self):
        if not self.session or self.worker:return
        if QMessageBox.question(self,"Confirm cloud queue","Queue a snapshot of total local event counts by category? No event messages or process identifiers are included.")!=QMessageBox.StandardButton.Yes:return
        try:self.queue_rows([cloud.event_summary()])
        except Exception:self.status.setText("Could not create event summary.")

    def queue_rows(self,rows):
        try:
            cloud.enqueue(self.client.url,self.session["owner"],rows)
            self.status.setText("Selected summaries queued locally. Click Sync queued records, or enable auto-retry.")
            self.refresh_controls()
        except Exception:self.status.setText("Could not queue records. Local benchmarks are unchanged.")

    def discard(self):
        if not self.session or self.worker:return
        if QMessageBox.question(self,"Discard pending","Discard unsent queued copies? Original local measurements and uploaded records will remain.")!=QMessageBox.StandardButton.Yes:return
        try:cloud.discard_pending(self.client.url,self.session["owner"]);self.refresh_controls();self.status.setText("Pending copies discarded.")
        except Exception:self.status.setText("Could not discard pending copies.")

    def retry(self):
        if self.session and not self.worker and self.auto.isChecked() and getattr(self,"can_run",lambda:True)():
            try:
                if cloud.stats(self.client.url,self.session["owner"]).get("pending",0):self.start("sync")
            except Exception:pass
