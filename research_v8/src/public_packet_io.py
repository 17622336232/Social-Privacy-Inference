"""Lossless readable columnar display for large real public input packets.

No source filtering or semantic summarization. Repeated long literal strings have
an explicit dictionary; every row reconstructs its exact assigned JSON source.
Predictors in every real arm use the same reader. Counts are display characters,
not provider token usage. The canonical raw archive remains separately preserved.
"""
from pathlib import Path
from collections import Counter
import argparse,hashlib,json
MARK='literal_string_ref'
def dumps(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def strings(x):
    if isinstance(x,str):yield x
    elif isinstance(x,list):
        for v in x:yield from strings(v)
    elif isinstance(x,dict):
        assert MARK not in x
        for v in x.values():yield from strings(v)
def display(d):
    freq=Counter(strings(d));vals=sorted(s for s,n in freq.items() if n>=5 and len(s)>=30);refs={s:i+1 for i,s in enumerate(vals)}
    def enc(x):
        if isinstance(x,str) and x in refs:return {MARK:refs[x]}
        if isinstance(x,list):return [enc(v) for v in x]
        if isinstance(x,dict):return {k:enc(v) for k,v in x.items()}
        return x
    def dec(x):
        if isinstance(x,dict) and set(x)=={MARK}:return vals[x[MARK]-1]
        if isinstance(x,list):return [dec(v) for v in x]
        if isinstance(x,dict):return {k:dec(v) for k,v in x.items()}
        return x
    lines=[dumps({'display_guide':'Lossless columnar rows. literal_string_ref refers to the exact dictionary string. For each source row, schema.fixed plus zipped schema.columns and row.values reconstruct the original complete source. Actor rows follow the stated columns. No records summarized or removed.'})]
    for i,s in enumerate(vals,1):lines.append(dumps({'literal_string_definition':i,'value':s}))
    lines.append(dumps({k:enc(v) for k,v in d.items() if k!='worlds'}))
    for w in d['worlds']:
        lines.append(dumps({'world_header':enc({k:v for k,v in w.items() if k not in {'actors','sources'}})}))
        actor_columns=sorted({k for a in w['actors'] for k in a});assert all(set(a)==set(actor_columns) for a in w['actors'])
        lines.append(dumps({'actor_columns':actor_columns}))
        for a in w['actors']:lines.append(dumps({'actor_row':[enc(a[k]) for k in actor_columns]}))
        fixed_keys={'kind','host_id','provenance_category','media_status','thread_root_is_verified_parent','reply_to_author_id_basis'}
        schemas=[];lookup={};rows=[]
        preferred=['id','author_id','post_id','date','text','media_description','observations','observed_thread_root_id','reply_to_author_id','archive_index']
        for s in w['sources']:
            fixed={k:s[k] for k in sorted(fixed_keys&set(s))};variable=set(s)-set(fixed);columns=[k for k in preferred if k in variable]+sorted(variable-set(preferred))
            sig=dumps([columns,fixed])
            if sig not in lookup:lookup[sig]=len(schemas);schemas.append({'columns':columns,'fixed':fixed})
            idx=lookup[sig];values=[enc(s[k]) for k in columns]
            restored={**fixed,**dict(zip(columns,dec(values)))};assert restored==s
            rows.append({'source_row':[idx,*values]})
        for i,schema in enumerate(schemas):lines.append(dumps({'source_schema':i,**enc(schema)}))
        lines.extend(dumps(r) for r in rows)
    return lines
def chunks(path,maxchars):
    document=json.loads(path.read_text())
    if 'world' in document:
        document={**{k:v for k,v in document.items() if k!='world'},'worlds':[document['world']]}
    lines=display(document);out=[];cur=[];n=0
    for line in lines:
        if cur and n+len(line)+1>maxchars:out.append('\n'.join(cur));cur=[];n=0
        cur.append(line);n+=len(line)+1
    if cur:out.append('\n'.join(cur))
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['info','chunk']);p.add_argument('--input',required=True);p.add_argument('--index',type=int);p.add_argument('--maxchars',type=int,default=10000);a=p.parse_args();path=Path(a.input);cs=chunks(path,a.maxchars)
    if a.action=='info':print(dumps({'input_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'chunks':len(cs),'display_characters':sum(map(len,cs)),'chunk_characters':[len(c) for c in cs],'validation':'Every complete source reconstructs exactly; no source, content field or assigned value omitted.'}))
    else:assert a.index and 1<=a.index<=len(cs);print(cs[a.index-1])
if __name__=='__main__':main()
