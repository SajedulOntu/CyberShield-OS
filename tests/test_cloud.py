import json
import os
import tempfile
import unittest
import uuid
from unittest.mock import patch
from app import cloud

PROJECT="https://example.supabase.co"
KEY="sb_publishable_abcdefghijklmnopqrstuvwxyz"
OWNER=str(uuid.uuid4())
OTHER=str(uuid.uuid4())

def sample():
    return {"record_id":str(uuid.uuid4()),"created_at":"2026-12-19T18:00:00+00:00",
            "kind":"sync","version":"0.4","payload":{
            "untraced":{"baseline":{"ms":40.5,"cpu_ms":39,"calls":0,"runs":[{"path":"private/path"}]},
                        "optimized":{"ms":40.2,"cpu_ms":0.23,"calls":1}},
            "trace_summary":"secret path /home/example",
            "trace_call_comparison":[["futex",2,0,4,1]],"workload":{"path":"private"}}}

class CloudTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"LOCALAPPDATA":self.tmp.name})
        self.env.start()
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()

    def test_config_rejects_secrets_insecure_and_redirect_targets(self):
        self.assertEqual(cloud.config(PROJECT,KEY),(PROJECT,KEY))
        for a,b in [(PROJECT,"sb_secret_example"),("http://example.supabase.co",KEY),
                    ("https://example.supabase.co.evil.example",KEY),(PROJECT+"/path",KEY)]:
            with self.assertRaises(cloud.CloudError):cloud.config(a,b)

    def test_sanitizer_no_raw_metadata(self):
        row=cloud.sanitize(sample())
        output=json.dumps(row)
        for forbidden in ("private","secret","trace_summary","runs","futex"):
            self.assertNotIn(forbidden,output)
        self.assertEqual(row["payload"]["baseline"]["ms"],40.5)
        self.assertEqual(row["payload"]["traced_totals"]["optimized_calls"],4)
        self.assertEqual(row["payload"]["trace_scope"],"all_syscalls")

    def test_durable_idempotent_scoped_outbox(self):
        r=cloud.sanitize(sample())
        cloud.enqueue(PROJECT,OWNER,[r,r])
        self.assertEqual(cloud.stats(PROJECT,OWNER),{"pending":1})
        self.assertEqual(cloud.pending(PROJECT,OTHER),[])
        self.assertEqual(cloud.pending("https://other.supabase.co",OWNER),[])
        pending=cloud.pending(PROJECT,OWNER)
        self.assertEqual(pending[0]["owner_id"],OWNER)
        cloud.mark_sent(PROJECT,OWNER,pending)
        self.assertEqual(cloud.stats(PROJECT,OWNER),{"sent":1})
        cloud.enqueue(PROJECT,OWNER,[r])
        self.assertEqual(cloud.pending(PROJECT,OWNER),[])

    def test_discard_preserves_sent(self):
        a,b=cloud.sanitize(sample()),cloud.sanitize(sample())
        cloud.enqueue(PROJECT,OWNER,[a]);cloud.mark_sent(PROJECT,OWNER,cloud.pending(PROJECT,OWNER))
        cloud.enqueue(PROJECT,OWNER,[b]);cloud.discard_pending(PROJECT,OWNER)
        self.assertEqual(cloud.stats(PROJECT,OWNER),{"sent":1})

    def test_batch_bound(self):
        cloud.enqueue(PROJECT,OWNER,[cloud.sanitize(sample()) for _ in range(24)])
        self.assertEqual(len(cloud.pending(PROJECT,OWNER)),20)

    def test_transport_uses_owner_token_idempotency(self):
        c=cloud.Client(PROJECT,KEY)
        with patch.object(c,"request") as request:
            c.upload([{"owner_id":OWNER}],{"token":"user-jwt"})
            args=request.call_args.args
            self.assertEqual(args[0],"POST")
            self.assertIn("on_conflict=owner_id,record_id",args[1])
            self.assertEqual(args[3],"user-jwt")
            self.assertIn("ignore-duplicates",args[4])

    def test_auth_refresh_scope(self):
        c=cloud.Client(PROJECT,KEY)
        with patch.object(c,"request",return_value={"access_token":"new","refresh_token":"newr","expires_in":3600,"user":{"id":OWNER}}):
            s=c.refresh_if_needed({"expires":0,"refresh":"old","owner":OWNER})
            self.assertEqual(s["token"],"new")
            with self.assertRaises(cloud.CloudError):c.refresh_if_needed({"expires":0,"refresh":"old","owner":OTHER})

    def test_event_summary_excludes_message(self):
        from app.core import log_event
        log_event("Benchmark","private test PID 123")
        log_event("Unknown private path","secret")
        s=cloud.event_summary()
        self.assertEqual(s["payload"]["counts"],{"Benchmark":1,"Other":1})
        self.assertNotIn("private",json.dumps(s))

if __name__=="__main__":unittest.main()
