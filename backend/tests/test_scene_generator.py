import json
import uuid
import unittest
from threading import Event, Thread
from unittest.mock import patch

from backend import comfyui, reel, storyboard
from test_comfyui import MockAPI, png, start
from test_workflow import client, wait_for
from backend.main import DATA


def graph(model, *, with_media=False):
    scenes = [
        dict(id="opening", text="First", duration=1, visualPrompt="Mountain"),
        dict(id="close", text="Last", duration=2.25, visualPrompt="Forest"),
    ]
    nodes = [
        dict(id="board", data=dict(kind="storyboard", board=scenes)),
        dict(id="generate", data=dict(kind="scene_generator", sceneGenerator=dict(style="Ink"),
                                     comfy=dict(model=model, width=256, height=256, seed=13))),
    ]
    edges = [dict(source="board", target="generate", sourceHandle="json")]
    if with_media:
        asset = uuid.uuid4().hex
        folder = DATA / "media"
        folder.mkdir(exist_ok=True)
        (folder / f"{asset}.png").write_bytes(png())
        (folder / f"{asset}.meta").write_text(json.dumps(
            dict(type="image", name="Manual", format="png", metadata={})), encoding="utf-8")
        scenes.insert(1, dict(id="manual", text="Middle", duration=3, mediaSource="media"))
        nodes.append(dict(id="media", data=dict(kind="media", asset=asset, assetType="image")))
        edges.append(dict(source="media", target="generate"))
    return dict(name="Scenes", nodes=nodes, edges=edges)


class SceneTests(unittest.TestCase):
    def test_population_reel_contract_cache_and_selected_regeneration(self):
        wf = graph("model.safetensors", with_media=True)
        wf["nodes"].append(dict(id="reel", data=dict(kind="reel", reel=dict(fps=24))))
        for port in ("timeline", "image"):
            wf["edges"].append(dict(source="generate", target="reel", sourceHandle=port))
        api = MockAPI()

        def verify_reel(settings, received, root, folder):
            board = reel.read_json(root / "runs" / folder.parent.name / "generate" / "storyboard.json")
            clock = reel.read_json(root / "runs" / folder.parent.name / "generate" / "timeline.json")
            scenes = reel.timeline(board,clock)
            compiled = reel.compile_scenes(settings, scenes, received, root, None, folder, board["scenes"])
            self.assertEqual([x["duration"] for x in compiled], [1,3,2.25])
            self.assertEqual([x["id"] for x in compiled], ["opening","manual","close"])
            self.assertEqual([x["layers"][0]["node"] for x in compiled], ["generate","media","generate"])
            (folder/"video.mp4").write_bytes(b"mocked render")
            return dict(scenes=3, cacheHits=0), []

        def submissions():
            return [body["prompt"] for method,path,body in api.calls if method=="POST" and path=="/prompt"]

        with patch.object(comfyui.Client,"request",side_effect=api.request), patch.object(
                reel,"render",side_effect=verify_reel) as render:
            run = start(wf)
            first = wait_for(run)
            self.assertEqual(first["status"],"done",first)
            first_rows = first["steps"]["generate"]["scenes"]
            self.assertEqual(first_rows["manual"]["phase"],"preserved")
            self.assertEqual(len(submissions()),2)
            self.assertEqual(submissions()[0]["2"]["inputs"]["text"],"Mountain\nInk")
            first_seeds = [q["5"]["inputs"]["seed"] for q in submissions()]
            self.assertNotEqual(*first_seeds)
            board_url = first["steps"]["generate"]["result"]["url"]
            board = client.get(board_url).json()
            self.assertEqual(board["scenes"][1]["visualAsset"]["node"],"media")
            preview = first_rows["opening"]["artifact"]["url"]
            self.assertEqual(client.get(preview).content,png())

            again = wait_for(start(wf))
            self.assertEqual(again["steps"]["generate"]["scenes"]["opening"]["phase"],"cached")
            self.assertEqual(len(submissions()),2)
            response = client.post(f"/api/runs/{run}/scenes/generate/regenerate",json={"scenes":["manual"]})
            self.assertEqual(response.status_code,422,response.text)
            response = client.post(f"/api/runs/{run}/scenes/generate/regenerate",json={"scenes":["close"],
                "edited":{"id":"close","text":"Close","duration":2.25,"visualPrompt":"Edited ending"}})
            self.assertEqual(response.status_code,202,response.text)
            regenerated = wait_for(response.json()["id"])
            self.assertEqual(regenerated["status"],"done",regenerated)
            self.assertEqual(set(regenerated["steps"]), {"generate"})
            self.assertEqual(render.call_count,2)
            rows = regenerated["steps"]["generate"]["scenes"]
            self.assertEqual(rows["opening"]["artifact"]["url"],preview)
            self.assertEqual(rows["close"]["phase"],"generated")
            self.assertEqual(len(submissions()),3)
            self.assertNotEqual(submissions()[2]["5"]["inputs"]["seed"],first_seeds[1])
            self.assertEqual(submissions()[2]["2"]["inputs"]["text"],"Edited ending\nInk")

    def test_validation_preview_and_per_scene_failure(self):
        wf = graph("model.safetensors")
        with self.assertRaisesRegex(ValueError,"unikalne"):
            storyboard.build([dict(text="A",duration=1,id="same")]*2,"")
        self.assertEqual(client.post("/api/validate",json={**wf,"edges":[]}).status_code,422)
        with patch.object(comfyui.Client,"request",side_effect=AssertionError("ComfyUI in simulation")):
            self.assertEqual(wait_for(start(wf,"preview"))["status"],"done")

        wf["nodes"][0]["data"]["board"][0]["visualPrompt"] = "Failure"
        api = MockAPI("error")
        with patch.object(comfyui.Client,"request",side_effect=api.request):
            rejected = wait_for(start(wf))
        rows = rejected["steps"]["generate"]["scenes"]
        self.assertEqual(rejected["status"],"failed")
        self.assertIn("OutOfMemoryError",rows["opening"]["error"])
        self.assertEqual(rows["close"]["phase"],"pending")

    def test_serializes_gpu_jobs_between_different_runs(self):
        entered, release = Event(), Event()
        submissions = []

        def infer(settings, cli, target, output, progress):
            submissions.append(settings.prompt)
            if settings.prompt=="First":
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("GPU test deadline")
            comfyui.write_png(output,png())

        wf_a, wf_b = graph("model.safetensors"), graph("model.safetensors")
        for wf, prompt in ((wf_a,"First"),(wf_b,"Second")):
            wf["nodes"][0]["data"]["board"] = [dict(id="only",text=prompt,visualPrompt=prompt,duration=1)]
            wf["nodes"][1]["data"]["sceneGenerator"] = {}
        with patch.object(comfyui,"infer",side_effect=infer):
            first = start(wf_a)
            try:
                self.assertTrue(entered.wait(5))
                second = start(wf_b)
                waiting = Event()

                def observe():
                    for _ in range(40):
                        snapshot = client.get(f"/api/runs/{second}").json()
                        step = snapshot["steps"].get("generate",{})
                        if step.get("scenes",{}).get("only",{}).get("phase")=="gpu_wait":
                            waiting.set()
                            return
                        if release.wait(.1):
                            return

                monitor = Thread(target=observe)
                monitor.start()
                try:
                    self.assertTrue(waiting.wait(4))
                    self.assertEqual(submissions,["First"])
                finally:
                    release.set()
                    monitor.join(5)
            finally:
                release.set()
            self.assertEqual(wait_for(first)["status"],"done")
            self.assertEqual(wait_for(second)["status"],"done")
            self.assertEqual(submissions,["First","Second"])

    def test_import_structured_storyboard(self):
        entries = [dict(id="shot",text="Scene",duration=1.5,visualPrompt="A cat")]
        response = client.post("/api/media",content=json.dumps(dict(version=1,scenes=entries)),
                               headers={"content-type":"application/octet-stream","x-filename":"shots.json"})
        self.assertEqual(response.status_code,201,response.text)
        asset = response.json()["asset"]
        self.assertEqual(client.get(f"/api/media/{asset}").json()["scenes"],[dict(entries[0],index=1)])
