import importlib.util,json,tempfile,unittest,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def mod(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
b=mod('blueprint');bridge=mod('web_ai_bridge');validator=mod('validate_ai_output')
class BlueprintTests(unittest.TestCase):
    def sample(self):
        return [{'schema':'deepcloner-browser-evidence/v1','url':'https://example.org/projects/12345678?secret=x#fragment','stateLabel':'create-open','viewport':{'width':1440,'height':900},'observations':{'nodes':[{'tag':'button','text':'Create Project'},{'tag':'input','text':'secret-token-123'},{'tag':'section','text':'hello'}]}}]
    def test_observed_not_backend(self):
        x=b.generate(self.sample(),'a'*64)
        self.assertEqual(x['metadata']['scope']['controls'],2)
        self.assertEqual(x['domainEntities'],[])
        self.assertEqual(x['workflows'],[])
        self.assertEqual(x['apiContracts'],[])
        self.assertEqual(x['featureCandidates'][0]['classification'],'CANDIDATE_REQUIRES_REVIEW')
        self.assertNotIn('Create Project',json.dumps(x))
        self.assertNotIn('secret',json.dumps(x))
        self.assertNotIn('12345678',json.dumps(x))
        self.assertNotIn('?',json.dumps(x['routes']))
    def test_reviewed_labels(self):
        x=b.generate(self.sample(),'a'*64,True)
        self.assertEqual(x['controls'][0]['reviewedLabel'],'Create Project')
        self.assertNotIn('reviewedLabel',x['controls'][1])
    def test_route_diagram(self):
        x=b.generate(self.sample(),'a'*64)
        d=b.diagram(x)
        self.assertIn('flowchart TB',d)
        self.assertIn('/:id',d)
    def test_schema_invalid(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'input.json';p.write_text('{"format":"bad"}')
            with self.assertRaises(ValueError):b.load_bundle(p)
    def test_ai_prompts_no_api(self):
        x=b.generate(self.sample(),'a'*64)
        prompts=bridge.generate(x)
        self.assertEqual(len(prompts),4)
        self.assertIn('No API key is required',prompts[0][1])
    def test_validate_ai_evidence(self):
        x=b.generate(self.sample(),'a'*64)
        r={'taskId':'inventory','status':'DRAFT','findings':[{'title':'Control','classification':'OBSERVED','evidenceIds':['bad-id']}],'questions':[],'proposals':[]}
        self.assertTrue(validator.validate(x,r))
        r['findings'][0]['evidenceIds']=[x['states'][0]['evidenceId']]
        self.assertFalse(validator.validate(x,r))
    def test_cli_end_to_end_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);e=root/'bundle.json';e.write_text(json.dumps({'format':'deepcloner-evidence-bundle/v1','records':self.sample()}))
            out=root/'blueprint';cmd=[sys.executable,str(ROOT/'scripts/blueprint.py'),str(e),'--out',str(out)]
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertTrue((out/'diagrams/observed-routes.mmd').is_file())
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            prompts=root/'prompts'
            cmd2=[sys.executable,str(ROOT/'scripts/web_ai_bridge.py'),str(out/'blueprint.json'),'--out',str(prompts)]
            self.assertEqual(subprocess.run(cmd2,capture_output=True).returncode,0)
            self.assertTrue((prompts/'inventory.prompt.md').exists())
if __name__=='__main__':unittest.main()
