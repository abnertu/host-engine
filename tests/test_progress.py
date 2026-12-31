import fcntl
import io
import os
import pty
import re
import select
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path

from host_engine import Look, Progress

ROOT = Path(__file__).parent
# Builders run many derivations at once; Python's start alone can take seconds.
PTY_DEADLINE = 30
FRAMES = "▙▛▜▟"
LOOK = f"Look(tuple({FRAMES!r}), '#E0A033')"
ESCAPE = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])")


def screen(output):
    """The lines that a terminal shows after `output`, without styles.

    It knows the codes that the display uses: cursor up and erase line.
    """
    lines, row, column = [""], 0, 0
    for part in re.findall(r"\x1b\[[0-9;?]*[A-Za-z]|[^\x1b]", output):
        code = ESCAPE.fullmatch(part)
        if code and code[2] == "A":
            row = max(0, row - int(code[1] or 1))
        elif code and code[2] == "K":
            lines[row] = ""
        elif code:
            continue
        elif part == "\r":
            column = 0
        elif part == "\n":
            row += 1
            lines += [""] * (row + 1 - len(lines))
        else:
            line = lines[row].ljust(column)
            lines[row] = line[:column] + part + line[column + 1 :]
            column += 1

    return [line.rstrip() for line in lines if line.strip()]


def _pipes(process):
    stdin, stdout = process.stdin, process.stdout
    assert stdin is not None and stdout is not None

    return stdin, stdout


def script(body):
    """A child process that drives Progress the way an adapter does."""
    return [
        sys.executable,
        "-c",
        "import time\nfrom host_engine import Look, Progress\n" + body,
    ]


class ProgressTests(unittest.TestCase):
    def _pty_process(self, command, env=None, width=80):
        master, slave = pty.openpty()
        fcntl.ioctl(slave, 0x5414, struct.pack("HHHH", 24, width, 0, 0))
        child_env = os.environ.copy()
        child_env["TERM"] = "xterm-256color"
        child_env.pop("NO_COLOR", None)
        child_env.pop("CI", None)
        child_env.pop("COLORTERM", None)
        if env:
            child_env.update(env)

        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=slave,
            env=child_env,
        )
        os.close(slave)

        return master, process

    def _wait_pty(self, master, process):
        """Read the terminal while the child runs, so a full PTY buffer cannot
        block it. The deadline allows a loaded builder; a hung child fails."""
        deadline = time.monotonic() + PTY_DEADLINE
        chunks = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                process.kill()
                self.fail(f"the child did not finish within {PTY_DEADLINE} s")

            ready, _, _ = select.select([master], [], [], remaining)
            if not ready:
                continue

            try:
                chunk = os.read(master, 65536)
            except OSError:  # EIO: the child closed the terminal.
                break

            if not chunk:
                break

            chunks.append(chunk)

        code = process.wait(timeout=max(deadline - time.monotonic(), 1))
        output = b"".join(chunks)
        os.close(master)
        stdin, stdout = _pipes(process)
        stdin.close()
        stdout.close()

        return code, output

    def test_plain_log_keeps_final_rows_and_unknown_totals(self):
        result = subprocess.run(
            script(
                "with Progress('x') as p:\n"
                "    with p.task('compile', total=2) as t:\n"
                "        t.update(1)\n"
                "    p.start('wait').finish('skip')\n"
            ),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("[done] compile", result.stderr)
        self.assertIn("[skip] wait", result.stderr)
        self.assertNotIn("\x1b[", result.stderr)

    def test_external_output_reaches_the_terminal_untouched(self):
        result = subprocess.run(
            script(
                "import subprocess, sys\n"
                "with Progress('x') as p:\n"
                "    with p.task('native') as t, t.external_output():\n"
                "        subprocess.run([sys.executable, '-c', 'print(\\'native output\\')'])\n"
            ),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stdout, "native output\n")

    def test_terminal_display_avoids_the_alternate_screen(self):
        master, process = self._pty_process(
            script(
                "with Progress('x') as p:\n"
                "    t = p.start('resize', total=1)\n"
                "    time.sleep(0.15)\n"
                "    t.finish('failed')\n"
            )
        )
        code, raw = self._wait_pty(master, process)
        output = raw.decode(errors="replace")
        self.assertEqual(code, 0, output)
        self.assertIn("resize", output)
        self.assertNotIn("\x1b[?1049h", output)

    def test_verbose_dumb_term_no_color_and_ci_never_emit_ansi(self):
        for environment, verbose in (
            ({"TERM": "xterm-256color"}, True),
            ({"TERM": "dumb"}, False),
            ({"TERM": ""}, False),
            ({"NO_COLOR": ""}, False),
            ({"CI": "true"}, False),
        ):
            master, process = self._pty_process(
                script(
                    f"with Progress('x', verbose={verbose}, look={LOOK}) as p:\n"
                    "    with p.task('plain', total=1):\n"
                    "        pass\n"
                ),
                env=environment,
            )
            code, output = self._wait_pty(master, process)
            self.assertEqual(code, 0)
            self.assertNotIn(b"\x1b[", output, environment)
            self.assertIn(b"plain", output, environment)
            self.assertNotRegex(output.decode(), f"[{FRAMES}]")

    def test_a_redirected_stream_shows_no_frame_of_a_look(self):
        result = subprocess.run(
            script(
                f"with Progress('x', look={LOOK}) as p:\n"
                "    with p.task('plain', total=1):\n"
                "        time.sleep(0.15)\n"
            ),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertRegex(
            result.stderr,
            r"\A\[start\] plain \([\d.]+s\)\n\[done\] plain \([\d.]+s\)\n\Z",
        )

    def test_a_look_draws_the_running_row_in_the_colors_of_the_terminal(self):
        for environment, style in (
            ({"TERM": "xterm"}, "36"),
            ({"TERM": "xterm-256color"}, "38;5;179"),
            ({"COLORTERM": "truecolor"}, "38;2;224;160;51"),
        ):
            for width in (80, 30):
                with self.subTest(environment, width=width):
                    master, process = self._pty_process(
                        script(
                            f"with Progress('x', look={LOOK}) as p:\n"
                            "    with p.task('look', total=2) as t:\n"
                            "        t.update(1)\n"
                            "        time.sleep(0.45)\n"
                        ),
                        env=environment,
                        width=width,
                    )
                    code, raw = self._wait_pty(master, process)
                    output = raw.decode()
                    self.assertEqual(code, 0, output)
                    glyphs = re.findall(f"\x1b\\[{style}m([{FRAMES}])", output)
                    self.assertGreater(len(set(glyphs)), 1, output)
                    self.assertEqual(
                        len(glyphs), len(re.findall(f"[{FRAMES}]", output))
                    )
                    if width == 80:
                        self.assertIn(f"\x1b[{style}m━", output)
                        self.assertIn(f"\x1b[{style}m1/2", output)

    def test_a_look_refuses_a_value_that_would_break_the_row(self):
        for frames, color in (
            ((), "#E0A033"),
            (("▙", ""), "#E0A033"),
            (("▙", "▙▛"), "#E0A033"),
            (("編",), "#E0A033"),
            (("▙",), "amber"),
        ):
            with self.subTest(frames, color=color), self.assertRaises(ValueError):
                Look(frames, color)

    def test_the_linux_console_gets_ascii_rows(self):
        """Its font has no glyph for the spinner, the bar and the end states."""
        for look in ("None", LOOK):
            with self.subTest(look):
                master, process = self._pty_process(
                    script(
                        f"with Progress('x', look={look}) as p:\n"
                        "    for status in ('done', 'skip', 'failed'):\n"
                        "        for total in (None, 2):\n"
                        "            t = p.start('console ' * 20, total)\n"
                        "            t.update(1)\n"
                        "            time.sleep(0.15)\n"
                        "            t.finish(status)\n"
                    ),
                    env={"TERM": "linux"},
                )
                code, raw = self._wait_pty(master, process)
                output = raw.decode()
                self.assertEqual(code, 0, output)
                self.assertEqual(re.findall(r"[^\x00-\x7f]", output), [])
                self.assertEqual(
                    [line[0] for line in screen(output)], list("++--!!"), output
                )

    def test_a_transient_task_follows_its_label_and_leaves_no_row(self):
        body = (
            "with Progress('x') as p:\n"
            "    with p.task('first', transient=True) as t:\n"
            "        time.sleep(0.15)\n"
            "        t.rename('sec\\nond')\n"
            "    p.start('kept').finish()\n"
            "    p.start('left', transient=True)\n"
        )
        master, process = self._pty_process(script(body))
        code, raw = self._wait_pty(master, process)
        output = raw.decode()
        self.assertEqual(code, 0, output)
        self.assertRegex(output, r"first[\s\S]*sec ond")
        self.assertEqual(len(screen(output)), 1, output)
        self.assertRegex(screen(output)[0], r"^✓ kept +0\.\ds$")

        result = subprocess.run(
            script(body), capture_output=True, text=True, check=True
        )
        self.assertRegex(
            result.stderr, r"\A\[start\] kept [^\n]+\n\[done\] kept [^\n]+\n\Z"
        )

    def test_output_loads_no_other_module_and_an_adapter_no_rich(self):
        """A command that prints with `output` must start fast."""
        code = """
import sys
import host_engine.output
print(*sorted(name for name in sys.modules if name.startswith("host_engine")))
from host_engine import BaseAdapter, run_adapter_cli
print("rich" in sys.modules)
"""
        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True
        )
        self.assertEqual(
            result.stdout, "host_engine host_engine.output\nFalse\n", result.stderr
        )

    def test_unknown_task_refreshes_timer_without_explicit_updates(self):
        master, process = self._pty_process(
            script(
                "with Progress('x') as p:\n"
                "    with p.task('waiting'):\n"
                "        time.sleep(0.25)\n"
            )
        )
        code, raw = self._wait_pty(master, process)
        output = raw.decode(errors="replace")
        self.assertEqual(code, 0)
        elapsed = re.findall(r"\d+\.\ds", output)
        self.assertGreaterEqual(len(set(elapsed)), 2, output)

    def test_nested_tasks_retain_one_final_row_each(self):
        code = """
from host_engine import Progress
with Progress('nested') as progress:
    with progress.task('parent'):
        with progress.task('child'):
            pass
"""
        master, process = self._pty_process([sys.executable, "-c", code])
        code, raw = self._wait_pty(master, process)
        output = raw.decode(errors="replace")
        self.assertEqual(code, 0, output)
        self.assertEqual(len(re.findall(r"✓[^\n]*child", output)), 1, output)
        self.assertEqual(len(re.findall(r"✓[^\n]*parent", output)), 1, output)

    def test_unicode_label_is_cropped_to_narrow_terminal(self):
        master, process = self._pty_process(
            script(
                "with Progress('x') as p:\n"
                "    p.start('編輯器-非常長的進度標籤').finish('skip')\n"
            ),
            width=20,
        )
        code, raw = self._wait_pty(master, process)
        output = raw.decode(errors="replace")
        self.assertEqual(code, 0, output)
        self.assertNotIn("Traceback", output)
        self.assertIn("↷", output)

    def test_ascii_terminal_uses_ascii_status_glyphs(self):
        master, process = self._pty_process(
            script(
                "with Progress('x') as p:\n"
                "    for status in ('done', 'skip', 'failed'):\n"
                "        p.start('ascii').finish(status)\n"
            ),
            env={"PYTHONIOENCODING": "ascii"},
        )
        code, raw = self._wait_pty(master, process)
        output = raw.decode(errors="replace")
        self.assertEqual(code, 0, output)
        self.assertIn("+", output)
        self.assertIn("-", output)
        self.assertIn("!", output)
        self.assertNotIn("Traceback", output)

    def test_stream_that_cannot_tell_its_kind_gets_no_output(self):
        class Broken(io.StringIO):
            def isatty(self):
                raise OSError("terminal closed")

        for verbose in (False, True):
            with self.subTest(verbose=verbose):
                stream = Broken()
                with Progress(verbose=verbose, stream=stream) as progress:
                    progress.start("work").finish()

                self.assertEqual(stream.getvalue(), "")

    def test_business_exception_survives_broken_ui_stream(self):
        code = """
import sys
from host_engine import Progress
class Broken:
    def isatty(self): return False
    def write(self, value): raise OSError('renderer closed')
    def flush(self): raise OSError('renderer closed')
real = sys.__stderr__
sys.stderr = Broken()
try:
    with Progress('broken') as progress:
        with progress.task('work'):
            raise ValueError('business failure')
except Exception as error:
    sys.stderr = real
    real.write(type(error).__name__ + ':' + str(error) + '\\n')
"""
        for probe in ("return False", "raise OSError('terminal closed')"):
            with self.subTest(isatty=probe):
                result = subprocess.run(
                    [sys.executable, "-c", code.replace("return False", probe)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("ValueError:business failure", result.stderr)
