"""下载巨潮资讯年报全文并检查文件、封面及页数。"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import csv, time, hashlib, json, re
import requests, pymupdf as fitz

HOME = Path(__file__).resolve().parent
RAW = HOME / 'data/raw'
INDEX = HOME / 'data/index'
COMPANIES = list(csv.DictReader((HOME/'data/sources.csv').read_text(encoding='utf-8-sig').splitlines()))

def validate(path, company):
    with fitz.open(path, filetype="pdf") as doc:
        cover = re.sub(r'\s+', '', doc[0].get_text())
        if len(doc) < 100 or "2025年年度报告" not in cover or "年度报告摘要" in cover:
            raise ValueError((company['name'], len(doc), cover[:160]))
        front = ''.join(re.sub(r'\s+', '', doc[i].get_text()) for i in range(12))
        if company['code'] not in front and company['name'] not in front and not (company['code']=='688012' and '中微半导体设备（上海）股份有限公司' in cover):
            raise ValueError(cover[:160])
        print(company['name'],len(doc),cover[:95],flush=True)
        return dict(**company,pages=len(doc),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def fetch(company):
    path=RAW/(company['code']+'.pdf')
    part=path.with_suffix('.part')
    if path.exists():
        return path
    if part.exists() and part.stat().st_size > 100000:
        try:
            with part.open('rb') as f:
                f.seek(-100, 2)
                if b'%%EOF' in f.read(): return part
        except OSError: pass
    for attempt in range(3):
        try:
            with requests.get(company['url'],stream=True,timeout=(10,60),headers={'Referer':'https://www.cninfo.com.cn/','User-Agent':'Mozilla/5.0'}) as resp:
                resp.raise_for_status()
                with part.open('wb') as out:
                    for blob in resp.iter_content(262144):
                        out.write(blob)
            with part.open('rb') as inp:
                if not inp.read(8).startswith(b'%PDF-'):
                    raise ValueError('未收到 PDF')
            print(company['name'], part.stat().st_size, flush=True)
            return part
        except Exception as ex:
            print(company['name'],ex,flush=True)
            if attempt==2: raise
            time.sleep(2 ** attempt)

if __name__ == '__main__':
    RAW.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(3) as pool:
        opts=[pool.submit(fetch,c) for c in COMPANIES]
    records=[]
    for company, task in zip(COMPANIES,opts):
        path = task.result()
        records.append(validate(path,company))
        if path.suffix=='.part':
            path.replace(path.with_suffix('.pdf'))
    (RAW/'manifest.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
