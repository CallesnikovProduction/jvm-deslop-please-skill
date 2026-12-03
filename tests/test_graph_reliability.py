import copy
import unittest
from test_python import report
from reports import compare
from query import query
from jvm_deslop import parser

class Reliability(unittest.TestCase):
    def test_inconsistent_derived_cycle_cannot_resolve(self):
        before=report(); after=copy.deepcopy(before)
        after['findings']=[]; after['graph']['package_edges']=[]
        self.assertFalse(compare(before,after)['resolved'])

    def test_query_rejects_inconsistent_cycle_projection(self):
        data=report();data['graph']['package_edges']=[]
        args=parser().parse_args(['query','unused','cycles'])
        result=query(data,args)
        self.assertEqual(result['matched'],2)
        self.assertEqual(result['coverage'],'partial')

    def test_relocated_heuristic_is_not_confirmed_resolved(self):
        before=report(); after=copy.deepcopy(before)
        item={'id':'line-1','confidence':'heuristic','category':'GOD_CLASS',
              'evidence':[{'source':'pmd','rule':'GodClass'}]}
        for data in (before,after):
            data['tools'].append({'engine':'pmd','version':'1','configuration':'x','status':'completed','coverage':[]})
        before['findings']=[item];after['findings']=[dict(item,id='line-2')]
        result=compare(before,after)
        self.assertFalse(result['resolved']);self.assertIn('line-1',result['unverified'])

    def test_malformed_source_does_not_produce_resolution(self):
        before=report();after=copy.deepcopy(before);after['findings']=[]
        after['graph']['bytecode_edges'][0]['sources']=[[]]
        with self.assertRaises(ValueError):compare(before,after)

    def test_missing_output_with_retained_source_is_unverified(self):
        before=report();after=copy.deepcopy(before);after['findings']=[]
        after['project']['compiled_inventory']=[r for r in after['project']['compiled_inventory'] if r['class']!='b.B']
        after['graph']['bytecode_edges']=[];after['graph']['package_edges']=[]
        result=compare(before,after)
        self.assertFalse(result['resolved'])
        self.assertEqual(result['dependency_edges']['status'],'unverified')

    def test_intentional_source_and_class_removal_is_supported(self):
        before=report();after=copy.deepcopy(before);after['findings']=[]
        after['project']['compiled_inventory']=[r for r in after['project']['compiled_inventory'] if r['class']!='b.B']
        after['project']['source_inventory']=[r for r in after['project']['source_inventory'] if r['path']!='b.java']
        after['graph']['bytecode_edges']=[];after['graph']['package_edges']=[]
        self.assertEqual(compare(before,after)['resolved'],[before['findings'][0]['id']])

    def test_project_config_requires_effective_provenance(self):
        before=report();after=copy.deepcopy(before);after['findings']=[]
        after['graph']['bytecode_edges']=[];after['graph']['package_edges']=[]
        for data in (before,after):
            for tool in data['tools']:tool['project_config']='custom.xml'
        self.assertFalse(compare(before,after)['resolved'])

    def test_slice_grouping_is_shared_with_cycle_query(self):
        from findings import bytecode_graph,consolidate
        before=report()
        before['scope']['slice_root']='app'
        before['graph'],raw=bytecode_graph({'archunit':{'edges':[['app.a.x.A','app.b.y.B'],['app.b.y.B','app.a.x.A']]}},
                                        __import__('pathlib').Path('.'),[],{},'app',[])
        before['findings']=consolidate(raw,[],[])
        args=parser().parse_args(['query','unused','cycles'])
        result=query(before,args)
        self.assertEqual([r['package'] for r in result['rows']],['app.a','app.b'])
        after=copy.deepcopy(before);after['findings']=[]
        self.assertFalse(compare(before,after)['resolved'])

if __name__=='__main__':unittest.main()
