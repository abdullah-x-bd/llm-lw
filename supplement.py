import json, hashlib, pathlib, urllib.request, subprocess
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from datetime import datetime, timezone
ROOT=pathlib.Path(__file__).parent
OUT=ROOT/'supplement'
OUT.mkdir(exist_ok=True)
class Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr': self.row=[]
        if tag in ('td','th') and self.row is not None: self.cell=[]
        if tag=='br' and self.cell is not None: self.cell.append(' ')
    def handle_data(self,data):
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None and self.row is not None:
            self.row.append(' '.join(''.join(self.cell).split())); self.cell=None
        if tag=='tr' and self.row is not None:
            if self.row: self.rows.append(self.row)
            self.row=None; self.cell=None
def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def acquire(item):
    id,kind,url=item
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'CorpusResearch/0.4'})
        with urllib.request.urlopen(req,timeout=45) as r: raw=r.read(30_000_001)
        if not raw or len(raw)>30_000_000: raise ValueError('Bad length')
        sha=hashlib.sha256(raw).hexdigest()
        path=OUT/id/sha; path.mkdir(parents=True,exist_ok=True)
        if kind=='pdf':
            if not raw.startswith(b'%PDF-'): raise ValueError('Not a PDF')
            p=path/'source.pdf'; p.write_bytes(raw)
            pages=subprocess.run(['pdftotext','-layout',str(p),'-'],capture_output=True,check=True).stdout.decode('utf-8',errors='replace').split('\f')
            pages=[dict(page=i,text=t) for i,t in enumerate(pages,1) if t.strip()]
            if not pages: raise ValueError('Empty text')
            dump(path/'pages.json',pages); count=len(pages)
        else:
            p=path/'source.html'; p.write_bytes(raw); parser=Rows(); parser.feed(raw.decode('utf-8',errors='replace'))
            if len(parser.rows)<100: raise ValueError('Unexpected table layout')
            dump(path/'rows.json',[dict(row=i,cells=row) for i,row in enumerate(parser.rows,1)]); count=len(parser.rows)
        result=dict(id=id,kind=kind,url=url,sha256=sha,count=count,status='downloaded_unverified',retrieved_at=datetime.now(timezone.utc).isoformat())
        dump(path/'metadata.json',result); return result
    except Exception as e: return dict(id=id,url=url,status='failed',error=str(e))
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(acquire,json.loads((ROOT/'data/supplement.json').read_text())))
    dump(OUT/'report.json',results); print(json.dumps(results,indent=2)); raise SystemExit(int(any(r['status']=='failed' for r in results)))
