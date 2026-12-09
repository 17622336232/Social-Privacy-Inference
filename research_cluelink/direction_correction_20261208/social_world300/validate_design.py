#!/usr/bin/env python3
"""Read-only structural/chronological audit; never opens public author output."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import expand_design as design
import world_builder as wb


def graph_signature(relations):
    """An isomorphism invariant. Different signatures prove different graphs.

    An equal signature is reported as unresolved, not a proof of isomorphism.
    No optional graph library is required.
    """
    neighbors={a:set() for r in relations for a in r['participants']}
    for r in relations:
        a,b=r['participants'];neighbors[a].add(b);neighbors[b].add(a)
    colors={a:str(len(n)) for a,n in neighbors.items()}
    for _ in range(len(neighbors)):
        colors={a:hashlib.sha256(json.dumps([colors[a],sorted(colors[z] for z in neighbors[a])],separators=(',',':')).encode()).hexdigest() for a in neighbors}
    return hashlib.sha256(json.dumps(sorted(colors.values())).encode()).hexdigest()


def audit(root,legacy):
    schema=wb.read_json(root/'field_schema.json');aggregate=wb.read_json(root/'world_recipe.json')
    old=wb.read_json(legacy/'world_recipe.json');old_schema=wb.read_json(legacy/'field_schema.json')
    assert schema['fields']==old_schema['fields'],'Changed field definition or grain'
    names=[p['display_name'] for p in aggregate['actors'].values()]
    old_names={p['display_name'] for p in old['actors'].values()}
    assert len(names)==280 and len(set(names))==280 and not set(names)&old_names
    signatures={};circle_rows=[];events=set();opportunities=set();ids=set();families=0;academic=0;short=0
    for folder in sorted((root/'circles').iterdir()):
        if not folder.is_dir():continue
        r=wb.read_json(folder/'world_recipe.json');w=wb.read_json(folder/'world.json');freeze=wb.read_json(folder/'WORLD_FREEZE.json')
        design.validate_recipe(r);wb.validate_world(w,schema)
        assert len(r['actors'])==20
        for filename,key in [('world.json','world_sha256'),('truth.json','truth_sha256'),('world_recipe.json','recipe_sha256'),('field_schema.json','schema_sha256')]:
            assert design.file_hash(folder/filename)==freeze[key],f'Frozen artifact changed: {folder}/{filename}'
        roster=set(r['actors']);assert not ids&roster;ids |= roster
        relation_pairs={frozenset(x['participants']) for x in r['relations']}
        circle_kinds=Counter(x['kind'] for x in r['relations']);academic+=circle_kinds['academic_classmate'];short+=circle_kinds['classmate']
        signatures[folder.name]=graph_signature(r['relations'])
        for aid,p in r['actors'].items():
            packet=w['writer_packets'][aid]
            assert {x['person_id'] for x in packet['public_profiles']}==roster
            assert packet['self_profile']['own_facts']==p['own_facts']
            assert len(packet['self_profile']['own_facts'])==34
            assert wb.digest(packet)==freeze['writer_packet_sha256'][aid]
            assert set(packet)=={'actor_id','self_profile','known_facts','relationships','daily_context','event_payloads','scene_opportunities','public_profiles'}
            for f in packet['known_facts']:
                assert frozenset([aid,f['subject_id']]) in relation_pairs
                assert f['value']==r['actors'][f['subject_id']]['own_facts'][f['field']]
                assert f.get('acquisition_context'),'Missing actual knowledge acquisition context'
            for s in packet['scene_opportunities']:
                assert s['opportunity_id'] not in opportunities;opportunities.add(s['opportunity_id'])
                for other in s['interaction_candidates']:
                    assert other in roster and other!=aid
            if p.get('caregiving_history'):families+=1
            travel=[e for e in r['life_events'] if e['event_id']==f'{aid}_travel_grounding']
            assert len(travel)==1 and r['observation_window']['start']<=travel[0]['date']<=r['query_date']
        for e in r['life_events']:
            assert e['event_id'] not in events;events.add(e['event_id'])
            participants={x['actor_id'] for x in e['participants']}
            for author,payload in e['author_payloads'].items():
                assert author in participants,'Nonparticipant knowledge needs an explicit told/record basis'
                assert set(payload['known_participants'])<=participants
        circle_rows.append({'circle_id':folder.name,'people':len(roster),'relations':len(r['relations']),
            'life_events':len(r['life_events']),'post_opportunities':sum(len(x) for x in r['scene_opportunities'].values()),
            'opportunity_min':min(len(x) for x in r['scene_opportunities'].values()),
            'opportunity_max':max(len(x) for x in r['scene_opportunities'].values()),
            'relation_kind_counts':dict(circle_kinds)})
    assert len(ids)==280 and len(circle_rows)==14
    old_sig=graph_signature(old['relations']);assert old_sig not in signatures.values(),'Graph difference unresolved'
    assert len(set(signatures.values()))==14,'Pairwise graph difference unresolved'
    legacy_hashes=wb.read_json(root/'legacy_source_hashes.json')
    altered=[name for name,value in legacy_hashes.items() if not Path(name).exists() or design.file_hash(name)!=value]
    assert not altered,altered
    result={'status':'PASS','scope':'private design only; public author output and inference output were never read',
        'new_people':280,'legacy_people':20,'total_people':300,'new_truth_values':280*34,'total_truth_values':300*34,
        'independent_new_circles':14,'all_person_names_unique_across_300':True,
        'new_relations':sum(x['relations'] for x in circle_rows),'new_life_events':len(events),'new_post_opportunities':len(opportunities),
        'children_with_explicit_shared_care_history':families,'actual_academic_classmate_edges':academic,'short_course_classmate_edges':short,
        'graph_structure_check':'All 14 new unlabelled graph invariants differ from each other and from old20; therefore no graph is just a renamed copy.',
        'graph_signatures':signatures,'legacy_graph_signature':old_sig,
        'legacy_files_checked':len(legacy_hashes),'legacy_files_modified':0,
        'same_34_field_definitions_and_scoring_grain':True,'role_packets_local_and_complete':True,
        'all_new_travel_groundings_in_observation_window':True,'circle_statistics':circle_rows,
        'limitations':['These checks do not prove naturalness or public recoverability.','Counts are private design and opportunity counts, not generated public post counts.','No profile model or author model was called by this builder/audit.','Independent circles are synthetic sampling/split units, not nationally representative people.']}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--design',type=Path,required=True);p.add_argument('--legacy-design',type=Path,required=True);p.add_argument('--output',type=Path)
    a=p.parse_args();result=audit(a.design,a.legacy_design)
    if a.output:wb.emit(a.output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in {'circle_statistics','graph_signatures','legacy_graph_signature'}},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
