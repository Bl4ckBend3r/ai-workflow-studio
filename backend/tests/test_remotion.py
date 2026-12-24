import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_workflow import client
from backend import reel, reel_visual, remotion_adapter, visual_engine


class RemotionTests(unittest.TestCase):
    def test_portable_runtime_is_selected_with_no_override(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            remotion_adapter,"data_roots",return_value=[Path(temporary)]
        ), patch.dict(remotion_adapter.os.environ,{"STUDIO_REMOTION_ROOT":""}):
            root = Path(temporary)/"remotion-4.0.550"
            for package in remotion_adapter.PACKAGES:
                manifest = root/"node_modules"/package/"package.json"
                manifest.parent.mkdir(parents=True)
                manifest.write_text(json.dumps({"version":"4.0.550"}),encoding="utf-8")
            self.assertEqual(remotion_adapter.detect("node","chrome")["root"],root)
            self.assertEqual(remotion_adapter.detect("node",None)["root"],root)

    def test_detects_consistent_local_packages_and_reports_missing(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            remotion_adapter.os.environ, {"STUDIO_REMOTION_ROOT": temporary}
        ):
            result = remotion_adapter.detect()
            self.assertIn("@remotion/bundler", result["missing"])
            self.assertIn("Chrome", result["missing"])
            for package in remotion_adapter.PACKAGES:
                manifest = Path(temporary)/"node_modules"/package/"package.json"
                manifest.parent.mkdir(parents=True)
                manifest.write_text(json.dumps({"version":"4.0.550"}), encoding="utf-8")
            self.assertEqual(remotion_adapter.detect("node","chrome")["missing"], [])
            manifest = Path(temporary)/"node_modules"/"remotion"/"package.json"
            manifest.write_text('{"version":"5.0.0"}', encoding="utf-8")
            self.assertIn("Zgodne wersje Remotion 4.x", remotion_adapter.detect("node","chrome")["missing"])

    def test_reuses_preview_timeline_and_stages_only_local_media(self):
        options = visual_engine.Options(renderer="remotion", template="kinetic-typography")
        scene = dict(text="Witaj", duration=1.5, visual=options.model_dump(exclude_none=True))
        preview = client.post("/api/reel/visual-preview",json=scene).json()
        self.assertEqual(preview["renderer"], "remotion")
        self.assertIn("seekLayers(t)", preview["html"])
        visual = visual_engine.resolve(options, scene["text"])
        staged = dict(visual=visual,camera=visual["camera"],frames=36,duration=1.5,captions=[],layers=[
            dict(role="video",file="visual-00.mp4",start=.5,end=1.5),
            dict(role="text",text="<script>invalid()</script>",start=0,end=1.5),
        ])
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder/"visual-00.mp4").write_bytes(b"synthetic fixture")
            runtime = dict(node="local-node", chrome="local-chrome", root=folder)
            with patch.object(remotion_adapter,"run_command") as run:
                remotion_adapter.render(staged,folder,runtime,(360,640),24,
                                         reel_visual.PRESETS["cinematic"],reel.SubtitleStyle())
            data = (folder/"scene-data.js").read_text(encoding="utf-8")
            self.assertIn("&lt;script&gt;", data)
            self.assertIn('"frames": 36', data)
            self.assertIn('"start": 0.5', data)
            self.assertTrue((folder/"public"/"visual-00.mp4").is_file())
            self.assertEqual(run.call_args.args[0][-1], "local-chrome")

    def test_remotion_has_distinct_cache_and_falls_back(self):
        visual = visual_engine.resolve(visual_engine.Options(renderer="remotion"), "A")
        scene = dict(visual=visual,camera=visual["camera"],captions=[],layers=[],duration=1,scene=1)
        settings = reel.Settings()
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            clip = folder/"cached.mp4"
            clip.write_bytes(b"fixture")
            tools = {"remotion":{"missing":[]}, "hyperframes":"local-cli"}
            versions = {"remotion":{"packages":{"remotion":"4.0.550"}}}
            with patch.object(reel,"cached_scene",side_effect=[reel.SceneRenderError("test"),(clip,True)]) as run:
                _, hits = reel.render_scenes(folder,folder/"cache",[scene],settings,tools,versions,{})
            selected, fallback = [call.args[1] for call in run.call_args_list]
            self.assertEqual(selected["renderMode"], "remotion")
            self.assertEqual((hits, scene["renderer"]), (1,"hyperframes-2"))
            self.assertNotEqual(reel.scene_key(selected,settings,versions,{}),
                                reel.scene_key(fallback,settings,versions,{}))
            self.assertEqual(reel.scene_key(fallback,settings,versions,{}), reel.scene_key(fallback,settings,{},{}))
            tools = {"remotion":{"missing":["@remotion/renderer"]},"hyperframes":None}
            with patch.object(reel,"cached_scene",return_value=(clip,True)) as run:
                reel.render_scenes(folder,folder/"cache",[scene],settings,tools,{}, {})
            self.assertEqual(run.call_args.args[1]["renderMode"], "ffmpeg")
            self.assertIn("@remotion/renderer",scene["renderFallback"])
