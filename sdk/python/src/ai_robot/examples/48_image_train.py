"""从47采集的数据训练课堂图像模型并导出NPZ；不打开摄像头或开发板。"""
from pathlib import Path
from ai_robot import ImageTrainer

DATASET = Path.cwd() / 'AI_Maker_Training'
MODEL = DATASET / 'classroom_model.npz'


def progress(stage, value, total):
    if stage == 'epoch':
        print('轮次', value['epoch'], '/', total,
              '验证准确率', round(value['val_accuracy'], 3))


def main():
    with ImageTrainer(DATASET) as trainer:
        report = trainer.train(MODEL, epochs=20, roi=75,
                               methods=('light', 'rotate'), copies=1,
                               report_path=DATASET/'classroom_report.json', progress=progress)
    print('训练/验证/测试样本：', report['split_counts'])
    print('测试准确率：', report['accuracy'], '；最佳轮次：', report['best_epoch'])
    print('模型已保存：', MODEL)
    print('训练成绩与模型分数都不是实际使用效果或实物验收。')


if __name__ == '__main__':
    main()
