import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import animation, narration, reel, reel_audio, word_captions


class WordCaptionsTests(unittest.TestCase):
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
