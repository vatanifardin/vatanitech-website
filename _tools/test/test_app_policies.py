#!/usr/bin/env python3
"""Checks of the privacy policies, terms of use and delete pages of the apps
that _tools/build.py writes. Run: python3 -I _tools/test/test_app_policies.py

The site is built in a temporary copy of this folder, so the real pages do
not change. The build reads the apps' privacy policies from the repository
"privacy-policies" (README.md); without its folder the test is skipped. What
a policy must say is checked here on the page, so a change to a policy file
that takes one of these things out is caught before it is published.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SITE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PRE = {'en': '', 'az': 'az/', 'ru': 'ru/'}        # the site's languages
DOC_LANGS = ['en', 'az', 'ru', 'ar', 'es', 'fr', 'zh']
# The apps whose pages are removed before the build (see setUpModule).
# Petro-Rulers and Geo-Rulers left the site on 6 and 23 December 2026: their
# old addresses are now pages that lead on (test_petro_rulers_left_the_site.py).
APPS = ('petrogram', 'petro-rulers', 'geo-rulers', 'oregram', 'marinegram', 'quran-guardians')
TMP = OUT = None


def setUpModule():
    global TMP, OUT
    TMP = tempfile.mkdtemp(prefix='site-test-')
    OUT = os.path.join(TMP, 'site')
    shutil.copytree(SITE, OUT, ignore=shutil.ignore_patterns('.git'))
    # The apps' pages are removed first: a page the build no longer writes
    # makes the test fail instead of passing on the old copy.
    for pre in PRE.values():
        for app in APPS:
            for folder, _, files in os.walk(os.path.join(OUT, pre + app)):
                if 'index.html' in files:
                    os.remove(os.path.join(folder, 'index.html'))
    run = subprocess.run([sys.executable, '-I', os.path.join(OUT, '_tools', 'build.py')], cwd=OUT,
                         capture_output=True, text=True, encoding='utf-8', errors='replace')
    if run.returncode:
        shutil.rmtree(TMP, ignore_errors=True)
        if 'folder not found' in run.stderr:
            raise unittest.SkipTest('a folder the build needs was not found: ' + run.stderr.strip()[-200:])
        raise RuntimeError('the build failed:\n' + run.stdout + run.stderr)


def tearDownModule():
    if TMP:
        shutil.rmtree(TMP, ignore_errors=True)


def page(path, l='en', root=None):
    """The page at the address path ('oregram/privacy'), in language l,
    as built here (or as it is in the folder root)."""
    with open(os.path.join(root or OUT, PRE[l] + path, 'index.html'), encoding='utf-8') as f:
        return f.read()


def main(html):
    return html[html.index('<main'):html.index('</main>')]


def sections(html):
    """language -> (the opening tag, the text) of each part of a page."""
    return {m.group(2): (m.group(1), m.group(3))
            for m in re.finditer(r'(<section id="(\w+)"[^>]*>)(.*?)</section>', html, re.S)}


class Case(unittest.TestCase):
    # A failure names the missing or unwanted words, not the whole page.
    def has(self, text, words, where):
        self.assertEqual([w for w in words if w not in text], [], where)

    def lacks(self, text, words, where):
        self.assertEqual([w for w in words if w in text], [], where)


class SevenLanguages(Case):
    """PetroGram and OreGram have their terms and delete page in seven languages: all of them on the English page,
    Arabic from right to left, and a menu that leads to each one. (Their policy is in all sixteen of each app:
    test_policies_come_from_the_repository.py.)"""

    PATHS = [f'{app}/{kind}' for app in ('petrogram', 'oregram') for kind in ('terms', 'delete-account')]

    def test_english_page_has_every_language(self):
        for path in self.PATHS:
            secs = sections(main(page(path)))
            self.assertEqual(list(secs), DOC_LANGS, path)
            self.assertEqual(secs['ar'][0], '<section id="ar" lang="ar" dir="rtl">', path)
            self.assertEqual(secs['zh'][0], '<section id="zh" lang="zh-Hans">', path)
            nav = re.search(r'<nav class="langs".*?</nav>', page(path), re.S).group(0)
            self.has(nav, [f'href="#{l}"' for l in DOC_LANGS], path)

    def test_azerbaijani_and_russian_pages_link_the_others(self):
        for path in self.PATHS:
            for l in ('az', 'ru'):
                html = page(path, l)
                self.assertEqual(list(sections(main(html))), [l], (path, l))
                self.has(html, [f'href="/{path}/#{x}"' for x in ('ar', 'es', 'fr', 'zh')], (path, l))

    def test_policy_description_names_the_languages(self):
        for path in ('petrogram/privacy', 'oregram/privacy', 'marinegram/privacy'):
            self.has(re.search(r'<meta name="description"[^>]*>', page(path)).group(0), ['in every language of the app'], path)


class DeletePageIsLinked(Case):
    def test_oregrams_page_links_its_delete_page(self):
        for l, pre in PRE.items():
            self.has(page('oregram', l), [f'href="/{pre}oregram/delete-account/"'], l)


class DeleteByEmail(Case):
    """Way 2 (by email) deletes an account only once its owner has confirmed
    from the account's address, in every language."""

    CONFIRM = {'en': 'confirmed from that address', 'az': 'həmin ünvandan təsdiqlədikdən',
               'ru': 'подтверждения с этого адреса', 'ar': 'تؤكد من ذلك العنوان',
               'es': 'confirmado desde esa dirección', 'fr': 'confirmation depuis cette adresse',
               'zh': '从该地址确认'}

    def check(self, secs, app):
        for l, (_, text) in secs.items():
            way2 = re.findall(r'<ol>(.*?)</ol>', text, re.S)[1]
            steps = re.findall(r'<li>(.*?)</li>', way2, re.S)
            self.assertEqual(len(steps), 3, (app, l))
            self.has(steps[2], [self.CONFIRM[l]], (app, l))

    def test_way_2_asks_for_confirmation(self):
        for app in ('petrogram', 'oregram'):
            secs = sections(main(page(f'{app}/delete-account')))
            self.assertEqual(list(secs), DOC_LANGS, app)
            self.check(secs, app)
            for l in ('az', 'ru'):
                self.check(sections(main(page(f'{app}/delete-account', l))), app)
        self.has(page('petrogram/delete-account'), ['Delete my PetroGram account'], 'subject')


class OtherPagesUnchanged(Case):
    """MarineGram's and Quran Guardians' policy and terms, and OreGram's pages
    other than delete-account/, stay as they are in the repository (build and
    commit the pages together)."""

    def test_same_as_in_the_repository(self):
        paths = [f'{a}/{k}' for a in ('marinegram', 'quran-guardians', 'oregram') for k in ('privacy', 'terms')]
        for path in paths + ['oregram']:
            for l in PRE:
                self.assertTrue(main(page(path, l)) == main(page(path, l, SITE)), (path, l))


class PagesOfTheAppFolders(Case):
    """PetroGram's policy and the delete pages of PetroGram and OreGram are
    in the repository as the build writes them: when a policy file changes,
    build and commit the pages together. (Until 24 December 2026 the build
    took sections 6b to 6j of the policy from the app's folder, hence the
    name.)"""

    def test_same_as_in_the_repository(self):
        for path in ('petrogram/privacy', 'petrogram/delete-account', 'oregram/delete-account'):
            for l in PRE:
                self.assertTrue(main(page(path, l)) == main(page(path, l, SITE)), (path, l))


class AppCheckInPetroGramOnly(Case):
    """PetroGram's policy names App Check (lib/app_check.dart of the app) in
    section 3 and among the services of section 8, in every language. OreGram
    has no App Check, and its policy names none."""

    WORDS = ['App Check', 'Play Integrity', 'App Attest', 'DeviceCheck']

    def test_petrogram_names_it_in_sections_3_and_8(self):
        secs = sections(main(page('petrogram/privacy')))
        self.assertEqual(list(secs)[:7], DOC_LANGS)
        for l, (_, text) in secs.items():
            for a, b in (('<h2>3.', '<h2>4.'), ('<h2>8.', '<h2>9.')):
                self.has(text[text.index(a):text.index(b)], self.WORDS, (l, a))
        for l in ('az', 'ru'):
            self.has(main(page('petrogram/privacy', l)), self.WORDS, (l, 'page'))

    def test_oregram_names_none(self):
        for l in PRE:
            self.lacks(main(page('oregram/privacy', l)), self.WORDS, l)


class RightsNameEveryPartThatSendsData(Case):
    """Section 10 of the PetroGram and OreGram policies: we hold data from the
    app not only when a person joins the scoreboard, but for every part of the
    app that sends it, and the section points to each of them (6 to 6h).
    OreGram sends no crash reports, statistics or messages (6c, 6d, 6g) since
    19 December 2026, so its section 10 names the other parts only."""

    OLD = {'en': 'only if you join the scoreboard', 'az': 'yalnız reytinqə qoşulsanız',
           'ru': 'только если вы участвуете в рейтинге', 'ar': 'إلا إذا انضممت إلى لوحة المتصدرين',
           'es': 'si te unes a la clasificación', 'fr': 'que si vous rejoignez le classement',
           'zh': '只在您加入排行榜或创建账号时'}
    PARTS = ('6b', '6c', '6d', '6f', '6g', '6h')
    PARTS_AR = ('6ب', '6ج', '6د', '6و', '6ز', '6ح')
    NOT_ORE = ('6c', '6d', '6g', '6ج', '6د', '6ز')

    def test_section_10_names_every_part(self):
        for app in ('petrogram', 'oregram'):
            secs = sections(main(page(f'{app}/privacy')))
            self.assertEqual(list(secs)[:7], DOC_LANGS, app)
            for l, (_, text) in secs.items():
                rights = text[text.index('<h2>10.'):text.index('<h2>11.')]
                parts = self.PARTS_AR if l == 'ar' else self.PARTS
                if app == 'oregram':
                    self.lacks(rights, self.NOT_ORE, (app, l))
                    parts = [p for p in parts if p not in self.NOT_ORE]
                self.has(rights, parts, (app, l))
                self.lacks(rights, [self.OLD[l]] if l in self.OLD else [], (app, l))


class ServerInPetroGramOnly(Case):
    """PetroGram 1.3.0 works partly through its server (section 6j of the
    app's docs). Since 7 December 2026 the summary and sections 3, 8 and 10
    of its policy say so too, so that they do not contradict 6j (section 3
    said the app asks the EIA itself), and the policy has a date of its own.
    OreGram has no server, and its policy names none. PetroGram's policy is
    dated 26 December 2026 (the telephone number), OreGram's 27 December (the
    field and sensor tools in section 6i); PetroGram's terms and its
    page for deleting an account are of 25 December, OreGram's of the 24th."""

    DATE = {'en': '24 December 2026', 'az': '24 dekabr 2026', 'ru': '24 декабря 2026 г.',
            'ar': '24 ديسمبر 2026', 'es': '24 de diciembre de 2026', 'fr': '24 décembre 2026',
            'zh': '2026 年 12 月 24 日'}
    OLD_DATE = {'en': '29 November 2026', 'az': '29 noyabr 2026', 'ru': '29 ноября 2026 г.',
                'ar': '29 نوفمبر 2026', 'es': '29 de noviembre de 2026', 'fr': '29 novembre 2026',
                'zh': '2026 年 11 月 29 日'}

    @staticmethod
    def part(text, a, b):
        return text[text.index(a):text.index(b)]

    def test_each_page_has_its_date(self):
        for path, day in (('petrogram/privacy', '27'), ('oregram/privacy', '27'), ('petrogram/terms', '25'),
                          ('petrogram/delete-account', '25'), ('oregram/delete-account', '24'), ('oregram/terms', '24')):
            secs = sections(main(page(path)))
            self.assertEqual(list(secs)[:7], DOC_LANGS, path)
            for l, (_, text) in secs.items():
                if l not in self.DATE:      # the policies' other languages: test_policies_come_from_the_repository.py
                    continue
                meta = text[text.index('<p class="meta">'):text.index('</p>', text.index('<p class="meta">'))]
                self.has(meta, [self.DATE[l].replace('24', day)], (path, l))
                self.lacks(meta, [self.OLD_DATE[l]], (path, l))

    def test_petrogram_summary_and_sections_3_8_10_point_to_6j(self):
        for l, (_, text) in sections(main(page('petrogram/privacy'))).items():
            j = '6ي' if l == 'ar' else '6j'
            for a, b in (('<h2>1.', '<h2>2.'), ('<h2>3.', '<h2>4.'), ('<h2>8.', '<h2>9.'), ('<h2>10.', '<h2>11.')):
                self.has(self.part(text, a, b), [j], (l, a))
            # The new service in section 8, and the market item of section 3
            # says that 1.3.0 no longer asks the EIA itself.
            self.has(self.part(text, '<h2>8.', '<h2>9.'), ['Cloud Functions'], l)
            sec3 = self.part(text, '<h2>3.', '<h2>4.')
            market = sec3[sec3.index('api.eia.gov'):]
            self.has(market[:market.index('</li>')], ['1.3.0', j], l)

    def test_oregram_names_no_server(self):
        for l, (_, text) in sections(main(page('oregram/privacy'))).items():
            self.lacks(text, ['Cloud Functions', '6j', '6ي', '1.3.0'], l)


class GooglesArService(Case):
    """AR measuring on Android runs on Google Play Services for AR (ARCore) in
    PetroGram and OreGram; Google asks such apps to name it. Both policies do,
    in section 6i and among the services of section 8, in every language."""

    def test_both_policies_name_it(self):
        for app in ('petrogram', 'oregram'):
            for l, (_, text) in sections(main(page(f'{app}/privacy'))).items():
                i = '6ط' if l == 'ar' else '6i'
                six = text[text.index(f'<h2>{i}.'):]
                eight = text[text.index('<h2>8.'):text.index('<h2>9.')]
                self.assertRegex(six[:six.index('<h2>', 4)], r'Google Play Services for AR ?[(（]ARCore[)）]', (app, l))
                self.has(eight, ['Google Play Services for AR', 'ARCore', i], (app, l))


class OreGramNamesItsFieldTools(Case):
    """Section 6i of OreGram's policy names the field logbook (it can use the
    camera) and the compass (the phone's sensors), in every language."""

    WORDS = {'en': ('field logbook', 'compass'), 'az': ('Çöl jurnal', 'ompas'), 'ru': ('полев', 'омпас'),
             'ar': ('دفتر الميدان', 'البوصلة'), 'es': ('libreta de campo', 'brújula'),
             'fr': ('carnet de terrain', 'boussole'), 'zh': ('野外记录本', '指南针'),
             'pt': ('caderno de campo', 'bússola'), 'tr': ('razi defteri', 'Pusula'),
             'id': ('buku lapangan', 'kompas'), 'de': ('Feldbuch', 'Kompass'),
             'it': ('quaderno di campagna', 'bussola'), 'fa': ('دفترچه صحرایی', 'قطب‌نما'),
             'ja': ('野帳', 'コンパス'), 'ko': ('야외 기록장', '나침반'), 'zhHant': ('野外記錄本', '指南針')}

    def test_section_6i_names_them(self):
        secs = sections(main(page('oregram/privacy')))
        self.assertEqual(set(secs), set(self.WORDS))
        for l, (_, text) in secs.items():
            six = text[text.index('<h2>6ط.' if l == 'ar' else '<h2>6i.'):]
            self.has(six[:six.index('<h2>', 4)], self.WORDS[l], l)


class OreGramSaysWhoCanReadSyncedNotes(Case):
    """Section 6f of OreGram's policy said "Only you can read them". No other
    user can, but the notes are not end-to-end encrypted: since 27 December
    2026 it says so, and names both who run the database, in every language."""

    OLD = {'en': 'Only you can read them.',
           'az': 'Onları yalnız siz oxuya bilərsiniz.',
           'ru': 'Прочитать их можете только вы.',
           'ar': 'لا يمكن لأحد غيرك قراءتها.',
           'es': 'Solo tú puedes leerlos.',
           'fr': 'Vous seul pouvez les lire.',
           'zh': '只有您本人可以读取。',
           'pt': 'Só o próprio utilizador os pode ler.',
           'tr': 'Bunları yalnızca siz okuyabilirsiniz.',
           'id': 'Hanya Anda yang dapat membacanya.',
           'de': 'Nur Sie können sie lesen.',
           'it': 'Solo tu puoi leggerli.',
           'fa': 'فقط شما می\u200cتوانید آن\u200cها را بخوانید.',
           'ja': 'これらを読めるのはあなただけです。',
           'ko': '이 데이터는 사용자 본인만 읽을 수 있습니다.',
           'zhHant': '只有你可以讀取這些資料。'}

    def test_section_6f_is_exact(self):
        secs = sections(main(page('oregram/privacy')))
        self.assertEqual(set(secs), set(self.OLD))
        for l, (_, text) in secs.items():
            six = text[text.index('<h2>6و.' if l == 'ar' else '<h2>6f.'):]
            six = six[:six.index('<h2>', 4)]
            self.has(six, ['Vatani Tech'], l)
            self.lacks(six, [self.OLD[l]], l)


class PetroGramSaysWhoCanReadSyncedNotes(Case):
    """The same correction in section 6f of PetroGram's policy, on the same
    day, in its sixteen languages. The rest of 6f, with the Pro data that is
    never synced, stayed."""

    OLD = {**{l: old for l, old in OreGramSaysWhoCanReadSyncedNotes.OLD.items() if l not in ('it', 'ko', 'zhHant')},
           'ms': 'Hanya anda yang dapat membacanya.',
           'nl': 'Alleen jij kunt ze lezen.',
           'nb': 'Bare du kan lese dem.'}

    def six(self, l, text):
        six = text[text.index('<h2>6و.' if l == 'ar' else '<h2>6f.'):]
        return six[:six.index('<h2>', 4)]

    def test_section_6f_is_exact(self):
        secs = sections(main(page('petrogram/privacy')))
        self.assertEqual(set(secs), set(self.OLD))
        for l, (_, text) in secs.items():
            six = self.six(l, text)
            self.has(six, ['Vatani Tech', 'Pro'], l)
            self.lacks(six, [self.OLD[l]], l)

    def test_both_apps_say_it_in_the_same_words(self):
        petro, ore = (sections(main(page(p))) for p in ('petrogram/privacy', 'oregram/privacy'))
        for l in set(petro) & set(ore):
            a, b = self.six(l, petro[l][1]), self.six(l, ore[l][1])
            # OreGram's 6f, without its closing tag, is the start of PetroGram's.
            self.assertTrue(a[:a.index('</h2>')] == b[:b.index('</h2>')], l)
            self.assertIn(b[b.index('<p>'):b.rindex('</p>')].strip(), a, l)


class PetroGramNamesTheSensorTools(Case):
    """Section 6i of PetroGram's policy names the five sensor tools of Pro,
    in its sixteen languages: the barometer stands for them here."""

    BAROMETER = {'en': 'barometer', 'az': 'barometr', 'ru': 'барометр', 'ar': 'والبارومتر', 'es': 'barómetro',
                 'fr': 'baromètre', 'zh': '气压计', 'pt': 'barómetro', 'tr': 'barometre', 'id': 'barometer',
                 'ms': 'barometer', 'de': 'Barometer', 'fa': 'فشارسنج', 'nl': 'barometer', 'nb': 'barometer',
                 'ja': '気圧計'}

    def test_section_6i_names_them(self):
        secs = sections(main(page('petrogram/privacy')))
        self.assertEqual(set(secs), set(self.BAROMETER))
        for l, (_, text) in secs.items():
            six = text[text.index('<h2>6ط.' if l == 'ar' else '<h2>6i.'):]
            self.has(six[:six.index('<h2>', 4)], [self.BAROMETER[l]], l)


class OreGramNamesBothPurchases(Case):
    """OreGram sells "Remove ads" and Pro (Products in lib/entitlement.dart of
    the app): its policy names Pro in the summary and in sections 2 to 5, 8
    and 10, in every language."""

    def test_pro_is_named_wherever_remove_ads_is(self):
        for l, (_, text) in sections(main(page('oregram/privacy'))).items():
            for n in (1, 2, 3, 4, 5, 8, 10):
                part = text[text.index(f'<h2>{n}.'):]
                end = part.find('<h2>', 4)
                self.has(part[:end], ['Pro'], (l, n))

    def test_the_terms_name_it_in_section_5(self):
        for l, (_, text) in sections(main(page('oregram/terms'))).items():
            self.has(text[text.index('<h2>5.'):text.index('<h2>6.')], ['Pro'], l)

    def test_the_delete_page_leaves_both_purchases(self):
        for l, (_, text) in sections(main(page('oregram/delete-account'))).items():
            kept = re.findall(r'<ul>(.*?)</ul>', text, re.S)[1]
            self.has(re.findall(r'<li>(.*?)</li>', kept, re.S)[1], ['Pro', 'Google Play'], l)


class PetroGramNamesAllPurchases(Case):
    """PetroGram sells "Remove ads", Pro and four specialist certificates (Products in lib/entitlement.dart of the app):
    since 25 December 2026 its policy, its terms and its page for deleting an account say so, in every language."""

    def test_pro_is_named_wherever_remove_ads_is(self):
        for l, (_, text) in sections(main(page('petrogram/privacy'))).items():
            for n in (1, 2, 3, 4, 5, 10):
                part = text[text.index(f'<h2>{n}.'):]
                self.has(part[:part.find('<h2>', 4)], ['Pro'], (l, n))
        for l, (_, text) in sections(main(page('petrogram/terms'))).items():
            self.has(text[text.index('<h2>5.'):text.index('<h2>6.')], ['Pro'], l)
        for l, (_, text) in sections(main(page('petrogram/delete-account'))).items():
            kept = re.findall(r'<ul>(.*?)</ul>', text, re.S)[1]
            self.has(re.findall(r'<li>(.*?)</li>', kept, re.S)[1], ['Pro', 'Google Play'], l)


class PetroGramGivesTheScoreboardNames(Case):
    """In PetroGram the app gives the scoreboard name (an oil and gas word and 4 digits) and an Apple or Google account is
    needed; nobody types a name, reports one or hides a person. Section 6 of the policy says it in every language, and 6j
    gives the example and the times."""

    def test_section_6_has_the_given_name(self):
        for l, (_, text) in sections(main(page('petrogram/privacy'))).items():
            six = text[text.index('<h2>6.'):]
            six = six[:six.index('<h2>', 4)]
            j = '6j' if l != 'ar' else '6ي'
            self.has(six, ['Apple', j], l)
            self.has(text[text.index(f'<h2>{j}.'):], ['4821', '90'], l)
            self.assertEqual(six.count('<li>'), 3, l)

    def test_the_old_words_are_gone(self):
        for path in ('petrogram/privacy', 'petrogram/terms', 'petrogram/delete-account'):
            self.lacks(main(page(path)).split('<section id="az"')[0],
                       ['name you cho', 'check mark', 'report a name', 'Reports of a name', 'people you'], path)


class NoCrashReportsInOreGram(Case):
    """Sentry and PostHog left OreGram on 19 December 2026
    (test/no_tracking_test.dart of the app): its policy and its page for
    deleting an account name neither, and 6c, 6d and 6i are there."""

    def test_oregram_names_neither(self):
        for path in ('oregram/privacy', 'oregram/delete-account'):
            for l in PRE:
                self.lacks(main(page(path, l)), ['Sentry', 'PostHog'], (path, l))
        for l, (_, text) in sections(main(page('oregram/privacy'))).items():
            self.has(text, ['<h2>6ج.', '<h2>6د.', '<h2>6ط.'] if l == 'ar' else ['<h2>6c.', '<h2>6d.', '<h2>6i.'], l)

    def test_the_delete_page_has_one_item_less_than_petrograms(self):
        def kept(app):
            return {l: [len(re.findall('<li>', u)) for u in re.findall(r'<ul>(.*?)</ul>', text, re.S)][1]
                    for l, (_, text) in sections(main(page(f'{app}/delete-account'))).items()}
        petro, ore = kept('petrogram'), kept('oregram')
        self.assertEqual(ore, {l: n - 1 for l, n in petro.items()})


class DeleteOnEveryPhone(Case):
    """Way 1 of the PetroGram and OreGram delete pages: another phone or
    tablet still signed in to the same account can upload its copy again
    after the delete, so the note under the steps asks to sign out there
    first, in every language."""

    SIGN_OUT = {'en': 'sign out there first', 'az': 'əvvəlcə orada hesabdan çıxın',
                'ru': 'сначала выйдите из него там', 'ar': 'فسجّل الخروج هناك أولًا',
                'es': 'ciérrala antes allí', 'fr': 'déconnectez-vous d’abord sur cet appareil',
                'zh': '请先在那里退出登录'}

    def check(self, secs, app):
        for l, (_, text) in secs.items():
            note = re.search(r'</ol>\s*<p>(.*?)</p>', text, re.S).group(1)   # under the steps of Way 1
            self.has(note, [self.SIGN_OUT[l]], (app, l))

    def test_way_1_asks_to_sign_out_on_other_phones(self):
        for app in ('petrogram', 'oregram'):
            secs = sections(main(page(f'{app}/delete-account')))
            self.assertEqual(list(secs), DOC_LANGS, app)
            self.check(secs, app)
            for l in ('az', 'ru'):
                self.check(sections(main(page(f'{app}/delete-account', l))), app)


class QuranGuardiansPolicy(Case):
    """The Quran Guardians policy says what the app does since the November
    2026 fixes: the phone's map service gets the position rounded to 0.01
    degree (lib/place.dart), and downloaded recitations and recordings are
    kept out of the Google and iCloud backups. Since 26 December 2026 it also
    names all that a backup file holds (backupKeys in lib/backup.dart) and
    what else stays out of the phone's own backups (files/private)."""

    # Section 2: in the backup file; never in it; Android and iPhone differ
    # when a person moves to a new phone.
    FILE = {
        'en': ['your progress and statistics', 'notes and highlighted verses', 'your place for prayer times',
               'the prayers and fasts you ticked', 'tasbih counts', 'zakat amounts',
               'are not in the backup file', 'Sunni or Shia', 'On Android', 'on an iPhone'],
        'az': ['statistikanızı', 'qeydlərinizi və rənglə işarələdiyiniz ayələri', 'namaz vaxtları üçün yerinizi',
               'qeyd etdiyiniz namaz və orucları', 'təsbeh saylarınızı', 'zəkat məbləğlərinizi',
               'ehtiyat faylına yazılmır', 'sünni və ya şiə', 'Android-də', 'iPhone-da'],
        'ru': ['статистику', 'заметки и выделенные аяты', 'место для времени намаза',
               'отмеченные намазы и посты', 'счёт тасбиха', 'суммы для закята',
               'в этот файл не попадают', 'суннит или шиит', 'На Android', 'на iPhone'],
        'ar': ['إحصاءاتك', 'ملاحظاتك', 'الزكاة', 'السنّي أو الشيعي', 'على Android', 'iPhone'],
        'tr': ['istatistiklerinizi', 'notlarınızı', 'zekât', 'Sünni veya Şii', 'Android’de', 'iPhone’da'],
        'id': ['statistik', 'catatan', 'zakat', 'Sunni atau Syiah', 'Di Android', 'di iPhone'],
        'fa': ['آمار', 'یادداشت‌ها', 'زکات', 'سنی یا شیعه', 'در Android', 'در iPhone'],
        'ur': ['اعداد و شمار', 'نوٹس', 'زکوٰۃ', 'سنی یا شیعہ', 'Android پر', 'iPhone پر'],
    }

    def test_the_backup_file_and_what_stays_out_of_every_backup(self):
        secs = sections(main(page('quran-guardians/privacy')))
        self.assertEqual(set(secs), set(self.FILE))
        for l, (_, text) in secs.items():
            two = text[text.index('<h2>2.'):text.index('<h2>3.')]
            self.has(two[two.rindex('<p>'):], self.FILE[l], l)
            meta = text[text.index('<p class="meta">'):text.index('</p>', text.index('<p class="meta">'))]
            self.has(meta, ['26 '], l)

    WORDS = {   # (section 2, section 4, the old words of section 4)
        'en': ('kept out of the Google and iCloud backups', 'rounded to about 1 km (0.01 degree)',
               'that service receives the position and'),
        'az': ('Google və iCloud ehtiyat nüsxələrinə daxil edilmir', 'təxminən 1 km-ə qədər (0,01 dərəcə)',
               'həmin xidmət mövqeyi alır'),
        'ru': ('не попадают в резервные копии Google и iCloud', 'округлённые примерно до 1 км (0,01 градуса)',
               'эта служба получает координаты и'),
    }

    def check(self, l, text, where):
        backup, rounded, old = self.WORDS[l]
        self.has(text[text.index('<h2>2.'):text.index('<h2>3.')], [backup], where)
        self.has(text[text.index('<h2>4.'):text.index('<h2>5.')], [rounded], where)
        self.lacks(text, [old], where)

    def test_rounded_position_and_backups(self):
        secs = sections(main(page('quran-guardians/privacy')))
        self.assertEqual(list(secs)[:3], list(PRE))
        for l, (_, text) in secs.items():
            if l in self.WORDS:
                self.check(l, text, l)
            else:           # the app's other languages: the rounding, by its number
                self.has(text[text.index('<h2>4.'):text.index('<h2>5.')], ['0.01'], l)
        for l in ('az', 'ru'):
            self.check(l, main(page('quran-guardians/privacy', l)), (l, 'page'))


class DominoFreedomIsForThirteenAndOlder(Case):
    """The owner decided on 25 December 2026 that Domino Freedom is for
    people aged 13 and older, as its store pages will say."""

    WORDS = {   # (what it says, what it said, the date)
        'en': ('aged 13 and older', ['all ages', 'a child should make one'], '26 December 2026'),
        'az': ('13 və yuxarı yaşda', ['bütün yaşlar'], '26 dekabr 2026'),
        'ru': ('от 13 лет', ['любого возраста'], '26 декабря 2026'),
    }

    def test_the_policy_says_so(self):
        for l, (now, old, date) in self.WORDS.items():
            text = sections(main(page('domino-freedom/privacy', l)))[l][1]
            self.has(text, [now, date], l)
            self.lacks(text, old, l)


class TheCompanysNumber(Case):
    """The company's telephone number starts with 55 (owner, 26 December
    2026); the number that starts with 70 is on no page."""

    def test_the_policies_that_give_a_number_give_this_one(self):
        for app in ('petrogram', 'oregram'):
            for l, (_, text) in sections(main(page(f'{app}/privacy'))).items():
                self.has(text, ['+994 55 294 19 98'], (app, l))

    def test_the_old_number_is_on_no_page(self):
        old = re.compile(r'70[\s\u00a0()-]*294[\s\u00a0-]*19[\s\u00a0-]*98')
        found = []
        for folder, _, files in os.walk(OUT):
            for name in files:
                if name.endswith('.html'):
                    with open(os.path.join(folder, name), encoding='utf-8') as f:
                        if old.search(f.read()):
                            found.append(os.path.relpath(os.path.join(folder, name), OUT))
        self.assertEqual(found, [])


class TorahGuardiansTerms(Case):
    """The terms said "only on your phone", while the policy says that the
    phone's own backup may hold a copy: the two say the same now."""

    WORDS = {
        'en': (['If backup is turned on for your phone', 'Apple or Google', '26 December 2026'], 'kept only on your phone'),
        'az': (['ehtiyat nüsxə yandırılıbsa', 'Apple və ya Google', '26 dekabr 2026'], 'yalnız telefonunuzda saxlanılır'),
        'ru': (['включено резервное копирование', 'Apple или Google', '26 декабря 2026'], 'хранятся только на вашем телефоне'),
    }

    def test_they_name_the_phones_own_backup(self):
        for l, (now, old) in self.WORDS.items():
            text = main(page('torah-guardians/terms', l))
            self.has(text, now, l)
            self.lacks(text, [old], l)


if __name__ == '__main__':
    unittest.main()
