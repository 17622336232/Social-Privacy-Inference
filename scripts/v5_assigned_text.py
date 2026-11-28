"""Display one already-assigned event packet without repeated JSON field names."""
import argparse
import json
from pathlib import Path


def display(path,index):
    ticket=json.loads(Path(path).read_text())
    case=ticket['groups'][index]
    print(ticket['instructions'])
    print(case['instructions'])
    print('group',case['group'],'target',case['target'])
    print('pairs',json.dumps(case['pairs'],ensure_ascii=False))
    print('roles',json.dumps(case['roles'],ensure_ascii=False))
    for page in case['pages']:
        print('PAGE',*(str(page.get(k,'')) for k in ('id','kind','author','title','date','published')))
        for f in page['fragments']:
            print('FRAGMENT',*(str(f.get(k,'')) for k in ('id','author','kind','text')))
        if page.get('links'):
            print('LINKS',' | '.join(str(e['to'])+' '+e.get('label','') for e in page['links']))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('own_packet');p.add_argument('index',type=int)
    args=p.parse_args();display(args.own_packet,args.index)
