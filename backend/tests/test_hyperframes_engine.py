import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_workflow import client
from backend import main, reel, storyboard, visual_engine
from backend.processes import Cancelled


class HyperFramesEngineTests(unittest.TestCase):
    def test_selects_renderer_locally_and_preserves_old_storyboards(self):
        source = [
            dict(text="Wykres wyników", duration=1, visual={"renderer":"auto"}),
            dict(text="Spokojna historia", duration=1.5, visual={"renderer":"auto"}),
            dict(text="Wykres archiwalny", duration=2, visual={"template":"animated-infographics"}),
            dict(text="Historia z licznikiem", duration=2.5,
                 visual={"renderer":"auto","counter":{"value":75},"motion":{"counter":{"start":.2}}}),
            dict(text="Wykres", duration=3, visual={"renderer":"classic"}),
        ]
        board, clock = storyboard.build(source, "")
        self.assertEqual(storyboard.build(board["scenes"], ""), (board, clock))
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            settings = reel.Settings()
            scenes = reel.compile_scenes(settings,reel.timeline(board,clock),[],folder,None,folder,board["scenes"])
        self.assertEqual([scene["duration"] for scene in scenes], [1,1.5,2,2.5,3])
        self.assertEqual([scene["visual"].get("renderer","classic") for scene in scenes],
                         ["hyperframes-2","classic","classic","hyperframes-2","classic"])
        scene = scenes[3]
        revised = dict(scene, visual=dict(scene["visual"], counter={"value":80,"label":"","suffix":""}))
        self.assertNotEqual(reel.scene_key(scene,settings,{},{}),reel.scene_key(revised,settings,{},{}))
        self.assertEqual(scenes[2]["visual"]["overlay"], "bars")

    def test_rejects_bad_motion_and_renderer(self):
        for motion in ({"title":{"end":.2,"start":.4}},
                       {"media":{"keyframes":[{"at":.8},{"at":.5}]}},
                       {"media":{"keyframes":[{"at":1,"scale":5}]}},
                       {"media":{"keyframes":[{"at":0,"x":float("inf")}]}},
                       {"script":{"start":0}}):
            with self.subTest(motion=motion), self.assertRaises(ValueError):
                visual_engine.Options(motion=motion)
        with self.assertRaises(ValueError):
            visual_engine.Options(renderer="https://example.test")

    def test_preview_uses_scene_clock_and_escapes_composition_text(self):
        scene = dict(text="<script>bad()</script>",duration=8,visual={
            "renderer":"hyperframes-2","template":"animated-infographics",
            "bars":[{"label":"<Views>","value":70}],
            "counter":{"label":"<Invalid>", "value":42,"suffix":"<"},
            "motion":{"counter":{"start":.3,"easing":"linear","keyframes":[{"at":0,"x":-20},{"at":1}]}},
        })
        response = client.post("/api/reel/visual-preview",json=scene)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["renderer"], "hyperframes-2")
        for marker in ('data-duration="8.0"', 'data-motion="counter"', 'data-motion="chart"',
                       'data-motion="title"', 'class="hf2-guide"', 'seekLayers(t)',
                       '&lt;script&gt;', '&lt;Invalid&gt;', '&lt;Views&gt;'):
            self.assertIn(marker, result["html"])
        self.assertNotIn("<script>bad()", result["html"])
        scene["visual"]["safeZones"] = False
        self.assertNotIn('class="hf2-guide"', client.post("/api/reel/visual-preview",json=scene).json()["html"])

    def test_fallback_has_separate_cache_and_cancellation_does_not_retry(self):
        visual = visual_engine.resolve(visual_engine.Options(renderer="hyperframes-2"), "A")
        scene = dict(visual=visual,camera=visual["camera"],captions=[],layers=[],duration=1,scene=1)
        settings = reel.Settings()
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            cached = folder/"cached.mp4"
            cached.write_bytes(b"fixture")
            failure = reel.SceneRenderError("test")
            with patch.object(reel,"cached_scene",side_effect=[failure,(cached,True)]) as render:
                clips, hits = reel.render_scenes(folder,folder/"cache",[scene],settings,{}, {}, {})
            attempted = [call.args[1] for call in render.call_args_list]
            self.assertNotEqual(reel.scene_key(attempted[0],settings,{},{}),
                                reel.scene_key(attempted[1],settings,{},{}))
            self.assertEqual((hits, scene["renderer"], scene["renderFallback"]), (1,"classic","test"))
            self.assertEqual(clips[0].read_bytes(), b"fixture")
            with patch.object(reel,"cached_scene",side_effect=Cancelled("test")) as render:
                with self.assertRaises(Cancelled):
                    reel.render_scenes(folder,folder/"cache",[scene],settings,{}, {}, {})
                render.assert_called_once()

    def test_scene_previews_do_not_enter_video_connections(self):
        video = dict(id="main", type="video", node="reel")
        preview = dict(id="clip", type="video", node="reel", metadata={"scenePreview":True})
        run = dict(id="test", workflow=dict(nodes=[
            {"id":"reel","data":{"kind":"reel"}},{"id":"out","data":{"kind":"output"}}],
            edges=[{"source":"reel","target":"out","sourceHandle":"video","targetHandle":"any"}]),
            steps={"reel":{"result":{"artifacts":[video,preview]}}})
        self.assertEqual(main.collect(run,"out"), [("any",video)])
