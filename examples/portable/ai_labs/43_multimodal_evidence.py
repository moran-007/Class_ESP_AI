"""分别生成图像/声音证据并汇总，不联网、不声称音画同步。"""
import numpy as np
from ai_robot import multimodal
from ai_robot.learning import vision, sound


def main():
    visual, _ = multimodal.visual_result(vision.demo_frame(), vision.ColorDetector(),
                                         vision.Settings(), '合成演示')
    audio = sound.synth('clap', np.random.default_rng(42))
    model = multimodal.demo_sound_model()
    classification = multimodal.sound_result(audio, model, '合成演示', '合成训练')
    evidence = multimodal.evidence(visual=visual, audio=classification,
                                   image_source='合成演示', audio_source='合成演示')
    print(multimodal.offline_summary(evidence))
    print('文字网关提示长度（未提交）：', len(multimodal.build_prompt('说明各项证据的限制', evidence)))


if __name__ == '__main__':
    main()
