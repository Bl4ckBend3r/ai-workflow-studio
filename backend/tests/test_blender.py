import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import blender_adapter, reel, reel_visual, storyboard, visual_engine


class BlenderTests(unittest.TestCase):
    def test_templates_and_validation(self):
        for template, kind in (("animated-infographics","chart"),("kinetic-typography","typography"),
                               ("product-showcase","product"),("modern-motion-graphics","abstract")):
            options = visual_engine.Options(renderer="blender",suggestion=template)
            self.assertEqual(visual_engine.resolve(options,"A")["blender"]["template"],kind)
        with self.assertRaises(ValueError):
            visual_engine.Options(renderer="blender",blender={"script":"arbitrary"})
        with self.assertRaises(ValueError):
            visual_engine.Options(renderer="blender",blender={"samples":100})

    def test_static_script_and_frame_count(self):
        board, clock = storyboard.build([dict(text="Studio",duration=.5,visual={"renderer":"blender"})],"")
        settings = reel.Settings(fps=24)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            scene, = reel.compile_scenes(settings,reel.timeline(board,clock),[],folder,None,folder)
            with patch.object(blender_adapter,"run_command") as run, self.assertRaisesRegex(ValueError,"klatek"):
                blender_adapter.render(scene,folder,{"blender":"blender"},(360,640),24,
                                       reel_visual.PRESETS["cinematic"],settings.captionStyle)
            self.assertEqual(run.call_args.args[0][-1],str(blender_adapter.SCRIPT))
            self.assertEqual(json.loads((folder/"scene.json").read_text())["frames"],12)

    def test_chart_reserves_space_for_smart_captions(self):
        board, clock = storyboard.build([dict(text="Ocean",duration=5,visual={"renderer":"blender",
                         "template":"animated-infographics","bars":[dict(label="Ocean",value=97)]})],"")
        settings = reel.Settings(showTitles=False,smartCaptions=True,placements=[
            dict(scene=1,role="caption",text="Woda oceanów",end=4)])
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            scene, = reel.compile_scenes(settings,reel.timeline(board,clock),[],folder,None,folder)
            self.assertEqual(scene["layers"],[])
            with patch.object(blender_adapter,"run_command"), self.assertRaisesRegex(ValueError,"klatek"):
                blender_adapter.render(scene,folder,{"blender":"blender"},(720,1280),24,
                                       reel_visual.PRESETS["cinematic"],settings.captionStyle)
            self.assertTrue(json.loads((folder/"scene.json").read_text())["reserveCaptions"])

    def test_fallback_and_cache_isolation(self):
        visual = visual_engine.resolve(visual_engine.Options(renderer="blender"),"A")
        scene = dict(scene=1,duration=1,layers=[],captions=[],camera="static",visual=visual)
        settings = reel.Settings()
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            clip = folder/"cached.mp4"
            clip.write_bytes(b"fixture")
            with patch.object(reel,"cached_scene",return_value=(clip,True)) as render:
                reel.render_scenes(folder,folder/"cache",[scene],settings,{"hyperframes":"cli"},{},{})
            fallback = render.call_args.args[1]
            self.assertEqual(scene["renderer"],"hyperframes-2")
            self.assertNotIn("blender",fallback["visual"])
            self.assertEqual(reel.scene_key(fallback,settings,{},{}),
                             reel.scene_key(fallback,settings,{"blender":"version"},{}))
            self.assertNotEqual(reel.scene_key(fallback,settings,{},{}),
                                reel.scene_key(dict(scene,renderMode="blender"),settings,{},{}))
