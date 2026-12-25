import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend import comfyui, image_video, main, reel, scene_generator, storyboard
from test_comfyui import png
from test_workflow import client


class SmartReelTests(unittest.TestCase):
    def test_composition_processes_and_engine_selection(self):
        steps = [("Woda paruje","evaporation"),("Chmury","clouds"),("Deszcz","rain"),("Rzeka","river")]
        rows = [dict(text=line,narration=line,duration=2.5,productionMode="hybrid",
                     visual={"renderer":"remotion" if i==1 else "hyperframes-2",
                             "composition":{"lighting":"dawn","character":True}})
                for i,(line,_) in enumerate(steps)]
        board,clock = storyboard.build(rows,"")
        with tempfile.TemporaryDirectory() as temporary, patch.object(comfyui,"generate") as generate:
            root = Path(temporary)
            board,clock,media = scene_generator.populate(root,"run","scenes",board,[],comfyui.Settings(),"",Mock())
            generate.assert_not_called()
            self.assertFalse(media)
            settings = reel.Settings(editorial=True,showTitles=False)
            scenes = reel.compile_scenes(settings,reel.timeline(board,clock),[],root,None,root,board["scenes"])
            self.assertEqual([x["visual"]["composition"]["process"] for x in scenes],[name for _,name in steps])
            self.assertEqual(scenes[1]["visual"]["renderer"],"remotion")
            self.assertEqual(sum(s["frames"] for s in scenes),300)
            html = reel.reel_visual.composition(scenes[0],360,640,reel.reel_visual.PRESETS["cinematic"],settings.captionStyle)
            self.assertIn("class=\"world\"",html)
            self.assertIn("function foreground",html)
            self.assertIn("function cloud",html)
            self.assertIn("function lake",html)

    def test_data_labels_are_escaped_in_composition_and_preview(self):
        scene = dict(text="Wykres",duration=3,productionMode="motion",
                     visual={"bars":[dict(label="</script><script>",value=32)]})
        result = client.post("/api/reel/visual-preview",json=scene)
        self.assertEqual(result.status_code,200,result.text[:100])
        html = result.json()["html"]
        self.assertNotIn("</script><script>",html)
        self.assertIn("function chart",html)
        self.assertIn("32.0",html)
        scene["visual"]["composition"] = {"process":"arbitrary"}
        self.assertEqual(client.post("/api/reel/visual-preview",json=scene).status_code,422)

    def test_speech_boundaries_preserve_polish_phrases(self):
        from backend import reel_audio
        line = "Gdy ubywa chlorofilu, pojawiają się żółte i pomarańczowe odcienie."
        words = [dict(text=word,start=i*.5,end=(i+1)*.5) for i,word in enumerate(line.split())]
        cues = reel_audio.aligned_cues(dict(text=line,start=0,end=5),words)
        self.assertEqual(cues[1]["start"],1.5)
        self.assertTrue(cues[1]["text"].startswith("pojawiają się"))
        self.assertEqual(" ".join(c["text"] for c in cues),line)

    def test_legacy_fit_never_stretches_or_cuts_voice(self):
        scenes = storyboard.scenes_of([dict(text="A",duration=5),dict(text="B",duration=2)])
        settings = reel.Settings(fps=24,editorial=True,voice="pl-PL",fitSpeech=True)
        with patch.object(reel.narration,"synthesize",return_value=[Path("a.wav"),Path("b.wav")]), \
             patch.object(reel.narration,"run_command") as runner, patch.object(reel,"probe",side_effect=[
                {"streams":[{"codec_type":"audio","duration":length}]} for length in (1.5,2.5)]):
            output = reel.compile_scenes(settings,scenes,[],Path("."),None,Path("."))
            runner.assert_not_called()
            self.assertEqual([s["duration"] for s in output],[5,2.5])
            self.assertEqual([s["captions"][0]["end"] for s in output],[1.5,2.5])

    def test_local_neural_speech_is_loopback_only(self):
        import io
        import wave
        from backend import narration
        stream = io.BytesIO()
        with wave.open(stream,"wb") as wav:
            wav.setparams((1,2,22050,0,"NONE",""))
            wav.writeframes(b"\0\0"*100)
        voice = narration.Voice(provider="local",style="expressive",speaker="pl",port=8086)
        with patch.object(narration.http.client,"HTTPConnection") as conn:
            result = conn.return_value.getresponse.return_value
            result.status = 200
            result.read.return_value = stream.getvalue()
            self.assertEqual(narration.local_speech(voice,"Kropla"),stream.getvalue())
            conn.assert_called_once_with("127.0.0.1",8086,timeout=60)
            self.assertEqual(conn.return_value.request.call_args.args[1],"/v1/audio/speech")
            result.status = 302
            with self.assertRaises(ValueError):
                narration.local_speech(voice,"Kropla")

    def test_production_modes_without_ai_images(self):
        modes = ["2d","whiteboard","motion","3d"]
        rows = [dict(text="Liść",narration="Liść",duration=2,productionMode=mode) for mode in modes]
        board,clock = storyboard.build(rows,"")
        with tempfile.TemporaryDirectory() as temporary, patch.object(comfyui,"generate") as generate:
            root = Path(temporary)
            populated, clock, files = scene_generator.populate(root,"run","scenes",board,[],comfyui.Settings(),
                                                                "",Mock(),production="fast")
            generate.assert_not_called()
            self.assertEqual(files,[])
            settings = reel.Settings(showTitles=False,editorial=True)
            scenes = reel.compile_scenes(settings,reel.timeline(populated,clock),[],root,None,root,populated["scenes"])
            self.assertEqual([x["visual"]["renderer"] for x in scenes],
                             ["hyperframes-2","hyperframes-2","remotion","blender"])
            self.assertEqual([x["productionMode"] for x in scenes],modes)
            self.assertEqual(scenes[-1]["visual"]["blender"]["template"],"leaf")

    def test_footage_requires_import_and_ai_video_uses_text_adapter(self):
        board,_ = storyboard.build([dict(text="Rzeka",duration=2,productionMode="documentary")],"")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            folder = root/"runs"/"run"/"scenes"
            folder.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError,"nagranie"):
                scene_generator.populate(root,"run","scenes",board,[],comfyui.Settings(),"",Mock())
            board["scenes"][0].update(productionMode="generative",visualPrompt="Flowing river")
            (folder/"scene-01.mp4").write_bytes(b"fixture")
            with patch.object(image_video,"generate",return_value=dict(cacheHit=True)) as generate:
                _,_,files = scene_generator.populate(root,"run","scenes",board,[],comfyui.Settings(),"",Mock(),
                                                     production="premium")
                self.assertIsNone(generate.call_args.args[4])
                self.assertEqual(generate.call_args.args[0].model,"wan22-5b")
                self.assertEqual(files[0]["type"],"video")

    def test_natural_speech_uses_recorded_lengths(self):
        scenes = storyboard.scenes_of([dict(text="A",duration=5),dict(text="B",duration=5)])
        settings = reel.Settings(fps=24,editorial=True,voice="pl-PL",naturalSpeech=True,fitSpeech=True)
        with patch.object(reel.narration,"synthesize",return_value=[Path("a.wav"),Path("b.wav")]), \
             patch.object(reel.narration,"run_command") as fit, patch.object(reel,"probe",side_effect=[
                {"streams":[{"codec_type":"audio","duration":length}]} for length in (1.5,2.5)]):
            output = reel.compile_scenes(settings,scenes,[],Path("."),None,Path("."))
            fit.assert_not_called()
            self.assertEqual([s["duration"] for s in output],[1.75,2.5])
            self.assertEqual(output[0]["captions"][0]["end"],1.5)

    def test_auto_plan_guided_json_and_normalization(self):
        body = dict(provider="local",brief="Jesień",duration=30,scenes=4,automatic=True,
                    local=dict(endpoint="http://127.0.0.1:8080/v1",model="bielik",managed=True,contextLength=4096))
        plan = dict(style="Golden light",scenes=[dict(narration=f" Zdanie   {i} ",visualPrompt="leaf") for i in range(4)])
        with patch("backend.local_llm.planner_server"), \
             patch("backend.local_llm.Endpoint.models",return_value=["bielik"]), \
             patch("backend.local_llm.Endpoint.request",return_value={"choices":[{"message":{"content":json.dumps(plan)}}]}) as request:
            for _ in range(2):
                result = client.post("/api/reel/plan",json=body)
                self.assertEqual(result.status_code,200,result.text)
                scenes = result.json()["scenes"]
                self.assertEqual(scenes[0]["text"],"Zdanie 0")
                self.assertEqual(len({s["visualPrompt"] for s in scenes}),4)
            request.assert_called_once()
            schema = request.call_args.args[1]["response_format"]["schema"]["properties"]["scenes"]
            self.assertEqual((schema["minItems"],schema["maxItems"]),(4,4))
        self.assertEqual(client.post("/api/reel/plan",json=dict(body,provider="claude",consent=True)).status_code,422)

    def test_concurrent_auto_submission_reuses_running_job(self):
        workflow = dict(name="Test",nodes=[dict(id="gen",data=dict(kind="scene_generator",sceneGenerator={"autoCheck":True}))],
                        edges=[],budget=None,resourceId="first")
        run = dict(id="one",workflow=workflow,order=["gen"],mode="execute",status="running")
        duplicate = dict(run,id="two",workflow=dict(workflow,resourceId="second"))
        with patch.object(main,"RUNS",{"one":run}):
            self.assertEqual(main.enqueue_run(duplicate),{"id":"one"})

    def test_unusable_still_is_replaced_with_a_new_seed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            folder = root/"runs"/"run"/"scenes"
            folder.mkdir(parents=True)
            board,_ = storyboard.build([dict(text="Ocean",duration=5,visualPrompt="Sea")],"")
            seeds = []
            def still(params,*args,**kwargs):
                seeds.append(params.seed)
                (folder/kwargs["filename"]).write_bytes(png())
            params = comfyui.Settings(model=scene_generator.SDXL.filename,width=256,height=256)
            with patch.object(comfyui,"generate",side_effect=still), \
                 patch.object(scene_generator,"check_still",side_effect=[ValueError("Blank"),None]):
                result,_,files = scene_generator.populate(root,"run","scenes",board,[],params,"",Mock(),
                                                          production="fast",auto_check=True)
            self.assertEqual(len(set(seeds)),2)
            self.assertEqual(result["scenes"][0]["variation"],1)
            self.assertEqual(files[0]["metadata"]["seed"],seeds[1])

    def test_production_plan_cache_and_distinct_shots(self):
        body = dict(provider="local",brief="Woda",duration=30,scenes=4,style="Makro",
                    local=dict(endpoint="http://127.0.0.1:8080/v1",model="bielik",managed=True,contextLength=4096))
        plan = dict(style="Blue",scenes=[dict(text=str(i),narration=f"Zdanie {i}",visualPrompt=f"Shot {i}")
                                        for i in range(4)])
        with patch("backend.local_llm.planner_server") as runtime, \
             patch("backend.local_llm.Endpoint.models",return_value=["bielik"]), \
             patch("backend.local_llm.Endpoint.request",return_value={"choices":[{"message":{"content":json.dumps(plan)}}]}) as request:
            for _ in range(2):
                result = client.post("/api/reel/plan",json=body)
                self.assertEqual(result.status_code,200,result.text)
            runtime.assert_called_once()
            request.assert_called_once()
            self.assertIn("Makro",request.call_args.args[1]["messages"][0]["content"])
            plan["scenes"][1]["visualPrompt"] = "Shot 0"
            request.return_value = {"choices":[{"message":{"content":json.dumps(plan)}}]}
            self.assertEqual(client.post("/api/reel/plan",json=dict(body,brief="Rzeka")).status_code,422)

    def test_invalid_motion_keeps_still(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            folder = root/"runs"/"run"/"scenes"
            folder.mkdir(parents=True)
            board,_ = storyboard.build([dict(text="Ocean",duration=5,visualPrompt="Sea",motionPrompt="Pan")],"")
            def still(*args,**kwargs):
                (folder/kwargs["filename"]).write_bytes(png())
            def broken(*args,**kwargs):
                (folder/kwargs["filename"]).write_bytes(b"broken")
                return {"cacheHit":True}
            params = comfyui.Settings(model=scene_generator.SDXL.filename,width=256,height=256)
            with patch.object(comfyui,"generate",side_effect=still),patch.object(image_video,"generate",side_effect=broken):
                result,_,files = scene_generator.populate(root,"run","scenes",board,[],params,"",Mock(),production="premium")
            self.assertTrue(result["scenes"][0]["motionFallback"])
            self.assertEqual([item["type"] for item in files],["image"])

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
                with patch.object(comfyui,"generate",side_effect=still), patch.object(image_video,"generate",side_effect=video), \
                     patch.object(scene_generator,"verify_motion"):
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
