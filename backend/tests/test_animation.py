import unittest
from pathlib import Path
from unittest.mock import patch

from backend import animation, main, reel, storyboard


class AnimationTests(unittest.TestCase):
    def setUp(self):
        self.board, _ = animation.script(animation.Studio(),[dict(text=t) for t in
            ("Wstęp","Podróż","Wniosek")],"Temat",None)

    def test_explicit_voice_and_approved_script(self):
        self.assertEqual(animation.Voice().speech.provider,"chatterbox")
        self.assertEqual(animation.Voice().speech.style,"expressive")
        self.assertEqual(animation.Voice(speech={"provider":"windows"}).speech.provider,"windows")
        with self.assertRaises(ValueError):
            animation.Voice(speech={"provider":"auto"})
        with self.assertRaises(ValueError):
            animation.approved([dict(s,narration="inna") for s in self.board["scenes"]],self.board["scenes"])

    def test_visual_cue_uses_observed_word_only(self):
        scene = dict(illustration={"anchor":"pyłek"},captions=[dict(words=[dict(text="Pyłek,",start=.83)])])
        animation.synchronize(scene)
        self.assertEqual(scene["beat"],.83)
        scene.pop("beat")
        scene["captions"][0]["words"] = []
        animation.synchronize(scene)
        self.assertNotIn("beat",scene)

    def test_natural_audio_and_exact_clock(self):
        tracks = [Path(f"take{i}.wav") for i in range(3)]
        metadata = [dict(streams=[dict(codec_type="audio",duration=d)]) for d in (2.459,3.859,5.124)]
        with patch("backend.narration.synthesize",return_value=tracks), patch("backend.reel.probe",side_effect=metadata):
            board, files = animation.recordings(Path("."),Path("."),self.board,animation.Voice())
        self.assertEqual(board["duration"],15)
        self.assertEqual([x[0] for x in files],tracks)
        scenes = storyboard.scenes_of(board["scenes"])
        compiled = reel.compile_scenes(reel.Settings(animation2d=True,fps=24),scenes,[],Path("."),"",Path("."))
        self.assertEqual(sum(s["frames"] for s in compiled),360)
        self.assertTrue(all(s["illustration"] for s in compiled))

    def test_plan_once_and_art_is_data(self):
        def plan(*args):
            return [dict(text="Dane",visual={"bars":[dict(label="</script>",value=50)]})]
        from unittest.mock import Mock
        planner = Mock(side_effect=plan)
        config = animation.Studio(style="infographic",local={"model":"local"})
        board,_ = animation.script(config,[],"Wynik",planner)
        planner.assert_called_once()
        preview = main.visual_preview(storyboard.scenes_of(board["scenes"])[0])
        self.assertNotIn('"</script>"',preview["html"])
        self.assertIn("function art(p)",preview["html"])

    def test_montage_cannot_bypass_voice_gate(self):
        nodes=[dict(id=k,data=dict(kind=kind,**extra)) for k,kind,extra in [
            ("script","storyboard",{}),("take","voice",{}),("gate","approval",{}),
            ("visual","storyboard",{"illustrate":True}),("edit2d","reel",{"reel":{"animation2d":True}})]]
        def edge(a,b,s,t):
            return dict(source=a,target=b,sourceHandle=s,targetHandle=t)
        links=[edge("script","take","json","json"),edge("take","gate","audio","any"),
               edge("take","gate","json","any"),edge("gate","visual","any","json"),
               edge("visual","edit2d","timeline","timeline"),edge("gate","edit2d","any","audio")]
        main.validate(main.Workflow(name="test",nodes=nodes,edges=links))
        links[-1]=edge("take","edit2d","audio","audio")
        with self.assertRaisesRegex(ValueError,"akceptacji"):
            main.validate(main.Workflow(name="test",nodes=nodes,edges=links))
