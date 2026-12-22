import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import comfyui, image_video, main, model_manager, reel, storyboard
from test_comfyui import start
from test_image_video import VideoAPI
from test_workflow import client, wait_for


def graph(model="wan22-5b", **changes):
    settings = dict(model=model, width=256, height=256, fps=8)
    settings.update(changes)
    return dict(name="Text-to-Video",nodes=[dict(id="clip",data=dict(kind="text_to_video",textVideo=settings))],edges=[])


def with_storyboard(workflow):
    workflow["nodes"].insert(0,dict(id="board",data=dict(kind="storyboard",board=[
        dict(id="opening",text="Wstęp",visualPrompt="First shot",duration=2),
        dict(id="outro",text="Koniec",visualPrompt="Camera pulls back",duration=1),
    ])))
    workflow["edges"].append(dict(source="board",target="clip",sourceHandle="json"))
    return workflow


class TextVideoTests(unittest.TestCase):
    def test_native_text_templates_and_model_capability(self):
        for key in ("wan22-5b","ltxv-2b"):
            with self.subTest(model=key):
                settings = image_video.TextSettings(model=key,prompt="A forest",negative="Fog",seed=21,steps=12,cfg=4)
                model = model_manager.VIDEO_MODELS[key]
                self.assertIn("image_to_video",model.video_tasks)
                self.assertIn("text_to_video",model.video_tasks)
                files = dict(((model.folder,model.filename),*model.dependencies))
                prompt = image_video.build(settings,files,None,"studio_video")
                self.assertFalse({"LoadImage","ImageFromBatch","LTXVImgToVideo"} &
                                 {node["class_type"] for node in prompt.values()})
                self.assertEqual(prompt["pos"]["inputs"]["text"],"A forest")
                self.assertEqual(prompt["neg"]["inputs"]["text"],"Fog")
                self.assertEqual(prompt["sample"]["inputs"]["cfg"],4)
                if key=="wan22-5b":
                    self.assertEqual(prompt["latent"]["class_type"],"Wan22ImageToVideoLatent")
                    self.assertNotIn("start_image",prompt["latent"]["inputs"])
                    self.assertEqual(prompt["sample"]["inputs"]["steps"],12)
                    self.assertEqual(prompt["sample"]["inputs"]["seed"],21)
                else:
                    self.assertEqual(prompt["latent"]["class_type"],"EmptyLTXVLatentVideo")
                    self.assertEqual(prompt["condition"]["inputs"]["positive"],["pos",0])
                    self.assertEqual(prompt["schedule"]["inputs"]["latent"],["latent",0])
                    self.assertEqual(prompt["schedule"]["inputs"]["steps"],12)
                    self.assertEqual(prompt["sample"]["inputs"]["noise_seed"],21)
                self.assertLessEqual(settings.estimated_gib(model),16)

    def test_scene_selection_validation_and_preview(self):
        for wf in (graph(sceneId="unconnected"),graph(strength=.3),graph(model="wan2.1"),
                   graph(duration=6)):
            self.assertEqual(client.post("/api/validate",json=wf).status_code,422)
        wf = with_storyboard(graph())
        with patch.object(comfyui.Client,"request",side_effect=AssertionError("ComfyUI during preview")):
            self.assertEqual(wait_for(start(wf,"preview"))["status"],"done")
            run = wait_for(start(wf))
            self.assertEqual(run["status"],"failed")
            self.assertIn("Wybierz ID sceny",run["error"])
        board = dict(scenes=[dict(text="Fallback caption",duration=6)])
        with self.assertRaisesRegex(ValueError,"od 1 do 5"):
            image_video.TextSettings().for_scene(board)
        self.assertEqual(image_video.TextSettings(duration=2).for_scene(board).prompt,"Fallback caption")
        with self.assertRaisesRegex(ValueError,"Brak sceny"):
            image_video.TextSettings(sceneId="missing").for_scene(board)

    def test_text_port_uses_input_and_never_uploads(self):
        wf = graph()
        wf["nodes"].insert(0,dict(id="brief",data=dict(kind="brief",text="A lantern floats upward")))
        wf["edges"].append(dict(source="brief",target="clip"))
        with patch.object(image_video,"generate",side_effect=ValueError("test stop")) as generate:
            run = wait_for(start(wf))
        self.assertEqual(run["error"],"test stop")
        self.assertEqual(generate.call_args.args[0].prompt,"A lantern floats upward")
        self.assertIsNone(generate.call_args.args[4])

    def test_running_text_job_cancels_and_releases_worker(self):
        server = VideoAPI(mode="running")
        with patch.object(comfyui.Client,"request",side_effect=server.request), patch.object(
                image_video,"resolve_tool",return_value="existing-tool"):
            run = start(graph(prompt="Moving clouds"))
            deadline = time.monotonic()+8
            while time.monotonic()<deadline:
                status = client.get(f"/api/runs/{run}").json()
                if status["steps"].get("clip",{}).get("progress",{}).get("phase")=="running":
                    break
                time.sleep(.05)
            else:
                self.fail(status)
            self.assertEqual(client.post(f"/api/runs/{run}/cancel",json={}).status_code,200)
            deadline = time.monotonic()+5
            while time.monotonic()<deadline:
                with main.LOCK:
                    if run not in main.WORKERS:
                        break
                time.sleep(.05)
            else:
                self.fail("Anulowany worker nie zakończył pracy")
        step = client.get(f"/api/runs/{run}").json()["steps"]["clip"]
        self.assertEqual(step["state"],"cancelled")
        self.assertEqual(step["progress"]["phase"],"cancel_accepted")
        self.assertEqual([path for method,path,_ in server.calls if method=="POST" and path.endswith("/cancel")],
                         [f"/api/jobs/{server.job}/cancel"])
        self.assertEqual(server.uploads,[])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Brak FFmpeg lub FFprobe")
    def test_storyboard_mocked_inference_real_mp4_cache_and_reel(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)/"fixture.webm"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=256x256:r=8",
                            "-frames:v","9","-c:v","libvpx-vp9",str(source)],check=True,timeout=30)
            server = VideoAPI(clip=source.read_bytes())
        wf = with_storyboard(graph("ltxv-2b",sceneId="outro"))
        wf["nodes"].append(dict(id="reel",data=dict(kind="reel",reel=dict(
            placements=[dict(scene=2,role="video",source="clip")]))))
        wf["edges"] += [dict(source="board",target="reel",sourceHandle="timeline"),
                        dict(source="clip",target="reel",sourceHandle="video")]

        def verify_reel(settings, received, root, folder):
            board = reel.read_json(root/"runs"/folder.parent.name/"board"/"storyboard.json")
            scenes = storyboard.scenes_of(board["scenes"])
            compiled = reel.compile_scenes(settings,scenes,received,root,None,folder)
            self.assertEqual(compiled[1]["layers"][0]["length"],1.125)
            (folder/"video.mp4").write_bytes(b"mocked reel output")
            return dict(scenes=2,cacheHits=0), []

        with patch.object(comfyui.Client,"request",side_effect=server.request), patch.object(
                reel,"render",side_effect=verify_reel), patch.object(
                main,"run_agent",side_effect=AssertionError("Unexpected LLM")):
            first = wait_for(start(wf))
            self.assertEqual(first["status"],"done",first.get("error"))
            video = first["steps"]["clip"]["result"]["artifacts"][0]
            self.assertEqual(video["type"],"video")
            self.assertEqual(video["metadata"]["sceneId"],"outro")
            self.assertEqual(video["metadata"]["streams"][0]["codec_name"],"h264")
            self.assertEqual(client.get(video["url"]).content[4:8],b"ftyp")
            self.assertEqual(server.graphs[0]["pos"]["inputs"]["text"],"Camera pulls back")
            self.assertEqual(server.graphs[0]["latent"]["inputs"]["length"],9)
            second = wait_for(start(wf))
            self.assertEqual(second["status"],"done",second.get("error"))
            self.assertTrue(second["steps"]["clip"]["result"]["metadata"]["cacheHit"])
            self.assertEqual(len(server.graphs),1)
            self.assertEqual(server.uploads,[])
