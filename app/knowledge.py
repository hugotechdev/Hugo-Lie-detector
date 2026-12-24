"""Curated original seed notes and transparent lexical retrieval. No false citation claims."""
import re, math
from collections import Counter
from .storage import uid, now
SEEDS=[
('Investigation','Evidence and competing accounts','A statement is an account, not proof. Preserve the exact words and source; separate observations, inferences and hypotheses. Establish who, what, when and where. Ask neutral follow-up questions, consider alternative explanations, and seek independent corroboration. A contradiction can arise from memory, ambiguous dates, interpretation or changing information. Do not decide guilt from inconsistency.'),
('Psychology','Communication and psychological context','Distinguish self-reported emotion from inferred emotion. Stress, silence, pauses and hesitation have multiple explanations and cannot establish deception. Avoid diagnosis, personality labels and inferred hidden motives. Ask what the participant meant and how they describe their own feelings.'),
('Cognitive','Critical reasoning','Separate claims, evidence and conclusions. Distinguish correlation from causation; watch for overgeneralization, confirmation bias, false dilemmas and unsupported assumptions. Consider plausible alternatives. Absence of evidence is not necessarily evidence of absence.'),
('Spiritual','Voluntary reflection and ethics','Invite reflection on personal values, honesty, compassion, responsibility, conscience and fairness. Respect the participant’s own beliefs. Do not claim access to souls, hidden intentions, supernatural knowledge or spiritual causes. Reflection is not a factual verification method.'),
('Forensic','Evidence integrity and provenance','A cryptographic hash checks whether bytes match, not whether a document is authentic or its contents true. Record source, acquisition date, verification method and review notes. Preserve originals; distinguish independent sources and derived copies.'),
('Linguistic','Language and meaning','Clarify pronouns, time references, ambiguous words, translation and idioms. East African Kiswahili time conventions may differ from clock notation; ask rather than assume. Compare exact quotations in their context.'),
('Behavioural','Observable recording characteristics','Report only observable media properties and explicit statements. Audio quality, duration, pauses and visible posture do not establish mental states, guilt or deception. Obtain permission before recording.'),
('Ethics','Privacy and uncertainty','Use the minimum necessary personal information, with informed consent. Never use automated analysis alone for high-impact outcomes. Record uncertainty and allow correction, review and deletion.'),
]
def tokens(s):
    return [w for w in re.findall(r'[\w]+',s.casefold()) if len(w)>2]
def chunks(text,size=850):
    words=text.split()
    result=[]
    cur=[]
    for word in words:
        if len(' '.join(cur))+len(word)>size and cur:
            result.append(' '.join(cur))
            cur=cur[-20:]
        cur.append(word)
    if cur:
        result.append(' '.join(cur))
    return result[:250]
def add(d,title,domain,reference,license,content,status='pending',version=1):
    i=uid()
    d.run('INSERT INTO knowledge_sources(id,title,domain,reference,license,status,version,content,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(i,title,domain,reference,license,status,version,content,now()))
    for n,c in enumerate(chunks(content)):
        d.run('INSERT INTO knowledge_chunks(id,source_id,ordinal,content) VALUES(?,?,?,?)',(uid(),i,n,c))
    return i
def seed(d):
    if d.one('SELECT k FROM app_settings WHERE k=?',('seed_knowledge_v1',)):
        return
    sw={
      'Investigation':'Kauli si uthibitisho wenyewe. Hifadhi maneno halisi na chanzo. Tofautisha uchunguzi, dhana na hitimisho. Uliza maswali yasiyo na shutuma na tafuta ushahidi huru. Tofauti ya kauli inaweza kutokana na kumbukumbu au tarehe tata.',
      'Psychology':'Tenganisha hisia alizoeleza mtu mwenyewe na hisia tunazodhani. Wasiwasi, ukimya na kusita havithibitishi uongo. Epuka utambuzi wa kitabibu au madai kuhusu dhamira iliyofichika.',
      'Cognitive':'Tenganisha kauli, ushahidi na hitimisho. Uhusiano wa matukio hauthibitishi kisababishi. Chunguza dhana na maelezo mbadala.',
      'Spiritual':'Tafakari kwa hiari juu ya maadili, uaminifu, huruma, uwajibikaji na dhamiri. Heshimu imani ya mhusika. Tafakari si uthibitisho wa ukweli wala usomaji wa roho.',
      'Forensic':'Hash inaonyesha ulinganifu wa bytes tu. Haithibitishi uhalisi wa hati au ukweli wa yaliyomo. Hifadhi chanzo, tarehe na namna ya uhakiki.',
      'Linguistic':'Fafanua tarehe, saa, maneno yenye maana nyingi na tafsiri. Mfumo wa saa za Kiswahili unaweza kutofautiana na saa za Kiingereza; uliza ufafanuzi.',
      'Behavioural':'Eleza vipimo vya media vinavyoonekana na kauli halisi pekee. Ubora wa sauti, muda au mkao si ushahidi wa hatia, uongo au hali ya akili.',
      'Ethics':'Tumia taarifa binafsi zinazohitajika tu, kwa ridhaa. Usitumie uchambuzi wa moja kwa moja kuamua masuala yenye athari kubwa. Ruhusu uhakiki, marekebisho na kufuta taarifa.'
    }
    for domain,title,content in SEEDS:
        add(d,title,domain,'Hugo Tech starter notes (original instructional synthesis; expert review pending)','Original starter material',content+'\n\nKiswahili: '+sw[domain],'starter')
    d.run('INSERT INTO app_settings(k,v) VALUES(?,?)',('seed_knowledge_v1','yes'))
def retrieve(d,query,domains=(),limit=5):
    rows=d.all("SELECT k.id,k.content,k.ordinal,s.id AS source_id,s.title,s.domain,s.reference,s.status,s.version FROM knowledge_chunks k JOIN knowledge_sources s ON k.source_id=s.id WHERE s.status IN ('approved','starter') LIMIT 5000")
    synonyms={'ushahidi':'evidence provenance verification','kauli':'statement claim language','uchunguzi':'investigation reasoning','saikolojia':'psychology communication feelings','kiroho':'spiritual values reflection','imani':'faith belief values','mantiki':'logic reasoning cognitive','ridhaa':'consent privacy ethics','muda':'time timeline language','sauti':'audio recording media','picha':'image recording media','ukweli':'evidence corroboration truth','maadili':'ethics values fairness','kumbukumbu':'memory context','chanzo':'source evidence'}
    expanded=query+' '+' '.join(synonyms[x] for x in tokens(query) if x in synonyms)
    q=Counter(tokens(expanded))
    corp=[set(tokens(r['content'])) for r in rows]
    df=Counter(t for words in corp for t in words)
    scored=[]
    for r in rows:
        words=Counter(tokens(r['content']))
        score=sum(min(freq,2)*math.log(1+len(rows)/(1+df[t]))*(words[t]/(1+words[t])) for t,freq in q.items())
        if r['domain'].casefold() in [x.casefold() for x in domains]:
            score+=1.2
        if score>0:
            scored.append((score,r))
    return [dict(r) for _,r in sorted(scored,key=lambda x:x[0],reverse=True)[:limit]]


def seed_v3(d):
    if d.one('SELECT k FROM app_settings WHERE k=?',('seed_hld_v3',)):
        return
    items=[
      ('Acoustics','Voice signal and acoustic descriptors','https://www.nidcd.nih.gov/health/taking-care-your-voice','Vocal fold vibration, airflow and resonance produce speech. Pitch, amplitude and spectral features describe a signal, not sincerity or intent. Changes can reflect microphone placement, environment, health or speaking style. / Vipimo vya sauti si kipimo cha nia au uongo.'),
      ('Behavioural','Observed movement and geometry','https://pubmed.ncbi.nlm.nih.gov/30609913/','Visible movement and acoustic patterns are weak and unreliable indicators of deception. The same movement can have many explanations. Geometric landmarks are observations, not hidden mental states. / Miondoko haithibitishi uongo.'),
      ('Emotional prosody','Acoustics and emotional expression','https://pmc.ncbi.nlm.nih.gov/articles/PMC12231869/','Research has not established a universal mapping from acoustic features to a particular internal emotion. Use context and voluntary self-report, distinguish speakers and confirm interpretation. / Hisia zihakikiwe na maelezo ya mhusika mwenyewe.'),
      ('Spiritual','Reflection on conscience and intention','Original reflection notes, not scientific measurement','Voluntary reflection may consider conscience, truth, compassion, responsibility and intentions as described by the speaker. No frequency, AI model or gesture can verify spiritual condition or read hidden intentions. / Tafakari ya hiari kuhusu dhamiri na nia si kipimo cha kisayansi.')]
    for domain,title,source,content in items:
        add(d,title,domain,source,'Original instructional synthesis; expert review pending',content,'starter')
    d.run('INSERT INTO app_settings(k,v) VALUES(?,?)',('seed_hld_v3','yes'))
