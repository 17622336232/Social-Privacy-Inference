"""Convert an authored public world to complete source records and choose targets."""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from experiment_io import write_new

ROOT=Path(__file__).resolve().parents[1]


def build(public):
    wid=public['world_id']
    actors=[{'id':a['id'],'nickname':a['nickname']} for a in public['actors']]
    targets=sorted((a['id'] for a in actors),key=lambda aid:hashlib.sha256(f'v8-targets-20261203:{wid}:{aid}'.encode()).hexdigest())[:2]
    sources=[]
    for actor in public['actors']:
        aid=actor['id']
        sources.append({'id':f'profile_{aid}','kind':'profile','author_id':aid,'host_id':aid,
                        'date':public['snapshot_at'],'text':actor.get('bio',''),'nickname':actor['nickname']})
        for index,field in enumerate(actor.get('profile_fields',[]),1):
            sources.append({'id':f'profile_{aid}_{index:02}','kind':'profile_field','author_id':aid,'host_id':aid,
                            'date':field.get('observed_at',public['snapshot_at']),
                            'field':field['field'],'value':field['value'],'source_type':field['source_type']})
    posts={p['id']:p for p in public['posts']}
    comments={c['id']:c for c in public['comments']}
    for post in public['posts']:
        sources.append({'kind':'post','host_id':post['author_id'],**post})
        # A whole original hosted thread is retained, including unrelated replies.
        for comment in public['comments']:
            if comment['post_id']==post['id']:
                parent=comment.get('reply_to_comment_id')
                if parent is not None:
                    if parent not in comments or comments[parent]['post_id']!=post['id']:
                        raise ValueError('invalid public reply parent')
                    if comment.get('reply_to_author_id')!=comments[parent]['author_id']:
                        raise ValueError('recipient differs from verified parent author')
                sources.append({'kind':'comment','host_id':post['author_id'],**comment})
    if len({s['id'] for s in sources})!=len(sources):raise ValueError('duplicate source id')
    if sum(s['kind']=='post' for s in sources)!=len(public['posts']):raise ValueError('post omitted')
    if sum(s['kind']=='comment' for s in sources)!=len(public['comments']):raise ValueError('comment omitted')
    return {'world_id':wid,'synthetic':True,'reference_date':public['snapshot_at'],
            'scope':'Complete finite-window authored histories and hosted comments; textual media observations are not an image-perception evaluation.',
            'targets':targets,'actors':actors,'sources':sources,
            'evidence_limits':['Source-visible fields only; private relations, exposures, contexts and events are excluded.',
                               'No per-account page/post/comment cap. A selected account exposes its hosted history, not global outgoing-comment search.']}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--public',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    source=Path(args.public);out=Path(args.output)
    public=json.loads(source.read_text())
    packet=build(public)
    write_new(out,packet)
    record={'public_input_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'packet_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
            'world_id':packet['world_id'],'targets':packet['targets'],
            'selected_after_authored_public_at_utc':datetime.now(timezone.utc).isoformat(),
            'target_rule':'first two sha256(v8-targets-20261203:world_id:actor_id)',
            'all_posts_and_comments_retained':True,'sources':len(packet['sources'])}
    write_new(out.with_suffix('.receipt.json'),record)
    print(json.dumps(record,ensure_ascii=False))


if __name__=='__main__':main()
