"""--run会驱动真实RGB/舵机；先核实供电、共地、角度与活动空间。默认只预览。"""
import argparse
import json
from ai_robot import Robot, ActionExecutor, HardwareBindings
from ai_robot.planning import offline, parse_plan

PORT='COM5'
SERVO_PIN=17
SERVO_MIN=40
SERVO_MAX=120


def run(options, *, robot_factory=Robot):
    raw=offline(options.task)
    actions=parse_plan(raw)
    if not actions: raise ValueError('离线规则未匹配，请使用允许的明确短语')
    report={'mode':'offline rules, not LLM','plan':json.loads(raw),
            'execution':None,'physical_verified':False}
    if options.run:
        with robot_factory(port=options.port) as robot:
            if robot.get_info()['capabilities'].get('session_pin_claims') is not True:
                raise RuntimeError('本例要求临时引脚声明能力')
            robot.servo.set(SERVO_PIN,name='arm',min_angle=SERVO_MIN,max_angle=SERVO_MAX)
            robot.start()
            executor=ActionExecutor(robot,bindings=HardwareBindings(servo_name='arm',
                servo_min_angle=SERVO_MIN,servo_max_angle=SERVO_MAX))
            ticket=executor.prepare(raw)
            report['execution']=executor.execute(ticket,confirmed=True).to_dict()
    print(json.dumps(report,ensure_ascii=False,indent=2)); return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true'); p.add_argument('--port',default=PORT)
    p.add_argument('--task',default='打开蓝灯，然后回到中间')
    run(p.parse_args())


if __name__=='__main__': main()
