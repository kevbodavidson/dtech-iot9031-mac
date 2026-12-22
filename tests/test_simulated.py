"""Runs the tool against a simulated adapter on this computer. No hardware needed."""
import os, socket, struct, sys, tempfile, threading, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dtech_iot9031 as t

DEV = bytes.fromhex("020000000001")


def factory_settings():
    d = bytearray(285)
    d[:16], d[16], d[17:23], d[29:35] = t.MAGIC, 0x82, DEV, bytes.fromhex("cc2121010206")
    d[35:41], d[56:62] = b"CH9121", DEV
    d[62:75] = bytes([192, 168, 1, 200, 192, 168, 1, 1, 255, 255, 255, 0, 0])
    target = bytes([192, 168, 1, 100])
    struct.pack_into(t.BLOCK, d, t.PORT2, 0, 0, 2, 1, 3000, target, 2000, 9600, 8, 1, 4)
    struct.pack_into(t.BLOCK, d, t.PORT1, 1, 1, 1, 1, 2000, target, 1000, 9600, 8, 1, 4)
    return bytes(d)


class Simulated(unittest.TestCase):
    def setUp(self):
        self.settings, self.writes = factory_settings(), 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", t.DEVICE_PORT))
        threading.Thread(target=self.serve, daemon=True).start()
        self.backup = os.path.join(tempfile.mkdtemp(), "backup.json")

    def tearDown(self):
        self.sock.sendto(b"stop", ("127.0.0.1", t.DEVICE_PORT))
        self.thread_done.wait(2)
        self.sock.close()

    thread_done = None

    def serve(self):
        self.thread_done = threading.Event()
        while True:
            d, _ = self.sock.recvfrom(999)
            if d == b"stop":
                return self.thread_done.set()
            head = t.MAGIC + bytes([d[16] | 0x80]) + DEV
            if d[16] == t.FIND:
                reply = head + bytes(11) + b"CH9121\0"
            elif d[16] == t.READ:
                reply = head + d[23:29] + self.settings[29:]
            else:
                self.settings, self.writes = d, self.writes + 1
                reply = head + d[23:]
            self.sock.sendto(reply, ("127.0.0.1", t.REPLY_PORT))

    def run_tool(self, *args, answer="yes", taken=False):
        with mock.patch.object(t, "DEST", "127.0.0.1"), \
             mock.patch.object(t, "interfaces", lambda: [("lo", b"\2" * 6)]), \
             mock.patch.object(t, "backup_path", lambda d: self.backup), \
             mock.patch.object(t, "address_taken", lambda ip, d: taken), \
             mock.patch.object(sys, "argv", ["x", *args]), \
             mock.patch("builtins.input", lambda p: answer):
            try:
                t.main()
            except SystemExit as e:
                return e.code

    def test_setup_changes_only_listed_fields_and_undo_restores(self):
        before = self.settings
        self.run_tool("setup", "--ip", "192.168.5.50", "--gateway", "192.168.5.1")
        self.assertEqual(self.writes, 1)
        changed = {i for i in range(29, 285) if before[i] != self.settings[i]}
        self.assertLessEqual(changed, set(range(62, 75)) | set(range(105, 110)) | set(range(116, 123)))
        after = dict(t.describe(self.settings))
        self.assertEqual((after["IP address"], after["RS232 port"], after["Mode"], after["Listen port"]),
                         ("192.168.5.50", "on", "TCP Server", "8222"))
        self.run_tool("undo")
        self.assertEqual(self.settings[29:], before[29:])

    def test_nothing_written_without_yes_or_if_address_taken_or_find(self):
        args = ("setup", "--ip", "192.168.5.50", "--gateway", "192.168.5.1")
        self.run_tool(*args, answer="no")
        self.run_tool(*args, taken=True)
        self.run_tool("find")
        self.assertEqual(self.writes, 0)


if __name__ == "__main__":
    unittest.main()
