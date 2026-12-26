import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import narration, xtts


class XttsTests(unittest.TestCase):
    def test_runtime_requires_verified_pinned_weights(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)/"xtts-v2"
            (home/".venv"/"Scripts").mkdir(parents=True)
            (home/".venv"/"Scripts"/"python.exe").write_bytes(b"")
            (home/"model").mkdir()
            for name,size in xtts.FILES.items():
                with open(home/"model"/name,"wb") as handle:
                    handle.truncate(size)
            with patch("backend.xtts.data_roots",return_value=[Path(tmp)]):
                self.assertIsNone(xtts.runtime())
                (home/"verified.json").write_text("{}",encoding="utf-8")
                self.assertEqual(xtts.runtime()[0],home)
                with open(home/"model"/"model.pth","wb") as handle:
                    handle.truncate(10)
                self.assertIsNone(xtts.runtime())

    def test_default_voice_is_curated(self):
        self.assertEqual(narration.Voice().xttsVoice,xtts.VOICES[0])
        with self.assertRaises(ValueError):
            narration.Voice(xttsVoice="../x")

    def test_provider_never_falls_back(self):
        voice = narration.Voice(provider="xtts")
        with patch("backend.xtts.runtime",return_value=None), self.assertRaisesRegex(ValueError,"XTTS"):
            narration.provider(voice,"pl-PL")
        with patch("backend.xtts.runtime",return_value=("h","p")), self.assertRaisesRegex(ValueError,"polskiego"):
            narration.provider(voice,"en-US")

    def test_worker_gets_polish_prompt_tempo_and_style(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, folder = Path(tmp)/"xtts-v2", Path(tmp)/"run"
            sent = {}
            def worker(args,cwd,stdin,env,timeout):
                sent.update(json.loads(stdin)); sent["env"] = env
                for i in range(2):
                    (cwd/f"scene-{i:02}.wav").write_bytes(b"RIFF")
            with patch("backend.xtts.runtime",return_value=(home,home/"python.exe")), \
                 patch("backend.xtts.run_command",side_effect=worker):
                voice = narration.Voice(provider="xtts",style="calm",speed=1.1)
                tracks = narration.synthesize(folder,["Pszczoły.","Miód gęstnieje."],"pl-PL",voice)
            self.assertEqual(len(tracks),2)
            self.assertEqual((sent["temperature"],sent["speed"],sent["reference"],sent["speaker"]),
                             (.5,1.1,None,"Claribel Dervla"))
            self.assertEqual(sent["lines"],["Pszczoły.","Miód gęstnieje."])
            self.assertEqual(sent["env"]["HF_HUB_OFFLINE"],"1")


if __name__=="__main__":
    unittest.main()
