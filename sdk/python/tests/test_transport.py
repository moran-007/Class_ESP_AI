"""Serial fragmentation and deadline checks without opening a physical port."""
import unittest

from ai_robot.transport import SerialTransport


class SerialStub:
    def __init__(self, payload=b"", timeout=0):
        self.pending = bytearray(payload)
        self._timeout = timeout
        self.reconfigurations = []
        self.reads = []

    @property
    def timeout(self):
        return self._timeout

    @timeout.setter
    def timeout(self, value):
        self.reconfigurations.append(value)
        self._timeout = value

    @property
    def in_waiting(self):
        return len(self.pending)

    def read(self, size):
        self.reads.append((size, self.timeout))
        result = bytes(self.pending[:size])
        del self.pending[:size]
        return result


class SerialReadTests(unittest.TestCase):
    def connect(self, payload=b"", timeout=0):
        wire = SerialTransport.__new__(SerialTransport)
        wire._serial = SerialStub(payload, timeout)
        return wire, wire._serial

    def test_zero_length_read_does_not_consume_or_reconfigure_serial(self):
        wire, port = self.connect(b"ABC", timeout=0.02)
        self.assertEqual(wire.read(0, 2), b"")
        self.assertEqual(port.pending, b"ABC")
        self.assertEqual(port.reads, [])
        self.assertEqual(port.reconfigurations, [])
        self.assertEqual(port.timeout, 0.02)
        self.assertEqual(wire.read(3, 2), b"ABC")

    def test_invalid_read_sizes_are_rejected_before_serial_io(self):
        for size in (-1, True, False, 0.0, 1.0, "1", None):
            with self.subTest(size=size):
                wire, port = self.connect(b"ABC", timeout=0.02)
                with self.assertRaises(ValueError):
                    wire.read(size, 2)
                self.assertEqual(port.pending, b"ABC")
                self.assertEqual(port.reads, [])
                self.assertEqual(port.reconfigurations, [])
                self.assertEqual(port.timeout, 0.02)

    def test_fragmented_response_does_not_reconfigure_each_read(self):
        payload = bytes(range(256)) * 5 + b"\n"
        wire, port = self.connect(payload)
        pieces = [wire.read(256, remaining) for remaining in (4, 3.9, 3.8, 3.7, 3.6, 3.5)]
        self.assertEqual(b"".join(pieces), payload)
        self.assertTrue(all(len(piece) <= 256 for piece in pieces))
        self.assertEqual(port.reconfigurations, [0.05])

    def test_empty_slices_can_be_retried_without_reconfiguring(self):
        wire, port = self.connect()
        self.assertEqual(wire.read(256, 2), b"")
        self.assertEqual(wire.read(256, 1.9), b"")
        port.pending.extend(b"ready\n")
        self.assertEqual(wire.read(256, 1.8), b"ready\n")
        self.assertEqual(port.reconfigurations, [0.05])

    def test_short_remaining_deadline_and_nonblocking_reads_are_respected(self):
        wire, port = self.connect()
        for remaining in (0.02, 0.005, 0, -1):
            self.assertEqual(wire.read(256, remaining), b"")
            self.assertLessEqual(port.timeout, max(0, remaining))
        self.assertEqual(port.reconfigurations, [0.02, 0.005, 0])

    def test_single_byte_and_short_replies_do_not_wait_for_full_buffer(self):
        wire, port = self.connect(b"OK\n")
        self.assertEqual(wire.read(1, 2), b"O")
        self.assertEqual(wire.read(256, 2), b"K\n")
        self.assertEqual([size for size, _ in port.reads], [1, 1, 1])


if __name__ == "__main__":
    unittest.main()
