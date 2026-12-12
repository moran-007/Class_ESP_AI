"""Exercise the classroom setup and light scripts through the real SDK parser.

ScriptTransport supplies synthetic board replies; these checks are not optical
or wireless hardware verification.
"""
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from ai_robot import DeviceError, Robot, UnsupportedCapability
from test_sdk import response
from test_wireless import WirelessWire, status

EXAMPLES = Path(__file__).resolve().parents[3] / "examples" / "portable"


def example(number):
    path = next(EXAMPLES.glob(f"{number}_*.py"))
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def board(*, role="master", mode="off", mac="02:00:00:00:00:01",
          ip="192.168.1.101", result=None, fail_save=False, screen=False):
    def mutate(request, reply):
        op = request["op"]
        if op == "device.info":
            reply["data"]["capabilities"].update(wifi_provisioning=mode != "espnow", display=True)
        elif op == "device.status":
            reply["data"]["display"] = {"configured": screen}
        elif op == "wifi.status":
            reply["data"] = dict(state="connected" if ip else "connecting", ip=ip)
        elif op == "wifi.connect":
            reply["data"] = result or dict(state="connected", provisioning="saved", ip=ip,
                                             ssid=request["args"]["ssid"], error="")
        elif op == "wireless.configure" and fail_save:
            return response(request, code="STORAGE_ERROR", message="synthetic save failure")
        elif op == "display.begin":
            reply["data"] = dict(width=160, height=128)
        return reply
    return WirelessWire(snapshot=status(role=role, mode=mode, mac=mac, ip=ip), outer_mutate=mutate)


def screen_board(*, screen_size=(160, 128), page_size=(160, 128), mode="lan"):
    from test_wireless_screen import ScreenWire
    def remote(request, reply):
        if request["op"] == "device.status":
            reply["data"]["display"] = dict(configured=True, width=screen_size[0], height=screen_size[1])
        elif request["op"] == "pages.info":
            reply["data"].update(width=page_size[0], height=page_size[1])
        elif request["op"] == "pages.show" and screen_size != page_size:
            return response(request, code="CONFIG_INVALID", message="Runtime screen size must match page canvas")
        return reply
    wire = ScreenWire(mode=mode, remote_mutate=remote)
    if mode == "lan":
        wire.snapshot["peer"] = "192.168.3.247"
    return wire


class WirelessExampleTests(unittest.TestCase):
    def run_example(self, number, wires, **arguments):
        module = example(number)
        wires = iter(wires)
        output = StringIO()
        def connect(*args, **options):
            return Robot(transport=next(wires), heartbeat_interval=None, **options)
        with patch.object(module, "Robot", side_effect=connect), \
                patch.object(Robot, "wait"), redirect_stdout(output):
            result = module.main(**arguments)
        return result, output.getvalue()

    def test_info_is_read_only_and_espnow_does_not_query_unavailable_wifi(self):
        wire = board(mode="espnow")
        _, text = self.run_example(32, [wire])
        self.assertIn("02:00:00:00:00:01", text)
        self.assertIn("没有路由器 IP", text)
        self.assertEqual({r["op"] for r in wire.requests}, {"device.info", "wireless.status"})
        self.assertTrue(wire.closed)

    def test_wifi_success_prints_ip_and_screen_uses_saved_wiring_without_echoing_password(self):
        probe, control = board(), board(screen=True)
        _, text = self.run_example(33, [probe, control], wifi_name="Classroom",
                                   wifi_password="synthetic-password", show_on_screen=True)
        self.assertIn("192.168.1.101", text)
        self.assertNotIn("synthetic-password", text)
        ops = [r["op"] for r in control.requests]
        self.assertNotIn("config.apply", ops)
        self.assertNotIn("maintenance.exit", ops)
        drawing = [r["args"]["text"] for r in control.requests if r["op"] == "display.text"]
        self.assertIn("192.168.1.101", "\n".join(drawing))
        self.assertTrue(probe.closed and control.closed)

    def test_failed_wifi_does_not_report_retained_old_ip_as_success(self):
        probe = board()
        control = board(result=dict(state="connected", provisioning="failed", ip="192.168.1.88",
                                    saved=True, error="connect_timeout"))
        output = StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(RuntimeError, "本次配网未确认成功"):
            self.run_example(33, [probe, control], wifi_name="Classroom", wifi_password="synthetic-password")
        self.assertNotIn("192.168.1.88", output.getvalue())
        self.assertTrue(control.closed)

    def test_espnow_wifi_failure_occurs_before_password_prompt_or_control_session(self):
        wire = board(mode="espnow")
        with patch("builtins.input", side_effect=AssertionError("must not prompt")):
            with self.assertRaisesRegex(RuntimeError, "暂停配网"):
                self.run_example(33, [wire])
        self.assertNotIn("session.open", [r["op"] for r in wire.requests])

    def test_pairing_reads_both_addresses_and_generates_one_private_key_for_both_modes(self):
        for mode in ("espnow", "lan"):
            with self.subTest(mode=mode):
                master = board()
                slave = board(role="slave", mac="02:00:00:00:00:02", ip="192.168.1.102")
                master.maintenance = slave.maintenance = True
                _, text = self.run_example(34, [master, slave], mode=mode)
                a = next(r["args"] for r in master.requests if r["op"] == "wireless.configure")
                b = next(r["args"] for r in slave.requests if r["op"] == "wireless.configure")
                self.assertEqual(a["key"], b["key"])
                self.assertRegex(a["key"], r"^[0-9a-f]{32}$")
                self.assertNotIn(a["key"], text)
                self.assertEqual(a["peer"], "02:00:00:00:00:02" if mode == "espnow" else "192.168.1.102")
                self.assertEqual(b["peer"], "02:00:00:00:00:01" if mode == "espnow" else "192.168.1.101")
                self.assertIn("RESET", text)
                self.assertFalse(master.maintenance or slave.maintenance)
                self.assertTrue(master.closed and slave.closed)

    def test_pairing_refuses_wrong_roles_or_missing_network_before_saving(self):
        for master, slave, mode in (
            (board(role="slave"), board(), "espnow"),
            (board(), board(role="slave", ip=""), "lan"),
            (board(mode="espnow"), board(role="slave"), "lan"),
        ):
            with self.assertRaises(RuntimeError): self.run_example(34, [master, slave], mode=mode)
            self.assertFalse(any(r["op"] in ("wireless.configure", "maintenance.exit")
                                 for r in master.requests + slave.requests))
            self.assertTrue(master.closed and slave.closed)

    def test_partial_save_closes_both_and_keeps_maintenance_without_retries(self):
        master, slave = board(), board(role="slave", fail_save=True)
        master.maintenance = slave.maintenance = True
        module = example(34)
        wires = iter([master, slave])
        output = StringIO()
        with patch.object(module, "Robot", side_effect=lambda **kw: Robot(
                transport=next(wires), heartbeat_interval=None, **kw)), redirect_stdout(output):
            with self.assertRaises(DeviceError): module.main()
        self.assertIn("可能只有一板保存", output.getvalue())
        self.assertTrue(master.maintenance and slave.maintenance)
        self.assertTrue(master.closed and slave.closed)
        for wire in (master, slave):
            self.assertEqual(sum(r["op"] == "wireless.configure" for r in wire.requests), 1)

    def test_wrong_light_target_never_opens_remote_session_or_reconfigures_pairing(self):
        for number, arguments in ((35, dict(slave_mac="02:99:99:99:99:99")),
                                  (36, dict(slave_ip="192.168.1.199")),
                                  (37, dict(address="wrong"))):
            wire = board(mode="lan" if number == 36 else "espnow")
            with self.assertRaises((ValueError, UnsupportedCapability)):
                self.run_example(number, [wire], **arguments)
            self.assertFalse(wire.remote.requests)
            self.assertFalse(any(r["op"] == "wireless.configure" for r in wire.requests))
            self.assertTrue(wire.closed)

    def test_light_scripts_send_only_remote_light_commands_and_close_both_sessions(self):
        for number in (35, 36, 37):
            with self.subTest(number=number):
                ip = "192.168.1.102"
                wire = WirelessWire(snapshot=status(mode="lan", peer=ip) if number == 36 else status())
                args = dict(slave_ip=ip) if number == 36 else dict(slave_mac=status()["peer"]) if number == 35 else dict(address=status()["peer"])
                self.run_example(number, [wire], **args)
                light_op = "gpio.write" if number == 37 else "led.set"
                self.assertEqual(sum(r["op"] == light_op for r in wire.remote.requests), 6 if number == 37 else 3)
                self.assertFalse(any(r["op"] in ("led.set", "gpio.write", "wireless.configure") for r in wire.requests))
                self.assertEqual(wire.remote.requests[-1]["op"], "session.close")
                self.assertEqual(wire.requests[-1]["op"], "session.close")
                self.assertTrue(wire.closed)

    def test_short_pair_examples_use_one_shared_code_and_only_apply_first_group(self):
        for number in (38, 39):
            with self.subTest(number=number):
                master = board()
                slave = board(role="slave", mac="02:00:00:00:00:02", ip="192.168.1.102")
                master.maintenance = slave.maintenance = True
                arguments = dict(second_ip="192.168.1.103") if number == 39 else {}
                _, text = self.run_example(number, [master, slave], **arguments)
                a = [r["args"] for r in master.requests if r["op"] == "wireless.configure"]
                b = [r["args"] for r in slave.requests if r["op"] == "wireless.configure"]
                self.assertEqual(len(a), 1)
                self.assertEqual(len(b), 1)
                self.assertEqual(a[0]["key"], b[0]["key"])
                self.assertNotIn(a[0]["key"], text)
                self.assertEqual(a[0]["peer"], "02:00:00:00:00:02" if number == 38 else "192.168.1.102")
                self.assertEqual(b[0]["peer"], "02:00:00:00:00:01" if number == 38 else "192.168.1.101")
                self.assertFalse(any(r["op"] == "wireless.request" for r in master.requests))
                self.assertTrue(master.closed and slave.closed)
                self.assertFalse(master.maintenance or slave.maintenance)

    def test_screen_example_switches_saved_pages_and_sends_text_without_persistent_writes(self):
        wire = screen_board()
        _, text = self.run_example(40, [wire], pages=("home", "detail"), pause=0, hold=0)
        screen = [r for r in wire.remote.requests if r["op"].startswith(("pages.", "display."))]
        self.assertEqual([r["op"] for r in screen], ["pages.info", "pages.show", "pages.text",
                                                    "pages.show", "pages.text", "display.begin",
                                                    "display.fill", "display.text"])
        self.assertEqual(screen[1]["args"], {"id": "home"})
        self.assertEqual(screen[3]["args"], {"id": "detail"})
        self.assertEqual(screen[-1]["args"]["text"], "主机发来的文字")
        self.assertFalse(any(r["op"] in ("config.apply", "pages.upload.begin", "pages.startup")
                             for r in wire.remote.requests))
        self.assertIn("回执不等于实物确认", text)
        self.assertTrue(wire.closed)

    def test_screen_example_missing_page_never_sends_show_or_text(self):
        wire = screen_board()
        with self.assertRaisesRegex(ValueError, "PAGE_IDS"):
            self.run_example(40, [wire], pages=("missing",), pause=0, hold=0)
        self.assertFalse(any(r["op"] in ("pages.show", "pages.text", "display.text")
                             for r in wire.remote.requests))
        self.assertTrue(wire.closed)

    def test_screen_example_skips_incompatible_saved_canvas_but_draws_direct_text(self):
        wire = screen_board(screen_size=(320, 240), page_size=(160, 128))
        _, text = self.run_example(40, [wire], pages=("home", "detail"), pause=0, hold=0)
        screen = [r for r in wire.remote.requests if r["op"].startswith(("pages.", "display."))]
        self.assertEqual([r["op"] for r in screen],
                         ["pages.info", "display.begin", "display.fill", "display.text"])
        self.assertEqual(screen[-1]["args"]["text"], "主机发来的文字")
        self.assertIn("跳过", text)
        self.assertFalse(any(r["op"] in ("config.apply", "pages.upload.begin", "pages.clear")
                             for r in wire.remote.requests))
        self.assertTrue(wire.closed)

    def test_screen_example_default_reuses_saved_espnow_peer_without_an_ip_preset(self):
        wire = screen_board(mode="espnow")
        self.run_example(40, [wire], pages=("home", "detail"), pause=0, hold=0)
        self.assertEqual(sum(r["op"] == "display.text" for r in wire.remote.requests), 1)
        self.assertFalse(any(r["op"] == "wireless.configure" for r in wire.requests))
        self.assertTrue(wire.closed)

    def test_screen_example_explicit_ip_still_checks_the_selected_peer(self):
        wire = screen_board()
        self.run_example(40, [wire], slave_ip="192.168.3.247",
                         pages=("home", "detail"), pause=0, hold=0)
        self.assertEqual(sum(r["op"] == "display.text" for r in wire.remote.requests), 1)
        wrong = screen_board()
        with self.assertRaises(UnsupportedCapability):
            self.run_example(40, [wrong], slave_ip="192.168.3.248", pause=0, hold=0)
        self.assertFalse(wrong.remote.requests)
        self.assertTrue(wire.closed and wrong.closed)


if __name__ == "__main__":
    unittest.main()
