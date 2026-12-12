"""Sync the explicit classroom example list into the SDK before building.

Use --check in verification. No hardware, user files or old credential-bearing
experiments are copied. examples/portable/ai_labs remains the editable source.
"""
import argparse
from pathlib import Path
import shutil


NAMES = (
    '32_knn_hardware.py', '33_sound_hardware.py', '34_text_hardware.py',
    '35_knowledge_hardware.py', '36_robot_hardware.py', '37_agent_hardware.py',
    '38_vision_contract.py', '39_image_training.py', '40_model_evaluation.py',
    '41_vision_rules.py', '42_gesture_training.py', '43_multimodal_evidence.py',
    '44_evidence_hardware.py', '45_image_function.py', '46_gesture_function.py',
    '47_image_collect.py', '48_image_train.py', '49_custom_image_function.py',
    '50_visual_classroom.py', '51_bundled_examples.py',
    '52_image_preview.py', '53_gesture_preview.py',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    options = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = root / 'examples' / 'portable' / 'ai_labs'
    target = root / 'sdk' / 'python' / 'src' / 'ai_robot' / 'examples'
    if not options.check:
        target.mkdir(parents=True, exist_ok=True)
    failures = []
    for name in NAMES:
        origin, destination = source / name, target / name
        if options.check:
            if not destination.is_file() or destination.read_bytes() != origin.read_bytes():
                failures.append(name)
        else:
            shutil.copyfile(origin, destination)
    if failures:
        raise SystemExit('SDK示例未同步：' + ', '.join(failures))
    print(f'{len(NAMES)} SDK examples ' + ('match' if options.check else 'synced'))


if __name__ == '__main__':
    main()
