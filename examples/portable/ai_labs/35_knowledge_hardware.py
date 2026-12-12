"""--run会配置并写入真实屏幕；默认展示原文检索，无联网生成或语音上传。"""
import argparse
import json
from ai_robot import Robot, ActionExecutor, HardwareBindings
from ai_robot.knowledge import retrieve

PORT='COM5'
SCREEN=dict(panel='st7789_240x320',SCL=10,SDA=11,CS=14,DC=21,RES=7,BLK=6,rotation=1)
DOCUMENTS={'我的作品':'作品名称是旋钮台灯。旋钮改变灯光亮度。LED串联合适的限流电阻。'}


def run(options, *, robot_factory=Robot):
    hits=retrieve(DOCUMENTS,options.question,top_k=1)
    text=hits[0].chunk.text[:40] if hits else '资料不足，请先补充作品资料。'
    report={'mode':'offline original excerpt, not generated answer','question':options.question,
            'text':text,'source':hits[0].chunk.source if hits else None,
            'execution':None,'physical_verified':False}
    if options.run:
        with robot_factory(port=options.port) as robot:
            if robot.get_info()['capabilities'].get('session_pin_claims') is not True:
                raise RuntimeError('本例要求临时引脚声明能力，请核对教学固件')
            robot.display.set(**SCREEN); robot.start()
            executor=ActionExecutor(robot,bindings=HardwareBindings(screen=True))
            ticket=executor.prepare({'reply':'检索原文','actions':[{'action':'show_text','text':text}]})
            report['execution']=executor.execute(ticket,confirmed=True).to_dict()
    print(json.dumps(report,ensure_ascii=False,indent=2)); return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true'); p.add_argument('--port',default=PORT)
    p.add_argument('--question',default='台灯的旋钮有什么作用？')
    run(p.parse_args())


if __name__=='__main__': main()
