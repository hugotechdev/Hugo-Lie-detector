# HUGO Interview Intelligence 5.4.1

- Ukurasa wa mahojiano umegawanywa kwa hatua nne: Andaa, Rekodi, Mazungumzo, Ripoti.
- Hakuna APK mpya. App ya 5.4.0 inapata muonekano huu yenyewe.

# 5.4.0

Toleo hili lina kila kitu cha 5.3.0. Kama hukupakia 5.3.0, pakia hili moja kwa moja.

## Mpya kwenye 5.4.0
- Video na sauti kamili zinabaki kwenye kifaa kilichorekodi.
- Sauti inapita kwenye server kwa vipande vya dakika moja. Kila kipande kinafutwa maandishi yake yakiwa tayari.
- App mpya ya Android inaweka rekodi kwenye Downloads, folda ya HUGO Interview. Kwenye browser kuna kitufe cha "Hifadhi kwenye mafaili".
- Kila rekodi ina alama ya kipekee (SHA-256). "Kagua faili la rekodi" inaonyesha kama faili limebadilishwa.
- Mtandao ukikatika, app ikifungwa au server ikiwaka upya, simu inatuma tena sauti iliyobaki.
- Kurekodi moja kwa moja kwenye ukurasa wa Ushahidi kumeondolewa, kwa sababu kulihifadhi rekodi kwenye server. Kupakia faili la ushahidi kunabaki.
- Rekodi za zamani zilizopo kwenye server hazijaguswa. Zinabaki hadi uzifute.
- APK mpya: 5.4.0 (build 49).

## Hayajajaribiwa
Kujenga APK, simu halisi, iPhone, OpenAI halisi na Railway.

# 5.3.0

## Kabla ya kupakia
1. Fanya backup ya PostgreSQL kwenye Railway.
2. Usibadilishe DATA_ENCRYPTION_KEY wala SESSION_SECRET.
3. Acha .github/workflows, variables za Railway na signing keys kama zilivyo.
4. Service ya Railway iwe na angalau GB 1 ya memory. Ujenzi wa kwanza utachukua muda zaidi kwa sababu unapakua model za sauti na uso.

## Mpya kwenye 5.3.0
- Skrini mpya ya kurekodi: hali, muda, maneno ya sasa, swali linalofuata na vitufe vitatu.
- Video: alama za uso, na mistari ya sauti, mwendo wa uso, macho na mwili. Vinapimwa ndani ya simu; picha haitumwi kwa ajili ya vipimo.
- Washiriki wanajitambulisha kwa sauti: wahojaji hadi 3 na mhojiwa 1.
- Mazungumzo yanagawanywa kwa msemaji. Unarekebisha, kisha unathibitisha.
- Kauli zisizokubaliana zinatafutwa kwa Kiswahili na Kiingereza. Baada ya kuthibitisha, kauli za mhojiwa tu ndizo zinalinganishwa. Wakati wa kurekodi, tahadhari ni rasimu.
- OpenAI: gpt-transcribe kwa maandishi na gpt-6-luna kwa mapendekezo. Majina ya model za zamani kwenye variables yanabadilishwa yenyewe.
- Wateja wataombwa kukubali masharti mapya.

## Faili za zamani za kufuta GitHub kama bado zipo
app/static/login.html, tests/test_basic.py, tests/test_flow.py, scripts/make_mobile_preview.py, scripts/make_public_preview.py, tests/mobile_preview_check.mjs

## Variables mpya (si lazima kuziweka; Dockerfile inaziweka)
HLD_SPEAKER_MODELS, HLD_FACE_FILES

## Hayajajaribiwa
OpenAI halisi, ujenzi wa Docker na Railway, simu halisi, iPhone, na sauti za watu halisi wa Kiswahili.

# 5.2.1

- Ukurasa wa Wateja kwa super admin: subscription, siku zilizobaki, malipo ya mwezi, matumizi na shughuli za kila mteja.
- Ongeza muda na rekodi malipo kwa hatua moja. Muda huongezwa kuanzia tarehe ya mwisho iliyopo, au leo kama umeisha.
- Super admin anaongeza watumiaji wa mteja, anabadili jukumu, anaweka nenosiri jipya na kuwazima. Kila tukio linaonekana kwenye historia ya mteja.
- Maudhui ya kesi za wateja hayaonyeshwi kwa super admin.
- Toleo hili halihitaji APK mpya.

# 5.2.0

Badala ya HUGO LIE DETECTOR 5.1.2. Faili hizi zinachukua nafasi ya zilizopo kwenye repo ileile ya GitHub.

## Kabla ya kupakia
1. Fanya backup ya PostgreSQL kwenye Railway. Toleo hili linasimba kauli, maswali na majibu ya zamani mara linapowashwa, na toleo la 5.1.2 haliwezi kuzisoma tena.
2. Usibadilishe DATA_ENCRYPTION_KEY wala SESSION_SECRET. Zikibadilika, taarifa zilizosimbwa hazitasomeka.
3. Acha folda ya .github/workflows, variables za Railway na signing keys kama zilivyo.

## Yaliyobadilika
- Jina, logo na rangi mpya kwenye web, PWA, ripoti na app.
- Rekodi huhifadhiwa kwenye kifaa kila sekunde hadi server ithibitishe. Simu ikiingia au app ikifungwa, zinaonekana kwenye "Rekodi ambazo hazijatumwa".
- Usajili wa wazi umeondolewa. "Omba demo" inaleta maombi kwenye Wateja na malipo.
- Wateja wote wanakubali masharti kabla ya kutumia. Maandishi yako app/static/terms.html. Ukiyabadilisha, badilisha pia TERMS_VERSION kwenye app/main.py ili wakubali upya.
- Akaunti binafsi ina mtumiaji mmoja.
- Reviewer anaweza kuhakiki kauli na ushahidi alioshirikishwa.
- Kesi iliyofungwa haibadilishwi hadi ifunguliwe tena.
- Kubadili nenosiri kunahitaji nenosiri la sasa. Mipaka ya kuingia inahesabiwa kwa IP halisi ya mtumiaji (X-Real-IP ya Railway).
- Unaweza kumwekea admin wa mteja nenosiri jipya; tukio linaonekana kwenye historia yake.
- Kauli, wasemaji, vyanzo, maswali, majibu na malengo ya mahojiano husimbwa.
- Video na sauti zinachezwa kwa vipande (byte ranges), kama iPhone inavyohitaji.
- App mpya inapakua ripoti kupitia browser ya simu kwa kiungo cha mara moja cha dakika 2.
- Ukurasa wa Wateja ulikuwa unashindwa kwenye PostgreSQL; umerekebishwa.

## Yaliyoachwa kwa makusudi
Jina la faili Hugo-Lie-Detector.apk, repo ya GitHub, domain na cookie havijabadilika, kwa sababu workflows na app zilizosakinishwa zinavitegemea.

## Majaribio
- Python 37, kurasa 24 (Kiswahili na Kiingereza), PostgreSQL 16, na Chromium halisi yenye maikrofoni na kamera za majaribio.
- Hayajafanyika: kujenga APK/IPA, simu halisi, iPhone, OpenAI live na Railway.
