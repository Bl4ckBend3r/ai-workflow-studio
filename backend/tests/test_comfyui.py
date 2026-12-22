import json
import os
import struct
import time
import unittest
import zlib
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from backend import artifacts, comfyui, reel
from test_workflow import client, wait_for


def png(width=256, height=256):
    def chunk(tag, data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))

    header = struct.pack(">IIBBBBB",width,height,8,2,0,0,0)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)
            +chunk(b"IDAT",zlib.compress(bytes((1+3*width)*height)))+chunk(b"IEND",b""))


class MockAPI:
    """Mock the local HTTP boundary and exercise the real adapter and workflow runner."""
    def __init__(self, mode="success"):
        self.mode = mode
        self.calls = []
        self.job = None
        self.prompt = None
        self.polls = 0

    def request(self, method, path, body=None, limit=None, **options):
        self.calls.append((method,path,body))
        if path=="/system_stats":
            value = dict(system={},devices=[dict(name="GPU",type="cuda",vram_free=1024,vram_total=2048)])
        elif path=="/object_info/CheckpointLoaderSimple":
            value = dict(CheckpointLoaderSimple=dict(input=dict(required=dict(ckpt_name=[["model.safetensors"],{}]))))
        elif path=="/object_info/KSampler":
            value = {"KSampler":{"input":{"required":{"sampler_name":["COMBO",{"options":["euler","dpmpp_2m"]}]}}}}
        elif path=="/prompt":
            self.prompt, self.job = body["prompt"],body["prompt_id"]
            value = {"prompt_id":self.job}
        elif path==f"/history/{self.job}":
            self.polls += 1
            if self.mode=="error":
                value = {self.job:dict(status=dict(status_str="error",messages=[
                    ["execution_error",{"exception_type":"OutOfMemoryError","exception_message":"private"}]
                ]))}
            elif self.mode=="running" or self.polls==1:
                value = {}
            else:
                prefix = self.prompt[comfyui.OUTPUT]["inputs"]["filename_prefix"]
                value = {self.job:dict(status=dict(completed=True),outputs={comfyui.OUTPUT:dict(
                    images=[dict(filename=prefix+"_00001_.png",subfolder="",type="output")])})}
        elif path=="/queue":
            value = dict(queue_running=[[1,self.job]],queue_pending=[])
        elif path==f"/api/jobs/{self.job}/cancel":
            value = {"cancelled":True}
        elif path.startswith("/view?"):
            filename = parse_qs(urlsplit(path).query)["filename"][0]
            assert filename.endswith("_00001_.png")
            return png()
        else:
            raise AssertionError((method,path,body))
        return json.dumps(value).encode()


def graph(**changes):
    settings = dict(prompt="Kadr", negative="szum", model="model.safetensors", width=256,height=256)
    settings.update(changes)
    return {"name":"ComfyUI","nodes":[{"id":"picture","data":{"kind":"text_to_image","comfy":settings}}],
            "edges":[]}


def start(data, mode="execute"):
    response = client.post("/api/runs",json={"workflow":data,"mode":mode})
    assert response.status_code==202, response.text
    return response.json()["id"]


class ComfyTests(unittest.TestCase):
    def test_only_http_loopback_and_no_redirects(self):
        for url in ("https://127.0.0.1:8188","http://127.0.0.1.evil:8188","http://192.168.1.2:8188",
                    "http://localhost:8188/base","http://a@localhost:8188","http://localhost:8188?x=1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                comfyui.Client(url)
        adapter = comfyui.Client("http://localhost:8188")
        with patch.object(comfyui.http.client,"HTTPConnection") as factory:
            http = factory.return_value
            http.getresponse.return_value.status = 302
            with self.assertRaisesRegex(comfyui.ComfyError,"302"):
                adapter.json("GET","/system_stats")
            factory.assert_called_once_with("127.0.0.1",8188,timeout=7)
            http.request.assert_called_once()

    def test_invalid_workflow_parameters_and_simulation(self):
        for invalid in (dict(width=513),dict(seed=-1),dict(model="../a"),dict(graph={}),dict(cfg=101),dict(sampler="../custom")):
            response = client.post("/api/validate",json=graph(**invalid))
            self.assertEqual(response.status_code,422,response.text)
        with patch.object(comfyui.Client,"request",side_effect=AssertionError("network not expected")):
            result = wait_for(start(graph(),"preview"))
        self.assertEqual(result["status"],"done")
        self.assertNotIn("artifacts",result["steps"]["picture"]["result"])

    def test_connected_server_can_fail_to_list_models(self):
        adapter = comfyui.Client()
        with patch.object(adapter,"json",return_value={"system":{},"devices":[]}), patch.object(
                adapter,"models",side_effect=comfyui.ComfyError("Brak listy modeli")):
            status = adapter.status()
        self.assertTrue(status["connected"])
        self.assertEqual(status["models"],[])
        self.assertIn("modeli",status["error"])
        self.assertEqual(comfyui.queue_ids([[3,"last"],[1,"first"],[2,"second"]]),["first","second","last"])

    def test_poll_deadline_limits_requests_and_waiting(self):
        adapter = comfyui.Client()
        phases = []
        elapsed = [0.0]
        with (patch.object(adapter,"json",return_value={}) as request,
              patch.object(comfyui.time,"monotonic",side_effect=lambda:elapsed[0]),
              patch.object(comfyui.time,"sleep",side_effect=lambda seconds:elapsed.__setitem__(0,elapsed[0]+seconds))):
            with self.assertRaisesRegex(comfyui.ComfyError,"limit oczekiwania"):
                adapter.wait("job",lambda *phase:phases.append(phase),timeout=0.03)
        self.assertIn(("queued",None),phases)
        self.assertTrue(all(0 < call.kwargs["timeout"] <= 0.03 for call in request.call_args_list))

    def test_connectivity_generation_typed_image_and_cache(self):
        api = MockAPI()
        with patch.object(comfyui.Client,"request",side_effect=api.request), patch.dict(
                os.environ,{"STUDIO_COMFYUI_URL":"http://127.0.0.1:38188"}):
            status = client.get("/api/comfyui").json()
            self.assertTrue(status["connected"])
            self.assertEqual(status["models"],["model.safetensors"])
            self.assertIn("dpmpp_2m",status["samplers"])
            self.assertEqual(status["devices"][0]["freeBytes"],1024)
            first = wait_for(start(graph(seed=17)))
            self.assertEqual(first["status"],"done",first.get("error"))
            first_result = first["steps"]["picture"]["result"]
            self.assertEqual(first_result["artifacts"][0]["type"],"image")
            self.assertEqual(client.get(first_result["url"]).content,png())
            self.assertFalse(first_result["metadata"]["cacheHit"])
            self.assertEqual(api.prompt["3"]["inputs"]["text"],"szum")
            self.assertEqual(api.prompt["5"]["inputs"]["seed"],17)
            self.assertEqual(api.prompt["5"]["inputs"]["cfg"],7.0)
            self.assertEqual(api.prompt["5"]["inputs"]["sampler_name"],"euler")
            self.assertEqual(len(api.prompt),7)
            second = wait_for(start(graph(seed=17)))
            self.assertTrue(second["steps"]["picture"]["result"]["metadata"]["cacheHit"])
            self.assertEqual(sum(p=="/prompt" for _,p,_ in api.calls),1)
            other = wait_for(start(graph(seed=18)))
            self.assertFalse(other["steps"]["picture"]["result"]["metadata"]["cacheHit"])
            self.assertEqual(sum(p=="/prompt" for _,p,_ in api.calls),2)

    def test_cfg_and_sampler_are_validated_and_part_of_the_cache_key(self):
        api = MockAPI()
        with patch.object(comfyui.Client,"request",side_effect=api.request), patch.dict(
                os.environ,{"STUDIO_COMFYUI_URL":"http://127.0.0.1:38191"}):
            options = {"cfg":4.5,"sampler":"dpmpp_2m"}
            run = wait_for(start(graph(**options)))
            self.assertEqual(run["status"],"done",run.get("error"))
            self.assertEqual(api.prompt["5"]["inputs"]["cfg"],4.5)
            self.assertEqual(api.prompt["5"]["inputs"]["sampler_name"],"dpmpp_2m")
            for other in ({"cfg":5,"sampler":"dpmpp_2m"},{"cfg":4.5,"sampler":"euler"}):
                run = wait_for(start(graph(**other)))
                self.assertFalse(run["steps"]["picture"]["result"]["metadata"]["cacheHit"])
            blocked = wait_for(start(graph(sampler="unknown")))
            self.assertIn("sampler",blocked["error"])
            self.assertEqual(sum(path=="/prompt" for _,path,_ in api.calls),3)

    def test_generated_png_is_delivered_to_reel_scene(self):
        api = MockAPI()
        data = graph()
        data["nodes"] += [
            {"id":"board","data":{"kind":"storyboard","board":[{"text":"Kadr","duration":1}]}},
            {"id":"reel","data":{"kind":"reel","reel":{"placements":[
                {"scene":1,"role":"image","source":"picture"}]}}},
        ]
        data["edges"] = [
            {"source":"board","target":"reel","sourceHandle":"timeline","targetHandle":"timeline"},
            {"source":"picture","target":"reel","sourceHandle":"image","targetHandle":"image"},
        ]
        verified = []

        def verify_input(settings, received, root, folder):
            image = next(item for port,item in received if port=="image")
            self.assertEqual(artifacts.locate(root,image).read_bytes(),png())
            compiled = reel.compile_scenes(settings,[reel.storyboard.Scene(text="Kadr",duration=1)],
                                           received,root,None,folder)
            self.assertEqual(compiled[0]["layers"][0]["path"],artifacts.locate(root,image))
            verified.append(image)
            raise RuntimeError("Stop after verifying the Reel input")

        with patch.object(comfyui.Client,"request",side_effect=api.request), patch.object(
                reel,"render",side_effect=verify_input), patch.dict(
                    os.environ,{"STUDIO_COMFYUI_URL":"http://127.0.0.1:38192"}):
            result = wait_for(start(data))
        self.assertEqual(result["steps"]["picture"]["state"],"done")
        self.assertEqual(result["error"],"Stop after verifying the Reel input")
        self.assertEqual(verified[0]["type"],"image")

    def test_error_and_unknown_checkpoint(self):
        api = MockAPI("error")
        with patch.object(comfyui.Client,"request",side_effect=api.request), patch.dict(
                os.environ,{"STUDIO_COMFYUI_URL":"http://127.0.0.1:38189"}):
            unknown = wait_for(start(graph(model="missing.safetensors")))
            self.assertIn("nie jest dostępny",unknown["error"])
            self.assertIsNone(api.job)
            failed = wait_for(start(graph()))
        self.assertEqual(failed["status"],"failed")
        self.assertIn("OutOfMemoryError",failed["error"])
        self.assertNotIn("private",failed["error"])

    def test_cancel_only_the_submitted_job(self):
        api = MockAPI("running")
        with patch.object(comfyui.Client,"request",side_effect=api.request), patch.dict(
                os.environ,{"STUDIO_COMFYUI_URL":"http://127.0.0.1:38190"}):
            run_id = start(graph())
            deadline = time.monotonic()+5
            url = f"/api/runs/{run_id}"
            while time.monotonic()<deadline:
                step = client.get(url).json()["steps"].get("picture",{})
                if step.get("progress",{}).get("phase")=="running":
                    break
                time.sleep(.025)
            else:
                self.fail("No running progress")
            self.assertEqual(client.post(url+"/cancel",json={}).status_code,200)
            while time.monotonic()<deadline:
                run = client.get(url).json()
                if run["steps"]["picture"]["progress"]["phase"]=="cancel_accepted":
                    break
                time.sleep(.025)
            else:
                self.fail("No scoped cancellation")
            self.assertEqual(run["status"],"cancelled")
        self.assertIn(("POST",f"/api/jobs/{api.job}/cancel",{}),api.calls)
        self.assertFalse(any(path=="/interrupt" for _,path,_ in api.calls))

    def test_legacy_cancel_only_dequeues(self):
        adapter = comfyui.Client()
        with patch.object(comfyui.Client,"request",side_effect=[comfyui.ComfyError("old server",404),b""]) as call:
            self.assertEqual(adapter.cancel("own-job"),"legacy")
            self.assertEqual(call.call_args.args,("POST","/queue",{"delete":["own-job"]}))
