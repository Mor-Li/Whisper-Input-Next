"""Windows backend tests. Never register shortcuts, open a mic or change the clipboard."""
import ctypes
import os
from ctypes import wintypes
import sys
import unittest
from unittest.mock import Mock, patch


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsTests(unittest.TestCase):
    def setUp(self):
        from src.ui.windows import Hotkeys
        from src.keyboard.listener import KeyboardManager

        with patch.dict(os.environ, HOTKEY_MODIFIER="ctrl", TRANSCRIPTIONS_BUTTON="f"):
            self.manager = KeyboardManager(Mock(), Mock(), Mock(), Mock())
        self.manager.toggle_recording = Mock()
        self.manager.toggle_local_recording = Mock()
        self.keys = Hotkeys()
        self.keys.user32 = Mock()

    def test_dispatch_and_unregister(self):
        from src.ui.windows import WM_HOTKEY, MOD_NOREPEAT
        self.keys.register(self.manager, True, True)
        api = self.keys.user32
        api.RegisterHotKey.assert_any_call(None, 1, MOD_NOREPEAT | 2, ord("F"))
        msg = wintypes.MSG(message=WM_HOTKEY, wParam=2)
        self.assertEqual(self.keys.nativeEventFilter(None, ctypes.addressof(msg)), (True, 0))
        self.manager.toggle_local_recording.assert_called_once()
        self.manager.toggle_recording.assert_not_called()
        self.keys.close()
        self.assertEqual(api.UnregisterHotKey.call_count, 2)

    def test_conflict_releases_registered_keys(self):
        api = self.keys.user32
        api.RegisterHotKey.side_effect = [True, False]
        with self.assertRaises(RuntimeError):
            self.keys.register(self.manager, True, True)
        api.UnregisterHotKey.assert_called_once_with(None, 1)

    def test_local_only_leaves_find_available(self):
        self.keys.register(self.manager, False, True)
        self.keys.user32.RegisterHotKey.assert_called_once_with(None, 1, 0x4002, ord("I"))

    def test_paste(self):
        from pynput.keyboard import Key
        from unittest.mock import MagicMock
        self.manager.keyboard = MagicMock()
        with patch("src.keyboard.listener.pyperclip.copy") as copy:
            self.manager.type_text("你好 Windows")
        copy.assert_called_once_with("你好 Windows")
        self.manager.keyboard.pressed.assert_called_once_with(Key.ctrl)
        self.manager.keyboard.press.assert_called_once_with("v")
        self.manager.keyboard.release.assert_called_once_with("v")

    def test_local_cli_uses_model_directory_for_unicode_paths(self):
        import json
        import tempfile
        from pathlib import Path
        from src.transcription.local_whisper import LocalWhisperProcessor

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "语音 输入"
            root.mkdir()
            cli = root / "whisper-cli.exe"
            model = root / "ggml-tiny.bin"
            cli.touch()
            model.touch()

            def run(cmd, **kwargs):
                self.assertEqual(kwargs["cwd"], str(root))
                self.assertEqual(cmd[0], str(cli))
                self.assertEqual(cmd[cmd.index("-m") + 1], model.name)
                prefix = cmd[cmd.index("-of") + 1]
                data = {"transcription": [{"text": "你好"}]}
                Path(prefix + ".json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            with patch.dict(os.environ, WHISPER_CLI_PATH=str(cli), WHISPER_MODEL_PATH=str(model)):
                processor = LocalWhisperProcessor()
            with patch("src.transcription.local_whisper.subprocess.run", side_effect=run):
                self.assertEqual(processor._call_whisper_cpp("sample.wav"), "你好")
