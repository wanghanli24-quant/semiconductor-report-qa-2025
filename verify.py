"""校验本地证据与固定评测的引用关系，不调用生成模型。"""
import hashlib, re, csv, json
from decimal import Decimal
import numpy as np
from download import HOME,RAW,INDEX,fitz,COMPANIES
from search import docs,signature
from evaluate import rows,D

def verify():
    raw=json.loads((RAW/'manifest.json').read_text('utf8'))
    assert len({r['code'] for r in raw})==10
    expected_pdf={row.split()[1]:row.split()[0] for row in (HOME/'data/reports.sha256').read_text('ascii').splitlines()}
    pages=tables=0
    for r in raw:
        p=RAW/(r['code']+'.pdf')
        assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']==expected_pdf[p.name]
        with fitz.open(p) as doc:
            assert len(doc)==r['pages'] and len(doc)>100
        pages+=r['pages']
        grids=list(map(json.loads,(INDEX/(r['code']+'.tables.jsonl')).read_text('utf8').splitlines()))
        assert all(len({len(k) for k in t['rows']})==1 for t in grids)
        tables+=len(grids)
    corpus=docs(); lookup={r['id']:r for r in corpus}
    assert len(corpus)==len(lookup)
    assert signature(corpus)==(INDEX/'signature').read_text('ascii')
    assert all(r['section'] and r['text'] and r['page']>0 for r in corpus)
    mat=np.load(INDEX/'bge.npy',allow_pickle=False)
    assert mat.shape==(len(lookup),512) and np.allclose(np.linalg.norm(mat,axis=1),1,atol=.001)
    gold=rows('独立核对.csv')
    test=list(map(json.loads,(D/'实测/问答明细.jsonl').read_text('utf8').splitlines()))
    assert len({(r['id'],r['mode']) for r in test})==30
    expected={r['company']:r for r in gold}
    order=sorted(expected,key=lambda name:-Decimal(expected[name]['revenue_yuan']))
    assert len(expected)==10 and len(rows('逐题评测.csv'))==30
    for r in test:
        assert all(i in lookup for i in r['raw']+r.get('split',[]))
        for s in r['sources']:
            source=lookup[s['id']]
            assert all(source[k]==s[k] for k in ('page','company','section','code'))
            assert s['url'].endswith('#page='+str(s['page']))
        if r['target']=='全部':
            assert len({s['code'] for s in r['sources']})==len(r['rows'])==10
            if r['id'] in ('Q08','Q09'):
                assert [v['company'] for v in r['rows']]==order
            for v in r['rows']:
                assert r['sources'][v['ref']-1]['company']==v['company']
                correct=expected[v['company']]
                fields={'Q08':['revenue_yuan'],'Q09':['revenue_yuan','revenue_yoy_pct'],'Q10':['profit_yuan','operating_cash_yuan']}[r['id']]
                pieces=v['value'].split('/')
                assert len(pieces)==len(fields)
                for part,k in zip(pieces,fields):
                    amount=Decimal(re.sub('[^0-9.-]','',part))
                    if k.endswith('_pct'): assert amount==Decimal(correct[k])
                    else: assert abs(amount*10**8-Decimal(correct[k]))<=500
    with fitz.open(HOME/'提交材料/一页结论.pdf') as pdf:
        assert len(pdf)==1 and '53.04' in pdf[0].get_text()
    assert len(list((HOME/'提交材料').glob('*.png')))>=2
    print(f'通过校验，{pages} 页、{tables} 张表格区域、{len(corpus)} 个证据块、{len(test)} 份答案，跨公司题已逐行核验。')

if __name__=='__main__':verify()
