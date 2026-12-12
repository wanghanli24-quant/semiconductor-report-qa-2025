"""仅在本机提供问答页，按固定清单提供本地年报。"""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit
from qa import Engine,HOME,RAW,BYCODE
import json,traceback

PORT=18086
HOSTS={f'127.0.0.1:{PORT}',f'localhost:{PORT}'}

class Handler(BaseHTTPRequestHandler):
    def send_body(self,data,kind='application/json; charset=utf-8',status=200):
        if isinstance(data,dict): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        if kind.startswith('text/html'):
            self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)
    def allowed(self):
        origin=self.headers.get('Origin')
        return self.headers.get('Host') in HOSTS and (not origin or origin in {'http://'+h for h in HOSTS})
    def do_GET(self):
        if not self.allowed(): return self.send_body({'error':'仅支持本机访问'},status=403)
        path=urlsplit(self.path).path
        if path=='/':
            return self.send_body((HOME/'web/index.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/info':
            data=engine.info()
            data['companies']=[dict(c,url='/reports/'+c['code']+'.pdf') for c in data['companies']]
            return self.send_body(data)
        if path=='/favicon.ico': return self.send_body(b'','image/x-icon',204)
        for code in BYCODE:
            if path==f'/reports/{code}.pdf': return self.send_body((RAW/(code+'.pdf')).read_bytes(),'application/pdf')
        self.send_body({'error':'没有该资源'},status=404)
    def do_POST(self):
        if not self.allowed(): return self.send_body({'error':'仅支持本机访问'},status=403)
        if self.path!='/api/ask': return self.send_body({'error':'路径不存在'},status=404)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if self.headers.get_content_type()!='application/json' or not 0<n<=12000: raise ValueError('请求格式不正确')
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict) or not isinstance(data.get('question'),str): raise ValueError('请输入问题')
            result=engine.ask(data['question'],data.get('mode','hybrid'))
            for src in result['sources']:
                src['url']=f"/reports/{src['code']}.pdf#page={src['page']}"
            return self.send_body(result)
        except ValueError as e: return self.send_body({'error':str(e)},status=400)
        except (BrokenPipeError,ConnectionResetError): return
        except Exception:
            traceback.print_exc()
            return self.send_body({'error':'本地查询未完成，请检查运行日志。'},status=500)

if __name__=='__main__':
    engine=Engine()
    with ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as httpd:
        print(f'http://127.0.0.1:{PORT}',flush=True)
        httpd.serve_forever()
