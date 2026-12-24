"""Deterministic, evidence-first interview copilot. No hidden-intent inference."""
import re
from .brain import candidates, normalize


def suggestions(brief, turns, claims, language='sw'):
    sw=language=='sw'
    items=[]
    asked={normalize(t['question']) for t in turns}
    def add(kind,en,ki,reason,refs=()):
        q=ki if sw else en
        if normalize(q) in asked or any(x['question']==q for x in items):
            return
        items.append({'kind':kind,'question':q,'reason':reason,'turn_ids':list(refs)})
    objective=brief.get('objective','')
    latest=turns[-1] if turns else None
    if not latest:
        add('opening','Please describe what happened, in your own words.','Tafadhali eleza kilichotokea kwa maneno yako mwenyewe.', 'Open account / Maelezo wazi')
        if objective:
            add('objective','What do you know directly about the subject of this interview?','Unafahamu nini moja kwa moja kuhusu suala la mahojiano haya?', ('Lengo: ' if sw else 'Objective: ')+objective[:300])
    else:
        answer=latest['answer']
        refs=[latest['id']]
        if re.search(r'\b(maybe|perhaps|not sure|don.t know|don.t remember|sijui|sikumbuki|labda|pengine|sina uhakika)\b',answer,re.I):
            add('clarify','What do you remember, and which parts are you uncertain about?','Unakumbuka nini, na ni sehemu gani huna uhakika nazo?', 'Explicit uncertainty in latest answer / Kutokuwa na uhakika kulikotajwa',refs)
        if not re.search(r'\b\d{1,2}:\d{2}\b|\b(saa|morning|evening|asubuhi|jioni|jana|today|yesterday|tarehe)\b',answer,re.I):
            add('timeline','When did this happen, approximately?','Tukio hili lilitokea lini, kwa makadirio?', 'Latest answer has no recognized time marker / Hakuna alama ya muda iliyotambuliwa',refs)
        add('source','Which parts did you observe directly, and which did you learn from someone else?','Ni sehemu gani ulizoshuhudia mwenyewe, na zipi ulielezwa na mtu mwingine?', 'Source clarification / Ufafanuzi wa chanzo',refs)
        add('detail','What happened immediately before and after what you described?','Nini kilitokea kabla na baada ya ulichokieleza?', 'Sequence clarification / Mpangilio wa tukio',refs)
    ids={t['claim_id']:t['id'] for t in turns}
    _,issues=candidates(claims)
    for issue in issues[:10]:
        linked=[ids[c] for c in issue['claim_ids'] if c in ids]
        if linked:
            add('conflict','Do these statements refer to the same event and date? Please clarify the difference.','Je, kauli hizi zinahusu tukio na tarehe ileile? Tafadhali fafanua tofauti.',issue['finding'],linked)
    if brief.get('context'):
        add('context','Which parts of your account could be checked against the existing case notes or records?','Ni sehemu gani za maelezo yako zinaweza kuhakikiwa kwa kutumia taarifa au rekodi za kesi zilizopo?', 'Case briefing supplied / Muktadha wa kesi umewekwa')
    add('evidence','What independent records or sources could help verify this account?','Rekodi au vyanzo gani huru vinaweza kusaidia kuhakiki maelezo haya?', 'Independent corroboration / Uhakiki huru')
    add('correction','Is there anything you would like to correct or add?','Kuna jambo lolote unalotaka kusahihisha au kuongeza?', 'Opportunity to correct / Nafasi ya kusahihisha')
    return {'mode':'local_rules','objective':objective,'latest_turn_id':latest['id'] if latest else None,'suggestions':items[:6],
            'notice':'Suggestions are neutral prompts, not conclusions about truth or intent.' if not sw else 'Mapendekezo ni maswali ya ufafanuzi, si hitimisho kuhusu ukweli au nia.'}
