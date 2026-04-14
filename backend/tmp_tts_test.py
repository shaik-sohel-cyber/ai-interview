import sys
sys.path.insert(0, r'G:\sols projects\ai-interiew\backend')
from silero_tts import TTS
import asyncio

async def main():
    tts = TTS()
    print('use_coqui', tts._use_coqui, 'use_torch', tts._use_torch, 'use_pyttsx3', tts._use_pyttsx3, 'use_windows_sapi', tts._use_windows_sapi)
    tts.prewarm()
    stream = tts.synthesize('Hello world this is a test.')
    frames = []
    async for ev in stream:
        print('frame', ev.frame.sample_rate, ev.frame.num_channels, ev.frame.samples_per_channel, ev.frame.duration, 'final', ev.is_final)
        frames.append(ev.frame)
    print('frames count', len(frames), 'total duration', sum(f.duration for f in frames))

asyncio.run(main())
