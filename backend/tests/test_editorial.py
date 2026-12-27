import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import animation, editorial, main, reel, storyboard

ROOT = Path(__file__).resolve().parents[2]
LINES = ["Pszczoła odwiedza nawet 5000 kwiatów dziennie.", "W ulu robotnice odparowują wodę z nektaru.",
         "Tak powstaje gęsty i złocisty miód.", "Jedna pszczoła zbiera łyżeczkę miodu w życiu.",
         "Woskowe plastry chronią zapasy na zimę.", "Bez pszczół zniknie wiele roślin."]


def plan_text(count=6, lines=LINES):
    scenes = [dict(title=f"Scena {i+1}", narration=line, anchor=line.split()[1],
                   design=editorial.default_design(i, f"Scena {i+1}", line, style).model_dump())
              for i, (line, style) in enumerate(zip(lines[:count], list(editorial.CATALOG["styles"])*2))]
    return "```json\n" + json.dumps(dict(title="Miód", scenes=scenes), ensure_ascii=False) + "\n```"


def compiled_scene(i, line, duration=5.0):
    words = [w.strip(".,") for w in line.split()]
    design = editorial.default_design(i, f"Scena {i+1}", line).model_dump()
    return dict(id=f"s{i}", scene=i+1, duration=duration, frames=round(duration*24),
                illustration=dict(style="editorial", design=design),
                layers=[dict(role="voice", path=Path("v.wav"), start=0, end=duration, offset=0, gain=1, fadeIn=0, fadeOut=0)],
                captions=[dict(start=0, end=duration, text=line,
                               words=[dict(text=w, index=k, start=.2+k*.4, end=.5+k*.4) for k, w in enumerate(words)])],
                speechCheck=dict(coverage=1, timingValid=True))


class EditorialTests(unittest.TestCase):
    def test_catalog_and_vector_library_match(self):
        self.assertEqual(sorted(editorial.ICONS), editorial.CATALOG["icons"])
        self.assertEqual(len(editorial.CATALOG["styles"]), 7)

    def test_every_style_has_a_designed_composition(self):
        for i, style in enumerate(editorial.CATALOG["styles"]):
            design = editorial.default_design(i, "Tytuł", LINES[i % 6], style)
            editorial.resolve(design)
            self.assertTrue(any(layer.kind not in editorial.TEXT_KINDS for layer in design.layers), style)

    def test_creative_director_plan_is_validated(self):
        entries = editorial.entries(plan_text(), 6)
        self.assertEqual(len(entries), 6)
        self.assertEqual(entries[0]["illustration"]["style"], "editorial")
        self.assertEqual(len({e["illustration"]["design"]["style"] for e in entries}), 6)
        with self.assertRaisesRegex(ValueError, "liczbę scen"):
            editorial.entries(plan_text(), 7)
        with self.assertRaisesRegex(ValueError, "za długa"):
            editorial.entries(plan_text(lines=[line+" "+" ".join(["słowo"]*10) for line in LINES]), 6)
        broken = json.loads(plan_text().strip("`json\n"))
        broken["scenes"][0]["design"]["layers"][0]["onclick"] = "alert(1)"
        with self.assertRaises(ValueError):
            editorial.entries(json.dumps(broken), 6)

    def test_out_of_range_depth_and_rotate_are_clamped(self):
        raw = json.loads(plan_text().strip("`json\n"))
        raw["scenes"][0]["design"]["layers"][0].update(depth=4, rotate=180)
        raw["scenes"][1]["design"]["layers"][0].update(depth=-2, rotate=-90, x=140, unit="kwiatów")
        raw["scenes"][2]["design"]["layers"][0].update(unit="bardzo-długa-jednostka")
        entries = editorial.entries(json.dumps(raw), 6)
        first, second, third = (e["illustration"]["design"]["layers"][0] for e in entries[:3])
        self.assertEqual((first["depth"], first["rotate"], second["depth"], second["rotate"], second["x"]), (3, 45, 0, -45, 100))
        self.assertEqual((second["unit"], len(third["unit"])), ("kwiatów", 12))

    def test_prompt_is_single_request_with_word_budget(self):
        text = editorial.prompt("Jak powstaje miód", 6)
        self.assertIn("Dokładnie 6 scen", text)
        self.assertIn(f"najwyżej {int(30*editorial.WORDS_PER_SECOND*.85)} słów", text)
        for name in editorial.CATALOG["icons"]:
            self.assertIn(name, text)

    def test_asset_resolver_blocks_missing_material(self):
        design = editorial.default_design(0, "Tytuł", LINES[0]).model_dump()
        design["layers"][2] = dict(kind="icon", asset="logo-firmy")
        with self.assertRaisesRegex(ValueError, "Brak materiału"):
            editorial.resolve(design)
        with self.assertRaisesRegex(ValueError, "Pusta kompozycja"):
            editorial.resolve(dict(layers=[dict(kind="word", text="Sam tekst")]))

    def test_animation_times_use_observed_words_only(self):
        scene = compiled_scene(0, LINES[0])
        design = scene["illustration"]["design"]
        design["layers"][0]["anchor"] = "kwiatów"
        design["highlight"] = ["kwiatów", "nieistniejące"]
        timing = editorial.synchronize(scene, final=True)
        spoken = next(w for w in scene["captions"][0]["words"] if w["text"] == "kwiatów")
        self.assertEqual(timing["layers"][0], round(spoken["start"], 3))
        self.assertEqual(timing["highlights"], [dict(text="kwiatów", start=round(spoken["start"], 3),
                                                     end=round(spoken["end"], 3))])
        self.assertEqual(timing["missing"], ["nieistniejące"])
        self.assertTrue(timing["final"])

    def test_composition_is_layered_escaped_and_inside_safe_zones(self):
        scene = compiled_scene(2, LINES[2])
        scene["illustration"]["design"]["headline"] = "</script><img src=x>"
        scene["illustration"]["design"]["layers"][0] = dict(kind="card", text="<b>miód</b>", x=95, y=95, w=80, h=80)
        editorial.synchronize(scene)
        css, markup, script = editorial.compose(scene)
        self.assertNotIn("<img", markup)
        self.assertNotIn("<b>", markup)
        self.assertNotIn("</script", script)
        self.assertGreaterEqual(markup.count('class="ed-el'), 4)
        self.assertGreater(markup.count('class="ed-deco'), 0)
        for top, height in re.findall(r'class="ed-el[^"]*" data-el="\d+" style="left:\d+px;top:(\d+)px;width:\d+px;height:(\d+)px',
                                      markup):
            self.assertGreaterEqual(int(top), editorial.GRAPHICS[1])
            self.assertLessEqual(int(top)+int(height), editorial.CAPTION_TOP)
        self.assertLess(editorial.HEADLINE[1]+editorial.HEADLINE[3], editorial.RAIL[1]+1)
        self.assertLess(editorial.RAIL[1]+editorial.RAIL[3], editorial.GRAPHICS[1]+1)

    def test_studio_rules(self):
        with self.assertRaisesRegex(ValueError, "30 s"):
            animation.Studio(style="editorial", duration=20)
        with self.assertRaisesRegex(ValueError, "Editorial"):
            animation.Studio(style="flat", director={"consent": True})
        config = animation.Studio(style="editorial", duration=30, motion="parallax")
        board, _ = animation.script(config, [dict(text=line) for line in LINES], "Miód", None)
        for scene in board["scenes"]:
            self.assertEqual(scene["illustration"]["design"]["style"], "parallax")
            self.assertEqual(scene["visual"]["renderer"], "hyperframes-2")
        self.assertEqual(board["duration"], 30)
        storyboard.scenes_of(board["scenes"])

    def test_director_needs_consent_and_one_cached_request(self):
        config = animation.Studio(style="editorial", duration=30, director={"consent": False})
        with self.assertRaisesRegex(ValueError, "zgodę"):
            main.studio_plan(config, "Miód")
        typed = [dict(text=f"Scena {i}", duration=5) for i in range(6)]
        with patch.object(main, "run_agent") as agent:
            board, _ = animation.script(config, typed, "Miód", main.studio_plan)
        agent.assert_not_called()
        self.assertEqual([s["text"] for s in board["scenes"]], [t["text"] for t in typed])
        config = animation.Studio(style="editorial", duration=30, director={"consent": True})
        with patch.object(main, "run_agent", return_value={"text": plan_text()}) as agent, \
                patch.object(main.resources, "cached_plan", side_effect=lambda target, validate, generate, prompt:
                             validate(generate())):
            board, _ = animation.script(config, [], "Miód", main.studio_plan)
        self.assertEqual(agent.call_count, 1)
        self.assertEqual(agent.call_args.args[0], "claude")
        self.assertEqual(len(board["scenes"]), 6)

    def test_soundtrack_expressions_follow_cuts_and_highlights(self):
        music, effects = editorial.expressions([5, 5, 5], "warm", [1.2])
        self.assertEqual(music.count("between(t,"), 3)
        self.assertEqual(effects.count("random(1)"), 2)
        self.assertIn("gte(t,1.200)", effects)
        self.assertEqual(editorial.expressions([5, 5, 5], "warm", [1.2]), (music, effects))

    def test_soundtrack_adds_music_and_effects_once(self):
        scenes = [compiled_scene(i, line) for i, line in enumerate(LINES)]
        for scene in scenes:
            editorial.synchronize(scene)
        with patch.object(editorial, "run_command") as command, patch.object(Path, "replace"), \
                patch.object(Path, "mkdir"), patch.object(Path, "is_file", return_value=False):
            self.assertEqual(editorial.soundtrack(scenes, Path("."), Path("cache"), "ffmpeg"), ["music", "effect"])
        self.assertEqual(command.call_count, 2)
        self.assertIn("aevalsrc=", command.call_args_list[0].args[0][7])
        roles = [layer["role"] for layer in scenes[0]["layers"]]
        self.assertEqual(roles, ["voice", "music", "effect"])
        self.assertEqual(scenes[0]["layers"][1]["end"], 30)

    def test_quality_gate_blocks_incomplete_reels(self):
        settings = reel.Settings(animation2d=True, format="9:16", resolution=1080, fps=24)
        scenes = [compiled_scene(i, line) for i, line in enumerate(LINES)]
        with self.assertRaisesRegex(ValueError, "Brak muzyki"):
            editorial.gate(scenes, settings)
        scenes[0]["layers"].append(dict(role="music"))
        editorial.gate(scenes, settings)
        scenes[1]["speechCheck"]["coverage"] = .9
        scenes[2]["frames"] -= 1
        with self.assertRaisesRegex(ValueError, "719 klatek.*synchronizacji"):
            editorial.gate(scenes, settings)
        with self.assertRaisesRegex(ValueError, "24 FPS"):
            editorial.gate(scenes, settings.model_copy(update={"fps": 30}))

    def test_ffprobe_gate_removes_wrong_export(self):
        scenes = [compiled_scene(i, line) for i, line in enumerate(LINES)]
        for scene in scenes:
            editorial.synchronize(scene)
        def probe(frames):
            return json.dumps(dict(format=dict(duration="30.000"), streams=[
                dict(codec_type="video", codec_name="h264", width=1080, height=1920, r_frame_rate="24/1",
                     nb_read_packets=str(frames)), dict(codec_type="audio", codec_name="aac")]))
        with patch.object(editorial, "run_command", return_value=probe(720)):
            report = editorial.verify(Path("video.mp4"), "ffprobe", Path("."), scenes)
        self.assertTrue(report["passed"])
        self.assertEqual(report["frames"], 720)
        with patch.object(editorial, "run_command", return_value=probe(719)), \
                patch.object(Path, "unlink") as unlink, self.assertRaisesRegex(ValueError, "frames=719"):
            editorial.verify(Path("video.mp4"), "ffprobe", Path("."), scenes)
        unlink.assert_called_once()

    def test_long_narration_is_retimed_never_cut(self):
        config = animation.Studio(style="editorial", duration=30)
        board, _ = animation.script(config, [dict(text=line) for line in LINES], "Miód", None)
        tracks = [Path(f"take{i}.wav") for i in range(6)]
        def probe(lengths):
            return [dict(streams=[dict(codec_type="audio", duration=d)]) for d in lengths]
        voice = animation.Voice(speech={"provider": "piper", "piperVoice": "darkman"})
        with patch("backend.narration.synthesize", return_value=tracks) as synth, \
                patch("backend.reel.probe", side_effect=probe([5.6]*6+[4.6]*6)):
            timed, _ = animation.recordings(Path("."), Path("."), board, voice)
        self.assertEqual(synth.call_count, 2)
        self.assertGreater(synth.call_args.args[3].speed, 1)
        self.assertEqual(timed["duration"], 30)
        self.assertEqual(sum(round(s["duration"]*24) for s in timed["scenes"]), 720)
        # Continuous narration: every cut follows its take; the spare time closes the reel.
        self.assertEqual([round(s["duration"]*24) for s in timed["scenes"][:-1]], [111]*5)
        self.assertEqual(round(timed["scenes"][-1]["duration"]*24), 720-555)
        # An engine that speeds up less than asked gets a second, measured retime (still at most 1.25x).
        with patch("backend.narration.synthesize", return_value=tracks) as synth, \
                patch("backend.reel.probe", side_effect=probe([6.0]*6+[5.4]*6+[4.9]*6)):
            timed, _ = animation.recordings(Path("."), Path("."), board, voice)
        self.assertEqual(synth.call_count, 3)
        self.assertEqual(synth.call_args.args[3].speed, 1.25)
        self.assertEqual(timed["duration"], 30)
        with patch("backend.narration.synthesize", return_value=tracks), \
                patch("backend.reel.probe", side_effect=probe([7.0]*6+[6.5]*6)), \
                self.assertRaisesRegex(ValueError, "Skróć scenariusz"):
            animation.recordings(Path("."), Path("."), board, voice)

    def test_importable_workflow_validates(self):
        data = json.loads((ROOT/"workflows"/"editorial-motion-reel-30s.json").read_text(encoding="utf-8"))
        main.validate(main.Workflow(**data))
        studio = next(n["data"]["studio"] for n in data["nodes"] if n["data"].get("studio"))
        self.assertEqual((studio["style"], studio["duration"]), ("editorial", 30))
        montage = next(n["data"]["reel"] for n in data["nodes"] if n["data"]["kind"] == "reel")
        reel.Settings.model_validate(montage)
        self.assertEqual((montage["resolution"], montage["fps"], montage["format"]), (1080, 24, "9:16"))


if __name__ == "__main__":
    unittest.main()
