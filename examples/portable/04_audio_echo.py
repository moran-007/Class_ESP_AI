"""运行后播放提示音、录音并回放；先按实际接线修改COM和IO。"""
from array import array
import sys
from time import perf_counter, sleep

from ai_robot import AudioClip, Robot

PORT = "COM4"
SECONDS = 8
# 仅调整电脑上的回放副本，原始录音不变；已经足够响时可设为1.0。
PLAYBACK_GAIN = 8.0


def main():
    with Robot(port=PORT) as robot:
        robot.audio.set(bclk=42, ws=41, din=21, dout=40, sd=39,
                        mic_channel="left", volume=20)
        robot.start()
        beep = AudioClip.tone(880, seconds=0.12, volume=0.15)
        print("一声短音后开始说话，两声短音表示录音结束，随后自动回放。", flush=True)
        for remaining in range(5, 0, -1):
            print(f"准备：{remaining}", flush=True)
            sleep(1)
        robot.audio.play(beep)
        sleep(0.15)
        print(f"正在录音，持续 {SECONDS} 秒……", flush=True)
        started = perf_counter()
        clip = robot.audio.record(seconds=SECONDS)
        elapsed = perf_counter() - started
        clip.to_wav("recording.wav")  # 先保存，结束提示音失败也不丢掉本次录音。
        robot.audio.play(beep)
        sleep(0.15)
        robot.audio.play(beep)
        # 限制峰值，避免直接乘增益造成16位样本溢出或削波。
        gain = min(PLAYBACK_GAIN, 14000 / max(1, clip.peak))
        samples = array("h", clip.pcm)
        if sys.byteorder != "little":
            samples.byteswap()
        gained = array("h", (round(sample * gain) for sample in samples))
        if sys.byteorder != "little":
            gained.byteswap()
        playback = AudioClip(gained.tobytes())
        playback.to_wav("recording_playback.wav")
        print(f"录音结束：音频 {clip.duration_seconds:.2f} 秒，耗时 {elapsed:.2f} 秒。", flush=True)
        print(clip.levels, flush=True)
        sleep(0.6)
        print(f"正在回放，实际增益 {gain:.2f} 倍，请检查人声、语速和断续。", flush=True)
        robot.audio.play(playback)
        print("测试结束，原始录音 recording.wav，回放副本 recording_playback.wav。", flush=True)


if __name__ == "__main__":
    main()
