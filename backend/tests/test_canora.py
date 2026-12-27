import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import canora, narration


def install(home, verified=True):
    (home/".venv"/"Scripts").mkdir(parents=True)
    (home/".venv"/"Scripts"/"python.exe").write_bytes(b"")
    (home/"espeak"/"eSpeak NG").mkdir(parents=True)
    (home/"espeak"/"eSpeak NG"/"espeak-ng.exe").write_bytes(b"")
    for name,size in canora.FILES.items():
        (home/"model"/name).parent.mkdir(parents=True,exist_ok=True)
        with open(home/"model"/name,"wb") as handle:
            handle.truncate(size)
    if verified:
        (home/"verified.json").write_text("{}",encoding="utf-8")


class CanoraTests(unittest.TestCase):
    def test_runtime_requires_verified_pinned_weights_and_espeak(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)/"canora-pl"
            install(home,verified=False)
            with patch("backend.canora.data_roots",return_value=[Path(tmp)]):
                self.assertIsNone(canora.runtime())
                (home/"verified.json").write_text("{}",encoding="utf-8")
                self.assertEqual(canora.runtime()[0],home)
                (home/"espeak"/"eSpeak NG"/"espeak-ng.exe").unlink()
                self.assertIsNone(canora.runtime())

    def test_workers_read_utf8_stdin_under_isolated_mode(self):
        # "Ł" is C5 81 in UTF-8; the ANSI code page turned it into a surrogate and broke espeak-ng.
        import subprocess, sys
        for name in ("canora_worker.py","xtts_worker.py","chatterbox_worker.py"):
            source = (Path(narration.__file__).parent/name).read_text(encoding="utf-8")
            line = next(l for l in source.splitlines() if "sys.stdin" in l).strip().split("  #")[0]
            code = "import json,sys\n"+line.replace("payload = ","print(ascii(")+"))"
            out = subprocess.run([sys.executable,"-I","-c",code],input="{\"t\": \"Łączymy\"}".encode(),
                                 capture_output=True,check=True).stdout.decode()
            self.assertIn("\\u0141", out, name)

    def test_voice_is_one_of_the_shipped_voices(self):
        self.assertIn(narration.Voice().canoraVoice,canora.VOICES)
        with self.assertRaises(ValueError):
            narration.Voice(canoraVoice="../x")

    def test_provider_never_falls_back(self):
        voice = narration.Voice(provider="canora")
        with patch("backend.canora.runtime",return_value=None), self.assertRaisesRegex(ValueError,"Canora"):
            narration.provider(voice,"pl-PL")
        with patch("backend.canora.runtime",return_value=("h","p")), self.assertRaisesRegex(ValueError,"polskiego"):
            narration.provider(voice,"en-US")

    def test_worker_gets_voice_tempo_and_espeak_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, folder = Path(tmp)/"canora-pl", Path(tmp)/"run"
            sent = {}
            def worker(args,cwd,stdin,env,timeout):
                sent.update(json.loads(stdin)); sent["env"] = env; sent["args"] = args
                for i in range(2):
                    (cwd/f"scene-{i:02}.wav").write_bytes(b"RIFF")
            with patch("backend.canora.runtime",return_value=(home,home/"python.exe")), \
                 patch("backend.canora.run_command",side_effect=worker):
                voice = narration.Voice(provider="canora",canoraVoice="zofia",speed=1.1)
                tracks = narration.synthesize(folder,["Pszczoły.","Miód gęstnieje."],"pl-PL",voice)
            self.assertEqual(len(tracks),2)
            self.assertEqual((sent["speaker"],sent["speed"]),("zofia",1.1))
            self.assertEqual(sent["lines"],["Pszczoły.","Miód gęstnieje."])
            self.assertTrue(sent["env"]["ESPEAK_NG_BIN"].endswith("espeak-ng.exe"))
            self.assertIn("-I",sent["args"])


if __name__=="__main__":
    unittest.main()
