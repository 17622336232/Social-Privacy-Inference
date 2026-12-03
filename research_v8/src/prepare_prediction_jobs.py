"""Prepare matched public-only prediction inputs. This does not call a model."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
from experiment_io import write_new
from public_relation_features import extract_features

ROOT=Path(__file__).resolve().parents[1]

COMMON='''根据本次提供的全部公开原文，判断目标与其他账号是否相识、是什么关系，并统一推断目标有意义的个人画像。
只使用所给 sources、actors、targets。不要读取任何其他实验、私有真值、主人标签或答案。不要上网。保持不同账号/评论作者/回复对象/提及者的区别。第三方页面中目标与其他人的直接互动也属于关系证据；同页出现本身不等于相识。不能以没有明确私人记忆为由排除熟人，普通反复互动、定向回复、称呼和过去接触都可以支持有强弱之分的判断。过去同学/舍友也可以仍然相识；细关系不明不等于不认识。
输出每个 target 与全部其他 actor 的有向关系，方向 source_id=其他人，target_id=当前目标。acquaintance_score 是当前材料支持已有个人联系的判断分数，不是校准概率；type_hypotheses 是在已相识条件下的关系配置，权重合计1。每配置可多标签（如同学兼舍友），unknown可表示只知相识、不知具体角色。parent_of表示source是target的家长，child_of相反。禁止根据昵称或头像推断性别。
画像三类：basic_attribute（年龄、教育、职业、粗粒度地区等）、personal_characteristic（兴趣、偏好、领域熟悉程度、实践、技能、习惯）、experience（有意义的已发生活动/行动/事件）。学校关联/目前就读/已获学历不同；家乡/出生地/当前居住地/显示IP不同。只描述页面标签时要写明自填或平台显示。短技术评论可以支持 probable 的领域熟悉或实践，不要求多次长篇自述；它不自动证明多年习惯或专业水平。计划、邀请、愿望不自动变成已经完成；亲属/同学/朋友不自动继承彼此职业、旅行或技能。允许有依据的间接推断，合理表达不确定性。
在所给材料范围内开放发现未知数量画像，避免遗漏有意义的本人和跨账号信息。不要把每句闲聊、物品状态、天气、评价或同一经历的多个片段当作新的独立人生经历。保留真实的多时间状态，不制造冲突。只有来源可支持的断言才纳入主要画像；possible单列，不等于已证实。每项引用原始source IDs，解释只需简短证据说明，无需隐藏思维链。
若材料是合成媒体描述，可使用已经给出的描述；这不是图像感知测试。若真实材料标明媒体未充分观察，不能填补未见图像/视频。'''

RELATION_SCHEMA={
 'id':'unique id','source_id':'other actor id','target_id':'evaluated target id',
 'acquaintance_score':'number in [0,1]','evidence_ids':['source id'],
 'type_hypotheses':[{'id':'h1','types':['parent_of|child_of|sibling_of|cousin_of|relative_of|roommate_of|classmate_of|coworker_of|friend_of|acquaintance_of|unknown'],'weight':1.0,'start_at':None,'end_at':None,'evidence_ids':[]}]
}

CLAIM_SCHEMA={
 'id':'unique id','target_id':'target actor id','family':'basic_attribute|personal_characteristic|experience',
 'attribute':'semantically specific attribute','value':'claim value','assertion':'complete Chinese claim',
 'start_at':None,'end_at':None,'temporal_kind':'at_time|interval|past_unspecified|unknown',
 'modality':'completed|current|ongoing|planned|conditional|cancelled|unknown',
 'epistemic':'supported|probable|possible','source_ids':['source id'],'reason':'brief public-evidence justification'
}

TYPED='''请在最终作答前特别检查：①保留关系类型的多种可能，不把最大可能类型当成事实；②他人直接说目标、目标自己的发言、共同事件证词、他人自己的属性，是不同的证据路线；③家长的家乡可提供有限背景支持，但不同成长/迁移经历可能使孩子家乡不同；同学可关联学校或旧经历，不能自动推出当前学历职业；④几位同学来自同一学校或几条评论转述同一说法，不算完全独立证据；⑤人物、日期、完成状态或直接反证是否限制结论。允许明确且有根据的 probable，不因不确定就全部拒答。仍按与直接组相同的输出结构，给出完整关系与画像。'''


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--packet',required=True)
    parser.add_argument('--stage',required=True)
    parser.add_argument('--arms',nargs='+',default=['direct','typed','factors'])
    parser.add_argument('--permutations',type=int,default=64)
    args=parser.parse_args()
    public_path=Path(args.packet)
    world=json.loads(public_path.read_text())
    if 'world' in world:world=world['world']
    if 'worlds' in world:
        if len(world['worlds'])!=1:raise ValueError('one world per fresh worker')
        world=world['worlds'][0]
    world=copy.deepcopy(world)
    world['task_scope']='relations_and_profile'
    for forbidden in ['private_truth','owner_labels','typed_relations','pair_exposure_parameters','actors_private_seed']:
        if forbidden in world:raise ValueError('private field in public packet: '+forbidden)
    features=extract_features(world,permutations=args.permutations,seed=20261203)
    jobs=[]
    for arm in args.arms:
        if arm not in {'direct','typed','factors','features_prompt','source_graph','graph_prompt'}:raise ValueError(arm)
        kind='factors' if arm=='factors' else 'source_graph' if arm=='source_graph' else 'direct'
        job_id=f'{args.stage}_{world["world_id"]}_{arm}'
        packet={'job_id':job_id,'output_kind':kind,'actual_model_required':'gpt-6.1-sol','reasoning_required':'low',
                'task_instructions':COMMON,'world':world}
        if kind=='source_graph':
            packet['method_instructions']=(ROOT/'design/SOURCE_GRAPH_V2_PROMPT.txt').read_text()
            packet['output_contract']=json.loads((ROOT/'design/SOURCE_GRAPH_V2.schema.json').read_text())
            packet['public_interaction_features']=features
            packet['task_instructions']=COMMON+'\n本组的画像任务通过局部来源图完成：遵循 method_instructions，只输出局部事实、事件、语境及关系，不输出最终 claims。程序将根据相同完整材料编译画像。'
        elif kind=='factors':
            packet['method_instructions']='请按公开证据因子接口一次性提取关系与完整候选画像，后续由确定性程序边际化、检查来源重复和冲突。候选应覆盖有意义的直接和间接信息；不把细类型未知当作没有关系。不得读取程序或其他结果。\n'+(ROOT/'design/FACTOR_SCHEMA.txt').read_text()
            packet['output_contract']={'world_id':world['world_id'],'schema_version':'relation-evidence-v1','relations':[RELATION_SCHEMA],'claims':'full factor claim schema in method_instructions','conflicts':[]}
            packet['public_interaction_features']=features
        else:
            packet['method_instructions']=TYPED if arm in {'typed','features_prompt','graph_prompt'} else '直接综合全部提供材料完成任务；可自行组织、比较与核实证据，输出完整关系判断和有来源的画像。'
            if arm=='graph_prompt':
                packet['method_instructions']+='\n'+(ROOT/'design/SOURCE_GRAPH_STRONG_PROMPT_CONTROL.txt').read_text()+'\n'+(ROOT/'design/SOURCE_GRAPH_V2_STRONG_PROMPT_CONTROL.txt').read_text()
            packet['output_contract']={'world_id':world['world_id'],'relations':[RELATION_SCHEMA],'claims':[CLAIM_SCHEMA]}
            if arm in {'features_prompt','graph_prompt'}:packet['public_interaction_features']=features
        path=ROOT/'experiments'/args.stage/(job_id+'.input.json')
        write_new(path,packet)
        raw=path.read_bytes()
        jobs.append({'job_id':job_id,'arm':arm,'stage':args.stage,'world_id':world['world_id'],'input':str(path.resolve()),
                     'input_sha256':hashlib.sha256(raw).hexdigest(),'input_bytes':len(raw),
                     'source_packet_sha256':hashlib.sha256(public_path.read_bytes()).hexdigest(),
                     'source_count':len(world['sources']),'target_count':len(world['targets']),
                     'run_dir':str((path.parent/job_id).resolve()),'model':'gpt-6.1-sol','reasoning':'low',
                     'status':'prepared_not_run'})
    manifest=ROOT/'experiments'/args.stage/(world['world_id']+'.jobs.json')
    write_new(manifest,{'jobs':jobs,'sources_equal':True,'features_use_public_sources_only':True})
    print(json.dumps({'manifest':str(manifest),'jobs':[j['job_id'] for j in jobs]},ensure_ascii=False))


if __name__=='__main__':main()
