"""Public 7P ST7789 preset. Copy to hardware_defaults.py for personal wiring."""
PORT = 'COM5'  # Explicit example only; choose your board's actual port.
CAMERA = 0
DISPLAY = dict(panel='st7789_240x320', sck=4, mosi=5, cs=15,
               dc=7, rst=6, backlight=-1, rotation=1, invert=True)
