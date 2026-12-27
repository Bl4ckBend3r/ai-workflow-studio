import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from backend import forced_alignment as forced


class ForcedTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/"take.wav"
        with wave.open(str(self.path),"wb") as target:
            target.setparams((1,2,16000,0,"NONE",""))
            target.writeframes(b"\x00\x20"*16000+b"\x00\x00"*16000)
        self.text = "Żółć, ćma!"
        self.rows = [dict(start=.05,end=.4,score=.9),dict(reason="confidence")]

    def test_manual_only_on_unresolved_speech(self):
        words,missing = forced.evaluate(self.text,self.path,2,self.rows)
        self.assertEqual([w["text"] for w in words],["Żółć,"])
        self.assertEqual(missing[0]["text"],"ćma!")
        correction = forced.Correction(index=1,start=.5,end=.9)
        result = forced.correct(dict(script=self.text,observations=self.rows),self.path,2,[correction])
        self.assertEqual(result["coverage"],1)
        self.assertTrue(result["words"][1]["manual"])
        for start,end in [(.2,.6),(1.2,1.8),(.6,2.1)]:
            with self.assertRaises(ValueError):
                forced.evaluate(self.text,self.path,2,self.rows,[forced.Correction(index=1,start=start,end=end)])

    def test_silence_never_becomes_a_word(self):
        self.rows[1] = dict(start=1.1,end=1.5)
        self.assertEqual(forced.evaluate(self.text,self.path,2,self.rows)[1][0]["reason"],"silence")
        with self.assertRaises(ValueError):
            forced.evaluate(self.text,self.path,2,self.rows,[forced.Correction(index=1,start=.6,end=.9)])

    def test_ctc_boundary_and_short_fricative(self):
        with wave.open(str(self.path),"wb") as target:
            target.setparams((1,2,16000,0,"NONE",""))
            target.writeframes(b"\x00\x20"*16000+b"\xb0\x00"*16000)
        rows = [dict(start=0,end=.94),dict(start=1.96,end=2.02)]
        words,missing = forced.evaluate(self.text,self.path,2,rows)
        self.assertEqual(missing,[])
        self.assertEqual(words[-1]["end"],2)
        rows[-1]["end"]=2.05
        self.assertEqual(forced.evaluate(self.text,self.path,2,rows)[1][0]["reason"],"boundary")

    def test_missing_runtime_is_explicit(self):
        scene = dict(layers=[dict(role="voice",path=self.path)],captions=[dict(text=self.text,start=0,end=2)])
        with patch.object(forced,"runtime",return_value=None),self.assertRaisesRegex(ValueError,"niedostępny"):
            forced.align([scene],self.path.parent,self.path.parent/"cache")
