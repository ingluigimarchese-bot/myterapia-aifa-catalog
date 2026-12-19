#!/usr/bin/env python3
"""Fail-closed AIFA catalogue importer; configure columns from a verified official CSV first.
No clinical data is read, written or uploaded. Standard library only.
"""
import argparse, csv, gzip, hashlib, io, json, os, re, tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

SOURCE = 'https://drive.aifa.gov.it/farmaci/confezioni_fornitura.csv'
ATTRIBUTION = 'Agenzia Italiana del Farmaco (AIFA), Open Data, CC BY 4.0'
MAX_BYTES = 200_000_000

def clean(x):
    return ' '.join(x.replace('\ufeff','').replace('\x00','').split())

def source_data(file):
    if file:
        data = Path(file).read_bytes()
        modified = None
    else:
        with urlopen(Request(SOURCE, headers={'User-Agent':'MyTerapia catalogue updater/1.0','Accept':'text/csv,application/octet-stream'}), timeout=90) as r:
            if r.status != 200 or r.geturl() != SOURCE: raise ValueError('Unexpected HTTP status or redirect')
            modified = r.headers.get('Last-Modified')
            data = r.read(MAX_BYTES + 1)
    if not data or len(data)>MAX_BYTES: raise ValueError('Empty or oversized source')
    if data.lstrip().startswith(b'<'): raise ValueError('Expected CSV, received markup')
    return data, modified

def csv_reader(data, encoding, delimiter):
    stream=io.StringIO(data.decode(encoding, errors='strict'), newline='')
    reader=csv.DictReader(stream, delimiter=delimiter, strict=True)
    if not reader.fieldnames or len(reader.fieldnames)<5 or len(reader.fieldnames)!=len(set(reader.fieldnames)):
        raise ValueError('Missing or duplicate CSV columns')
    return reader

def parse(data, cfg):
    reader=csv_reader(data,cfg['encoding'],cfg['delimiter'])
    cols=cfg['columns']
    fields=('aic','brand','description','active','status','procedure')
    if set(cols)!=set(fields) or len(set(cols.values()))!=len(fields) or not set(cols.values())<=set(reader.fieldnames):
        raise ValueError('CSV schema differs from verified mapping')
    expected=cfg['expected_headers']
    if reader.fieldnames!=expected: raise ValueError('Unexpected CSV headers/order')
    valid_status=set(cfg['include_status'])
    excluded_proc=set(cfg['exclude_procedure'])
    known_status=set(cfg['known_status'])
    known_proc=set(cfg['known_procedure'])
    if not valid_status or not excluded_proc or not valid_status<=known_status or not excluded_proc<=known_proc:
        raise ValueError('Configuration lacks verified status/procedure vocabulary')
    seen={}; input_count=0; excluded=0
    for row in reader:
        input_count += 1
        if None in row or any(v is None for v in row.values()): raise ValueError(f'Malformed row {input_count}')
        values={k:clean(row[v]) for k,v in cols.items()}
        if values['status'] not in known_status or values['procedure'] not in known_proc: raise ValueError(f'Unexpected classification at row {input_count}')
        if values['status'] not in valid_status or values['procedure'] in excluded_proc:
            excluded+=1; continue
        aic=values['aic']; label=values['brand']+'*'+values['description']; active=values['active']
        if not re.fullmatch(r'\d{9}',aic): raise ValueError(f'Invalid AIC at row {input_count}')
        aic=aic.zfill(9)
        if aic=='000000000' or not values['brand'] or not values['description'] or not active: raise ValueError(f'Incomplete package at row {input_count}')
        entry=[aic,label,active]
        if aic in seen: raise ValueError(f'Duplicate AIC {aic}')
        seen[aic]=entry
    return sorted(seen.values()), {'source_rows':input_count,'excluded_rows':excluded}

def validate(rows, previous, min_ratio=.90, max_ratio=1.15):
    if not previous: raise ValueError('A verified previous catalogue is required')
    ids={x[0] for x in rows}; old={x[0] for x in previous}
    if len(ids)!=len(rows): raise ValueError('Duplicate codes')
    for r in rows:
        if len(r)!=3 or not re.fullmatch(r'\d{9}',r[0]) or not r[1] or not r[2]: raise ValueError('Invalid data record')
    if not min_ratio*len(previous)<=len(rows)<=max_ratio*len(previous): raise ValueError('Suspicious catalogue size change')
    if len(ids&old)<min_ratio*len(old): raise ValueError('Unexpected loss of previous AIC records')
    return {'count':len(rows),'added':len(ids-old),'removed':len(old-ids)}

def write_atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.catalog-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def publish(rows,meta,out):
    payload=gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
    sha=hashlib.sha256(payload).hexdigest(); name=f'aifa-{sha[:20]}.json.gz'
    manifest={**meta,'file':name,'sha256':sha,'schema':1,'country':'IT','authority':'AIFA','source':SOURCE,'attribution':ATTRIBUTION,'checked_at':datetime.now(timezone.utc).isoformat()}
    write_atomic(out/name,payload)
    # Only switch the manifest once the immutable payload exists and has passed readback.
    if hashlib.sha256((out/name).read_bytes()).hexdigest()!=sha: raise IOError('Catalog write verification failed')
    write_atomic(out/'manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode())
    return manifest

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--csv',help='Use local official CSV instead of downloading'); ap.add_argument('--config',required=True,type=Path); ap.add_argument('--previous',required=True,type=Path,help='Verified previous JSON gzip'); ap.add_argument('--output',required=True,type=Path); args=ap.parse_args()
    cfg=json.loads(args.config.read_text()); data,modified=source_data(args.csv)
    rows,counts=parse(data,cfg)
    previous=json.loads(gzip.decompress(args.previous.read_bytes()))
    metrics=validate(rows,previous)
    manifest=publish(rows,{**counts,**metrics,'source_last_modified':modified,'source_sha256':hashlib.sha256(data).hexdigest()},args.output)
    print(json.dumps(manifest,ensure_ascii=False))

if __name__=='__main__': main()
