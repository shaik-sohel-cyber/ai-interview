import sys
sys.path.insert(0, r'G:\sols projects\ai-interiew\backend')
from TTS.api import TTS
print('TTS import ok')
for model in ['tts_models/en/ljspeech/fast_pitch', 'tts_models/en/ljspeech/vits', 'tts_models/en/ljspeech/speedy-speech', 'tts_models/en/ljspeech/glow-tts']:
    print('\nMODEL:', model)
    try:
        tts = TTS(model_name=model, progress_bar=False, gpu=False)
        print('loaded model', model)
        wav = tts.tts('Testing one two three', speed=1.1)
        print('generated audio len', len(wav) if hasattr(wav, 'tobytes') else len(wav))
    except Exception as e:
        print('ERROR', type(e).__name__, e)
