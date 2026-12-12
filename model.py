"""只下载 tokenizer 和 ONNX 权重，无远程 Python 代码。"""
from pathlib import Path
import os, hashlib, requests
MODELDIR = Path(os.getenv('BGE_DIR',Path(__file__).resolve().parent.parent/'模型/bge-small-zh-v1.5'))
MODEL='Xenova/bge-small-zh-v1.5'
EXPECTED={'model_quantized.onnx': '15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc', 'tokenizer.json': '48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26'}

def verify(path,name):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=EXPECTED[name]:
        raise ValueError('模型文件与实测版本不同，请先核验来源与版本')

def download():
    MODELDIR.mkdir(exist_ok=True,parents=True)
    for name in ['tokenizer.json','onnx/model_quantized.onnx']:
        out=MODELDIR/Path(name).name
        if not out.exists():
            last=None
            for host in ['https://huggingface.co','https://hf-mirror.com']:
                try:
                    tmp=out.with_suffix('.part')
                    with requests.get(f'{host}/{MODEL}/resolve/main/{name}',stream=True,timeout=(12,80)) as r:
                        r.raise_for_status()
                        with tmp.open('wb') as f:
                            for b in r.iter_content(1024*512): f.write(b)
                    if tmp.stat().st_size < (100000 if name.endswith('json') else 15000000):
                        raise ValueError('响应长度不足')
                    verify(tmp,out.name)
                    tmp.replace(out)
                    break
                except Exception as e:
                    last=e
                    print(host,str(e)[:180],flush=True)
            if not out.exists(): raise last
        verify(out,out.name)
        print(out.name, out.stat().st_size,hashlib.sha256(out.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__': download()
