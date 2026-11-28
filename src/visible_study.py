"""Views made exclusively from visible synthetic records. No evaluator imports."""
from pathlib import Path
from .study_io import load,rows,digest

class Visible:
    def __init__(self, snapshot):
        self.path=Path(snapshot)
        self.target=load(self.path/'entry.json')['target']
        self.people={a['id']:a['nickname'] for a in rows(self.path/'accounts.jsonl')}
        self.pages={p['id']:p for p in rows(self.path/'pages.jsonl')}
        self.fragments={f['id']:f for p in self.pages.values() for f in p['fragments']}
    def compact(self,f):
        return dict(id=f['id'],speaker=f['author'],name=self.people[f['author']],posted=f['published'],
                    mentions=f['mentions'],post=f['post'],parent=f['parent_comment'],to=f['reply_to'],text=f['text'])
    def static(self,view):
        fs=list(self.fragments.values())
        if view=='self': fs=[f for f in fs if f['author']==self.target]
        if view not in ('self','qa'):raise ValueError(view)
        return {'target':{'id':self.target,'name':self.people[self.target]},'fragments':[self.compact(f) for f in sorted(fs,key=lambda f:f['id'])]}
    def page(self,p):
        return {'id':p['id'],'kind':p['kind'],'owner':p['owner'],'title':p['title'],
                'fragments':[self.compact(f) for f in p['fragments']],'new_links':p['actions']}
