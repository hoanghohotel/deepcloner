import importlib.util, tempfile, unittest, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('i18n_catalog',ROOT/'scripts/i18n_catalog.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
spec2=importlib.util.spec_from_file_location('check_i18n',ROOT/'scripts/check_i18n.py')
v=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(v)
class I18nTests(unittest.TestCase):
    def sample(self):return [{'schema':'deepcloner-browser-evidence/v1','url':'https://example.com/dashboard','i18n':{'htmlLang':'vi','dir':'ltr'},'observations':{'nodes':[{'tag':'button','text':'Tạo dự án','selector':'body > button:nth-of-type(1)'},{'tag':'h1','text':'Trang chủ','selector':'body > h1:nth-of-type(1)'},{'tag':'input','text':'Mật khẩu','selector':'body > input:nth-of-type(1)'},{'tag':'p','text':'hi@example.com','selector':'body > p:nth-of-type(2)'}]}}]
    def test_locales_not_hardcoded(self):
        data=m.create(self.sample(),'vi',['en','zh-CN'],True)
        self.assertEqual(data['sourceLocale'],'vi');self.assertEqual(data['observedLocales'],['vi']);self.assertEqual(len(data['entries']),2)
        self.assertEqual(set(data['catalogs']['en']),set(data['catalogs']['vi']))
        self.assertTrue(all(x is None for x in data['catalogs']['zh-CN'].values()))
    def test_no_text_without_optin(self):
        data=m.create(self.sample(),'vi',['en'],False)
        self.assertEqual(data['entries'],[])
    def test_wrong_locale_not_mapped_as_translation(self):
        data=m.create(self.sample(),'en',['vi'],True)
        self.assertEqual(data['entries'],[])
        self.assertTrue(data['warnings'])
    def test_catalog_quality_gate(self):
        data=m.create(self.sample(),'vi',['en'],True)
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            for loc,cat in data['catalogs'].items(): (folder/f'{loc}.json').write_text(json.dumps(cat,ensure_ascii=False))
            self.assertTrue(v.check(folder,'vi'))
            (folder/'en.json').write_text(json.dumps(data['catalogs']['vi'],ensure_ascii=False))
            self.assertEqual(v.check(folder,'vi'),[])
    def test_invalid_locale(self):
        with self.assertRaises(ValueError):m.norm_locale('../secret')
if __name__=='__main__':unittest.main()
