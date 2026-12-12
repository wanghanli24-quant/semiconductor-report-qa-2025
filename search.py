"""中文 BGE 向量索引、BM25 倒排表和分组 RRF。"""
from collections import Counter,defaultdict
import hashlib, json, math, os, re, time
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from download import INDEX,COMPANIES
from model import MODELDIR

def docs():
    rows=[]
    for co in COMPANIES:
        raw=(INDEX/(co['code']+'.chunks.jsonl')).read_text(encoding='utf8')
        rows.extend(json.loads(r) for r in raw.splitlines())
    return rows

def label(r):
    return r['company']+' '+r['section']+' '+r['text'].replace('\n','')

def grams(text):
    for word in re.findall(r'[\u3400-\u9fff]+|[a-z]+|\d+(?:\.\d+)?',text.lower()):
        if '\u3400'<=word[0]<='\u9fff':
            yield from (word[k:k+2] for k in range(len(word)-1))
        else:
            yield word

class Encoder:
    def __init__(self):
        self.tok=Tokenizer.from_file(str(MODELDIR/'tokenizer.json'))
        self.tok.enable_truncation(max_length=512)
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=int(os.getenv('BGE_THREADS','6'))
        opts.inter_op_num_threads=1
        opts.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.session=ort.InferenceSession(str(MODELDIR/'model_quantized.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])

    def encode(self,batch):
        ids=[e.ids for e in self.tok.encode_batch(batch)]
        seq=np.zeros((len(ids),max(map(len,ids))),dtype=np.int64)
        for i,t in enumerate(ids): seq[i,:len(t)]=t
        inputs={'input_ids':seq,'attention_mask':(seq!=0).astype('int64'),'token_type_ids':np.zeros_like(seq)}
        out=self.session.run(None,inputs)[0][:,0,:]
        return out/np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-8)

def sparse(corpus):
    freq=defaultdict(list)
    lengths=[]
    for i,r in enumerate(corpus):
        count=Counter(grams(label(r)))
        lengths.append(sum(count.values()))
        for term,n in count.items(): freq[term].append((i,n))
    avg=sum(lengths)/len(lengths)
    vocab={}; idx=[]; weights=[]
    for term,posts in freq.items():
        start=len(idx)
        idf=math.log(1+(len(corpus)-len(posts)+.5)/(len(posts)+.5))
        for i,n in posts:
            idx.append(i)
            weights.append(idf*n*2.5/(n+1.5*(.25+.75*lengths[i]/avg)))
        vocab[term]=[start,len(idx)]
    np.savez(INDEX/'bm25.npz',ids=np.asarray(idx,dtype='int32'),w=np.asarray(weights,dtype='float32'))
    (INDEX/'vocab.json').write_text(json.dumps(vocab,ensure_ascii=False),encoding='utf8')
    print('BM25 terms',len(vocab),flush=True)

def signature(corpus):
    return hashlib.sha256(''.join(r['id']+label(r) for r in corpus).encode()).hexdigest()

def build():
    corpus=docs()
    print('chunks',len(corpus),flush=True)
    sparse(corpus)
    enc=Encoder()
    order=sorted(range(len(corpus)),key=lambda i:len(label(corpus[i])))
    matrix=np.zeros((len(corpus),512),dtype='float32')
    begin=time.time()
    for n in range(0,len(order),24):
        batch=order[n:n+24]
        matrix[batch]=enc.encode([label(corpus[i]) for i in batch])
        if n%480==0: print(n,round(time.time()-begin,1),flush=True)
    np.save(INDEX/'bge.npy',matrix)
    (INDEX/'signature').write_text(signature(corpus),encoding='ascii')
    print(matrix.shape,round(time.time()-begin,1),flush=True)

class Search:
    def __init__(self):
        self.items=docs()
        if signature(self.items)!=(INDEX/'signature').read_text('ascii'):
            raise RuntimeError('证据文本发生变化，需要重新运行 search.py')
        self.enc=Encoder()
        self.matrix=np.load(INDEX/'bge.npy',allow_pickle=False)
        self.vocab=json.loads((INDEX/'vocab.json').read_text('utf8'))
        with np.load(INDEX/'bm25.npz',allow_pickle=False) as db:
            self.ids,self.weights=db['ids'],db['w']
        self.codes=np.array([r['code'] for r in self.items])
        self.special=np.array([r['kind']=='M' for r in self.items])

    def scores(self,q,mode):
        vectors=[]
        if mode in ('vector','hybrid'):
            query='为这个句子生成表示以用于检索相关文章：'+q
            vectors.append(self.matrix @ self.enc.encode([query])[0])
        if mode in ('bm25','hybrid'):
            scores=np.zeros(len(self.items),dtype='float32')
            for term in set(grams(q)):
                if term in self.vocab:
                    lo,hi=self.vocab[term]
                    scores[self.ids[lo:hi]]+=self.weights[lo:hi]
            vectors.append(scores)
        return vectors

    def rank(self,scores,codes,limit,split=False,financial=False):
        groups=[[v] for v in codes] if split else [codes]
        result=[]
        for group in groups:
            mask=np.isin(self.codes,group)
            if financial: mask&=self.special
            pool=np.flatnonzero(mask)
            if not len(pool): continue
            total=Counter()
            for s in scores:
                order=pool[np.argsort(-s[pool],kind='stable')[:60]]
                for rank,i in enumerate(order,1):
                    if s[i]>0: total[int(i)]+=1/(60+rank)
            result.extend(self.items[i] for i,_ in total.most_common(limit))
        return result

if __name__=='__main__': build()
