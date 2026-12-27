import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend import animation, code_video, main, narration, resource_manager, storyboard


class CodeVideoTests(unittest.TestCase):
    def test_components_and_preview(self):
        examples = [
            dict(kind="kinetic"),dict(kind="motion"),dict(steps=["Początek","Koniec"]),
            dict(bars=[dict(label="A",value=45)]),dict(asset="a"*32)
        ]
        self.assertEqual([code_video.Component(**e).resolve("Test") for e in examples],
                         ["kinetic","motion","diagram","statistics","image"])
        for example in examples[:-1]:
            scene = storyboard.Scene(text="Wyjaśnienie",duration=5,illustration=dict(style="code",code=example))
            result = main.visual_preview(scene)
            self.assertEqual(result["renderer"],"hyperframes-2")
            self.assertIn("function draw(p)",result["html"])
        self.assertNotIn("</script><script>",main.visual_preview(storyboard.Scene(text="</script><script>",
            duration=5,illustration=dict(style="code",code={})))["html"])

    def test_dark_theme_is_validated_and_drawn(self):
        css, markup, script = code_video.compose(dict(story="Sieć",illustration=dict(code=dict(kind="kinetic",theme="dark"))))
        self.assertIn('"theme": "dark"',script)
        with self.assertRaises(ValueError):
            code_video.Component(theme="neon")

    def test_reject_executable_plan(self):
        for row in [dict(title="A",narration="B",script="alert(1)"),dict(title="A",narration="B",asset="x")]:
            with self.assertRaises(ValueError):
                code_video.validated_plan(json.dumps(dict(scenes=[row])),1)

    def test_manual_script_bypasses_planner(self):
        config=animation.Studio(style="code",duration=30)
        board,_=animation.script(config,[dict(text="Krótka kwestia")],"Temat",None)
        self.assertEqual(board["scenes"][0]["visual"]["renderer"],"hyperframes-2")
        self.assertEqual(board["scenes"][0]["illustration"]["style"],"code")

    def test_voice_cache_reuses_only_unchanged_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            voice=narration.Voice(provider="piper",piperVoice="darkman")
            def synth(folder,lines,*args):
                path=folder/"take.wav"
                path.write_bytes(lines[0].encode())
                return [path]
            with (patch.object(narration,"provider",return_value="piper"),
                  patch.object(code_video,"voice_keys",side_effect=lambda lines,voice:lines),
                  patch.object(narration,"synthesize",side_effect=synth) as call):
                code_video.cached_speech(root,root/"first",["a","b"],voice,None)
                second=code_video.cached_speech(root,root/"second",["a","c"],voice,None)
                self.assertEqual(call.call_count,3)
                self.assertEqual([x.read_bytes() for x in second],[b"a",b"c"])

    def test_single_cached_planner_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)/"script.json"
            generate=Mock(return_value='{"scenes":[{"title":"A","narration":"B"}]}')
            for _ in range(2):
                resource_manager.cached_plan(cache,lambda text:code_video.validated_plan(text,1),generate,"Temat")
            generate.assert_called_once()

    def test_rejected_answer_is_kept_for_a_fixed_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)/"script.json"
            generate=Mock(return_value='{"x":1}')
            def strict(text): raise ValueError("bad")
            with self.assertRaises(ValueError):
                resource_manager.cached_plan(cache,strict,generate,"Temat")
            self.assertEqual(resource_manager.cached_plan(cache,lambda text:text,generate,"Temat"),'{"x":1}')
            generate.assert_called_once()
