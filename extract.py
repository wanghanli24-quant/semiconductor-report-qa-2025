"""从 PDF 页面提取原文和二维表格，按页生成带出处的证据块。"""
import os,re,json
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal,InvalidOperation
from download import RAW, INDEX, COMPANIES,fitz

def compact(s):
    return re.sub(r'\s+','',s or '').replace('−','-').replace('﹣','-')

def dumps(x):
    return json.dumps(x, ensure_ascii=False,separators=(',',':'))

def split_text(s,limit=410,overlap=65):
    pos=0
    while pos<len(s):
        end=min(len(s),pos+limit)
        if end<len(s):
            stop=max(s.rfind(sep,pos+limit//2,end) for sep in ['。','；','\n'])
            if stop>=0: end=stop+1
        if s[pos:end].strip(): yield s[pos:end].strip()
        if end==len(s): break
        pos=end-overlap

def amount(v):
    n=v.replace(',','').replace('，','').strip('%')
    if n.startswith('(') and n.endswith(')'): n='-'+n[1:-1]
    try: return Decimal(n)
    except InvalidOperation: return None

def main_metrics(rows,unit):
    if not rows or '主要会计数据' not in ''.join(rows[0]) or '2025年' not in rows[0] or not unit:
        return None
    scale={'元':1,'千元':1000,'万元':10000,'百万元':1000000}.get(unit)
    if not scale: return None
    names={'营业收入':'营业收入','归属于上市公司股东的净利润':'归母净利润',
           '经营活动产生的现金流量净额':'经营现金流净额','利润总额':'利润总额',
           '归属于上市公司股东的扣除非经常性损益的净利润':'扣非归母净利润'}
    vals={}; lines=[]
    col=rows[0].index('2025年')
    for row in rows[1:]:
        if len(row)<=col or row[0] not in names: continue
        val=amount(row[col])
        if val is None: continue
        key=names[row[0]]
        vals[key]=str(val*scale)
        delta=''
        if len(row)>3 and '增减' in rows[0][3] and amount(row[3]) is not None:
            vals[key+'同比']=str(amount(row[3]))
            delta='，同比'+str(amount(row[3]))+'%'
        lines.append(row[0]+('（'+key+'）' if key!=row[0] else '')+' '+row[col]+unit+delta)
    if '营业收入' in vals:
        return vals,'主要会计数据 · 2025年 | 单位：人民币'+unit+'\n'+'\n'.join(lines)

def heading(text,section):
    choices={'释义','致股东的信','董事会报告','公司简介和主要财务指标','管理层讨论与分析',
             '公司治理、环境和社会','重要事项','股份变动及股东情况','债券相关情况','财务报告'}
    captions=re.findall(r'(?m)^第[一二三四五六七八九十百]+节\n?([^\n。…]{2,22})$',text)
    if len(captions)<3 and '目录' not in text[:12]:
        for h in captions:
            if h in choices: section=h
    if re.search(r'第[八九十]节财务报告一、审计报告',compact(text)):
        section='财务报告'
    return section

def extract(co):
    code=co['code']
    section='封面与重要提示'
    chunks=[]; tables=[]; pages=[]
    with fitz.open(RAW/(code+'.pdf')) as doc:
        for num,page in enumerate(doc,1):
            raw=page.get_text()
            lines=[compact(v) for v in raw.splitlines() if compact(v)]
            lines=[v for v in lines if not re.fullmatch(r'(\d{1,3}/\d{2,3}|.{0,40}2025年年度报告|\d{1,3}/\d{1,3}页)',v)]
            text='\n'.join(lines)
            section=heading(text,section)
            meta=dict(company=co['name'],code=code,year=2025,section=section,page=num)
            pages.append(dict(**meta,text=raw))
            def add(kind,ix,s,**extra):
                chunks.append(dict(**meta,id=f'{code}-P{num:03}-{kind}{ix}',kind=kind,text=s,**extra))
            for i,part in enumerate(split_text(text)): add('T',i+1,part)
            if not page.get_drawings(): continue
            try:
                found=page.find_tables().tables
            except Exception as err:
                print(code,num,'table error',str(err)[:80],flush=True)
                continue
            for tid,t in enumerate(found,1):
                grid=[[compact(c) for c in r] for r in t.extract()]
                if not grid or len(grid[0])<2: continue
                before=compact(page.get_text(clip=fitz.Rect(0,0,page.rect.width,max(1,t.bbox[1]+2))))
                units=re.findall(r'单位[:：](?:人民币)?(百万元|万元|千元|元)',before)
                unit=units[-1] if units else ''
                tables.append(dict(**meta,table=tid,unit=unit,bbox=list(t.bbox),rows=grid))
                summary=main_metrics(grid,unit)
                if summary:
                    vals,excerpt=summary
                    add('M',tid,excerpt,metrics=vals,table=tid,unit=unit)
                prefix=('单位：'+unit+'\n' if unit else '')+' | '.join(grid[0])[:160]
                acc=prefix; count=0
                for rid,row in enumerate(grid[1:],2):
                    line=' | '.join(row)
                    if len(acc)+len(line)>405 and acc!=prefix:
                        count+=1; add('B',f'{tid}.{count}',acc,table=tid,unit=unit)
                        acc=prefix
                    if len(line)+len(prefix)>415:
                        for seg in split_text(line,415-len(prefix),25):
                            count+=1; add('B',f'{tid}.{count}',prefix+'\n'+seg,table=tid,unit=unit)
                    else: acc+='\n'+line
                if acc!=prefix or len(grid)==1:
                    add('B',f'{tid}.{count+1}',acc,table=tid,unit=unit)
    for name,rows in [('chunks',chunks),('tables',tables),('pages',pages)]:
        (INDEX/f'{code}.{name}.jsonl').write_text(''.join(dumps(r)+'\n' for r in rows),encoding='utf8')
    return (co['name'],len(pages),len(tables),len(chunks),[(r['page'],r['unit'],r['metrics']) for r in chunks if 'metrics' in r])

if __name__=='__main__':
    INDEX.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=min(6,os.cpu_count() or 1)) as pool:
        for result in pool.map(extract,COMPANIES):
            print(*result,flush=True)
