import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend import acceleration, reel
from backend.processes import Cancelled
from test_workflow import TEMP, client, wf


class AccelerationTests(unittest.TestCase):
    def test_whisper_python_reads_the_console_launcher_target(self):
        with tempfile.TemporaryDirectory(dir=TEMP.name) as tmp:
            launcher = Path(tmp)/"whisper.exe"
            launcher.write_bytes(f'MZ\0#!"{sys.executable}"\nPK'.encode("utf-8"))
            self.assertEqual(acceleration.whisper_python(str(launcher)),str(Path(sys.executable)))

    def test_explicit_cpu_does_not_probe_and_auto_falls_back(self):
        with patch.object(acceleration,"torch_status",return_value={"devices":[]}) as probe:
            self.assertEqual(acceleration.whisper_device("cpu","whisper",Path(TEMP.name)),("cpu",False))
            probe.assert_not_called()
            self.assertEqual(acceleration.whisper_device("auto","whisper",Path(TEMP.name)),("cpu",False))
            with self.assertRaisesRegex(ValueError,"CUDA"):
                acceleration.whisper_device("gpu","whisper",Path(TEMP.name))

    def test_whisper_selects_cuda_with_most_free_memory_and_detected_precision(self):
        devices = [{"index":0,"freeBytes":2**31,"fp16":True},
                   {"index":2,"freeBytes":2**32,"fp16":False}]
        with patch.object(acceleration,"torch_status",return_value={"devices":devices}):
            self.assertEqual(acceleration.whisper_device("gpu","whisper",Path(TEMP.name)),("cuda:2",False))

    def test_whisper_auto_retries_cpu_but_cancellation_does_not(self):
        with tempfile.TemporaryDirectory(dir=TEMP.name) as tmp:
            folder = Path(tmp)
            args = ("whisper",folder/"sample.wav",folder/"base.pt",folder,"auto")
            with patch.object(acceleration,"whisper_device",return_value=("cuda:0",True)):
                execute = Mock(side_effect=[RuntimeError("GPU"),None])
                self.assertEqual(acceleration.transcribe(*args,runner=execute),
                                 {"device":"cpu","fp16":False,"fallback":True})
                calls = [call.args[0] for call in execute.call_args_list]
                self.assertEqual([(argv[argv.index("--device")+1],argv[argv.index("--fp16")+1]) for argv in calls],
                                 [("cuda:0","True"),("cpu","False")])
                execute = Mock(side_effect=Cancelled)
                with self.assertRaises(Cancelled):
                    acceleration.transcribe(*args,runner=execute)
                execute.assert_called_once()

    def test_nvenc_requires_a_successful_encode(self):
        with patch.object(acceleration,"run_command",side_effect=[" V....D h264_nvenc NVIDIA",RuntimeError()]) as run:
            self.assertEqual(acceleration.nvenc_status("ffmpeg",Path(TEMP.name))["state"],"failed")
            self.assertIn("h264_nvenc",run.call_args.args[0])
        with patch.object(acceleration,"run_command",return_value=" V....D libx264"):
            self.assertEqual(acceleration.nvenc_status("ffmpeg",Path(TEMP.name))["state"],"not_supported")

    def test_reel_nvenc_failure_falls_back_to_libx264_and_old_cpu_cuts_copy(self):
        with tempfile.TemporaryDirectory(dir=TEMP.name) as tmp:
            folder = Path(tmp)
            args = (folder,[folder/"clip-01.mp4"],[{"duration":1,"frames":30}])
            with patch.object(acceleration,"nvenc_status",return_value={"state":"ready"}):
                with patch.object(reel,"run_command",side_effect=[RuntimeError("GPU"),None]) as run:
                    result = reel.assemble(*args,reel.Settings(encoder="nvenc"),None,"ffmpeg")
                    self.assertEqual(result,{"encoder":"libx264","encoderFallback":True})
                    self.assertIn("h264_nvenc",run.call_args_list[0].args[0])
                    self.assertIn("libx264",run.call_args.args[0])
            with patch.object(reel,"run_command") as run:
                self.assertEqual(reel.assemble(*args,reel.Settings(),None,"ffmpeg")["encoder"],"copy")
                run.assert_called_once()

    def test_consent_and_device_validation(self):
        self.assertEqual(client.post("/api/acceleration",json={"approve":False}).status_code,403)
        with patch.object(acceleration,"report",return_value={"nvenc":{"state":"ready"}}):
            self.assertEqual(client.post("/api/acceleration",json={"approve":True}).json()["nvenc"]["state"],"ready")
        data = wf("audio","transcribe")
        data["nodes"][1]["data"]["device"] = "invalid"
        self.assertEqual(client.post("/api/validate",json=data).status_code,422)

    @unittest.skipUnless(os.getenv("TEST_NVENC")=="1", "Opcjonalny test sprzętowy NVENC")
    def test_real_nvenc_reel_assembly(self):
        folder = Path(TEMP.name)
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        status = acceleration.nvenc_status(ffmpeg,folder)
        if status["state"]!="ready" or not ffprobe:
            self.skipTest(f"NVENC/FFprobe niedostępne: {status['state']}")
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path = Path(temp)
            clip = path/"clip-01.mp4"
            subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i","color=size=360x360:rate=24:duration=1",
                            "-c:v","libx264",str(clip)],check=True,timeout=20)
            settings = reel.Settings(format="1:1",resolution=360,fps=24,encoder="nvenc")
            encoded = reel.assemble(path,[clip],[{"duration":1,"frames":24}],settings,None,ffmpeg)
            self.assertEqual(encoded["encoder"],"h264_nvenc")
            reel.verify_video(path/"video.mp4",ffprobe,settings,1,False)
