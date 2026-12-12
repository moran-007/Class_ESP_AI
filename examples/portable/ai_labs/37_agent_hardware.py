"""--run会读取ADC并向真实屏幕和RGB执行有限计划；默认仅虚拟演示，不联网。"""
import argparse
import json
from ai_robot import Robot, ActionExecutor, HardwareBindings
from ai_robot.agent import World, build, local_plan, execute

PORT='COM5'
ADC_PIN=1
SCREEN=dict(panel='st7789_240x320',SCL=10,SDA=11,CS=14,DC=21,RES=7,BLK=6,rotation=1)
TOOLS=('light','read_sensor','show_text')
DOCS={'旋钮助手':'旋钮读数范围为0到4095。本例读取一次ADC，由本人发起下一轮，不自主循环。'}


def run(options, *, robot_factory=Robot):
    def prepare(adc):
        world=World(adc=adc)
        prompt,hits=build(options.task,DOCS,{},world,TOOLS)
        raw=local_plan(options.task,hits,True,TOOLS)
        return world,raw,prompt
    if options.run:
        with robot_factory(port=options.port) as robot:
            if robot.get_info()['capabilities'].get('session_pin_claims') is not True:
                raise RuntimeError('本例要求临时引脚声明能力')
            robot.display.set(**SCREEN); robot.start(); robot.analog.set(ADC_PIN)
            adc=robot.adc.read(ADC_PIN)
            world,raw,prompt=prepare(adc)
            executor=ActionExecutor(robot,bindings=HardwareBindings(adc_pin=ADC_PIN,screen=True),allowed_tools=TOOLS)
            ticket=executor.prepare(raw)
            execution=executor.execute(ticket,confirmed=True).to_dict()
            logs=None
    else:
        adc=2048
        world,raw,prompt=prepare(adc)
        _,logs=execute(world,raw,TOOLS)
        execution=None
    report={'mode':'offline single-round rules','adc_context':adc,
            'context_source':'esp32_adc' if options.run else 'simulation',
            'plan':json.loads(raw),'execution':execution,'virtual_logs':logs,
            'physical_verified':False}
    print(json.dumps(report,ensure_ascii=False,indent=2)); return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true'); p.add_argument('--port',default=PORT)
    p.add_argument('--task',default='读取传感器，然后打开绿灯，然后显示文字：旋钮助手')
    run(p.parse_args())


if __name__=='__main__': main()
