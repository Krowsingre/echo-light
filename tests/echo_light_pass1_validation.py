from pathlib import Path
root = Path(__file__).resolve().parents[1]
text = (root / 'echo_ui' / 'light_app.py').read_text(encoding='utf-8')
main = (root / 'main_light.py').read_text(encoding='utf-8')
required = ['class MediaValidationWorker(QThread)','class EchoLightWindow(EchoWindow)','Path.home() / "Documents" / "Echo Light"','strftime("%Y-%m-%d %H-%M-%S")','model_name="small"','def _request_termination_confirmation','def _confirm_termination','def closeEvent(self, event)','def dragEnterEvent(self, event)','def dropEvent(self, event)','Transcription complete.']
for token in required: assert token in text, token
assert 'from echo_ui.light_app import run' in main
assert 'worker.start()' in text
assert '.wait(' not in text
print('Echo Light Pass 1 cumulative validation: PASS')
