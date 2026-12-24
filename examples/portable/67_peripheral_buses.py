"""显式选择实验才连接开发板。I²C 要外接 3.3V 上拉，SPI/UART 使用回环。"""
import argparse

from ai_robot import Robot

PORT = "AUTO"
I2C_SDA, I2C_SCL, I2C_ADDRESS = 4, 5, 0x40
SPI_SCK, SPI_MISO, SPI_MOSI, SPI_CS = 4, 5, 6, 7
UART_TX, UART_RX = 4, 5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", choices=("i2c", "spi", "uart"))
    parser.add_argument("--port", default=PORT)
    args = parser.parse_args()
    if args.run is None:
        parser.print_help()
        return

    with Robot(port=args.port) as robot:
        robot.start()
        if args.run == "i2c":
            # 这里读取一个字节。寄存器型设备应按资料填写 write 参数。
            robot.i2c.set(I2C_SDA, I2C_SCL)
            print(robot.i2c.transfer(I2C_ADDRESS, read=1).hex())
        elif args.run == "spi":
            # 仅回环时短接 MOSI 与 MISO，别同时接外部 SPI 从机。
            robot.spi.set(SPI_SCK, SPI_MISO, SPI_MOSI, SPI_CS)
            print(robot.spi.transfer(b"SPI").hex())
        else:
            # 仅回环时短接 TX 与 RX，使用 GPIO TTL 电平。
            robot.uart.set(UART_TX, UART_RX)
            robot.uart.write(b"UART")
            robot.wait(0.05)
            print(robot.uart.read(4))


if __name__ == "__main__":
    main()
