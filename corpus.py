"""Collect public source snapshots; all extracted records require review."""
import datetime, hashlib, json, pathlib, subprocess, urllib.request
ROOT = pathlib.Path(__file__).parent
OUT = ROOT / 'corpus'
OUT.mkdir(exist_ok=True)
def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
def ingest(item):
    req = urllib.request.Request(item['url'], headers={'User-Agent': 'CorpusResearch/0.2'})
    with urllib.request.urlopen(req, timeout=60) as response:
        raw = response.read(50_000_001)
    if not raw or len(raw) > 50_000_000:
        raise ValueError('Invalid download size')
    sha = hashlib.sha256(raw).hexdigest()
    folder = OUT / item['id'] / sha
    folder.mkdir(parents=True, exist_ok=True)
    meta = dict(item, sha256=sha, bytes=len(raw), retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(), review_status='unverified')
    if item['kind'] == 'pdf':
        if not raw.startswith(b'%PDF-'):
            raise ValueError('Expected PDF')
        path = folder / 'source.pdf'
        path.write_bytes(raw)
        pages = subprocess.run(['pdftotext','-layout',str(path),'-'], check=True,capture_output=True).stdout.decode('utf-8',errors='replace').split('\f')
        if pages[-1] == '':
            pages.pop()
        if not any(p.strip() for p in pages):
            raise ValueError('No text extracted')
        dump(folder/'pages.json',[dict(page=i,text=p,source_sha256=sha,review_status='unverified') for i,p in enumerate(pages,1)])
        meta['page_count']=len(pages)
    else:
        obj=json.loads(raw)
        articles=obj['articles']
        keys=[str(a['article_number']) for a in articles]
        if len(keys)!=len(set(keys)) or len(keys)!=item['expected_articles'] or any(not isinstance(a.get('text'),str) for a in articles):
            raise ValueError('Article validation failed')
        (folder/'source.json').write_bytes(raw)
        dump(folder/'articles.json',[dict(a,source_sha256=sha,review_status='unverified') for a in articles])
        for key in ('schedules','appendices','preamble'):
            if key in obj:
                dump(folder/(key+'.json'),obj[key])
        meta['article_count']=len(articles)
    dump(folder/'metadata.json',meta)
    return meta
if __name__=='__main__':
    results=[]
    for item in json.loads((ROOT/'data/sources.json').read_text()):
        try:
            results.append(dict(id=item['id'],status='downloaded_unverified',metadata=ingest(item)))
        except Exception as exc:
            results.append(dict(id=item['id'],status='failed',error=str(exc)))
    dump(OUT/'report.json',results)
    print(json.dumps(results,indent=2))
    raise SystemExit(int(any(r['status']=='failed' for r in results)))
