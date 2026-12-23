import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend import comfyui, image_video, main, reel, scene_generator, storyboard
from test_comfyui import png
from test_workflow import client


class SmartReelTests(unittest.TestCase):
    def test_planner_requires_consent_and_calls_agent_once(self):
        body = dict(provider="codex",brief="Zimowy las",scenes=2)
        plan = dict(style="Snow, cool shadows",scenes=[
            dict(text="Las",visualPrompt="Snowy forest"),
            dict(text="Dalej",visualPrompt="Snowy path",motionPrompt="Slow camera push"),
        ])
        with patch.object(main,"run_agent",return_value={"text":json.dumps(plan)}) as agent:
            self.assertEqual(client.post("/api/reel/plan",json=body).status_code,403)
            agent.assert_not_called()
            response = client.post("/api/reel/plan",json=dict(body,consent=True))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["scenes"][1]["motionPrompt"],"Slow camera push")
            agent.assert_called_once()

    def test_gpu_preflight_releases_on_switch_and_respects_external_queue(self):
        provider = Mock(origin=comfyui.DEFAULT)
        device = lambda free: [dict(type="cuda",freeBytes=free*comfyui.GIB)]
        phases = []
        with patch.object(comfyui,"GPU_MODELS",{provider.origin:"sdxl"}), patch.object(comfyui.time,"sleep"):
            provider.devices.side_effect = [device(3),device(14)]
            provider.json.return_value = dict(queue_running=[],queue_pending=[])
            with comfyui.gpu_job(provider,"ltx",lambda phase,_:phases.append(phase),minimum=8,release_retained=True):
                provider.request.assert_called_once_with("POST","/free",dict(unload_models=True,free_memory=True))
                self.assertEqual(comfyui.GPU_MODELS[provider.origin],"ltx")
            self.assertEqual(phases,["checking_vram","releasing_vram"])
            provider.devices.side_effect = [device(14)]
            provider.json.return_value = dict(queue_running=[[1,"external"]],queue_pending=[])
            with self.assertRaisesRegex(comfyui.ComfyError,"zajęta"):
                with comfyui.gpu_job(provider,"wan",lambda *_:None,minimum=10,release_retained=True):
                    self.fail("GPU job entered with external work queued")
            self.assertEqual(provider.request.call_count,1)

    def test_presets_batch_sd_xl_and_fall_back_without_changing_scene_times(self):
        board, _ = storyboard.build([
            dict(id="intro",text="A",duration=4,visualPrompt="Forest",motionPrompt="Pan right"),
            dict(id="middle",text="B",duration=6,visualPrompt="Path"),
            dict(id="outro",text="C",duration=5,visualPrompt="Stream",motionPrompt="Pull back"),
        ],"")
        for production, model in (("fast",None),("quality","ltxv-2b"),("premium","wan22-5b")):
            with self.subTest(preset=production), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                folder = root/"runs"/"run"/"scenes"
                folder.mkdir(parents=True)
                calls, events = [], []

                def still(params, cli, dest, cache, progress, *, filename, minimum_vram):
                    self.assertEqual(minimum_vram,scene_generator.SDXL.vram_gib)
                    self.assertTrue(params.prompt.endswith("One shared style"))
                    calls.append(("image",params.seed))
                    (dest/filename).write_bytes(png())
                    return True

                def video(params, cli, root, dest, item, progress, *, filename, release_retained):
                    self.assertTrue(release_retained)
                    self.assertEqual(item["metadata"]["sceneId"],"intro")
                    calls.append(("video",params.model))
                    if production=="quality":
                        raise comfyui.ComfyError("Video model unavailable")
                    (dest/filename).write_bytes(b"\x00\x00\x00\x20ftypmp42")
                    return dict(cacheHit=True)

                params = comfyui.Settings(model=scene_generator.SDXL.filename,width=256,height=256)
                with patch.object(comfyui,"generate",side_effect=still), patch.object(image_video,"generate",side_effect=video):
                    result, clock, files = scene_generator.populate(
                        root,"run","scenes",board,[],params,"One shared style",
                        lambda entry,phase,**detail:events.append((entry["id"],phase)),
                        production=production)
                self.assertEqual([x["duration"] for x in result["scenes"]],[4,6,5])
                self.assertEqual(clock["duration"],15)
                self.assertEqual([x[0] for x in calls],["image"]*3 + (["video"] if model else []))
                self.assertEqual(len({entry[1] for entry in calls[:3]}),3)
                if model:
                    self.assertEqual(calls[-1],("video",model))
                if production=="quality":
                    self.assertTrue(result["scenes"][0]["motionFallback"])
                    self.assertIn(("intro","motion_fallback"),events)
                if production=="premium":
                    self.assertIn("motionAsset",result["scenes"][0])
                with patch.object(reel.media,"probe",return_value={
                    "streams":[{"codec_type":"video"}],"format":{"duration":2}
                }):
                    scenes = reel.compile_scenes(reel.Settings(),reel.timeline(result,clock),
                                                 [(x["type"],x) for x in files],root,None,folder,result["scenes"])
                self.assertEqual([x["duration"] for x in scenes],[4,6,5])
                self.assertEqual([layer["role"] for layer in scenes[0]["layers"]],
                                 ["image","video","text"] if production=="premium" else ["image","text"])
