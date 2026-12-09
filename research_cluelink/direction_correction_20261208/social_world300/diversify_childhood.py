#!/usr/bin/env python3
"""Prospective, date-preserving childhood episode revision for c05--c14.

Uses existing v4 projection code. Never reads predictions, scores or questions,
never writes public language, and refuses circles with an author dispatch.
The small episode catalog is a research construction prior, not a population
model or a naturalness score. Actor objects and every historical date are fixed.
"""
from __future__ import annotations
import argparse
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timezone
import json
from pathlib import Path
import shutil

import diversify_scenes as v4
import expand_design as v2
import generator
import world_builder as wb

CIRCLES=tuple(f'c{i:02d}' for i in range(5,15))

# Each card is an actual small episode: action, object/process, and consequence.
# They supply private world material, not words for a public post. Analog objects
# work across the saved 1960--2016 dates; no internet, smartphone, invented family
# member, purchase amount or new family resource level is supplied.
FACILITY={
 '公共图书馆':[
  ('借书登记','借阅时漏看了归还日期，回到借阅台重新问清，并把日期记在一张已有纸条上','把纸条夹进所借的书，离开前又核对了一次'),
  ('归还核对','归还一本借过的书时不确定应交到哪边，先观察办理顺序，再把书交到指定位置','等工作人员核对完，才收好自己带来的袋子'),
  ('找书方法','想找一本记得内容却不记得书名的书，按主题翻看书架，没有找到原来的那本','最后只读了另一本中的一小段，没有把它当成已经找到'),
  ('阅读让位','坐着看书时有人需要经过，先把脚边的袋子挪进座位下面，再接着看','离开前把袋子取出，确认没有夹在椅脚里'),
  ('插图对照','看到书中一幅器物图，试着在废纸背面画出自己看懂的一部分','发现有一处画不通，回去再看原图后才收笔'),
  ('书签归位','看见一本书里夹着不属于自己的纸片，没有带走，而是交给管理处','自己的阅读位置另用已有纸条记住'),
  ('朗读尝试','对书中一小段文字先默读，遇到不认识的字便停下记住位置','当天只把认得的部分看完，那个字留着以后再问'),
  ('封皮误认','把一本封皮相近的书误认成先前那本，打开后才发现内容不同','重新放好误拿的书，记住应该看书名而不只看颜色'),
 ],
 '文化站':[
  ('布置座位','站里一项普通活动开始前，需要给出入留通道，自己把一只空凳挪到旁边','活动结束后照原先位置把空凳放回'),
  ('抄下时间','看到一张活动告示，最先只记住了日期，随后返回把具体开始时间补记下来','把两项写到同一张纸上，避免以后只记一半'),
  ('折纸示范','看一次公开的折纸示范，第一遍把两边折得不齐，展开后重新照步骤做','第二次仍有一道旧折痕，保留它而没有另找新纸'),
  ('节目等候','等一段节目开始时，自己猜测布置人员还要忙多久，结果比猜的晚','等候期间只看清了其中一项准备，不知道整场如何安排'),
  ('辨认字迹','告示上有一个字写得不太清楚，先照自己的猜测读，听旁人公开念出后改正','把改正的读法记住，没有因此认识那位陌生人的其他经历'),
  ('排练节奏','在一旁看公开排练，试着跟随一个简单节奏，却比实际拍子快了一点','停下来听了几遍再跟，后来才对上其中一小段'),
  ('找回借物','活动中临时借用的一支笔不在手边，回到刚才站过的位置才找到','将笔归还后确认自己的纸还在'),
  ('整理纸张','帮忙把活动后散放的纸按已用和空白分开，发现一张背面仍可以使用','把那张放回可继续使用的一摞，没有擅自拿走'),
 ],
 '集贸市场':[
  ('分清清单','带去的小纸条上两项名称写得挨在一起，先停下逐个读清，再找对应摊位','办完后在纸上划去已完成的那一项'),
  ('篮内摆放','装进篮里的东西有轻有重，自己先把轻的一包放到底部，发现容易压住','换过位置后把较轻的放上面，再提起检查'),
  ('辨认摊位','记得一个摊位的大概位置，却发现当天摊位次序有变化，重新看招牌和所售东西','确认是要找的摊位后才继续等候'),
  ('纸包打结','观察物品如何包好后，试着给自己带来的小包重新扎紧，第一次结打得太松','解开重扎一次，提起来试过才拿稳'),
  ('凑错说法','把要买物品的叫法说得含糊，对方拿出的并不是自己要找的那样','指清楚目标后重新说明，原来拿错的留在摊上'),
  ('排队次序','一旁两个队伍挨得近，自己一开始站错了地方，问清后退到正确队尾','这次等候较久，但没有把原来的位置算作自己应有的顺序'),
  ('摊边观察','看人把同类货物按大小分开，自己原以为只是随手堆放，后来注意到规律','自己试着辨认大小，发现其中几件并不好区分'),
  ('忘带容器','原想把一件东西直接放进篮里，发现现有容器不合适，先把原来的东西分开放好','等找到合适包法后再收拢，没有添买新的器具'),
 ],
 '客运站':[
  ('班次辨认','看纸面班次时把两个相近地名认错，后来照着字逐个比对才分清','记下自己实际需要的一行，没有把整张表都抄下'),
  ('等候位置','在等候区坐下后发现看不到出入口，起身换到能看到动静的位置','换位后把原座位边带来的物品一并拿走'),
  ('行李记号','几件布包靠在一起，自己先记颜色，后来发现颜色相似又改记提手的样子','只取回自己实际带来的那件'),
  ('广播没听清','听到公开报出的一个去向却没听清末尾，等它再次播报后才确认','把没听清的部分留空，没有凭印象补成另一个地名'),
  ('票面小字','端详一张已经拿到的纸票，先注意大字，后来才发现角落还有一行小字','问清楚那行的用途后把票放回原处'),
  ('找服务位置','原先以为所有窗口都能回答同一种问题，问过后才知道需要去旁边的服务位置','按现场指示找到位置，把原问题重新说明'),
  ('空位判断','见到一排座位中间放着包，没有直接坐下，而是先确认旁边是否还有人要回来','最后在另一处空位等候'),
  ('临走核对','准备离开等候区时先数自己带来的几件小物，发现少了刚才拿出的纸张','在座位旁找到后再收好，没有改变原来的出行去向'),
 ],
 '公共渡口':[
  ('轮次等候','在岸上的安全等候处以为下一轮就能结束等待，看到人群依次前进后才明白顺序','继续留在原先等候范围，没有自己靠近水边'),
  ('招牌辨字','岸上标示里有一个不熟悉的字，先按相似字认，听到公开说明后才改正','记住的是这次读错，不据此补出没有听见的地名'),
  ('包口整理','等候时发现随身布包的开口没有收好，先把里面的小物往里放，再系好包口','拿起时又确认一次，之后才继续等候'),
  ('指向判断','站在岸上观察指示方向，起初把来和去的方向混淆，后来按现场标示重新辨清','没有在水边试路，也没有改成独自渡水'),
  ('等待消遣','在安全等候区域把一张已有纸折成小物，折到一半散开便重来','等候结束时把纸收进自己口袋，没有丢进水中'),
  ('物件避让','等候区域里一只空筐占了窄处，在看管者允许后把空筐挪到旁边','确认没有挡住别人经过，再回原处等候'),
  ('听清提醒','听到现场工作人员对等候次序的提醒，最先只记住前半句，后来留意听完','按已经听清的要求待在指定区域'),
  ('辨认归属','等候处两件外形相近的物品放在一起，先查看自己原先记得的细节','确认属于自己后才拿起，其余留在原处'),
 ],
 '邮政所':[
  ('折叠信纸','一张已写好的信纸放不进信封，先折成太窄的一条，又展开按信封尺寸重折','装好后只检查有没有折到外面，没有改动信的内容'),
  ('地址位置','看一只待寄信封时没分清收寄信息的位置，照着柜台旁的纸面示例重新辨认','只整理位置，没有添加自己并不知道的地址'),
  ('贴票位置','准备把已拿到的邮票贴到信封上，先对齐位置，发现歪了便在粘牢前轻轻调整','贴稳后让信封平放，等表面不再潮再拿起'),
  ('纸张递交','把要办事用的几张纸混在一起，自己先拿错一张，核对后递交了正确的那张','余下纸张重新夹好，不把别人的内容拿来阅读'),
  ('取物核对','去领取一件已经通知可取的普通物品时，先按纸面信息核对，发现自己看漏了一处','问清楚后等工作人员确认，再接过属于自己这次办理的物品'),
  ('包裹边角','围观普通包裹如何包边，注意到只拉紧中间会使边角松开','拿自己的空纸试着折出同样的角，结束后收好纸片'),
  ('营业时间','到门边才看清当天营业时间与自己想的不一样，先记下纸面安排','这次只确认时间，真正办理留到原定可办理的时候'),
  ('票据保管','办完后拿到一张小纸凭据，差点和废纸放在一起，随后单独夹好','离开前确认它仍在夹层，没把它当成另一件事的记录'),
 ],
 '公共运动场':[
  ('轮流使用','一处普通活动位置正有人使用，自己先等对方结束，再按顺序使用','轮到下一人时把位置让出，没有继续占着'),
  ('计数出错','给自己的一段简单活动计数，分心后发现数不清，停下来从能够确认的部分再记','没有把猜出来的次数当作真正完成的次数'),
  ('归还器具','用完一件临时借用的普通器具后不确定放在哪儿，询问后送回指定位置','归还后才把自己带来的东西拿走'),
  ('划界理解','做一项简单游戏时没看清场上的界线，先按自己的理解站，别人说明后重新站好','按说明重新试了一次，这回先看清界线再开始'),
  ('收拾外衣','活动前把脱下的外衣放得太远，结束时从另一侧找了一圈才看见','取回后将口袋里的小物一并收好'),
  ('试着示范','想演示一个已经看过的简单动作，实际做时顺序不一样，停下再看一遍','只练会其中的一小部分，余下动作当天没有继续练'),
  ('等待同伴','约好在场边碰面时自己先到，先挑一个对方容易看见的位置等','等候期间没有离开约定范围，碰面后才改变安排'),
  ('清理使用处','结束一小段活动后发现自己留下纸屑，先收回纸屑再检查旁边有没有遗漏','只清理本人实际用过的位置，没有代称整个场地都由自己负责'),
 ],
 '乡镇卫生院':[
  ('窗口方向','到卫生院办一件普通小事，没看清指示而到了不对应的窗口','按现场指示回到正确位置，重新说明当时要办的事情'),
  ('纸件顺序','带来的几张纸先后放乱，自己按已经标明的顺序整理好，再交给实际办理的人','只看与这次整理有关的位置，没有读出别人的病情'),
  ('等候让位','在等候处坐着时有人需要经过，先把脚边东西挪开，再往里让出一点空间','结束等候时把自己的物件全部带走'),
  ('取水准备','等候期间按现场允许的方式给自己的容器接水，水快到边沿时停下','拿稳后回到原先等候处，没有替不认识的人处理饮食或用药'),
  ('听清叫号','等待公开叫到自己这一行办理顺序时，先听错一次，核对后继续等候','真正轮到时才起身，离开座位前收好自己带来的东西'),
  ('登记小字','一张普通登记纸上的小字看不清，先凑近确认标题，再请办理者说明需要看哪项','只完成自己能做的整理，没有代替大人填写未知内容'),
  ('归拢衣物','等候时随手放下的外衣压住纸张，自己拿起衣服后把折到的纸角理平','离开前又检查一次，免得只拿衣服漏下纸张'),
  ('洗手次序','按现场要求清洁双手时先把袖口弄湿，停下卷好袖口后重新处理','清洁完把袖口放下，再回到原先等候的位置'),
 ],
}
HOME=[
 ('衣扣整理','在那段童年住所整理一小包衣扣，先按大小分开，发现两枚外观相近却并不一样','把分好的一小包收回原处，暂时没有分清的另放在一起'),
 ('修正折法','在住处用一张已有纸折小物，第一次合不拢便展开重新找对折线','保留带着旧折痕的成品，放回自己的小物旁'),
 ('擦拭顺序','帮着整理住处时先擦一小块表面，后来发现上面的东西还没拿开，重新调整顺序','做完自己负责的这一小块，把用过的布清洁后放好'),
 ('找回失物','以为一件自己用的小物丢了，按当天用过的顺序找，最后在收纳处夹层找到','取出来后才想起原来是本人先前放在那里'),
 ('换种归类','给自己当时常用的纸张归类，原先按大小排，使用时又改成把同一用途放在一起','整理后只确认当时要找的一张变得好找'),
 ('绳结重来','给自己的一个小包系结，第一次留得太短解不开，先请在场办理的人看清再重新系','随后练着留出能拉住的绳头，再试一次能否解开'),
 ('记住交代','接到一件普通小差事时觉得自己记得住，准备开始才发现忘了其中一步','问清楚后把要点记在已有纸上，只完成这次的事情'),
 ('借用归还','短时借用一件普通文具，做完自己的事情后才想起还没归还','找到借用时的原位置，把物品放回并说明已经用完'),
]
SCHOOL=[
 ('读题遗漏','童年一段普通学习里，自己先看图就动手，后来才发现题目还写着另一项要求','回到纸面把遗漏那一步补上，再把要求从头读完整'),
 ('抄写错行','抄一小段文字时跳过一行，回看上下文才发现不连贯','把错的位置标出来，重新抄清漏掉的部分'),
 ('小组等候','一次普通的共同练习中先做完自己那一小部分，等其他人完成后才对到一起','发现自己的摆放方向不一样，照共同约定转过来'),
 ('分发纸张','临时帮着分发练习纸，最后数目对不上，回来核对才发现两张粘在一起','分开后把遗漏的一张补到正确位置'),
 ('借尺画线','临时借用尺子画一条线，画完才发现尺子的起点并不是自己以为的位置','重画这一条后归还尺子，把原先画错的位置标清'),
 ('口头说明','想向别人说明自己刚做过的一步，讲得太快，对方没听明白','放慢后只说清一个动作，未说明的留到下一次'),
 ('观察变化','在一次普通观察中记下前后不同的样子，后来发现自己只写了结论没有写看见什么','把实际看见的一处补到记录里，不补出没有观察过的过程'),
 ('收回材料','学习结束时把当天用过的小片材料收拢，发现其中一块与别人的相似','先核对再收回自己的那份，其余留在原处'),
]
PURPOSES=[
 ('讲清误会','愿意的话，可谈当时怎么弄清一个小误会。'),
 ('交流办法','愿意的话，可借这次旧事聊一种自己试过的办法。'),
 ('办事经验','愿意的话，可谈那次普通办事为什么多花了一点工夫。'),
 ('自我调侃','愿意的话，可拿当时的一个小判断失误开自己的玩笑。'),
 ('记一件顺利事','愿意的话，可记下那次怎样完成自己做到的一个小步骤。'),
 ('请人比较','愿意的话，可聊自己那时的做法，并听别人是否有不同经历。'),
 ('解释习惯','愿意的话，可聊自己后来再办同类小事时，还记不记得这次经历。'),
 ('当时感受','愿意的话，可说自己当时在意什么，后来又怎样想。'),
 ('求证记忆','愿意的话，可区分自己仍记得的部分与已经记不清的部分。'),
 ('给旧事收尾','愿意的话，可只说最后怎样把那件小事收好。'),
 ('随手记录','愿意的话，可留下这件本人仍记得、未必有大道理的小事。'),
 ('参与闲聊','愿意的话，可在普通闲聊中分享这次自己的经历。'),
]


def now():return datetime.now(timezone.utc).isoformat()
def read(p):return v4.read(p)
def sha(p):return v4.sha(p)
def emit(p,v):return wb.emit(p,v)


def is_personal(e):
    return '_life_' in e['event_id'] and int(e['event_id'].rsplit('_',1)[1])%7==3


def card_for(person,seed,key,family=False):
    landmark=person['own_facts']['childhood_landmark']
    band='facility' if family else v4.choose(['facility','facility','facility','home','school'],seed,key+':setting')
    catalog=FACILITY[landmark] if band=='facility' else HOME if band=='home' else SCHOOL
    card=v4.choose(catalog,seed,key+':episode')
    return band,card


def location_text(person,band):
    f=person['own_facts']
    return f'{f["upbringing_city"]}那段{f["childhood_settlement"]}生活中的'+(
        f'{f["childhood_landmark"]}一带' if band=='facility' else '当时住处' if band=='home' else '一次普通学习场合')


def resource_tail(payload):
    begin='安排接送或办事。';end='这是你做家长那段生活'
    if begin not in payload or end not in payload:
        raise ValueError('Unrecognized saved family knowledge; do not silently drop it')
    return payload.split(begin,1)[1].split(end,1)[0]


def revise_circle(old,seed):
    r=deepcopy(old);cid=r['design_parameters']['circle_id']
    if cid not in CIRCLES:raise ValueError('Only uncalled c05--c14 may be revised')
    r['world_id']=old['world_id'].removesuffix('_v4')+'_v5'
    r['design_parameters'].update(revision='v5_childhood_episode_variety',childhood_revision_seed=f'{seed}:{cid}',
        superseded_world_id=old['world_id'],childhood_revision_scope='episode content and optional exchange purpose; every actor object and date unchanged')
    scenes={}
    for aid,ss in r['scene_opportunities'].items():
        for s in ss:scenes.setdefault(s['event_id'],[]).append((aid,s))
    groups={}
    for e in r['life_events']:
        if is_personal(e):
            aid=e['participants'][0]['actor_id'];groups.setdefault((aid,e['date']),[]).append(e['event_id'])
    changes=[];labels=[]
    for e in r['life_events']:
        if not(is_personal(e) or '_family_' in e['event_id']):continue
        previous=deepcopy(e);eid=e['event_id'];family='_family_' in eid
        if family:
            children=[x['actor_id'] for x in e['participants'] if x['role']=='当时被抚养的孩子']
            assert len(children)==1;child=children[0];person=r['actors'][child]
            key=eid
        else:
            child=e['participants'][0]['actor_id'];person=r['actors'][child];key=f'{child}:{e["date"]}'
        band,(title,action,closing)=card_for(person,seed,key,family)
        where=location_text(person,band)
        assert date.fromisoformat(person['date_of_birth']).year+6<=int(e['date'][:4])<=date.fromisoformat(person['date_of_birth']).year+15
        group=groups.get((child,e['date']),[eid]);segment=group.index(eid) if not family else 0
        # The old life_03/life_10 entries sometimes duplicate the same date.
        # They now describe two local aspects of one coherent saved episode,
        # never two invented dates or contradictory versions of the day.
        episode=f'地点与阶段：{where}。实际经过：{action}。随后：{closing}。'
        e['summary']=f'既定日期的一次童年普通经历（{title}）。{episode}'
        if not family:
            if segment==0:
                local=f'这是本人在已记录历史日期亲历的一件小事。{episode}'
            else:
                local=f'这是同一历史日期、同一次“{title}”经历的收尾视角，不是另一段新童年史。{episode} 本条侧重本人实际收尾的部分。'
            e['author_payloads'][child]['payload']=local
        else:
            e['author_payloads'][child]['payload']=f'这是本人当时仍为孩子、与本事件中已经登记的照料者共同经历的小事。{episode} 你只知道当时自己做过与在场看见的部分。'
            parents=[a for a in e['author_payloads'] if a!=child]
            for index,aid in enumerate(parents):
                tail=resource_tail(previous['author_payloads'][aid]['payload'])
                role=('你在现场负责确认这件小事的办理或使用顺序，并看见孩子完成自己那一部分。' if index==0 else
                      '你在现场照看孩子并确认离开前没有遗漏本人带来的物件，具体经办细节只掌握当时看见的部分。')
                e['author_payloads'][aid]['payload']=(f'这是既定历史日期你成年后实际照料{person["display_name"]}的一次经历。共同经过：{episode} '
                    f'{role} 你当时实际知道的家庭资源背景仍为：{tail}这是你做家长那段生活，不是你自己的童年。')
                assert tail in e['author_payloads'][aid]['payload']
        changed_scenes=[]
        for aid,s in scenes.get(eid,[]):
            oldscene=deepcopy(s);purpose,prompt=v4.choose(PURPOSES,seed,s['opportunity_id']+':purpose')
            s.update(scene=f'{title}：{purpose}',prompt_context=prompt)
            changed_scenes.append({'actor_id':aid,'before':oldscene,'after':deepcopy(s)})
            labels.append({'actor_id':aid,'event_id':eid,'purpose':purpose,'setting':band,'episode':title,'family':family})
        changes.append({'event_id':eid,'category':'shared_childhood_care' if family else 'personal_childhood',
            'historical_date_unchanged':e['date'],'setting':band,'episode':title,'segment_index':segment,
            'before':previous,'after':deepcopy(e),'opportunities':changed_scenes})
    return r,changes,labels


def project(oldworld,recipe):
    world=v4.project(oldworld,recipe)
    world['provenance'].update(scene_revision='v5_childhood_episode_variety',previous_world_sha256=wb.digest(oldworld),
        construction_trigger='c03 public repeated childhood episodes and retained c01 public-reader remarks; no predictions, scores or hidden questions read')
    return world


def verify(old,r,oldworld,world,schema,changes):
    assert old['actors']==r['actors'];assert oldworld['actors']==world['actors']
    for k in old:
        if k not in {'world_id','design_parameters','life_events','scene_opportunities'}:assert old[k]==r[k],k
    before={e['event_id']:e for e in old['life_events']};after={e['event_id']:e for e in r['life_events']};changed={x['event_id'] for x in changes}
    assert set(before)==set(after)
    for eid,e in after.items():
        olde=before[eid]
        if eid not in changed:assert e==olde
        for k in olde:
            if k not in {'summary','author_payloads'}:assert e[k]==olde[k],(eid,k)
        assert set(e['author_payloads'])==set(olde['author_payloads'])
        for aid,payload in e['author_payloads'].items():
            assert set(payload)==set(olde['author_payloads'][aid])
            for k in payload:
                if k!='payload':assert payload[k]==olde['author_payloads'][aid][k]
        if eid in changed:
            child=next(x['actor_id'] for x in e['participants'] if x['role']=='当时被抚养的孩子') if '_family_' in eid else e['participants'][0]['actor_id']
            f=r['actors'][child]['own_facts'];year=int(e['date'][:4]);birth=int(f['birth_year'])
            assert 6<=year-birth<=15
            assert e['date'] in str(e['time_context']) or str(year) in e['time_context']
            for aid in e['author_payloads']:
                if aid!=child:assert year-int(r['actors'][aid]['own_facts']['birth_year'])>=18
    scenes=0
    for aid,ss in r['scene_opportunities'].items():
        bs={s['opportunity_id']:s for s in old['scene_opportunities'][aid]}
        assert set(bs)=={s['opportunity_id'] for s in ss}
        for s in ss:
            prev=bs[s['opportunity_id']]
            for k in s:
                if k not in {'scene','prompt_context'}:assert s[k]==prev[k],(aid,k)
            if s['event_id'] not in changed:assert s==prev
            assert after[s['event_id']]['date']<=s['date'];scenes+=1
        for k in oldworld['writer_packets'][aid]:
            if k not in {'event_payloads','scene_opportunities'}:assert oldworld['writer_packets'][aid][k]==world['writer_packets'][aid][k]
        for k in oldworld['knowledge'][aid]:
            if k!='event_payloads':assert oldworld['knowledge'][aid][k]==world['knowledge'][aid][k]
        for local in world['knowledge'][aid]['event_payloads']:
            e=after[local['event_id']];p=e['author_payloads'][aid]
            assert local['date']==e['date'] and local['time_context']==e['time_context']
            assert local['payload']==p['payload'] and local['basis']==p['basis'] and local['known_participants']==p['known_participants']
        assert world['knowledge'][aid]['event_payloads']==world['writer_packets'][aid]['event_payloads']
        assert world['observable_scene_opportunities'][aid]==world['writer_packets'][aid]['scene_opportunities']
    v2.validate_recipe(r);result=wb.validate_world(world,schema)
    result.update(revision='v5_childhood_episode_variety',all_actor_objects_unchanged=True,all_event_dates_and_time_contexts_unchanged=True,
        all_opportunity_dates_ids_and_recipients_unchanged=True,changed_childhood_event_records=len(changes),
        opportunity_count=scenes,model_calls_by_revision_program=0,public_language_generated=0)
    return result


def write_circle(out,src,r,w,validation):
    emit(out/'world_recipe.json',r);emit(out/'world.json',w);emit(out/'validation.json',validation)
    for name in ['truth.json','relationships.json','field_schema.json']:
        shutil.copy2(src/name,out/name)
    emit(out/'WORLD_FREEZE.json',{'world_id':w['world_id'],'query_date':w['query_date'],
        'world_sha256':sha(out/'world.json'),'truth_sha256':sha(out/'truth.json'),
        'recipe_sha256':sha(out/'world_recipe.json'),'schema_sha256':sha(out/'field_schema.json'),
        'writer_packet_sha256':{a:wb.digest(p) for a,p in w['writer_packets'].items()},
        'supersedes_v4_world_sha256':sha(src/'world.json'),'pre_language_for_v5':True,
        'all_v4_dates_and_actor_objects_unchanged':True,'truth_relationship_schema_bytes_unchanged':True})


def author_dispatches(root):
    path=root/'AUTHOR_DISPATCHES.jsonl'
    rows=[json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return [r for r in rows if r.get('circle') in CIRCLES or str(r.get('actor_id',''))[:3] in CIRCLES]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-root',type=Path,required=True)
    p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--revision-seed',required=True);args=p.parse_args()
    root=args.run_root;arc=args.snapshot;src=arc/'design';design=root/'design'
    assert (arc/'SNAPSHOT_MANIFEST.json').is_file()
    protected=read(arc/'C01_C04_EXISTING_BYTES_BASELINE.json');oldgens=read(arc/'V4_GENERATION_MANIFEST.json')
    concurrent=[]
    if (arc/'CONFIRMED_CONCURRENT_METADATA_UPDATE.json').exists():
        change=read(arc/'CONFIRMED_CONCURRENT_METADATA_UPDATE.json')
        assert protected[change['path']]==change['before_sha256']
        assert sha(change['path'])==change['confirmed_after_sha256']
        protected[change['path']]=change['confirmed_after_sha256'];concurrent.append(change)
    interfaces=read(arc/'UNTOUCHED_INTERFACE_BASELINE.json');oldactive=read(arc/'ACTIVE_GENERATIONS.json');active=read(root/'ACTIVE_GENERATIONS.json')
    assert active==oldactive;assert set(CIRCLES)<=set(read(root/'AUTHOR_HOLDS.json')['circles'])
    assert not author_dispatches(root),'A revised circle already has an author dispatch'
    for baseline in [protected,oldgens,interfaces]:assert not v4.verify_files(baseline)
    staging=root/'design_v5_staging';staging.mkdir(exist_ok=False)
    schema=read(src/'field_schema.json');recipes={};worlds={};rows=[];labels=[];validations={};object_hashes={}
    for cid in CIRCLES:
        folder=src/'circles'/cid;old=read(folder/'world_recipe.json');oldworld=read(folder/'world.json')
        r,changes,cuelabels=revise_circle(old,args.revision_seed);w=project(oldworld,r)
        validation=verify(old,r,oldworld,w,schema,changes);write_circle(staging/'circles'/cid,folder,r,w,validation)
        recipes[cid]=r;worlds[cid]=w;rows.extend(changes);labels.extend(cuelabels);validations[cid]=validation
        object_hashes[cid]={'actors_before':wb.digest(old['actors']),'actors_after':wb.digest(r['actors']),
            'relations_before':wb.digest(old['relations']),'relations_after':wb.digest(r['relations']),
            'event_times_before':wb.digest([(e['event_id'],e['date'],e['time_context']) for e in old['life_events']]),
            'event_times_after':wb.digest([(e['event_id'],e['date'],e['time_context']) for e in r['life_events']]),
            'scene_times_before':wb.digest({a:[(s['opportunity_id'],s['date']) for s in ss] for a,ss in old['scene_opportunities'].items()}),
            'scene_times_after':wb.digest({a:[(s['opportunity_id'],s['date']) for s in ss] for a,ss in r['scene_opportunities'].items()})}
    mixedr=read(src/'world_recipe.json');mixed=read(src/'world.json')
    mixedr['world_id']='independent280_20261209_mixed_v2_v3_v4_v5';mixed['world_id']=mixedr['world_id']
    mixedr['design_parameters'].update(revision='mixed_c01_v2_c02_v3_c03_c04_v4_c05_c14_v5',childhood_revision_seed=args.revision_seed)
    mixed['design_parameters']=deepcopy(mixedr['design_parameters'])
    for cid,r in recipes.items():
        for aid in r['actors']:
            mixedr['scene_opportunities'][aid]=r['scene_opportunities'][aid]
            for k in ['knowledge','observable_scene_opportunities','writer_packets']:mixed[k][aid]=worlds[cid][k][aid]
    replacement={e['event_id']:e for r in recipes.values() for e in r['life_events']}
    mixedr['life_events']=[replacement.get(e['event_id'],e) for e in mixedr['life_events']];mixed['life_events']=deepcopy(mixedr['life_events'])
    versions={'c01':'v2','c02':'v3','c03':'v4','c04':'v4',**{c:'v5' for c in CIRCLES}}
    mixed['provenance'].update(recipe_sha256=wb.digest(mixedr),version_map=versions,childhood_revision_seed=args.revision_seed,
        note='c01-c04 unchanged; c05-c14 childhood episode content/purpose only; fixed actors, histories, relations and all dates')
    assert mixedr['actors']==read(src/'world_recipe.json')['actors'];assert mixed['actors']==read(src/'world.json')['actors']
    wb.validate_world(mixed,schema)
    # Promote once, retaining both the full backup and displaced live directories.
    assert not author_dispatches(root)
    displaced=arc/'live_replaced_circles';displaced.mkdir(exist_ok=False)
    for cid in CIRCLES:
        shutil.move(str(design/'circles'/cid),str(displaced/cid));shutil.move(str(staging/'circles'/cid),str(design/'circles'/cid))
    for name,val in [('world_recipe.json',mixedr),('world.json',mixed)]: (design/name).write_bytes(wb.json_bytes(val))
    for name in ['truth.json','relationships.json','field_schema.json']:assert sha(design/name)==sha(src/name)
    for cid in CIRCLES:
        for name in ['truth.json','relationships.json','field_schema.json']:
            assert sha(design/'circles'/cid/name)==sha(src/'circles'/cid/name)
    manifest=read(src/'EXPANSION_MANIFEST.json')
    for row in manifest['new_circles']:
        cid=row['circle_id'];row['design_version']=versions[cid];row['world_sha256']=sha(design/'circles'/cid/'world.json')
    manifest['active_design']='c01 v2; c02 v3; c03-c04 v4; c05-c14 v5; no old author output changed'
    (design/'EXPANSION_MANIFEST.json').write_bytes(wb.json_bytes(manifest))
    (design/'WORLD_FREEZE.json').write_bytes(wb.json_bytes({'world_id':mixed['world_id'],'query_date':mixed['query_date'],
        'world_sha256':sha(design/'world.json'),'truth_sha256':sha(design/'truth.json'),'recipe_sha256':sha(design/'world_recipe.json'),
        'schema_sha256':sha(design/'field_schema.json'),'version_map':versions,'childhood_revision_seed':args.revision_seed,
        'writer_packet_sha256':{a:wb.digest(p) for a,p in mixed['writer_packets'].items()},'pre_language_for_v5':True,
        'c01_c04_original_freezes_preserved':True,'all_historical_dates_unchanged':True}))
    packets={};packet_count=0
    for cid in CIRCLES:
        run=root/'circles'/cid/'generation_v5';assert not run.exists()
        packets[cid]=generator.prepare(design/'circles'/cid/'world.json',run);active[cid]=str(run)
        cfg=read(run/'private/config.json');receipt=read(run/'private/prepare_receipt.json')
        assert sha(run/'private/config.json')==receipt['config_sha256']
        assert not (run/'private/accepted').exists()
        for aid in worlds[cid]['roster']:
            assert sha(run/'private/roles'/f'{aid}.json')==cfg['role_packet_sha256'][aid]
            assert read(run/'private/roles'/f'{aid}.json')==worlds[cid]['writer_packets'][aid]
            newreq=read(run/'private/packets/posts'/aid/'request.json')
            oldreq=read(root/'circles'/cid/'generation_v4/private/packets/posts'/aid/'request.json')
            assert newreq['input_sha256']!=oldreq['input_sha256'];packet_count+=1
    assert packet_count==200
    for baseline in [protected,oldgens,interfaces]:assert not v4.verify_files(baseline)
    assert {k for k in active if active[k]!=oldactive[k]}==set(CIRCLES)
    (root/'ACTIVE_GENERATIONS.json').write_bytes(wb.json_bytes(active))
    emit(design/'V5_POSTS_PACKET_MANIFEST.json',packets);emit(design/'CHILDHOOD_EVENT_CHANGELOG_v5.json',rows)
    emit(design/'V5_PROTECTED_OBJECT_HASHES.json',object_hashes)
    summary=read(src/'validation.json');summary.update(active_design_versions=versions,childhood_revision_audit='V5_FINAL_DELIVERY_AUDIT.json')
    for row in summary['circles']:
        cid=row['circle_id'];row['design_version']=versions[cid]
        if cid in validations:row['world_id']=validations[cid]['world_id']
    (design/'validation.json').write_bytes(wb.json_bytes(summary))
    # Only design files are read for the final consistency pass; no historical
    # trial directories, predictions, hidden questions or scores are traversed.
    for n in range(1,15):
        folder=design/'circles'/f'c{n:02d}';r=read(folder/'world_recipe.json');w=read(folder/'world.json');freeze=read(folder/'WORLD_FREEZE.json')
        v2.validate_recipe(r);wb.validate_world(w,schema)
        for name,key in [('world.json','world_sha256'),('world_recipe.json','recipe_sha256'),('truth.json','truth_sha256'),('field_schema.json','schema_sha256')]:assert sha(folder/name)==freeze[key]
    audit=read(src/'FINAL_CONSISTENCY_AUDIT.json');audit.update(active_design_versions=versions,childhood_revision_audit='V5_FINAL_DELIVERY_AUDIT.json',
        v5_followup_check='All 14 current design recipes/worlds/freeze hashes and aggregate world validated; no trial directories opened; prior legacy graph and source invariants retained from the v4 audit.')
    (design/'FINAL_CONSISTENCY_AUDIT.json').write_bytes(wb.json_bytes(audit))
    personal=[x for x in rows if x['category']=='personal_childhood'];family=[x for x in rows if x['category']=='shared_childhood_care']
    report={'status':'PASS','checked_at_utc':now(),'revision':'v5_childhood_episode_variety','snapshot':str(arc),'revision_seed':args.revision_seed,
        'ready_circles':list(CIRCLES),'revised_people':200,'truth_values_unchanged':6800,'all_actor_objects_and_relationships_unchanged':True,
        'all_life_history_fact_period_knowledge_dates_unchanged':True,'all_event_dates_and_time_contexts_unchanged':True,'all_opportunity_dates_ids_and_interaction_candidates_unchanged':True,
        'personal_childhood_event_records_changed':len(personal),'shared_care_event_records_changed':len(family),'changed_opportunities':len(labels),
        'personal_distinct_episodes':len({(x['setting'],x['episode']) for x in personal}),'shared_care_distinct_episodes':len({x['episode'] for x in family}),
        'personal_episode_setting_counts':dict(Counter(x['setting'] for x in personal)),'optional_communication_purposes':dict(Counter(x['purpose'] for x in labels)),
        'same_day_duplicate_personal_records':len(personal)-200,'same_day_handling':'Existing life_03/life_10 pairs retain their dates and refer to two aspects of one coherent episode; no additional childhood chronology created.',
        'posts_packets':packet_count,'all_posts_input_hashes_differ_from_v4':True,'new_generation_author_outputs':0,
        'c01_c04_existing_files_checked':len(protected),'c01_c04_existing_files_changed_by_v5':v4.verify_files(protected),
        'c01_c04_original_baseline_unchanged_files':len(protected)-len(concurrent),'confirmed_concurrent_public_metadata_updates':concurrent,
        'old_v4_generation_files_checked':len(oldgens),'old_v4_generation_files_changed':v4.verify_files(oldgens),
        'untouched_interface_files_checked':len(interfaces),'untouched_interface_files_changed':v4.verify_files(interfaces),
        'truth_relation_schema_files_equal':30,'active_generations_changed_keys':list(CIRCLES),'active_trials_unchanged':True,
        'author_dispatches_in_revised_circles_before_revision':0,'holds_left_unchanged':True,'writer_prompt_and_posts_template_unchanged':True,
        'public_trigger_evidence':['reports/CHILDHOOD_SCENE_ISSUE_20261209.json','trials/c01_fullcontrol/public_evidence_review/naturalness_raw.json'],
        'inference_outputs_scores_or_hidden_questions_read':False,'model_calls_by_revision_program':0,'paid_api_calls':0,'public_posts_written':0,
        'new_profile_or_naturalness_experiment':False,'source_code_sha256':sha(Path(__file__)),
        'limitations':['A finite agent/program-constructed episode catalog is not a natural population distribution or a realism validation.',
            'All original historical dates remain fixed, including the common around-age-ten anchor; this revision changes activities and purposes, not historical ages.',
            'Every actor retains childhood/family opportunities and original own-history facts; optional does not guarantee a writer will choose varied disclosure.',
            'Future natural language has not been generated or judged by this revision; c01-c04 observed repetition remains frozen.']}
    emit(design/'V5_FINAL_DELIVERY_AUDIT.json',report)
    emit(design/'V5_DELIVERY_HASHES.json',{'source_code_sha256':sha(Path(__file__)),'files':{str(p):sha(p) for cid in CIRCLES for p in (root/'circles'/cid/'generation_v5').rglob('*') if p.is_file()}})
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
