"""已有本地服务时，截取实际页面，检查出处与页面宽度。"""
from pathlib import Path
import json,os,re
from playwright.sync_api import sync_playwright
from download import HOME

BASE='http://127.0.0.1:18086'
OUT=HOME/'提交材料'
CHROME=os.getenv('CHROME_EXE',r'C:\Program Files\Google\Chrome\Application\chrome.exe')

def check():
    OUT.mkdir(exist_ok=True)
    questions=json.loads((HOME/'评测/题库.json').read_text('utf-8-sig'))
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--disable-background-networking','--no-first-run','--disable-sync','--disk-cache-size=1'])
        ctx=browser.new_context(viewport={'width':1440,'height':1000},device_scale_factor=1.25,locale='zh-CN')
        page=ctx.new_page()
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE)
        page.wait_for_selector('.ready.on',timeout=25000)
        for i,name in [(2,'01_产品指标问答'),(8,'02_跨公司对照'),(9,'03_利润与现金流')]:
            page.fill('#question',questions[i]['question'])
            with page.expect_response('**/api/ask',timeout=160000) as res:
                page.click('#submit')
            data=res.value.json()
            assert 'error' not in data,data
            page.wait_for_selector('#output:not([hidden])')
            page.wait_for_timeout(400)
            print(i+1,data['answer'][:90],page.locator('#sources .source').count(),page.locator('#rows tr').count(),flush=True)
            assert page.locator('#sources .source').count()>0
            assert page.evaluate('document.body.scrollWidth<=window.innerWidth')
            assert data['sources'][0]['url'].startswith('/reports/')
            link=data['sources'][0]['url'].split('#')[0]
            assert ctx.request.get(BASE+link).body()[:4]==b'%PDF'
            if i==2:
                page.locator('#source-1 .more').click()
                assert '65.6%' in page.locator('#source-1 .excerpt').inner_text()
            if i==9:
                page.locator('#answer .ref').first.click()
                page.wait_for_timeout(600)
                assert '寒武纪' in page.locator('#sources .source.active').inner_text()
            page.evaluate('window.scrollTo(0,0)')
            page.wait_for_timeout(300)
            page.screenshot(path=OUT/(name+'.png'),full_page=True,animations='disabled')
        page.set_viewport_size({'width':390,'height':844})
        print('mobile',page.evaluate('[document.body.scrollWidth,window.innerWidth]'),'errors',errors)
        assert not errors,errors
        browser.close()

if __name__=='__main__': check()
