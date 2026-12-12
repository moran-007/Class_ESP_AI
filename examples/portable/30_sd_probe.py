"""运行会驱动SDMMC信号并只读首扇区；不挂载、写文件或格式化SD卡。"""
from ai_robot import Robot

PORT = "COM5"
CLK, CMD, D0, D1, D2, D3, CD = 1, 8, 13, 2, 9, 12, 5
FREQUENCY_KHZ = 20000

# 当前PCB以参考项目pinmap为准，勿混用旧PCB的屏幕默认接线；无需重接当前PCB。
# SD采用4位SDMMC；CD低电平表示插卡，cd=-1可禁用CD检测。
with Robot(port=PORT, timeout=15.0) as robot:
    report = robot.sd.probe(clk=CLK, cmd=CMD, d0=D0, d1=D1, d2=D2, d3=D3,
                            cd=CD, frequency_khz=FREQUENCY_KHZ)
    print(report)
    if not (report["read_ok"] and report["cleanup_ok"]):
        raise RuntimeError(f"SD只读探测未通过：{report['error']}")
    print("SD首扇区读取及GPIO清理通过；physical_verified仍为False，实物效果待人工确认。")
