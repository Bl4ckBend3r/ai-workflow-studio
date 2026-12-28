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

    def test_every_style_and_component_is_valid_javascript(self):
        import shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("Brak Node.js")
        extras = dict(counter=dict(number=87,unit="%"),chart=dict(bars=[dict(label="A",value=20),dict(label="B",value=80)]),
                      diagram=dict(steps=["A","B"]),statistics=dict(bars=[dict(label="A",value=40)]),
                      character=dict(asset="a"*32),image=dict(asset="a"*32))
        with tempfile.TemporaryDirectory() as tmp:
            for style in ["custom",*code_video.STYLES]:
                for kind in code_video.COMPONENTS:
                    code = dict(kind=kind,style=style,**extras.get(kind,{}))
                    css, markup, script = code_video.compose(dict(story="Trzy nawyki na poranek",illustration=dict(code=code)))
                    path = Path(tmp,"scene.js")
                    path.write_text(script,encoding="utf-8")
                    result = subprocess.run([node,"--check",str(path)],capture_output=True,text=True)
                    self.assertEqual(result.returncode,0,f"{style}/{kind}: {result.stderr[-300:]}")

    def test_hyperframes_blocks_are_offline_scene_timed_and_validated(self):
        import shutil, subprocess
        extras = {"count-up":dict(number=75,unit="%"),"chart-story":dict(bars=[dict(label="A",value=20),dict(label="B",value=80)]),
                  "constellation-hub":dict(steps=["A","B","C"])}
        node = shutil.which("node")
        for name in code_video.BLOCK_NAMES:
            body, scripts = code_video.block_source(name)
            # HyperFrames would hide an inner clip after its own data-duration, before the scene ends.
            self.assertNotRegex(body,r'data-(start|duration)=')
            css, markup, script = code_video.compose(dict(story="Bez pszczół mniej jedzenia",illustration=dict(
                code=dict(kind="block",block=name,**extras.get(name,{})))))
            self.assertNotRegex(markup+script,r"src=\\?[\"']https?:")
            self.assertIn("GSAP",markup)
            if node:
                with tempfile.TemporaryDirectory() as tmp:
                    for i,code in enumerate([script,*scripts]):
                        path = Path(tmp,f"{i}.js"); path.write_text(code,encoding="utf-8")
                        result = subprocess.run([node,"--check",str(path)],capture_output=True,text=True)
                        self.assertEqual(result.returncode,0,f"{name}/{i}: {result.stderr[-300:]}")
        self.assertEqual(code_video.block_vars(code_video.Component(kind="block",block="count-up",number=75,unit="%"),"x")["end"],75)
        for bad in [dict(block="count-up"),dict(block="chart-story",bars=[dict(label="A",value=1)]),dict(block="constellation-hub",steps=["A"])]:
            with self.assertRaises(ValueError):
                code_video.Component(kind="block",**bad)

    def test_style_sets_effects_and_fonts_unless_overridden(self):
        def spec(**code):
            script = code_video.compose(dict(story="Tekst",illustration=dict(code=dict(kind="kinetic",**code))))[2]
            return json.loads(script[len("const spec="):script.index(";\n")])
        red = spec(style="dark-red")
        self.assertEqual(red["look"]["decor"],"circles")
        self.assertIn("underline",red["effects"])
        self.assertEqual(spec(style="dark-red",effects=[])["effects"],[])
        self.assertEqual(spec(style="neon",font="serif")["font"],"Georgia,serif")
        plain = spec()
        self.assertIsNone(plain["look"])
        self.assertEqual((plain["effects"],plain["font"]),([],"Arial"))
        for bad in (dict(kind="character"),dict(kind="counter"),dict(kind="chart",bars=[dict(label="A",value=1)]),
                    dict(effects=["explode"]),dict(intensity=3)):
            with self.assertRaises(ValueError):
                code_video.Component(**bad)

    def test_fixed_length_code_reel_fits_at_30_fps(self):
        config = animation.Studio(style="code",duration=30)
        board, _ = animation.script(config,[dict(text=f"Zdanie {i}") for i in range(6)],"Temat",None)
        tracks = [Path(f"take{i}.wav") for i in range(6)]
        probe = lambda lengths: [dict(streams=[dict(codec_type="audio",duration=d)]) for d in lengths]
        voice = animation.Voice(fps=30,fit=True,speech={"provider":"piper","piperVoice":"darkman"})
        with patch("backend.code_video.cached_speech",return_value=tracks), \
                patch("backend.narration.synthesize",return_value=tracks) as synth, \
                patch("backend.reel.probe",side_effect=probe([5.4]*6+[4.6]*6)):
            timed, _ = animation.recordings(Path("."),Path("."),board,voice)
        self.assertEqual(synth.call_count,1)
        self.assertEqual(sum(round(s["duration"]*30) for s in timed["scenes"]),900)
        self.assertEqual([round(s["duration"]*30) for s in timed["scenes"][:-1]],[138]*5)
        # Without fit a code reel keeps the measured length, as before.
        with patch("backend.code_video.cached_speech",return_value=tracks), \
                patch("backend.reel.probe",side_effect=probe([5.4]*6)):
            timed, _ = animation.recordings(Path("."),Path("."),board,animation.Voice(speech={"provider":"piper","piperVoice":"darkman"}))
        self.assertGreater(timed["duration"],30)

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
                paths=[folder/f"take{i}.wav" for i in range(len(lines))]
                for path,line in zip(paths,lines):
                    path.write_bytes(line.encode())
                return paths
            with (patch.object(narration,"provider",return_value="piper"),
                  patch.object(code_video,"voice_keys",side_effect=lambda lines,voice:lines),
                  patch.object(narration,"synthesize",side_effect=synth) as call):
                code_video.cached_speech(root,root/"first",["a","b"],voice,None)
                second=code_video.cached_speech(root,root/"second",["a","c"],voice,None)
                # One synthesis per run, only for the changed lines.
                self.assertEqual([c.args[1] for c in call.call_args_list],[["a","b"],["c"]])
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
