"""视觉后端接口示例：构造测试帧与检测结果，不访问摄像头或控制硬件。"""
import json
from ai_robot import Frame, Detection, PerceptionResult, VisionProvider


class TeachingProvider:
    """A deterministic test adapter, not an image recognition model."""
    def predict(self, frame):
        return PerceptionResult(frame,(Detection('test_target',1.0,(0,0,1,1)),),
                                model_id='contract-test-only')


def main():
    frame=Frame(bytes(2*2*3),2,2,'rgb24',frame_id='test-frame',source='generated-test')
    provider=TeachingProvider()
    assert isinstance(provider,VisionProvider)
    result=provider.predict(frame)
    print(json.dumps(result.to_dict(),ensure_ascii=False,indent=2))
    print('此输出只验证接口；后续真实视觉模型实现predict(frame)并还原原图坐标。')


if __name__=='__main__': main()
