"""冻结每次输出。参考值只在这里用于检验，问答服务不读评测目录。"""
from decimal import Decimal
import argparse,csv,json,hashlib
from qa import Engine,HOME,available
from download import INDEX
D=HOME/'评测'
def rows(file):
    return list(csv.DictReader((D/file).read_text('utf-8-sig').splitlines()))
def run():
    p=argparse.ArgumentParser()
    p.add_argument('--name',default='复测')
    args=p.parse_args()
    dest=D/args.name
    dest.mkdir(exist_ok=True,parents=True)
    if not available(): raise RuntimeError('本地 Gemma 尚未启动')
    db=Engine()
    gold=rows('独立核对.csv')
    targets={f"{r['code']}-P{int(r['page']):03}" for r in gold}
    for r in gold:
        ms=[d for d in db.search.items if d['code']==r['code'] and d['kind']=='M']
        assert len(ms)==1 and ms[0]['page']==int(r['page'])
        for field,k in zip(('营业收入','营业收入同比','归母净利润','经营现金流净额'),('revenue_yuan','revenue_yoy_pct','profit_yuan','operating_cash_yuan')):
            assert Decimal(ms[0]['metrics'][field])==Decimal(r[k]),(field,r['code'])
    print('40/40 主要数据与独立核验值一致',flush=True)
    qs=json.loads((D/'题库.json').read_text('utf-8-sig'))
    records=[]
    with (dest/'问答明细.jsonl').open('w',encoding='utf8') as log:
        for item in qs:
            id=item['id']
            if item['target']=='全部': pages=targets
            else:
                code,pg=item['target'].split(':')
                pages={f'{code}-P{int(pg):03}'}
            for mode in ('hybrid','bm25','vector'):
                a=db.ask(item['question'],mode,trace=True)
                assert a['method']!='仅检索','本机生成中断'
                entry=dict(**item,mode=mode,**a)
                used=[s['id'] for s in a['sources']]
                if used!=a['raw'] and a['method']=='Gemma 3 4B':
                    entry['before']=db.ask(item['question'],mode,trace=True,refine=False)['answer']
                for source in entry['sources']:
                    source.pop('text',None)
                log.write(json.dumps(entry,ensure_ascii=False)+'\n'); log.flush()
                def hits(ids):
                    return len({v[:11] for v in ids}&pages)
                rec=[id,mode,len(pages),hits(a['raw']),hits(used),len(set(x[:6] for x in a['raw'])),
                     ' '.join(a['raw']),' '.join(a.get('split',[])),' '.join(used),a['answer'],a.get('before','')]
                records.append(rec)
                print(id,mode,rec[3:6],a['answer'][:60],flush=True)
    with (dest/'检索对照.csv').open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.writer(out); w.writerow(['题号','模式','参考页数','初检命中页数','最终命中页数','初检公司数','初检块','按公司各取一块','最终证据块','实际回答','限定小节前的回答'])
        w.writerows(records)
    (dest/'索引指纹.txt').write_text((INDEX/'signature').read_text('ascii')+'\n',encoding='ascii')
if __name__=='__main__': run()
