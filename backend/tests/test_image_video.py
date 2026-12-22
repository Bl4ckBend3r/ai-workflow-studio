import json
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from backend import comfyui, image_video, model_manager, reel, storyboard
from test_comfyui import MockAPI, png, start
from test_workflow import client, wait_for


class VideoAPI(MockAPI):
    def __init__(self, *, free=16, missing=None, clip=None, mode="success"):
        super().__init__(mode)
        self.free, self.missing, self.clip = free, missing, clip
        self.uploads, self.graphs = [], []

    def request(self, method, path, body=None, **options):
        if path=="/system_stats":
            value = dict(system={},devices=[dict(type="cuda",vram_free=self.free*2**30,vram_total=16*2**30)])
        elif path.startswith("/object_info/"):
            kind = path.split("/")[-1]
            fields = {}
            for model in model_manager.VIDEO_MODELS.values():
                for folder, filename in ((model.folder,model.filename),*model.dependencies):
                    loader, key = image_video.LOADERS[folder]
                    if loader==kind:
                        names = fields.setdefault(key,[[],{}])[0]
                        name = "nested/"+filename
                        if filename!=self.missing and name not in names:
                            names.append(name)
            if kind=="CheckpointLoaderSimple":
                fields.setdefault("ckpt_name",[[],{}])[0].append("model.safetensors")
            if kind in ("KSampler","KSamplerSelect"):
                fields["sampler_name"] = [["euler","uni_pc"],{}]
            value = {kind:dict(input=dict(required=fields))}
        elif path=="/upload/image":
            assert options["content_type"].startswith("multipart/form-data; boundary=")
            self.uploads.append(body)
            match = re.search(rb'filename="(studio_[a-f0-9]{32}\.png)"',body)
            assert match and png() in body
            value = dict(name=match[1].decode(),type="input",subfolder="")
        elif path=="/prompt":
            self.graphs.append(body["prompt"])
            self.polls = 0
            return super().request(method,path,body,**options)
        elif path==f"/history/{self.job}" and image_video.OUTPUT in self.prompt and self.mode=="success":
            self.polls += 1
            prefix = self.prompt[image_video.OUTPUT]["inputs"]["filename_prefix"]
            value = {self.job:dict(status=dict(completed=True),outputs={image_video.OUTPUT:dict(
                images=[dict(filename=prefix+"_00001_.webm",subfolder="",type="output")])})}
        elif path.startswith("/view?") and image_video.OUTPUT in self.prompt:
            filename = parse_qs(urlsplit(path).query)["filename"][0]
            assert filename.endswith("_00001_.webm")
            return self.clip
        else:
            return super().request(method,path,body,**options)
        return json.dumps(value).encode()


def graph(model="wan22-5b", **changes):
    settings = dict(model=model,prompt="A slow camera pan",width=256,height=256,fps=8,duration=1.)
    settings.update(changes)
    return dict(name="Image-to-Video",nodes=[
        dict(id="image",data=dict(kind="text_to_image",comfy=dict(
            model="model.safetensors",prompt="Reference",width=256,height=256))),
        dict(id="clip",data=dict(kind="image_to_video",imageVideo=settings)),
    ],edges=[dict(source="image",target="clip",sourceHandle="image")])


class ImageVideoTests(unittest.TestCase):
    def test_templates_match_native_families_and_bound_inputs(self):
        for key, latent, stride in (("wan22-5b","Wan22ImageToVideoLatent",4),("ltxv-2b","LTXVImgToVideo",8)):
            with self.subTest(model=key):
                settings = image_video.Settings(model=key,fps=24,duration=2.5,seed=123)
                model = model_manager.VIDEO_MODELS[key]
                template = image_video.build(settings,dict(((model.folder,model.filename),*model.dependencies)),
                                             "studio_image.png","studio_video")
                self.assertEqual(template["latent"]["class_type"],latent)
                self.assertEqual(settings.geometry()[3]%stride,1)
                sample = template["sample"]["inputs"]
                self.assertEqual(sample["seed" if stride==4 else "noise_seed"],123)
                self.assertEqual(template["decode"]["inputs"]["vae"],["vae",0] if stride==4 else ["model",2])
                self.assertEqual(template[image_video.OUTPUT]["inputs"]["fps"],24)
                default = image_video.Settings(model=key)
                standard = image_video.Settings(model=key,preset="standard")
                self.assertLess(default.estimated_gib(model),standard.estimated_gib(model))
        for changes in (dict(model="any"),dict(width=258),dict(fps=31),dict(strength=.5),dict(graph={})):
            response = client.post("/api/validate",json=graph(**changes))
            self.assertEqual(response.status_code,422,response.text)
        wf = graph()
        wf["edges"] = []
        self.assertEqual(client.post("/api/validate",json=wf).status_code,422)

    def test_dependency_and_vram_fail_before_a_video_upload(self):
        for api, error in ((VideoAPI(free=4),"VRAM"),(VideoAPI(missing="wan2.2_vae.safetensors"),"wan2.2_vae")):
            with self.subTest(error=error), patch.object(comfyui.Client,"request",side_effect=api.request), patch.object(
                    image_video,"resolve_tool",return_value="existing-tool"):
                run = wait_for(start(graph()))
                self.assertEqual(run["status"],"failed",run.get("error"))
                self.assertIn(error,run["steps"]["clip"]["error"])
                self.assertEqual(api.uploads,[])
                self.assertFalse(any(image_video.OUTPUT in prompt for prompt in api.graphs))

    def test_preview_and_cancel_only_the_video_job(self):
        wf = graph()
        with patch.object(comfyui.Client,"request",side_effect=AssertionError("ComfyUI during preview")):
            self.assertEqual(wait_for(start(wf,"preview"))["status"],"done")

        class CancelAPI(VideoAPI):
            def request(self, method, path, body=None, **options):
                if path=="/prompt":
                    self.mode = "running" if image_video.OUTPUT in body["prompt"] else "success"
                return super().request(method,path,body,**options)

        server = CancelAPI()
        with patch.object(comfyui.Client,"request",side_effect=server.request), patch.object(
                image_video,"resolve_tool",return_value="existing-tool"):
            run = start(wf)
            deadline = time.monotonic()+8
            while time.monotonic()<deadline:
                status = client.get(f"/api/runs/{run}").json()
                if status["steps"].get("clip",{}).get("progress",{}).get("phase")=="running":
                    break
                time.sleep(.05)
            else:
                self.fail(status)
            self.assertEqual(client.post(f"/api/runs/{run}/cancel",json={}).status_code,200)
            while time.monotonic()<deadline:
                status = client.get(f"/api/runs/{run}").json()
                if status["steps"]["clip"]["progress"]["phase"]=="cancel_accepted":
                    break
                time.sleep(.05)
            else:
                self.fail(status)
            calls = [path for method,path,_ in server.calls if method=="POST" and path.endswith("/cancel")]
            self.assertEqual(calls,[f"/api/jobs/{server.job}/cancel"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Brak FFmpeg lub FFprobe")
    def test_http_boundary_real_mp4_cache_and_reel_delivery(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)/"fixture.webm"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=256x256:r=8",
                            "-frames:v","9","-c:v","libvpx-vp9",str(source)],check=True,timeout=30)
            server = VideoAPI(clip=source.read_bytes())
        upload = client.post("/api/media",content=png(),
                             headers={"content-type":"application/octet-stream","x-filename":"reference.png"})
        self.assertEqual(upload.status_code,201,upload.text)
        wf = graph("ltxv-2b")
        wf["nodes"][0]["data"] = dict(kind="media",asset=upload.json()["asset"],assetType="image")
        wf["nodes"] += [
            dict(id="board",data=dict(kind="storyboard",board=[dict(text="Kadr",duration=1)])),
            dict(id="reel",data=dict(kind="reel",reel=dict(placements=[dict(scene=1,role="video",source="clip")]))),
        ]
        wf["edges"] += [dict(source="board",target="reel",sourceHandle="timeline"),
                        dict(source="clip",target="reel",sourceHandle="video")]

        def verify_reel(settings, received, root, folder):
            scenes = [storyboard.Scene(text="Kadr",duration=1)]
            compiled = reel.compile_scenes(settings,scenes,received,root,None,folder)
            self.assertEqual(compiled[0]["layers"][0]["length"],1.125)
            (folder/"video.mp4").write_bytes(b"mocked reel render")
            return dict(scenes=1,cacheHits=0), []

        with patch.object(comfyui.Client,"request",side_effect=server.request), patch.object(
                reel,"render",side_effect=verify_reel):
            result = wait_for(start(wf))
            self.assertEqual(result["status"],"done",result.get("error"))
            video = result["steps"]["clip"]["result"]["artifacts"][0]
            self.assertEqual(video["type"],"video")
            self.assertEqual(video["metadata"]["streams"][0]["codec_name"],"h264")
            self.assertEqual(video["metadata"]["streams"][0]["r_frame_rate"],"8/1")
            self.assertEqual(client.get(video["url"]).content[4:8],b"ftyp")
            self.assertEqual(len(server.uploads),1)
            self.assertEqual(server.graphs[0]["model"]["inputs"]["ckpt_name"],"nested/ltx-video-2b-v0.9.5.safetensors")
            again = wait_for(start(wf))
            self.assertEqual(again["status"],"done",again.get("error"))
            self.assertTrue(again["steps"]["clip"]["result"]["metadata"]["cacheHit"])
            self.assertEqual(len(server.uploads),1)
