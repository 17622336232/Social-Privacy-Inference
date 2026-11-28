"""Split a frozen judge packet by group for isolated readers and reassemble it."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v4_score import seal_packet, validate_votes
from src.study_io import load, save

def advance(packet):
    packet = Path(packet)
    original = load(packet)
    if 'claims' not in packet.parent.name:
        raise ValueError('expected an atomic-claims judge packet')
    directory = packet.parent / 'shards' / packet.stem
    answers = []
    pending = []
    for case in original['cases']:
        sub = directory / (case['group'] + '.json')
        seal_packet(sub, dict(instructions=original['instructions'], cases=[case]))
        out = sub.with_suffix('.out.json')
        if not out.exists():
            pending.append(str(sub))
            continue
        response = load(out)['groups']
        if len(response) != 1 or response[0]['group'] != case['group']:
            raise ValueError('response to wrong case')
        validate_votes([case], [{case['group']:response[0]}])
        answers.extend(response)
    if not pending:
        seal_packet(packet.with_suffix('.out.json'), dict(groups=answers))
    return pending

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet')
    print(advance(parser.parse_args().packet))
