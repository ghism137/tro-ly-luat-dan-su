"""An approved `.doc` received again (spec 002 T068, data-model §12): a new conversion is not a new file."""

import io
import shutil
import unittest
import zipfile
from pathlib import Path

from tests import fixtures_e2e as e
from tests.fixtures_cli import run_cli
from tests.test_intake_e2e import TODAY
from tests.test_intake_replace import ReplaceCase


class ConvertedDocTests(ReplaceCase):
    """A converter stamps the properties of each docx anew: the approved `.doc` must still be the same file."""

    def setUp(self):
        super().setUp()
        self.made = 0

    def convert(self, source: Path, out_dir: Path) -> Path:
        self.made += 1
        buffer = io.BytesIO(e.converted_docx())
        with zipfile.ZipFile(buffer, "a") as archive:
            archive.writestr("docProps/core.xml", f"<lan>{self.made}</lan>")
        target = out_dir / "van_ban.docx"
        target.write_bytes(buffer.getvalue())
        return target

    def test_the_same_doc_is_not_a_new_file(self):
        def cli(*argv):
            return run_cli(self.root, *argv, today=TODAY, convert=self.convert)

        cli("run", e.DOC)
        e.propose(self.root, e.DOC)
        cli("b4", e.DOC)
        code, _, err = self.decide(e.DOC)
        self.assertEqual(code, 0, err)
        stored = self.work(e.DOC, "intake.json")["file_sha256"]

        before = self.stamps()
        self.assertIn("không có file mới", self.cli("b1", e.DOC)[1])  # no soffice needed for this
        self.assertEqual(self.stamps(), before)

        shutil.rmtree(self.root / "xu_ly" / e.DOC)
        self.assertNotIn("giữ nguyên tới khi approve", cli("b1", e.DOC)[1])
        self.assertEqual(self.work(e.DOC, "intake.json")["file_sha256"], stored)


if __name__ == "__main__":
    unittest.main()
