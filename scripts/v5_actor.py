"""Read one sealed fictional observation or submit a human/model-authored response."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.v5_trials import actor
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split');p.add_argument('arm');p.add_argument('batch',type=int)
    p.add_argument('op',choices=('read','submit'));p.add_argument('answer',nargs='?')
    args=p.parse_args()
    print(json.dumps(actor(args.split,args.arm,args.batch,args.op,args.answer),ensure_ascii=False,separators=(',',':')))
