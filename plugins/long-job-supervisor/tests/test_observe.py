import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from supervisor import JobStore, SupervisorError, build_parser
from process_identity import require_process_identity

class ObserveTest(unittest.TestCase):
    def test_external_process_keeps_running_and_observation_does_not_claim_exit_status(self):
        with tempfile.TemporaryDirectory() as d:
            target = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2); raise SystemExit(7)"])
            store = JobStore(Path(d) / "state")
            identity = require_process_identity(target.pid)
            args = dict(name="external", cwd=d, command=[], observation={"pid":target.pid,"start_ticks":identity["start_ticks"]}, request_id="observe-test-123")
            job = store.start_job(**args)
            self.assertTrue(job["observation_only"])
            self.assertIsNone(target.poll())
            replay = store.start_job(**args)
            self.assertEqual(job["process"], replay["process"])
            self.assertEqual(target.wait(timeout=6), 7)
            event = store.wait_any([job["job_id"]])
            self.assertTrue(event["observation_only"])
            self.assertEqual(event["reason"], "external_process_ended")
            self.assertIn("exit code is unknown", event["detail"])
            result=json.loads(Path(job["paths"]["result"]).read_text())
            self.assertIsNone(result["target_exit_code"])
            self.assertTrue(store.start_job(**args)["observation_only"])
            store.ack_event(job["job_id"],event["event_id"])
            for _ in range(100):
                if not store.inspect_job(job["job_id"])["process_state"]["active"]: break
                time.sleep(.02)
            store.clean_job(job["job_id"])
    def test_wrong_identity_rejected_without_registration(self):
        with tempfile.TemporaryDirectory() as d:
            store=JobStore(Path(d)/"state")
            with self.assertRaises(SupervisorError):
                store.start_job(name="wrong",cwd=d,command=[],observation={"pid":os.getpid(),"start_ticks":1})
            self.assertEqual(list(store.jobs_root.iterdir()),[])
    def test_observe_schema_requires_start_identity(self):
        a=build_parser().parse_args(["observe","--name","existing","--cwd","/tmp","--pid","123","--start-ticks","456"])
        self.assertEqual(a.start_ticks,456)
    def test_observation_cannot_launch_command(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SupervisorError):
                JobStore(Path(d)/"state").start_job(name="wrong",cwd=d,command=["bad"],observation={"pid":1,"start_ticks":1})

class NodeRouteTest(unittest.TestCase):
    def test_recorded_node_is_used_for_status_and_wait(self):
        from remote import RemoteClient
        client=RemoteClient.__new__(RemoteClient)
        client.via=None
        client.node=None
        client.locator_path=lambda _: Path(__file__)
        client.locator=lambda _: {"target":"head","state_root":"/state","node":"10.0.0.2"}
        calls=[]
        def rpc(action,**kwargs):
            calls.append((action,kwargs))
            return {"job_id":"external-123", "event_type":"completed"}
        client.rpc=rpc
        client.inspect_job("external-123")
        client.wait_any(["external-123"])
        self.assertTrue(all(k["node"]=="10.0.0.2" for _,k in calls))

    def test_transport_does_not_require_a_local_control_socket(self):
        from remote import RemoteClient
        from unittest.mock import patch, MagicMock
        client=RemoteClient.__new__(RemoteClient)
        client.target="head"; client.node=None; client.via=None; client.local=Path("/project/.local")
        client.config={"targets":{"head":{"ssh_alias":"head-alias"}},"supervisor":{"python":"python3","entry":"/runtime/remote.py","state_root":"/state"}}
        process=MagicMock(); process.communicate.return_value=("{}", ""); process.returncode=0; process.poll.return_value=0
        with patch("remote.subprocess.Popen",return_value=process) as launch:
            client.rpc("capabilities")
        argv=launch.call_args.args[0]
        self.assertIn("-oControlMaster=no",argv)
        self.assertIn("-oControlPath=none",argv)
        self.assertNotIn("-oStrictHostKeyChecking=no",argv)


class ObservationDiagnosticsTest(unittest.TestCase):
    def test_empty_monitor_contract_does_not_touch_event_storage(self):
        from monitoring import MonitorEngine
        from unittest.mock import patch
        with patch('monitoring.read_json', side_effect=AssertionError('unexpected read')), patch('monitoring.locked_events', side_effect=AssertionError('unexpected lock')):
            MonitorEngine(Path('/unused'), {'monitors': []}, 123).tick()

    def test_observation_error_preserves_traceback_without_claiming_target_failure(self):
        from unittest.mock import patch
        from durable import atomic_write_json
        from worker import observe_process
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            registration={'job_id':'diagnostic-test', 'observation':{'pid':123,'start_ticks':456}, 'monitors':[]}
            atomic_write_json(root/'events.json', {'events':[], 'next_event_id':1})
            with patch('worker.process_identity', side_effect=[{'pid':123,'start_ticks':456,'state_code':'R'},None]), patch('worker.MonitorEngine.tick', side_effect=FileNotFoundError(2,'No such file or directory')), patch('worker.time.sleep'):
                self.assertEqual(observe_process(root, registration),0)
            events=json.loads((root/'events.json').read_text())['events']
            self.assertEqual([e['event_type'] for e in events],['supervisor_error','completed'])
            self.assertIn('FileNotFoundError',events[0]['evidence']['traceback'])
            self.assertIn('engine.tick()',events[0]['evidence']['traceback'])
            self.assertIsNone(json.loads((root/'result.json').read_text())['target_exit_code'])
