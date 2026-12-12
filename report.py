"""根据已核验的实测记录生成 A4 结论页，Chrome 打印后用 PyMuPDF 验页。"""
from collections import Counter
from html import escape
from capture import sync_playwright,OUT,CHROME
from evaluate import D,rows
import pymupdf as fitz

def build():
    scores=rows('逐题评测.csv')
    track=rows('实测/检索对照.csv')
    panorama=[r for r in track if r['模式']=='hybrid' and int(r['参考页数'])==10]
    assert len(scores)==30 and len(panorama)==3
    chart=''
    for r,title in zip(panorama,['营收排名','规模与增速','利润与现金流']):
        old=int(r['初检公司数'])
        new=int(r['最终命中页数'])
        chart+=f'<div class="bar"><span>{title}</span><div class="track"><div style="width:{old*10}%"></div></div><b>{old} → {new} 家</b></div>'
    table=''
    for name in ('混合','BM25','向量'):
        c=Counter(row['判定'] for row in scores if row['模式']==name)
        table+=f"<tr><th>{name}</th><td>{c['正确']}</td><td>{c['部分正确']}</td><td>{c['错误']}</td></tr>"
    html="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
<title>芯研｜十家半导体企业年报问答实验</title>
<style>
@page {size:A4;margin:0}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;color:#132f46;font-family:"Microsoft YaHei",sans-serif;font-size:15px;line-height:1.6}
main{position:relative;width:209.8mm;height:296.6mm;padding:46px 52px 40px}
header,footer,.line,.caps{display:flex;align-items:center;justify-content:space-between}
header{font-size:14px;padding-bottom:14px;border-bottom:1.5px solid #1c4155}
.brand{color:#007568;font-weight:bold;letter-spacing:1.2px}.gray{color:#526d7b}
h1,h2,p{margin:0}
h1{font-size:33px;letter-spacing:-.7px;margin:23px 0 8px;line-height:1.35;font-weight:700}
.lead{font-size:16.5px;line-height:1.72;color:#334e5e}
strong{color:#006e61}
.nums{margin:21px 0 22px;padding:12px 18px 14px;background:#10364b;color:#fff;display:grid;grid-template-columns:1fr 1.25fr 1.28fr 1fr}
.stat{padding-left:19px;border-left:1px solid #426071}.stat:first-child{padding-left:3px;border:none}
.stat b{font:700 26px Arial;letter-spacing:.3px;color:#c0f0e3}.stat p{font-size:13px;color:#ecf6fa;margin-top:2px}
h2{font-size:19px;line-height:1.45;margin-bottom:9px}h2 em{font:700 16px Arial;color:#008272;margin-right:10px}
.grid{display:grid;grid-template-columns:1.09fr 1fr;gap:29px;margin-top:13px}
.cap{font-size:13px;color:#426070;font-weight:600;margin-bottom:7px}
.bar{display:grid;align-items:center;grid-template-columns:95px 1fr 76px;gap:7px;height:34px;font-size:13px}
.bar b{text-align:right;font-size:13px;color:#0a5960;font-variant-numeric:tabular-nums}
.track{height:12px;background:#ade2d6}.track div{height:100%;background:#156378}
.legend{font-size:12px;color:#506a75;display:flex;gap:15px;margin:5px 0 0}
.legend i{width:10px;height:10px;background:#156378;display:inline-block;margin-right:5px}.legend span+span i{background:#ade2d6}
table{border-collapse:collapse;width:100%;text-align:center;font-size:13px}
th,td{border-bottom:1px solid #dbe6e7;height:31px;padding:3px 5px}
th{text-align:left}thead{color:#476372;background:#f1f5f6}tbody tr:first-child{color:#007567;font-weight:bold}
.small{font-size:13px;line-height:1.62;color:#506878;margin-top:12px}
section + section{margin-top:19px;border-top:1px solid #c9d8dd;padding-top:17px}
.case{display:grid;grid-template-columns:98px 1fr;gap:13px;margin:11px 0;line-height:1.67;font-size:14.5px}
.case label{color:#12394c;font-weight:bold;border-left:3px solid #0a8879;padding-left:10px;align-self:start}
.case.warn label{border-color:#cb8024}
.call{background:#eff8f6;border-left:4px solid #05806f;padding:14px 18px 15px;margin-top:19px;color:#213f50;font-size:14.5px;line-height:1.7}
.call b{display:block;color:#006959;font-size:16px;margin-bottom:3px}
footer{position:absolute;bottom:35px;left:52px;right:52px;border-top:1px solid #c9d8dd;padding-top:11px;font-size:11.5px;color:#536e7b}
footer b{font:600 12px Arial;letter-spacing:1px}
</style>
<main>
<header><div class="brand">芯研　/　半导体企业年报问答</div><span class="gray">人工智能与数据分析　·　作业 3　/　方向 A</span></header>
<div id="contents">
<h1>查十家公司的营收，为什么只找到五家？</h1>
<p class="lead">混合检索按相关性取前十块，同一家公司的多个片段会挤占名额。改为逐家公司检索“主要会计数据”，再统一单位、排序，<strong>三道跨公司题都拿到了十家公司的证据。</strong></p>
<div class="nums">
<div class="stat"><b>10</b><p>份 2025 年年报</p></div>
<div class="stat"><b>2,436</b><p>页全文</p></div>
<div class="stat"><b>12,021</b><p>个可追溯证据块</p></div>
<div class="stat"><b>9 / 10</b><p>混合模式答对</p></div>
</div>
<section>
<h2><em>01</em>同一组问题，分别检查覆盖范围和回答质量</h2>
<p>7 道单公司题各取 5 块，3 道全景题各取 10 块。对照三种检索方式，表格题按列计算，文本题由本机 Gemma 3 4B 据原文作答。逐条核对数值、单位和引用，共检查 30 份回答。</p>
<div class="grid"><div>
<div class="cap">混合检索覆盖的公司数</div>CHART
<div class="legend"><span><i></i>全库前十块</span><span><i></i>逐家查同一张表后</span></div>
</div><div>
<div class="cap">每种方式均回答 10 题</div>
<table><thead><tr><th>方式</th><td>正确</td><td>部分正确</td><td>错误</td></tr></thead><tbody>TABLE</tbody></table>
</div></div>
<p class="small">三组共用表格计算和小节筛选规则。右表反映整个系统的表现。答案有漏项、错引或单位混用，均记为部分正确。</p>
</section>
<section>
<h2><em>02</em>金额可复核，日期和计算过程仍需细看</h2>
<div class="case"><label>单位换算</label><div>中芯国际第 8 页的营业收入为 67,323,192 千元，换算后为 <strong>673.23192 亿元</strong>，规模居首。营收增速第一的是寒武纪，第 9 页披露同比增长 <strong>453.21%</strong>。</div></div>
<div class="case warn"><label>相似日期</label><div>兆易创新第 109 页写明公司于 2016 年 8 月 18 日上市。混合检索找到了这页，模型却选了激励股份上市流通日。按题目指定的“公司概况”筛选后答对。向量检索前五块漏掉了该页，仍答错。</div></div>
<div class="case warn"><label>增速差值</label><div>芯原股份第 41 页列出量产和芯片设计收入增速 73.98% 和 20.94%。混合模式算出差值 <strong>53.04 个百分点</strong>，解释中却又写成“多增长 53.04%”，因此只算部分正确。</div></div>
</section>
<div class="call"><b>结论　需要逐页核验、随年报更新的事实，适合建库检索。</b>保留原表、单位和页码，能复查每个数字。全景题先检查公司是否齐全，再计算排名。微调可另用于练习答复口径，本次没有训练模型。样本仅含十家公司和十道题，结果不宜外推。</div>
</div>
<footer><span>来源　巨潮资讯 · 10 家上市公司 2025 年年度报告全文　｜　题目、证据块及原始输出见仓库“评测”目录</span><b>01 / 01</b></footer>
</main></html>""".replace('CHART',chart).replace('TABLE',table)
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
        page=browser.new_page()
        page.set_content(html)
        page.emulate_media(media='print')
        gap=page.evaluate("document.querySelector('footer').getBoundingClientRect().top-document.querySelector('#contents').getBoundingClientRect().bottom")
        print('foot gap',gap)
        path=OUT/'一页结论.pdf'
        page.pdf(path=path,prefer_css_page_size=True,print_background=True,tagged=True)
        browser.close()
    with fitz.open(path) as doc:
        print(len(doc),len(doc[0].get_text()))
        assert len(doc)==1 and '53.04' in doc[0].get_text() and gap>=8
if __name__=='__main__':build()
