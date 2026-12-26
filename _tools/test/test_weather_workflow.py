#!/usr/bin/env python3
"""The workflow that puts the website online with MarineGram's weather file
(.github/workflows/pages.yml), and the check of that file. The packages that
read NOAA's data must never be able to change a page or to publish, and a
damaged file must never go online.

Plain text, no YAML library: python3 -I -B _tools/test/test_weather_workflow.py
"""
import gzip
import importlib.util
import re
import struct
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
TEXT = (SITE / '.github/workflows/pages.yml').read_text(encoding='utf-8')
PRICES = (SITE / '.github/workflows/geo-rulers-prices.yml').read_text(encoding='utf-8')
CODE = '\n'.join(line for line in TEXT.split('\n') if not line.lstrip().startswith('#'))
JOBS = dict(re.findall(r'(?ms)^  (\w+):\n(.*?)(?=^  \w+:\n|\Z)', CODE[CODE.index('\njobs:\n') + 7:]))

spec = importlib.util.spec_from_file_location('check_weather', SITE / '_tools/weather/check_weather.py')
weather = importlib.util.module_from_spec(spec)
spec.loader.exec_module(weather)


def rights(text):
    found = re.search(r'(?m)^( *)permissions:\n((?:\1  .*\n)+)', text)
    return dict(line.strip().split(': ') for line in found.group(2).strip().split('\n'))


def good_file(cells=None, times=2, rows=3, cols=4):
    body = gzip.compress(bytes((6 * times + 1) * rows * cols) if cells is None else cells)
    return (b'MGWX\x01' + struct.pack('<IB', 499000, times) + struct.pack('<%dH' % times, *range(times))
            + struct.pack('<HHhHI', rows, cols, 8400, 1000, len(body)) + body)


class WeatherWorkflowTest(unittest.TestCase):
    def test_only_the_deploy_job_can_publish(self):
        self.assertEqual(list(JOBS), ['forecast', 'site', 'deploy'])
        self.assertEqual(rights(CODE[:CODE.index('\njobs:\n')] + '\n'), {'contents': 'read'})
        self.assertEqual(rights(JOBS['forecast']), {'contents': 'read'})
        self.assertEqual(rights(JOBS['site']), {'contents': 'read'})
        self.assertEqual(rights(JOBS['deploy']), {'pages': 'write', 'id-token': 'write'})
        self.assertNotIn('run:', JOBS['deploy'])
        for word in ('secrets.', 'github.token', 'write-all', 'pull_request'):
            self.assertNotIn(word, CODE)

    def test_outside_packages_never_meet_the_pages(self):
        self.assertIn('pip', JOBS['forecast'])
        self.assertNotIn('pip', JOBS['site'] + JOBS['deploy'])
        self.assertIn('--require-hashes --only-binary :all:', JOBS['forecast'])
        self.assertNotIn('upload-pages-artifact', JOBS['forecast'])
        needs = (SITE / '_tools/weather/requirements.txt').read_text(encoding='utf-8')
        packages = re.split(r'(?m)^(?=[a-z])', needs)[1:]
        self.assertGreater(len(packages), 2)
        for p in packages:
            self.assertRegex(p, r'^[a-z]+==[\d.]+ \\\n    --hash=sha256:[0-9a-f]{64}')

    def test_actions_are_pinned_and_no_token_is_kept(self):
        uses = re.findall(r'uses: (\S+)', CODE)
        self.assertEqual(len(uses), 6)
        for u in uses:
            self.assertRegex(u, r'^actions/[\w-]+@[0-9a-f]{40}$')
        self.assertEqual(CODE.count('actions/checkout@'), CODE.count('persist-credentials: false'))

    def test_no_expression_inside_a_shell_script(self):
        scripts = re.findall(r'(?m)^( *)(?:- )?run: (\|\n(?:\1  .*\n)+|.*\n)', CODE)
        self.assertEqual(len(scripts), 5)
        for _, s in scripts:
            self.assertNotIn('${{', s)

    def test_every_file_is_checked_before_it_goes_online(self):
        site = JOBS['site']
        self.assertLess(site.index('check_weather.py'), site.index('/site/marinegram/weather.bin'))
        self.assertLess(site.index('/site/marinegram/weather.bin'), site.index('upload-pages-artifact'))

    def test_the_price_robot_is_still_followed(self):
        name = re.search(r'(?m)^name: (.+)$', PRICES).group(1)
        self.assertIn("workflows: ['%s']" % name, CODE)

    def test_weather_is_never_saved_in_the_repository(self):
        self.assertFalse((SITE / 'marinegram/weather.bin').exists())


class WeatherFileTest(unittest.TestCase):
    def test_a_good_file(self):
        self.assertEqual(weather.check(good_file()).year, 2026)

    def test_damaged_files_are_refused(self):
        good = good_file()
        bad = {
            'empty': b'', 'a page': b'<!doctype html><title>404</title>', 'header only': good[:9],
            'cut off': good[:-3], 'longer': good + b'x', 'a changed byte': good[:-6] + bytes([good[-6] ^ 1]) + good[-5:],
            'other version': good.replace(b'MGWX\x01', b'MGWX\x02'), 'no times': good_file(times=0),
            'too few values': good_file(cells=bytes(10)), 'too many values': good_file(cells=bytes(10 ** 7)),
            'too big': good + bytes(weather.MAX_BYTES),
        }
        for name, data in bad.items():
            with self.subTest(name), self.assertRaises(ValueError):
                weather.check(data)


if __name__ == '__main__':
    unittest.main()
