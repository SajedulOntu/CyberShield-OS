"""Separate fast host telemetry from expensive process enumeration."""
import os
import threading
import time
import psutil
from PyQt6.QtCore import QThread, pyqtSignal
from app.collector import ProcessState

class Monitor(QThread):
    snapshot=pyqtSignal(dict)
    error=pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.stop_event=threading.Event()
        self.process_lock=threading.Lock()
        self.rows=[]; self.alerts=[]; self.process_ms=None
        self.process_timestamp=None; self.process_generation=0
        self.process_error=None; self.backend="Initializing"; self.fallback_reason=None

    def process_loop(self):
        state=ProcessState(); interval=4
        while not self.stop_event.is_set():
            try:
                rows,alerts,elapsed=state.collect()
                with self.process_lock:
                    self.rows=rows; self.alerts.extend(alerts); self.process_ms=elapsed
                    self.process_timestamp=time.monotonic(); self.process_generation+=1
                    self.process_error=None; self.backend=state.backend; self.fallback_reason=state.fallback_reason
                # Rate cap: never continuously enumerate at high load.
                interval=max(4,min(12,elapsed/1000*3))
            except Exception as exc:
                with self.process_lock:self.process_error=str(exc)
            self.stop_event.wait(interval)

    def run(self):
        worker=threading.Thread(target=self.process_loop,daemon=True)
        worker.start()
        cores=psutil.cpu_count() or 1
        own=psutil.Process()
        own.cpu_percent(None); psutil.cpu_percent(None)
        sample=0; disk=None; disk_at=0
        try:
            while not self.stop_event.is_set():
                started=time.perf_counter()
                try:
                    vm=psutil.virtual_memory()
                    if disk is None or started-disk_at>=10:
                        disk=psutil.disk_usage(os.path.abspath(os.sep)); disk_at=started
                    cpu=psutil.cpu_percent(None)
                    self_cpu=own.cpu_percent(None)/cores
                    self_rss=own.memory_info().rss/1048576
                    with self.process_lock:
                        rows=self.rows; alerts=list(self.alerts); self.alerts.clear()
                        process_ms=self.process_ms; stamp=self.process_timestamp
                        generation=self.process_generation; process_error=self.process_error; backend=self.backend; fallback=self.fallback_reason
                    sample+=1
                    self.snapshot.emit(dict(cpu=cpu,ram=vm.percent,disk=disk.percent,
                        mem_used=vm.total-vm.available,mem_total=vm.total,disk_total=disk.total,
                        cores=cores,processes=rows,alerts=alerts,sample_ms=(time.perf_counter()-started)*1000,
                        sample=sample,process_ms=process_ms,process_age=None if stamp is None else time.monotonic()-stamp,
                        generation=generation,self_cpu=self_cpu,self_rss=self_rss,process_error=process_error,backend=backend,fallback=fallback))
                except Exception as e:self.error.emit(str(e))
                self.stop_event.wait(max(.1,1-(time.perf_counter()-started)))
        finally:
            self.stop_event.set()
            worker.join(timeout=2)
    def stop(self):
        self.stop_event.set()
