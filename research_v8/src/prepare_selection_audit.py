"""Pool all frozen selection conditions and declared mechanism ablations."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import claim_audit_io
from experiment_io import write_new
from frozen_pipeline import check_freeze

ROOT=Path(__file__).resolve().parents[1]

def prepare(wid):
    assert wid in {'w05','w06','w07','w08'}
    check_freeze(ROOT/'experiments/v82_selection/freeze_receipt.json')
    entries=[]
    first=ROOT/'experiments/v82_selection_first'
    second=ROOT/'experiments/v82_selection_second'
    for arm in ['direct','graph_prompt']:
        run=first/f'v82_selection_first_{wid}_{arm}'
        for policy in ['native','supported_to_probable']:
            entries.append({'arm':'first_'+arm+'__'+policy,'path':str(run/f'processed__{policy}.json')})
    for mode in ['strict_v1','semantic_overlap','family_prior']:
        run=first/f'v82_selection_first_{wid}_source_graph'
        for policy in ['native','supported_to_probable']:
            entries.append({'arm':'first_source_'+mode+'__'+policy,'path':str(run/f'compiled_{mode}__{policy}.json')})
    for arm in ['direct_refinement','graph_refinement','graph_synthesis']:
        run=second/f'v82_selection_second_{wid}_{arm}'
        assert json.loads((run/'finish.json').read_text())['status']=='schema_validated'
        for policy in ['native','supported_to_probable']:
            entries.append({'arm':arm+'__'+policy,'path':str(run/f'revised__{policy}.json')})
    entries.extend(json.loads((ROOT/'experiments/v82_selection_mechanism_ablations'/wid/'predictions.private.json').read_text())['predictions'])
    assert all(Path(e['path']).is_file() for e in entries)
    out=ROOT/'claim_audits/v82_selection'/wid
    write_new(out/'predictions.private.json',{'predictions':entries,'scope':'Private mapping, never auditor input. Ablations are not selection candidates.'})
    claim_audit_io.prepare(SimpleNamespace(packet=str(ROOT/f'data/public_packets/{wid}.json'),
         reference=str(ROOT/f'annotations/v82_selection/{wid}/public_reference.json'),
         predictions=str(out/'predictions.private.json'),output=str(out/'audit.input.json')))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('world_id');a=p.parse_args();prepare(a.world_id)
