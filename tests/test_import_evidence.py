import importlib.util, json, tempfile, unittest
from pathlib import Path

P = Path(__file__).resolve().parents[1] / 'scripts' / 'import_evidence.py'
spec=importlib.util.spec_from_file_location('deepcloner_import',P)
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

class ImportTests(unittest.TestCase):
    def test_redacts_url_query_and_hash(self):
        self.assertEqual(mod.safe_url('https://example.com/private?token=s3cr3t#fragment'), 'https://example.com/private')
    def test_capture_counts_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'capture.json';p.write_text(json.dumps({'kind':'deepcloner-browser-capture','schemaVersion':1,'page':{'url':'https://site.test/path?key=secret','viewport':{'width':300,'height':700}},'elements':[{'label':'private'}], 'fonts':[{}],'resources':[{'initiatorType':'css'}], 'settings':{'visibleTextIncluded':False}}))
            r=mod.summarize(p)
            self.assertEqual(r['url'],'https://site.test/path')
            self.assertEqual(r['elementCount'],1)
            self.assertNotIn('\"label\": \"private\"',json.dumps(r))
    def test_har_no_headers(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.har';p.write_text(json.dumps({'log':{'entries':[{'request':{'url':'https://a.test/abc?token=secret','headers':[{'name':'Authorization','value':'token123'}]}}]}}))
            r=mod.summarize(p)
            self.assertEqual(r['entryCount'],1)
            self.assertNotIn('token123',json.dumps(r))
            self.assertNotIn('secret',json.dumps(r))
    def test_companion_v14_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bundle.json'
            p.write_text(json.dumps({'format':'deepcloner-evidence-bundle/v1','records':[{
                'schema':'deepcloner-browser-evidence/v1','url':'https://sample.test/dashboard?token=SECRET',
                'stateLabel':'dialog-open','viewport':{'width':390,'height':844},
                'screenshot':'data:image/jpeg;base64,PRIVATE',
                'observations':{'nodes':[{'selector':'div','text':'Sensitive account data'}],
                                'fonts':[{'family':'Example'}],'media':[{'src':'https://sample.test/img'}]}
            }]}))
            result=mod.summarize(p)
            self.assertEqual(result['captureCount'],1)
            self.assertEqual(result['pages'][0]['elementCount'],1)
            self.assertTrue(result['pages'][0]['hasScreenshot'])
            self.assertNotIn('SECRET',json.dumps(result))
            self.assertNotIn('Sensitive account data',json.dumps(result))
            self.assertNotIn('PRIVATE',json.dumps(result))
    def test_invalid_schema(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.json';p.write_text('{}')
            with self.assertRaises(ValueError):mod.summarize(p)
if __name__=='__main__':unittest.main()
