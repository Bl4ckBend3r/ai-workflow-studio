import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import animation, narration, reel, reel_audio, word_captions
from backend.chatterbox_worker import phrases, trim_tail


class WordCaptionsTests(unittest.TestCase):
    def test_context_must_have_independent_overlapping_observations(self):
        source = [dict(text="pszczoła",start=.9,end=1.3)]
        candidate = [dict(text="pszczołę",start=.92,end=1.31)]
        self.assertTrue(word_captions.corroborated(["pszczołę"],source,candidate,2))
        self.assertFalse(word_captions.corroborated(["pszczołę"],[],candidate,2))
        self.assertFalse(word_captions.corroborated(["pszczołę"],source,candidate,1))
        self.assertFalse(word_captions.corroborated(["pszczołę"],source,[dict(candidate[0],start=1.4,end=1.6)],2))
        self.assertFalse(word_captions.corroborated(["pszczołę"],source,[dict(candidate[0],end=.92)],2))

    def test_strict_gate_rejects_bad_language_and_substitutions(self):
        words = [dict(text="Pszczoła",start=0,end=.4)]
        check = word_captions.report("Pszczołę",words,1,False,[])
        self.assertEqual(check["coverage"],0)
        self.assertEqual(check["substitutions"],[dict(expected="Pszczołę",observed="Pszczoła")])
        with self.assertRaises(ValueError):
            word_captions.require_complete(dict(check,language="pl",confidence=.99))
        good = word_captions.report("Pszczoła!",words,1,False,[])
        word_captions.require_complete(dict(good,language="pl",confidence=.99))
        for fields in [dict(language="en"),dict(confidence=.49),dict(untimed=["a"]),
                       dict(timingValid=False),dict(coverage=24/39)]:
            with self.assertRaises(ValueError):
                word_captions.require_complete({**good,"language":"pl","confidence":.99,**fields})

    def test_tail_recovery_uses_observed_coordinates(self):
        words = [dict(text="się",start=1.5,end=2),dict(text="pomyłka",start=2.2,end=2.8)]
        retry = [dict(text="zapylanie.",start=1.35,end=1.92)]
        recovered = word_captions.recover(["się","zapylanie."],words,retry,.8,3)
        self.assertEqual(recovered,["zapylanie."])
        self.assertEqual((words[-1]["start"],words[-1]["end"]),(2.15,2.72))
        report = word_captions.report("się zapylanie.",words,3,True,recovered)
        self.assertEqual(report["status"],"recovered")
        self.assertEqual(report["coverage"],1)
        self.assertTrue(report["timingValid"])

    def test_no_speech_or_unverified_speech(self):
        words = [dict(text="się",start=1.5,end=2)]
        for signal,status in [(False,"silentTail"),(True,"unverified")]:
            report = word_captions.report("się zapylanie.",words,3,signal,[])
            self.assertEqual(report["status"],status)
            self.assertEqual(report["coverage"],.5)
        self.assertEqual(word_captions.recover(["się","zapylanie."],words,
                         [dict(text="zapylanie.",start=1,end=2.2)],.8,3),[])
        self.assertEqual(len(words),1)

    def test_trim_only_long_silent_tail(self):
        import numpy as np
        samples = np.zeros(2000)
        samples[100:500] = .2
        samples[1150:1200] = .001
        result = trim_tail(samples,1000)
        self.assertEqual(len(result),1380)
        self.assertTrue(np.array_equal(result,samples[:1380]))
        self.assertEqual(len(trim_tail(samples[:1300],1000)),1300)
        self.assertEqual(phrases("Np. pszczoła. Tak!"),["Np. pszczoła.","Tak!"])
    def test_only_active_word_and_gaps(self):
        cue = dict(text="Żółć, ćma i liść.",start=0,end=2)
        words = [dict(text=t,start=i*.5,end=i*.5+.35) for i,t in enumerate(("żółć","ćma","i","liść"))]
        cues = word_captions.align(cue,words)
        events = list(word_captions.events(cues[0],reel.SubtitleStyle()))
        self.assertEqual(events[1][2],cue["text"])
        self.assertEqual(events[0][2],r"{\1c&H00FFFF&}Żółć,{\r} ćma i liść.")
        self.assertTrue(all(text.count(r"\1c")<=1 for _,_,text in events))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"captions.ass"
            style = reel.SubtitleStyle(activeColor="#12ab34",highlight="underline")
            reel_audio.write_ass([dict(duration=2,captions=cues)],path,(1080,1920),style)
            self.assertIn(r"\1c&H34AB12&\u1",path.read_text(encoding="utf-8"))

    def test_missing_word_is_not_guessed(self):
        cue = dict(text="Tak zaczyna się zapylanie.",start=0,end=3)
        words = [dict(text=t,start=i*.5,end=i*.5+.35) for i,t in enumerate(("tak","zaczyna","się"))]
        result = word_captions.align(cue,words)[0]
        self.assertEqual(result["text"],cue["text"])
        self.assertEqual(len(result["words"]),3)

    def test_reference_requires_authorization_and_no_fallback(self):
        voice = narration.Voice(provider="chatterbox")
        with self.assertRaises(ValueError):
            animation.Voice(speech=voice,referenceAsset="a"*32)
        with patch("backend.chatterbox.runtime",return_value=None):
            with self.assertRaisesRegex(ValueError,"Chatterbox"):
                narration.provider(voice,"pl-PL")

    def test_caption_style_does_not_invalidate_illustration(self):
        scene = dict(illustration={"style":"flat"},variation=1,story="Pszczoła",layers=[],camera="static",
                     captions=[],duration=2)
        settings = reel.Settings(editorial=True,animation2d=True)
        key = reel.scene_key(scene,settings,{"pipeline":"old"},{})
        settings.captionStyle.activeColor="#aabbcc"
        self.assertEqual(key,reel.scene_key(scene,settings,{"pipeline":"new"},{}))
