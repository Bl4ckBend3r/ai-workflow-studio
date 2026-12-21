import os
import tempfile
import time
import shutil
import unittest
from pathlib import Path

TEMP = tempfile.TemporaryDirectory()
os.environ['STUDIO_DATA_DIR'] = TEMP.name
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

def wf(*kinds):
    nodes = [{"id":f"n{i}","position":{"x":i*250,"y":0},"data":{"kind":k,"label":k,"text":"AI Studio" if k=="brief" else "", **({"duration":1,"format":"16:9","animation":"slide","text":"Test animacji"} if k=="video" else {})}} for i,k in enumerate(kinds)]
    return {"name":"test","nodes":nodes,"edges":[{"id":str(i),"source":f"n{i}","target":f"n{i+1}"} for i in range(len(nodes)-1)]}

def wait_for(run_id, states=("done","failed"), timeout=30):
    end=time.time()+timeout
    while time.time()<end:
        data=client.get('/api/runs/'+run_id).json()
        if data['status'] in states:return data
        time.sleep(.1)
    raise AssertionError('run did not reach expected state: '+str(data))

class WorkflowTests(unittest.TestCase):
    def test_proposal_builds_branches_and_checks_each_media_dependency(self):
        import json
        from unittest.mock import patch
        plan = {"name": "Dwie gałęzie", "steps": [
            {"kind": "brief", "after": []},
            {"kind": "approval", "after": [0]},
            {"kind": "audio", "after": [1]},
            {"kind": "image", "after": [1]},
            {"kind": "transcribe", "after": [2]},
            {"kind": "output", "after": [3, 4]},
        ]}
        request = {"provider": "codex", "brief": "Zaplanuj film", "consent": True}
        with patch("backend.main.run_agent", return_value={"text": json.dumps(plan)}):
            response = client.post("/api/propose", json=request)
        self.assertEqual(response.status_code, 200, response.text)
        proposal = response.json()
        self.assertEqual(proposal["models"], ["Whisper base.pt"])
        self.assertIn({"node": "p3", "format": "PNG"}, proposal["results"])
        self.assertEqual(
            proposal["workflow"]["edges"][-2:],
            [{"source": "p3", "target": "p5"}, {"source": "p4", "target": "p5"}],
        )
        self.assertLess(proposal["order"].index("p2"), proposal["order"].index("p4"))
        for invalid in ([0], [3], [True], [1, 1]):
            plan["steps"][3]["after"] = invalid
            with patch("backend.main.run_agent", return_value={"text": json.dumps(plan)}):
                self.assertEqual(client.post("/api/propose", json=request).status_code, 422)

    def test_cancel_stops_active_process(self):
        import sys
        from threading import Event
        from unittest.mock import patch
        from backend import main, processes

        stopped = Event()
        stop_process = processes.stop_process
        marker = Path(TEMP.name) / "child-started"
        script = "from pathlib import Path; import sys,time; Path(sys.argv[1]).touch(); time.sleep(20)"

        def render(data, text, folder, run_id, node_id):
            processes.run_command([sys.executable, "-c", script, str(marker)], folder, timeout=30)
            self.fail("Anulowany proces zakończył się bez wyjątku")

        def stop(process):
            stop_process(process)
            if process.poll() is not None:
                stopped.set()

        with patch.object(main, "render_video", side_effect=render), patch.object(processes, "stop_process", side_effect=stop):
            rid = client.post("/api/runs", json={"workflow": wf("video", "output"), "mode": "execute"}).json()["id"]
            deadline = time.monotonic() + 10
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(marker.exists())
            self.assertEqual(client.post(f"/api/runs/{rid}/cancel", json={}).status_code, 200)
            self.assertTrue(stopped.wait(8))
            state = wait_for(rid, ("cancelled",))
            self.assertEqual(state["steps"]["n0"]["state"], "cancelled")
            self.assertNotIn("n1", state["steps"])

    def test_archive(self):
        import io, zipfile
        from backend import main
        data=wf("brief","output")
        data["nodes"][0]["data"]["apiKey"]="forbidden"
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute"}).json()["id"]
        wait_for(rid)
        main.RUNS.pop(rid)
        main.restore()
        url=client.get("/api/runs/"+rid).json()["steps"]["n1"]["result"]["url"]
        self.assertEqual(client.get(url).text,"AI Studio")
        response=client.get("/api/archive?project=true&run_id="+rid)
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            self.assertEqual(len(z.namelist()),3)
            self.assertNotIn(b"forbidden",z.read(rid+"/workflow.json"))
        data["nodes"][0]["data"]["text"]="API_KEY=private"
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute"}).json()["id"]
        wait_for(rid)
        self.assertEqual(client.get("/api/archive?run_id="+rid).status_code,409)

    def test_composition(self):
        from backend.film import Film,composition
        self.assertIn("&lt;script&gt;",composition(Film(text="<script>",duration=1,scenes=1)))
        with self.assertRaises(ValueError):
            composition(Film(text="a",duration=1,scenes=2))

    @unittest.skipUnless(os.getenv("TEST_HF")=="1","Opt-in HyperFrames")
    def test_film(self):
        import subprocess
        data=wf("video")
        data["nodes"][0]["data"].update(engine="hyperframes",text="A\nB",scenes=2,duration=2,
                                      animation="Motion Graphics",fps=24,music=True,effects=True)
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute"}).json()["id"]
        run=wait_for(rid,timeout=420)
        self.assertEqual(run["status"],"done",run.get("error"))
        result=run["steps"]["n0"]["result"]
        self.assertEqual([x["codec_name"] for x in result["metadata"]["streams"]],["h264","aac"])
        path=Path(TEMP.name)/"runs"/rid/"n0"/"video.mp4"
        frames=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-vf","fps=1,scale=1:1",
            "-pix_fmt","rgb24","-f","rawvideo","-"],timeout=20)
        self.assertEqual(len(frames),6)
        self.assertGreater(abs(frames[1]-frames[4]),20)
        self.assertIn(b"index.html",client.get("/api/archive?project=true&run_id="+rid).content)

    def test_control(self):
        def start(*k):
            return client.post("/api/runs",json={"workflow":wf(*k),"mode":"execute"}).json()["id"]
        rid=start("brief","approval","output")
        wait_for(rid,("waiting",))
        self.assertEqual(client.post("/api/runs/"+rid+"/cancel",json={}).json()["status"],"cancelled")
        self.assertEqual(client.post("/api/runs/"+rid+"/decision",json={"approve":True}).status_code,409)
        from unittest.mock import patch
        with patch("backend.main.film.soundtrack",side_effect=ValueError("test")):
            rid=start("brief","audio")
            failed=wait_for(rid)
        self.assertEqual(failed["status"],"failed")
        client.post("/api/runs/"+rid+"/retry",json={})
        done=wait_for(rid)
        self.assertEqual(done["status"],"done")
        self.assertEqual(done["steps"]["n0"],failed["steps"]["n0"])
        self.assertTrue(client.get(done["steps"]["n1"]["result"]["url"]).content.startswith(b"RIFF"))

    @unittest.skipUnless(os.name == "nt" and os.getenv("TEST_HF") == "1"
                         and os.getenv("TEST_WINDOWS_TTS") == "1", "Opt-in HyperFrames and Windows TTS")
    def test_windows_voice_in_film(self):
        import io
        import wave
        import zipfile
        data = wf("video")
        data["nodes"][0]["data"].update(
            engine="hyperframes", text="Dzień dobry.\nDo widzenia.", scenes=2, duration=4,
            animation="Typografia", voice="pl-PL", fps=24,
        )
        rid = client.post("/api/runs", json={"workflow": data, "mode": "execute"}).json()["id"]
        run = wait_for(rid, timeout=420)
        self.assertEqual(run["status"], "done", run.get("error"))
        result = run["steps"]["n0"]["result"]
        self.assertEqual([x["codec_name"] for x in result["metadata"]["streams"]], ["h264", "aac"])
        archive = client.get("/api/archive?project=true&run_id=" + rid)
        with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
            with wave.open(io.BytesIO(bundle.read(f"{rid}/n0/sound.wav"))) as voice:
                scene_frames = 2 * voice.getframerate()
                for _ in range(2):
                    self.assertTrue(any(voice.readframes(scene_frames)))

    @unittest.skipUnless(os.getenv("TEST_HF") == "1", "Opt-in HyperFrames")
    def test_depth_templates_render_motion(self):
        import subprocess
        samples = []
        for animation in ("Parallax 2.5D", "Izometria"):
            with self.subTest(animation=animation):
                data = wf("video")
                data["nodes"][0]["data"].update(
                    engine="hyperframes", text="Scena", scenes=1, duration=1,
                    animation=animation, fps=24, subtitles=False,
                )
                rid = client.post("/api/runs", json={"workflow": data, "mode": "execute"}).json()["id"]
                run = wait_for(rid, timeout=420)
                self.assertEqual(run["status"], "done", run.get("error"))
                path = Path(TEMP.name) / "runs" / rid / "n0" / "video.mp4"
                frames = subprocess.check_output(
                    ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "fps=4,scale=32:18",
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], timeout=20,
                )
                frame_size = 32 * 18 * 3
                self.assertEqual(len(frames), frame_size * 4)
                first, second = frames[:frame_size], frames[frame_size:2 * frame_size]
                self.assertGreater(sum(abs(a - b) for a, b in zip(first, second)), 1000)
                samples.append(first)
        self.assertNotEqual(*samples)

    def test_connections(self):
        for k in [("brief","transcribe"),("output","file"),("unknown",)]:
            self.assertEqual(client.post("/api/runs",json={"workflow":wf(*k)}).status_code,422)
        data=wf("brief","condition","export")
        data["nodes"][1]["data"]["text"]="missing"
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute"}).json()["id"]
        self.assertEqual(wait_for(rid)["steps"]["n2"]["state"],"skipped")

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg unavailable")
    def test_png(self):
        rid=client.post("/api/runs",json={"workflow":wf("brief","image"),"mode":"execute"}).json()["id"]
        r=wait_for(rid)
        self.assertEqual(r["status"],"done",r.get("error"))
        self.assertIn(b"PNG",client.get(r["steps"]["n1"]["result"]["url"]).content[:8])

    def test_plan_and_catalog(self):
        from backend.main import proposal_graph
        from backend.catalog import verify
        for url in ("versions","package"):
            self.assertEqual(client.post("/api/"+url,json={"approve":False}).status_code,403)
        self.assertEqual(client.post("/api/propose",json={"brief":"Film","provider":"codex"}).status_code,403)
        graph={"name":"Test","steps":[{"kind":"brief"},{"kind":"approval"},
                {"kind":"video","text":"Test","duration":2,"scenes":1,"command":"bad"},{"kind":"output"}]}
        plan=proposal_graph(graph)
        self.assertNotIn("command",str(plan))
        self.assertIn("hyperframes",plan["tools"])
        graph["steps"][1]["kind"]="shell"
        with self.assertRaises(KeyError):
            proposal_graph(graph)
        with self.assertRaises(ValueError):
            verify(Path(__file__))
        self.assertIn("cpu",client.get("/api/system").json())
        self.assertTrue(all("missing" in t for t in client.get("/api/tools").json()))

    def test_document(self):
        data=wf("brief","export")
        data["nodes"][0]["data"]["text"]="<script>alert(1)</script>"
        data["nodes"][1]["data"]["document"]=True
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute"}).json()["id"]
        doc=client.get(wait_for(rid)["steps"]["n1"]["result"]["url"])
        self.assertIn("sandbox",doc.headers["Content-Security-Policy"])
        self.assertIn("&lt;script&gt;",doc.text)
        self.assertNotIn("<script>",doc.text)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_montage(self):
        data=wf("video","video","edit")
        data["edges"][0]["target"]="n2"
        data["nodes"][1]["data"]["text"]="Druga część"
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute"}).json()["id"]
        run=wait_for(rid,timeout=120)
        self.assertEqual(run["status"],"done",run.get("error"))
        meta=run["steps"]["n2"]["result"]["metadata"]
        self.assertAlmostEqual(float(meta["format"]["duration"]),2,delta=0.1)
        self.assertEqual(len(meta["streams"]),2)

    def test_gate_restart(self):
        from backend import main
        data=wf("brief","approval","export")
        data["nodes"][2]["data"]["label"]="Dokument końcowy"
        rid=client.post("/api/runs",json={"workflow":data,"mode":"execute","allow_external_ai":True}).json()["id"]
        wait_for(rid,("waiting",))
        main.RUNS.pop(rid)
        main.restore()
        self.assertFalse(main.RUNS[rid]["allow_external_ai"])
        state=client.get("/api/runs/"+rid).json()
        self.assertEqual(state["steps"]["n1"]["review"][0]["label"],"Dokument końcowy")
        self.assertEqual(client.post("/api/runs/"+rid+"/decision",json={"approve":"true"}).status_code,422)
        client.post("/api/runs/"+rid+"/decision",json={"approve":True})
        self.assertEqual(wait_for(rid)["status"],"done")
        data["edges"].append({"source":"n2","target":"n1"})
        self.assertEqual(client.post("/api/validate",json=data).status_code,422)

    def test_persistence(self):
        data=wf('brief','output')
        r=client.post('/api/workflows',json=data); self.assertEqual(r.status_code,201)
        id=r.json()['id']; data['name']='updated'
        self.assertEqual(client.put('/api/workflows/'+id,json=data).status_code,200)
        self.assertTrue(any(x['id']==id and x['name']=='updated' for x in client.get('/api/workflows').json()))
    def test_cycle(self):
        data=wf('brief','output'); data['edges'].append({'source':'n1','target':'n0'})
        self.assertEqual(client.post('/api/runs',json={'workflow':data}).status_code,422)
    def test_preview_no_render(self):
        r=client.post('/api/runs',json={'workflow':wf('brief','video','output'),'mode':'preview'})
        result=wait_for(r.json()['id']); self.assertEqual(result['status'],'done'); self.assertNotIn('artifact',result['steps']['n1']['result'])
    def test_approval_and_rejection(self):
        r=client.post('/api/runs',json={'workflow':wf('brief','approval','output'),'mode':'execute'})
        id=r.json()['id']; result=wait_for(id,('waiting',)); self.assertNotIn('n2',result['steps'])
        self.assertEqual(client.post(f'/api/runs/{id}/decision',json={'approve':False}).status_code,200)
        self.assertEqual(client.get('/api/runs/'+id).json()['status'],'rejected')
    def test_agent_denied(self):
        data=wf('brief','agent');data['nodes'][1]['data']['provider']='claude'
        r=client.post('/api/runs',json={'workflow':data,'mode':'execute'})
        result=wait_for(r.json()['id']);self.assertEqual(result['status'],'failed');self.assertIn('not authorized',result['error'])
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
    def test_real_render_after_approval(self):
        r=client.post('/api/runs',json={'workflow':wf('brief','approval','video','output'),'mode':'execute'})
        id=r.json()['id'];wait_for(id,('waiting',));client.post(f'/api/runs/{id}/decision',json={'approve':True})
        result=wait_for(id);self.assertEqual(result['status'],'done',result)
        video=result['steps']['n2']['result']; self.assertEqual(video['metadata']['streams'][0]['width'],1280)
        self.assertGreater(len(client.get(video['artifact']).content),1024)
    def test_untrusted_origin(self):
        r=client.post('/api/workflows',json=wf('brief'),headers={'Origin':'https://example.com'})
        self.assertEqual(r.status_code,403)

if __name__=='__main__':unittest.main()
