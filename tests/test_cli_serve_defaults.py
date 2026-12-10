"""`cli.py serve` 的绑定地址默认值测试。"""
from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

import cli


class TestServeHostDefault(unittest.TestCase):
    def _parse(self, argv: list[str]):
        with patch.object(sys, "argv", ["cli.py", *argv]):
            with patch.object(cli, "cmd_serve", return_value=0) as served:
                self.assertEqual(cli.main(), 0)
        return served.call_args.args[0]

    def test_default_host_is_loopback(self) -> None:
        args = self._parse(["serve"])
        self.assertEqual(args.host, "127.0.0.1")

    def test_explicit_host_still_overrides(self) -> None:
        args = self._parse(["serve", "--host", "0.0.0.0"])
        self.assertEqual(args.host, "0.0.0.0")


if __name__ == "__main__":
    unittest.main()
