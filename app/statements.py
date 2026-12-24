"""Finds statements that need clarification, in Kiswahili and English.

Plain rules on what was said: opposite wording, times, days, places, amounts and company. A finding is a
question to ask, never proof of lying. Rules read the wording only, so they miss paraphrases.
"""
import re

NUMBERS={'moja':1,'mbili':2,'tatu':3,'nne':4,'tano':5,'sita':6,'saba':7,'nane':8,'tisa':9,'kumi':10,'ishirini':20,'thelathini':30,'arobaini':40,'hamsini':50,'sitini':60,'sabini':70,'themanini':80,'tisini':90}
AGREEING={'mmoja':1,'wawili':2,'watatu':3,'wanne':4,'watano':5,'wanane':8,'kimoja':1,'viwili':2,'vitatu':3,'vinne':4,'vitano':5,'vinane':8,'mbili':2,'miwili':2,'mitatu':3,'minne':4,'mitano':5,'mawili':2,'matatu':3,'manne':4,'matano':5}
SCALES={'mia':100,'elfu':1000,'laki':100000,'milioni':1000000,'bilioni':1000000000}
PARTS='asubuhi|alfajiri|mchana|jioni|usiku'
DAYS={'leo':'today','today':'today','jana':'yesterday','yesterday':'yesterday','juzi':'two days ago','jumatatu':'mon','monday':'mon','jumanne':'tue','tuesday':'tue','jumatano':'wed','wednesday':'wed','alhamisi':'thu','thursday':'thu','ijumaa':'fri','friday':'fri','jumamosi':'sat','saturday':'sat','jumapili':'sun','sunday':'sun'}
NOT_PLACES={'nani','nini','lini','kwanini','yakini','amini','chini','ndani','jirani','kwani','jioni','mimi','sisi','kundini','awali','zamani','hatimani','makini','masikini','milioni','bilioni','laini','mbalini','ni','peni','sabini','themanini','tisini','thelathini','sitini','ishirini','hamsini','arobaini','kuhani','mgeni','wageni','mwalimuni','rafikini','imani','thamani','mtihani','yangu','sahani','ramani','laini','ubani','utani'}
LABELS={'namba','nambari','number','no','mwaka','year','chumba','gari','basi','ukurasa','simu'}   # numbers that name a thing
STOP=set('na ya wa za la cha vya kwa ni i the a an to of and in at on my was were is mimi yeye wao sisi yangu yake zangu hapana ndiyo ndio lakini kisha halafu pia tu sana basi then but also no yes that it had have did do'.split())
# Kiswahili subject markers. The negative past uses "ku", the negative perfect "ja".
POSITIVE=re.compile(r'^(ni|u|a|tu|m|wa|i|li|ya|zi|ki|vi)(li|na|me|ta)(\w{2,})$')
NEGATIVE=re.compile(r'^(si|hu|ha|hatu|ham|hawa|hai|hali|haya|hazi|haki|havi)(ku|ja|ta|)(\w{2,})$')
PERSON={'si':'ni','hu':'u','ha':'a','hatu':'tu','ham':'m','hawa':'wa','hai':'i','hali':'li','haya':'ya','hazi':'zi','haki':'ki','havi':'vi'}
NOT_VERBS={'siku','sikukuu','simu','sisi','siri','sita','silaha','sikio','hapa','hapo','hasa','hata','hati','hali','haki','haya','hayo','huyu','huyo','huku','huko','hili','hizi','hizo','hela','halafu','hapana','hawa','hawo','hakika','hesabu','hisia','hukumu','huduma','hundi','huru','humo','simba','sifa','siasa','sikitiko','watatu','wanne','watu','wana','mtu','mtoto','anani','tuna'}
SHORT={'kuwa':'wa','kula':'la','kuja':'ja','kunywa':'nywa','kufa':'fa','kwenda':'enda','kwisha':'isha','wenda':'enda','kuenda':'enda'}
ENGLISH_NOT=re.compile(r"\b(?:not|never)\b|n['’]t\b")

def normalize(s):
    return ' '.join(s.casefold().replace('’',"'").split())
def words(s):
    return re.findall(r"[\w']+",normalize(s))
def sentences(text):
    parts=re.split(r'(?<=[.!?;])\s+|\n+|,?\s+(?=(?:kisha|halafu|baadaye|lakini)\s)',text.strip())
    return [p.strip() for p in parts if p and p.strip()]

def number(tokens):
    """Read a Kiswahili or digit number from the start of `tokens`; returns (value, tokens used)."""
    def small(ts):
        total,used=0,0
        for t in ts:
            if t=='na' and used and len(ts)>used+1 and ts[used+1] in NUMBERS:
                used+=1
                continue
            v=NUMBERS.get(t)
            if v is None or (total and not (total>=10 and total%10==0 and v<10)):
                break
            total+=v
            used+=1
        return total,used
    if not tokens:
        return None,0
    t=tokens[0]
    if re.fullmatch(r'\d+(?:\.\d+)?',t):
        value,used=float(t),1
        if len(tokens)>1 and tokens[1] in SCALES:
            return value*SCALES[tokens[1]],2
        return value,used
    if t in SCALES:   # "milioni mbili na laki tano", "elfu 50"
        total,used=0,0
        while used<len(tokens) and tokens[used] in SCALES:
            scale=SCALES[tokens[used]]
            used+=1
            if used<len(tokens) and re.fullmatch(r'\d+(?:\.\d+)?',tokens[used]):
                v,n=float(tokens[used]),1
            else:
                v,n=small(tokens[used:])
            if used+n<len(tokens) and tokens[used+n]=='nusu':
                v,n=v+.5,n+1
            elif tokens[used+n:used+n+2]==['na','nusu']:
                v,n=v+.5,n+2
            total+=scale*(v or 1)
            used+=n
            if tokens[used:used+1]==['na'] and used+1<len(tokens) and tokens[used+1] in SCALES and SCALES[tokens[used+1]]<scale:
                used+=1
            else:
                break
        return total,used
    value,used=small(tokens)
    return (value,used) if used else (None,0)

def clock(text):
    """Minutes after midnight, or None when the wording leaves the time open."""
    t=normalize(text)
    m=re.search(r'\bsaa\s+(.+)',t)
    if m:
        tokens=re.findall(r'\d{1,2}:\d{2}|\w+',m[1])[:9]
        if not tokens:
            return None
        digits=re.fullmatch(r'(\d{1,2}):(\d{2})',tokens[0])
        if digits:
            hour,minute,used=int(digits[1]),int(digits[2]),1
        else:
            value,used=number(tokens[:3])
            if not value or value!=int(value):
                return None
            hour,minute=int(value),0
        if hour>23 or minute>59:
            return None
        if hour>12:
            return hour*60+minute
        rest=tokens[used:]
        if rest[:2]==['na','nusu']:
            minute,rest=30,rest[2:]
        elif rest[:2]==['na','robo']:
            minute,rest=15,rest[2:]
        elif rest[:2]==['kasoro','robo']:
            minute,rest=-15,rest[2:]
        elif rest[:2] in (['na','dakika'],['kasoro','dakika']):
            v,n=number(rest[2:])
            if v:
                minute,rest=int(v)*(1 if rest[0]=='na' else -1),rest[2+n:]
        if rest[:1]==['za']:
            rest=rest[1:]
        if rest[:1]==['ya']:
            rest=rest[1:]
        part=rest[0] if rest and re.fullmatch(PARTS,rest[0]) else None
        if not part:
            return None   # "saa tatu" alone may be morning or night
        base=hour%12+6    # saa moja is seven o'clock
        if part in ('asubuhi','alfajiri'):
            base%=12
        elif part=='jioni' and base<12:
            base+=12
        elif part=='usiku':
            base=base+12 if base<12 else base-12
        return (base*60+minute)%1440
    m=re.search(r'\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b|\b(\d{1,2}):(\d{2})\b',t)
    if not m:
        return None
    hour,minute,suffix=int(m[1] or m[4]),int(m[2] or m[5] or 0),m[3]
    if minute>59 or hour>23 or (suffix and not 1<=hour<=12):
        return None
    if suffix:
        hour=hour%12+(12 if suffix=='pm' else 0)
    elif hour<13:
        return None
    return hour*60+minute
def spell(minutes):
    return f'{minutes//60:02d}:{minutes%60:02d}'

def verbs(tokens):
    """(person, stem, tense, denied) for each Kiswahili verb. The stem drops its last vowel, which negation changes."""
    out=[]
    for i,t in enumerate(tokens):
        if t in NOT_VERBS or len(t)<4:
            continue
        found=None
        m=NEGATIVE.match(t)
        if m and not re.match(r'(ha|hu|ku)\w?$',t):
            person,marker,stem=m.groups()
            if marker=='' and re.match(r'k?wenda$',stem):
                marker='ku'
            tense={'ku':'past','ja':'past','ta':'future','':'present'}[marker]
            if marker or stem.endswith(('i','fahamu','samehe','jibu')):
                found=(PERSON[person],stem,tense,True)
        if not found:
            m=POSITIVE.match(t)
            if m:
                found=(m[1],m[3],{'li':'past','me':'past','na':'present','ta':'future'}[m[2]],False)
            elif re.match(r'na\w{4,}$',t) and t not in ('nafasi','namba','namna','naomba'):
                found=('ni',t[2:],'present',False)   # nafahamu = ninafahamu
        if found:
            person,stem,tense,denied=found
            stem=SHORT.get(stem,stem)
            out.append((person,stem[:-1] if len(stem)>2 else stem,tense,denied,i))
    return out

def facts(claim,sentence):
    tokens=words(sentence)
    low=normalize(sentence)
    v=verbs(tokens)
    names={w.casefold() for w in re.findall(r'(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}\b',sentence)}
    first=re.match(r'\s*([A-Z][a-z]{2,})\b',sentence)
    if first and v and v[0][4]>0 and first[1].casefold() not in DAYS and first[1].casefold() not in STOP and v[0][0] in ('a','wa'):
        names.add(first[1].casefold())
    day=next((DAYS[t] for t in tokens if t in DAYS),None)
    m=re.search(r'\btarehe\s+(\d{1,2})\b',low)
    if m:
        day='date '+m[1]
    part=next((t for t in tokens if re.fullmatch(PARTS,t)),None)
    places={t[:-2] if len(t)>5 else t for t in tokens if t.endswith('ni') and len(t)>4 and t not in NOT_PLACES and not any(t==tokens[x[4]] for x in v)}
    if 'home' in tokens:
        places.add('nyumba')
    if 'office' in tokens or 'ofisi' in tokens:
        places.add('ofisi')
    if 'work' in tokens:
        places.add('kazi')
    places={{'kazi':'ofisi'}.get(p,p) for p in places}
    amounts=[]
    clean=re.sub(r'(?<=\d),(?=\d{3})','',low).replace('/=',' ')
    t2=re.findall(r'\d+(?:\.\d+)?|\w+',re.sub(r'\bsaa\s+(?:\d{1,2}(?::\d{2})?|\w+(?: na (?:'+'|'.join(NUMBERS)+r'))?)|\btarehe\s+\d+|\d{1,2}:\d{2}','',clean))
    i=0
    while i<len(t2):
        value,used=number(t2[i:])
        if used:
            before=t2[i-1] if i else ''
            money=t2[i] in SCALES or (used>1 and t2[i+1] in SCALES) or before in ('sh','shilingi','tzs','tsh','dola','usd') or value>=1000
            if before not in LABELS and (money or (before and before not in STOP and before not in NUMBERS)):
                amounts.append(('money' if money else before,value))
            i+=used
            continue
        if t2[i] in AGREEING and i:
            amounts.append((t2[i-1],AGREEING[t2[i]]))
        i+=1
    skip={tokens[x[4]] for x in v}|set(DAYS)|set(NUMBERS)|set(SCALES)|set(AGREEING)|STOP|set(PARTS.split('|'))|{'saa','nusu','robo','kasoro','dakika','sh','shilingi','tzs','peke','hiyo','ile','hizo','zile','yule','huyo'}
    rest={(t[:-2] if t.endswith('ni') and len(t)>5 else t) for t in tokens if t not in skip and not t.isdigit() and ':' not in t}
    alone=bool(re.search(r'\bpeke (?:yangu|yetu)\b|\balone\b|\bby myself\b',low))
    company=re.search(r'\b(?:nilikuwa|nilikaa|nilikwenda|nilienda|nilitoka|nilifika) (?:\w+ )?(?:pamoja )?na ([A-Z][a-z]{2,})',sentence,re.I)
    company=company[1].casefold() if company and re.search(r'\bna '+re.escape(company[1])+r'\b',sentence) and company[1][0].isupper() else None
    if not company:
        m=re.search(r'\bI was with ([A-Z][a-z]{2,})',sentence)
        company=m[1].casefold() if m else None
    return {'claim':claim,'id':claim['id'],'speaker':normalize(claim.get('speaker') or ''),'date':claim.get('event_date') or '','text':sentence,'low':low,'verbs':v,'names':names,'day':day,'part':part,
        'time':clock(sentence),'places':places,'amounts':amounts,'rest':rest,'alone':alone,'company':company,'english_not':bool(ENGLISH_NOT.search(low))}

def same_occasion(a,b):
    """Different stated dates, or different days in the wording, are not one event."""
    if a['date'] and b['date'] and a['date']!=b['date']:
        return False
    return not (a['day'] and b['day'] and a['day']!=b['day'])
def same_voice(a,b):
    return not (a['speaker'] and b['speaker'] and a['speaker']!=b['speaker'])
def topic(a,b):
    """Share of the shorter statement's own words found in the other; 1 when one adds no detail."""
    x,y=a['rest'],b['rest']
    small=min(len(x),len(y))
    return 1 if not small else len(x&y)/small
def plain(t):
    t=re.sub(r"\bcan(?:'t|not)\b",'can',t)
    t=re.sub(r"\bwon't\b",'will',t)
    t=re.sub(r"\b(?:did|do|does)(?:n't| not)\b",'',t)
    return ' '.join(words(ENGLISH_NOT.sub('',t)))
IRREGULAR={'took':'take','went':'go','saw':'see','left':'leave','gave':'give','got':'get','knew':'know','met':'meet','said':'say','told':'tell','had':'have','did':'do','came':'come','paid':'pay','bought':'buy','sold':'sell'}
def base_form(t):
    return ' '.join(IRREGULAR.get(w,re.sub(r'(?:ed|s)$','',w) if len(w)>4 else w) for w in t.split())
DEPART=re.compile(r"\b(?:left|departed|(?:ni|a|tu|wa)li(?:ondoka|toka))\b")
ARRIVE=re.compile(r"\b(?:arrived|reached|already|(?:ni|a|tu|wa)li(?:fika|ingia|kuwa))\b")

FINDINGS={
 'explicit_negation':('One statement says something the other denies.','Kauli moja inasema jambo ambalo nyingine inalikataa.','These two statements seem to disagree. Do they refer to the same event?','Kauli hizi mbili zinaonekana kupingana. Je, zinahusu tukio lilelile?'),
 'timeline_candidate':('Arrival time is earlier than departure time if these refer to the same journey and day.','Muda wa kufika ni kabla ya muda wa kuondoka, kama ni safari na siku ileile.','Do these times refer to the same day and journey?','Je, muda huu unahusu siku na safari ileile?'),
 'time_differs':('Two different times are given for the same thing.','Muda mbili tofauti umetajwa kwa jambo lilelile.','Which time is right, and what helps you remember it?','Muda sahihi ni upi, na nini kinakusaidia kuukumbuka?'),
 'day_differs':('Two different days are given for the same thing.','Siku mbili tofauti zimetajwa kwa jambo lilelile.','Which day did this happen?','Jambo hili lilitokea siku gani?'),
 'amount_differs':('Two different amounts are given for the same thing.','Kiasi viwili tofauti vimetajwa kwa jambo lilelile.','Which amount is right? Is there a record of it?','Kiasi sahihi ni kipi? Kuna kumbukumbu yake?'),
 'place_differs':('Two different places are given for the same time.','Mahali pawili tofauti pametajwa kwa wakati uleule.','Where were you at that time? Did you move from one place to the other?','Ulikuwa wapi wakati huo? Je, ulitoka sehemu moja kwenda nyingine?'),
 'company_differs':('One statement says alone, the other names someone present.','Kauli moja inasema alikuwa peke yake, nyingine inamtaja mtu mwingine.','Who was with you, and at what point?','Nani alikuwa nawe, na wakati gani?'),
}
def compare(a,b):
    """The first rule that applies to two facts, or None."""
    voice=same_voice(a,b)
    if not same_occasion(a,b):
        if voice and a['day'] and b['day'] and a['day']!=b['day'] and not (a['date'] and b['date'] and a['date']!=b['date']):
            shared={(x[0],x[1]) for x in a['verbs'] if not x[3] and len(x[1])>2}&{(x[0],x[1]) for x in b['verbs'] if not x[3]}
            if shared and a['rest'] and a['rest']==b['rest']:
                return 'day_differs'
        return None
    for x in a['verbs']:
        for y in b['verbs']:
            if x[0]!=y[0] or x[1]!=y[1] or x[2]!=y[2]:
                continue
            third=x[0] in ('a','wa') and a['names']&b['names']
            if not voice and not third:
                continue   # "I was there" from two people is two accounts
            if x[0] in ('a','wa') and a['names'] and b['names'] and not a['names']&b['names']:
                continue
            if x[3]!=y[3]:
                if a['places'] and b['places'] and not a['places']&b['places']:
                    continue
                if topic(a,b)>=.5:
                    return 'explicit_negation'
                continue
            if x[3]:
                continue
            if a['amounts'] and b['amounts'] and topic(a,b)>=.5:
                left,right=dict(a['amounts']),dict(b['amounts'])
                if any(k in right and right[k]!=v for k,v in left.items()):
                    return 'amount_differs'
            if x[1] in ('wa','ka') and a['places'] and b['places'] and not a['places']&b['places']:
                known=a['time'] is not None and b['time'] is not None
                if known and abs(a['time']-b['time'])<=15 or not known and a['part'] and a['part']==b['part'] and (a['day'] or a['date'])==(b['day'] or b['date']):
                    return 'place_differs'
            elif x[1] not in ('wa','ka') and a['time'] is not None and b['time'] is not None and abs(a['time']-b['time'])>15 and a['places']==b['places'] and (a['rest'] or a['places']) and topic(a,b)>=.5:
                return 'time_differs'
    if not voice:
        return None
    if (a['alone'] and b['company'] or b['alone'] and a['company']) and not (a['part'] and b['part'] and a['part']!=b['part']) and not (a['places'] and b['places'] and not a['places']&b['places']):
        return 'company_differs'
    if a['english_not']!=b['english_not'] and not a['verbs'] and not b['verbs'] and base_form(plain(a['low']))==base_form(plain(b['low'])):
        return 'explicit_negation'
    if a['time'] is not None and b['time'] is not None:
        leave=lambda f:bool(DEPART.search(f['low'])) and 'ofisi' in f['places']
        reach=lambda f:bool(ARRIVE.search(f['low'])) and 'nyumba' in f['places']
        for p,q in ((a,b),(b,a)):
            if leave(p) and reach(q) and q['time']<p['time']:
                return 'timeline_candidate'
    return None

def conflicts(claims,limit=100):
    found=[f for c in claims[:300] for s in sentences(c['text'])[:12] for f in [facts(c,s)] if f['verbs'] or f['places'] or f['english_not'] or f['time'] is not None or f['low']]
    found=found[:600]
    issues,seen=[],set()
    for i,a in enumerate(found):
        for b in found[i+1:]:
            kind=compare(a,b)
            key=(kind,*sorted((a['id'],b['id'])))
            if not kind or key in seen:
                continue
            seen.add(key)
            en,sw,ask,uliza=FINDINGS[kind]
            detail=f" ({spell(a['time'])} / {spell(b['time'])})" if kind in ('time_differs','timeline_candidate') else ''
            issues.append({'claim_ids':list(dict.fromkeys((a['id'],b['id']))),'type':kind,'finding':en+detail,'finding_sw':sw+detail,'question':ask,'question_sw':uliza,'quotes':[a['text'][:300],b['text'][:300]]})
            if len(issues)>=limit:
                return issues
    return issues

ASKING=re.compile(r"\?|\b(?:u(?:li|na|me|ta)|m(?:li(?!nzi|ma)|na|me))[a-z]{3,}|\b(?:did|do|were|are|have|can|could) you\b",re.I)
def against(text,earlier,claims):
    """Conflicts between words just heard and what was said before. Nobody has confirmed the words or the speaker yet,
    so questions and sentences addressed to the other person are left out."""
    def answers(value):
        return ' '.join(x if x.rstrip().endswith(('.','!')) else x+'.' for x in sentences(value) if not ASKING.search(x))
    drafts=[{'id':f'heard-{n}','text':answers(value)} for n,value in enumerate([text]+[x for x in earlier if x!=text])]
    if not drafts[0]['text']:
        return []
    return [x for x in conflicts([x for x in drafts if x['text']]+list(claims)) if 'heard-0' in x['claim_ids']][:3]
