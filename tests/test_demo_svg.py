import io
import runpy
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import mock_open, patch


class DemoSvgTests(unittest.TestCase):
    def test_cli_renders_terminal_output_as_svg(self):
        script = Path(__file__).resolve().parents[1] / "make_svg.py"
        rows = [
            ("  Deel → OpenAccountants", "#58a6ff"),
            ("🌍 Croft Manor", "#e6edf3"),
            ("✅ Complete", "#3fb950"),
            ("⚠ Review", "#d29922"),
            ("ℹ Summary", "#39c5cf"),
            ("OpenAccountants → Checked", "#39c5cf"),
            ("Plain <text> & totals", "#c9d1d9"),
        ]
        terminal = "\n".join([rows[0][0], "", *(line for line, _ in rows[1:])]) + "\n"
        render = subprocess.CompletedProcess([], 0, stdout=terminal)
        output = io.StringIO()
        with (
            patch("subprocess.run", return_value=render) as run,
            patch("builtins.open", mock_open()) as write,
            redirect_stdout(output),
            self.assertRaises(SystemExit) as exit_status,
        ):
            runpy.run_path(str(script), run_name="__main__")

        self.assertEqual(exit_status.exception.code, 0)
        run.assert_called_once_with(
            [sys.executable, "-X", "utf8", "pipeline.py"],
            cwd=script.parent, capture_output=True, text=True, encoding="utf-8", check=True,
        )
        write.assert_called_once_with(script.with_name("demo.svg"), "w", encoding="utf-8")
        svg = ET.fromstring(write.return_value.write.call_args.args[0])
        text = svg.findall("{http://www.w3.org/2000/svg}text")
        self.assertEqual([(node.text, node.attrib["fill"]) for node in text], rows)
        self.assertGreater(int(text[1].attrib["y"]) - int(text[0].attrib["y"]), 22)
        self.assertIn("wrote demo.svg", output.getvalue())
