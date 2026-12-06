"""No tracked file holds text shaped like a provider credential (D10; distribution rule 7).

The plugin directory's safety scan reads every committed file. A fixture or an example that only
looks like an AWS key, a GitHub or Slack token or a private key is reported as a leaked secret, and
that blocked two releases. So no tracked file may hold such a shape at all, test data included: a
test that needs one builds it at run time from parts.

There is no allow-list. The patterns below are assembled from pieces for the same reason, so this
file does not match itself.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 2 * 1024 * 1024     # larger files are not text the plugin ships

_UP = "A-Z"
_AN = "A-Za-z0-9"
SHAPES = {
    # AWS access key id: a four-letter prefix and 16 upper-case letters or digits
    "AWS access key id": r"(?<![" + _AN + r"])(?:AK" + r"IA|AS" + r"IA)[0-9" + _UP + r"]{16}(?![" + _AN + r"])",
    # GitHub tokens: classic (personal, OAuth, user-to-server, server-to-server, refresh) and fine-grained
    "GitHub token": r"(?<![" + _AN + r"_])gh" + r"[pousr]_[" + _AN + r"]{36,}",
    "GitHub fine-grained token": r"(?<![" + _AN + r"_])github" + r"_pat_[" + _AN + r"_]{22,}",
    # Slack bot, user, app, refresh and legacy tokens
    "Slack token": r"(?<![" + _AN + r"])xo" + r"x[abeprs]-[" + _AN + r"-]{10,}",
    # A PEM private-key header of any kind (RSA, EC, DSA, OPENSSH, PGP, encrypted or plain)
    "PEM private-key header": r"-----BEG" + r"IN (?:[A-Z0-9]+ )*PRIV" + r"ATE KEY(?: BLOCK)?-----",
}
COMPILED = {name: re.compile(pattern) for name, pattern in SHAPES.items()}


def tracked_files() -> list[Path]:
    """Every tracked file, plus untracked files git would add (so a new fixture is caught before
    it is committed). Falls back to a walk when this is not a git checkout."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, check=True).stdout.decode("utf-8", "replace")
        names = [n for n in out.split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = []
    if not names:
        names = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*")
                 if p.is_file() and ".git" not in p.relative_to(ROOT).parts]
    return sorted(ROOT / n for n in names if (ROOT / n).is_file())


def find_shapes(text: str) -> list[tuple[str, int]]:
    """(shape name, line number) for each match in text. The matched text itself is never returned."""
    hits = []
    for name, pattern in COMPILED.items():
        for m in pattern.finditer(text):
            hits.append((name, text.count("\n", 0, m.start()) + 1))
    return hits


class NoSecretShapesTests(unittest.TestCase):
    def test_no_tracked_file_holds_a_provider_key_shape(self) -> None:
        files = tracked_files()
        self.assertGreater(len(files), 50, "the file list is suspiciously short")
        found = []
        for path in files:
            if path.stat().st_size > MAX_BYTES:
                continue
            text = path.read_bytes().decode("utf-8", "replace")
            for name, line in find_shapes(text):
                found.append(f"{path.relative_to(ROOT)}:{line}: {name}")
        self.assertEqual(found, [], "credential-shaped text in tracked files (build such strings at run time "
                                    "from parts; nothing is exempt):\n  " + "\n  ".join(found))

    def test_the_patterns_catch_each_shape(self) -> None:
        """Samples are assembled here, at run time, so this file holds none of them."""
        samples = {
            "AWS access key id": "key = " + "AK" + "IA" + "IOSFODNN7" + "EXAMPLE",
            "GitHub token": "token: " + "gh" + "p_" + "a1B2" * 9,
            "GitHub fine-grained token": "github" + "_pat_" + "11AAAAAAA0" + "_abcDEF123456789",
            "Slack token": "xo" + "xb-" + "123456789012-abcdefABCDEF",
            "PEM private-key header": "-----BEG" + "IN RSA PRIV" + "ATE KEY-----",
        }
        self.assertEqual(set(samples), set(SHAPES))
        for name, sample in samples.items():
            with self.subTest(shape=name):
                self.assertIn(name, [n for n, _ in find_shapes(sample)])
        for name, sample in (("AWS access key id", "AS" + "IA" + "Z" * 16),
                             ("GitHub token", "gh" + "s_" + "x" * 40),
                             ("Slack token", "xo" + "xp-" + "1-2-3-abcdefgh"),
                             ("PEM private-key header", "-----BEG" + "IN OPENSSH PRIV" + "ATE KEY-----"),
                             ("PEM private-key header", "-----BEG" + "IN PRIV" + "ATE KEY-----"),
                             ("PEM private-key header", "-----BEG" + "IN PGP PRIV" + "ATE KEY BLOCK-----")):
            with self.subTest(shape=name, sample=sample[:8]):
                self.assertIn(name, [n for n, _ in find_shapes(sample)])

    def test_lookalikes_are_not_reported(self) -> None:
        for text in ("AK" + "IA[0-9A-Z]{16}",                   # a scanner's own pattern, not a key
                     "the AK" + "IA prefix marks an access key id",
                     "gh" + "p_<token>", "gh" + "p_" + "short",
                     "xo" + "xb-<your-token>", "xo" + "x[baprs]-",
                     "-----BEG" + "IN PUBLIC KEY-----", "-----BEG" + "IN CERTIFICATE-----",
                     "MAK" + "IAB" + "C" * 15):                  # the prefix inside a longer word
            with self.subTest(text=text[:16]):
                self.assertEqual(find_shapes(text), [])

    def test_this_file_does_not_match_itself(self) -> None:
        self.assertEqual(find_shapes(Path(__file__).read_text(encoding="utf-8")), [])

    def test_a_report_never_repeats_the_matched_text(self) -> None:
        secret = "AK" + "IA" + "Q" * 16
        (name, line), = find_shapes("line one\nid = " + secret + "\n")
        self.assertEqual((name, line), ("AWS access key id", 2))
        self.assertNotIn(secret, repr((name, line)))


if __name__ == "__main__":
    unittest.main()
