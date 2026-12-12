"""仅电脑合成图像训练；不采集摄像头、不联网、不操作开发板。"""
import tempfile
from pathlib import Path
from ai_robot.learning import image


def main():
    with tempfile.TemporaryDirectory() as folder:
        dataset = image.Dataset(folder)
        dataset.demo(n=12)
        model, extractor, report = image.train(folder, dataset.rows, epochs=8)
        sample = image.image_read(dataset.path(dataset.rows[0]))
        scores = model.forward(extractor.one(image.crop_roi(sample, model.roi)))[0]
        print('合成教学数据；不是实景准确率：', report['split_counts'])
        print(image.decide(model.labels, scores, model.threshold, model.margin))
        target = Path(folder) / 'model.npz'
        model.save(target)
        assert image.Model.load(target).labels == model.labels


if __name__ == '__main__':
    main()
