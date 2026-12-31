import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import setup_local as launch


class LauncherTests(unittest.TestCase):
    def test_fresh_settings_are_isolated_and_preserved(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            one = launch.settings(True, Path(first))
            another = launch.settings(True, Path(second))
            self.assertEqual(one, launch.settings(True, Path(first)))
            self.assertNotEqual(one["COMPOSE_PROJECT_NAME"], another["COMPOSE_PROJECT_NAME"])
            self.assertNotIn(one["MEDLOOP_PORT"], ["8000", "8001"])
            self.assertNotEqual(one["DEMO_SECRET"], another["DEMO_SECRET"])

    def test_keep_unrecognised_file_and_do_not_stop_an_unrelated_project(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ".env"
            with self.assertRaises(RuntimeError):
                launch.settings(False, Path(root))
            self.assertFalse(path.exists())
            path.write_text("COMPOSE_PROJECT_NAME=medloop", encoding="utf8")
            with self.assertRaises(RuntimeError):
                launch.settings(True, Path(root))
            self.assertEqual(path.read_text(), "COMPOSE_PROJECT_NAME=medloop")

    def test_empty_env_is_preserved_and_reported(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ".env"
            content = b" \n\t\r\n"
            path.write_bytes(content)
            for create in (False, True):
                with self.assertRaisesRegex(RuntimeError, r"\.env is empty"):
                    launch.settings(create, Path(root))
                self.assertEqual(path.read_bytes(), content)
            with (
                patch.object(
                    launch,
                    "main",
                    side_effect=RuntimeError("The existing .env is empty. It was left unchanged."),
                ),
                patch.object(launch.os, "umask"),
                patch.object(launch.sys, "stderr", new_callable=io.StringIO) as error,
            ):
                self.assertEqual(launch.entry("setup"), 1)
            self.assertIn("The existing .env is empty. It was left unchanged.", error.getvalue())

    def test_start_and_stop_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = launch.settings(True, Path(folder))
        with (
            patch.object(launch, "settings", return_value=saved),
            patch.object(launch.subprocess, "run") as run,
            patch.object(launch, "ready") as health,
            patch.object(launch.webbrowser, "open") as browse,
            patch.object(launch, "login_menu"),
            patch.dict(os.environ, {"COMPOSE_PROJECT_NAME": "medloop", "MEDLOOP_PORT": "8000"}),
        ):
            launch.main("start")
            launch.main("stop")
        url = "http://127.0.0.1:" + saved["MEDLOOP_PORT"] + "/"
        health.assert_called_once_with(url)
        browse.assert_called_once_with(url)
        self.assertEqual(len(run.call_args_list), 3)
        for op, suffix in zip(
            run.call_args_list, [["config", "--quiet"], ["up", "-d", "--build"], ["down"]]
        ):
            self.assertEqual(
                op.args[0],
                [
                    "docker",
                    "compose",
                    "--project-name",
                    saved["COMPOSE_PROJECT_NAME"],
                    "--env-file",
                    ".env",
                    "-f",
                    "compose.yaml",
                ]
                + suffix,
            )
            self.assertTrue(op.kwargs["check"])
            for k in saved:
                self.assertEqual(op.kwargs["env"][k], saved[k])

    def test_empty_start_preserves_existing_sample_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            saved = launch.settings(True, root)
            original = (root / ".env").read_bytes()
            with (
                patch.object(launch, "ROOT", root),
                patch.object(launch, "settings", return_value=saved),
                patch.object(launch.subprocess, "run") as run,
            ):
                with self.assertRaisesRegex(RuntimeError, "preserved"):
                    launch.main("start-empty")
                run.assert_not_called()
            self.assertEqual((root / ".env").read_bytes(), original)

    def test_copy_only_the_selected_training_credential(self):
        with (
            patch.dict(os.environ, {"SystemRoot": "C:/Windows"}),
            patch("builtins.input", side_effect=["S", "p", ""]),
            patch.object(launch.subprocess, "run") as copy,
        ):
            launch.login_menu("example")
        self.assertEqual(
            [c.kwargs["input"] for c in copy.call_args_list], [b"example", b"example0"]
        )


if __name__ == "__main__":
    unittest.main()
