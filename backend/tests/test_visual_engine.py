import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_workflow import client
from backend import main, reel, scene_generator, storyboard, visual_engine


class VisualEngineTests(unittest.TestCase):
    def test_storyboard_roundtrip_and_selection(self):
        source = [
            dict(text="Wykres wyników",duration=1,visual={}),
            dict(text="Produkt",duration=1.5,visual={"template":"minimalist-editorial","suggestion":"product-showcase",
                                                      "camera":"pan","transition":"cut"}),
            dict(text="Poprzedni workflow",duration=1),
        ]
        board, clock = storyboard.build(source,"")
        restored, restored_clock = storyboard.build(board["scenes"],"")
        self.assertEqual((restored,restored_clock),(board,clock))
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            settings = reel.Settings()
            scenes = reel.compile_scenes(settings,reel.timeline(board,clock),[],folder,None,folder,board["scenes"])
            with patch.object(scene_generator.reel,"local_asset"):
                populated, _, _ = scene_generator.populate(
                    folder,"run","scenes",dict(board,scenes=[dict(board["scenes"][1],mediaSource="image")]),
                    [{"node":"image","id":"still","type":"image"}],None,"",lambda *_args,**_details:None)
                self.assertEqual(populated["scenes"][0]["visual"],board["scenes"][1]["visual"])
        self.assertEqual(scenes[0]["visual"]["template"],"animated-infographics")
        self.assertEqual(scenes[1]["visual"]["template"],"minimalist-editorial")
        self.assertEqual((scenes[1]["camera"],scenes[1]["transition"]),("pan","cut"))
        self.assertNotIn("visual",scenes[2])
        self.assertEqual([scene["duration"] for scene in scenes],[1,1.5,1])
        self.assertEqual(visual_engine.resolve(visual_engine.Options(suggestion="parallax"),"Wykres")["template"],
                         "parallax")
        changed = dict(scenes[1],visual=dict(scenes[1]["visual"],easing="linear"))
        self.assertNotEqual(reel.scene_key(scenes[1],settings,{},{}),reel.scene_key(changed,settings,{},{}))
        self.assertEqual(reel.scene_key(scenes[1],settings,{},{}),
                         reel.scene_key(dict(scenes[1],transition="fade"),settings,{},{}))
        for field in ("template","camera","easing","overlay","palette","typography","transition"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                storyboard.build([dict(text="A",duration=1,visual={field:"invalid; malicious"})],"")

    def test_preview_uses_renderer_and_escapes_text(self):
        outputs = set()
        for template in visual_engine.TEMPLATES:
            scene = dict(text="<script>alert(1)</script>",duration=2,visual={"template":template,
                         "bars":[{"label":"<Views>","value":70}]})
            response = client.post("/api/reel/visual-preview",json=scene)
            self.assertEqual(response.status_code,200)
            preview = response.json()
            self.assertEqual(preview["template"],template)
            self.assertIn(f'class="ve ve-{template}"',preview["html"])
            self.assertIn("&lt;script&gt;",preview["html"])
            self.assertNotIn("<script>alert",preview["html"])
            self.assertIn("requestAnimationFrame",preview["html"])
            outputs.add(preview["html"])
        self.assertEqual(len(outputs),8)
        self.assertEqual(client.post("/api/reel/visual-preview",json={
            "text":"A","duration":1,"visual":{"bars":[{"label":"Views","value":130}]}
        }).status_code,422)

    def test_planner_suggests_templates_in_existing_call(self):
        plan = dict(style="Contrast",scenes=[dict(text="A",visualPrompt="Red cup",visualTemplate="product-showcase"),
                                             dict(text="B",visualPrompt="Blue cup",visualTemplate="invented")])
        with patch.object(main,"run_agent",return_value={"text":json.dumps(plan)}) as agent:
            response = client.post("/api/reel/plan",json=dict(provider="codex",brief="Kubek",scenes=2,consent=True))
            agent.assert_called_once()
        self.assertEqual(response.status_code,200)
        self.assertEqual([x["visualTemplate"] for x in response.json()["scenes"]],["product-showcase",None])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Brak FFmpeg lub FFprobe")
    def test_mixed_transition_boundaries_keep_frame_count(self):
        ffmpeg, ffprobe = shutil.which("ffmpeg"),shutil.which("ffprobe")
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            scenes = [dict(duration=1,frames=24,transition=mode) for mode in ("cut","slide","cut","fade")]
            clips = []
            for i, color in enumerate(("red","blue","green","yellow")):
                clip = folder/f"test-{i}.mp4"
                subprocess.run([ffmpeg,"-v","error","-y","-f","lavfi","-i",f"color={color}:s=360x360:r=24:d=1",
                                "-pix_fmt","yuv420p",str(clip)],check=True,timeout=30)
                clips.append(clip)
            settings = reel.Settings(format="1:1",resolution=360,fps=24)
            reel.assemble(folder,clips,scenes,settings,None,ffmpeg)
            result = reel.verify_video(folder/"video.mp4",ffprobe,settings,4,False)
            self.assertAlmostEqual(float(result["format"]["duration"]),4,places=3)
