#!/usr/bin/env python3
"""This repository is public: no private e-mail address in any file, and no
path of someone's home folder in the build scripts (they find the app
folders through Path.home() or an environment variable).
  python3 -I -B _tools/test/test_no_private_details.py
"""
import os
import re
import subprocess
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
# Written in pieces, so that this file does not match itself.
PRIVATE_MAIL = re.compile('@' + 'gmail' + r'\.com', re.I)
HOME_PATH = re.compile('(/' + 'Users/|/' + r'home/|[A-Za-z]:[\\/]+' + r'Users[\\/]+)[^/\\\s\'"]+')


def files():
    """Every file of the repository that is or would be committed."""
    try:
        out = subprocess.run(['git', 'ls-files', '-z', '-co', '--exclude-standard'], cwd=SITE,
                             capture_output=True, check=True).stdout
        return [SITE / n for n in out.decode('utf-8').split('\0') if n]
    except (OSError, subprocess.CalledProcessError):
        return [Path(d) / f for d, ds, fs in os.walk(SITE) if '.git' not in Path(d).parts for f in fs]


def text(path):
    try:
        return path.read_bytes().decode('utf-8')
    except (OSError, UnicodeDecodeError):
        return None  # an image or another binary file


class NoPrivateDetailsTest(unittest.TestCase):
    def test_no_private_mail_address(self):
        found = [str(p.relative_to(SITE)) for p in files()
                 if p.is_file() and PRIVATE_MAIL.search(text(p) or '')]
        self.assertEqual(found, [])

    def test_no_home_folder_in_the_scripts(self):
        scripts = sorted((SITE / '_tools').rglob('*.py'))
        self.assertTrue(scripts)
        found = [(str(p.relative_to(SITE)), m.group(0)) for p in scripts
                 for m in HOME_PATH.finditer(text(p) or '')]
        self.assertEqual(found, [])

    def test_the_working_notes_are_in_the_private_repository(self):
        # The owner's decision of 26 December 2026: the to-do list, the notes
        # for Claude and the documentation are in the private repository
        # "privacy-policies", folder website-notes; here is only the way to it.
        names = {p.relative_to(SITE).as_posix() for p in files() if p.is_file()}
        self.assertEqual(sorted(n for n in names if n.startswith('.claude/')), ['.claude/CLAUDE.md'])
        self.assertEqual([n for n in names if n.rsplit('/', 1)[-1].upper().startswith('TODO')], [])
        for name in ('README.md', '.claude/CLAUDE.md'):
            words = text(SITE / name)
            self.assertIn('website-notes', words, name)
            self.assertIn('vatanifardin/privacy-policies', words, name)
            self.assertLess(len(words), 3000, name)     # a pointer, not the notes themselves

    def test_the_patterns_work(self):
        self.assertTrue(PRIVATE_MAIL.search('someone' + '@' + 'Gmail.com'))
        for path in ('/' + 'Users/someone/Developer', 'C:' + '\\' + 'Users' + '\\someone', 'C:/' + 'Users/someone'):
            self.assertTrue(HOME_PATH.search(path), path)
        self.assertFalse(HOME_PATH.search("Path.home() / 'Developer'"))


if __name__ == '__main__':
    unittest.main()
