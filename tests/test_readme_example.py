# pyright: standard
"""Run the example of the README in a temporary root and compare each block with the real output."""

import contextlib
import io
import os
import re
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import host_engine
from host_engine import Files

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "docs/assets/demo"
BLOCK = re.compile(r"^```(\w+)\n(.*?)^```$", re.DOTALL | re.MULTILINE)


def run_example(root: Path, phase: str) -> str:
    """Run `motd.py` as the README does, but below `root` and as the present user."""
    run_adapter_cli = host_engine.run_adapter_cli

    def below_root(load, name):
        def factory(manifest, context):
            files = Files(root, (os.getuid(), os.getgid()))
            adapter = type(load(manifest, context))

            return adapter(manifest, context=context, root=root, files=files)

        argv = [str(DEMO / "manifest.json"), phase]

        return run_adapter_cli(factory, name, require_root=False, argv=argv)

    output = io.StringIO()
    source = compile((DEMO / "motd.py").read_text(), "motd.py", "exec")
    with (
        mock.patch.object(host_engine, "run_adapter_cli", below_root),
        contextlib.redirect_stdout(output),
        contextlib.redirect_stderr(output),
        contextlib.suppress(SystemExit),
    ):
        exec(source, {"__name__": "__main__"})

    return output.getvalue()


class ReadmeExampleTests(unittest.TestCase):
    def test_each_block_of_the_usage_section_equals_the_files_and_the_real_output(self):
        usage = (REPO / "README.md").read_text().split("\n## Usage\n")[1]
        blocks = BLOCK.findall(usage.split("\n## ")[0])
        self.assertEqual(
            [language for language, _ in blocks],
            ["python", "json", *["bash", "text"] * 3],
        )
        self.assertEqual(blocks[0][1], (DEMO / "motd.py").read_text())
        self.assertEqual(blocks[1][1], (DEMO / "manifest.json").read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "etc").mkdir()
            for (_, commands), (_, expected) in zip(
                blocks[2::2], blocks[3::2], strict=True
            ):
                output = ""
                for command in commands.splitlines():
                    words = shlex.split(command)
                    if words[:3] == ["python", "motd.py", "manifest.json"]:
                        output += run_example(root, words[3])
                    elif words[:2] == ["ln", "-sf"]:
                        link = root / words[3].lstrip("/")
                        link.unlink(missing_ok=True)
                        link.symlink_to(words[2])
                    else:
                        self.fail(f"The test cannot run this README command: {command}")

                self.assertEqual(output, expected, commands)


if __name__ == "__main__":
    unittest.main()
