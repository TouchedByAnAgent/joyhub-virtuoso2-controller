import contextlib
from io import StringIO
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from touched_by_an_agent import ble
from touched_by_an_agent.cli import build_parser, main, run
from touched_by_an_agent.protocol import all_off_commands


class CliTests(unittest.TestCase):
    def capture_main(self, argv):
        stream = StringIO()
        with contextlib.redirect_stdout(stream), patch.object(
            ble, "_load_bleak", side_effect=AssertionError("offline command accessed Bluetooth")
        ):
            code = main(argv)
        return code, stream.getvalue()

    def test_parser_defaults_to_validated_device_address(self):
        args = build_parser().parse_args(["preset", "all-actuators-max", "--dry-run"])
        self.assertEqual(args.address, "FF:25:07:11:DD:36")

    def test_combined_preset_prints_ordered_commands_and_both_stops(self):
        code, out = self.capture_main(["preset", "all-actuators-max", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "a00d000003ff", "a003ffff0000aa", "# cleanup", "a00300000000aa", "a00d00000000",
        ])

    def test_raw_send_dry_run_prints_automatic_cleanup(self):
        code, out = self.capture_main(["send", "a003ff000000aa", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertIn("a003ff000000aa", out)
        self.assertIn("# cleanup", out)

    def test_presets_command_lists_verified_presets(self):
        code, out = self.capture_main(["presets"])
        self.assertEqual(code, 0)
        self.assertIn("all-off", out.splitlines())
        self.assertIn("vibration-9", out)
        self.assertIn("tongue-9", out)
        self.assertIn("combined-9", out)
        self.assertIn("suction-p3", out)
        self.assertIn("all-actuators-max", out)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_attempts_both_stops_after_a_write_fails(self):
        client = MagicMock()
        client.__aenter__.return_value = client
        client.write_gatt_char = AsyncMock(side_effect=[OSError("fixture write failed"), None, None])
        factory = MagicMock(return_value=client)
        args = build_parser().parse_args(["send", "00"])

        with patch.object(ble, "_load_bleak", return_value=(factory, None)):
            with self.assertRaisesRegex(OSError, "fixture write failed"):
                await run(args)

        expected = [b"\x00", *(bytes.fromhex(command) for command in all_off_commands())]
        self.assertEqual([call.args[1] for call in client.write_gatt_char.await_args_list], expected)


if __name__ == "__main__":
    unittest.main()
