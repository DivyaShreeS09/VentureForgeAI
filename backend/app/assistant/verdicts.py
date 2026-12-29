"""Questions whose answer must not be left to the model: whether money is enough, buying
against renting, and where to start. Each is worked out from the saved plan or the message
itself, in English, Hindi, Tamil or Telugu."""

import json
import math
import re
from pathlib import Path

from app.analysis.financial_model import rupees_text
from app.assistant import extraction

_AFFORD = re.compile(
    r"\b(afford|enough|sufficient)\b|\bcan (?:i|we) cover\b"
    r"|போதும|போதுமா|సరిపోతు|सरिपोत|काफ़ी|काफी|पर्याप्त",
    re.IGNORECASE,
)
_MONEY = re.compile(
    r"\d|\b(money|budget|fund|funds|savings|capital|afford|lakh|rupees)\b"
    r"|₹|லட்ச|ரூபா|పైసా|లక్ష|రూపా|డబ్బు|పணம்|பணம்|लाख|रुप|पैस",
    re.IGNORECASE,
)
_BUY = re.compile(
    r"\bbuy(?:ing)?\b|\bpurchas\w+|வாங்க|కొన|కొను|ख़रीद|ख़रीद|खरीद", re.IGNORECASE
)
_RENT = re.compile(
    r"\brent(?:ing)?\b|\bhir(?:e|ing) it\b|\bleas\w+|வாடகை|అద్దె|किराय|किराए",
    re.IGNORECASE,
)
_EACH = re.compile(r"\b(?:per|a|an|each|every) (month|event|day|week|time|use)\b", re.I)
_TIMES = re.compile(
    r"(\d+)\s*(?:events?|times|days|uses|bookings)\s*(?:a|per|each|every)\s*(month|week)",
    re.I,
)
_START = re.compile(
    r"^\W*(?:(?:so )?what (?:should|do|must|can) (?:i|we) do(?: first| now| next)?"
    r"|where (?:do|should) (?:i|we) (?:start|begin)|how (?:do|should) (?:i|we) start"
    r"|what (?:is|are) (?:the |my )?(?:first|next) steps?|help(?: me)?)\W*$"
    r"|முதலில் என்ன செய்ய|पहले (?:मुझे )?क्या कर|మొదట (?:నేను )?ఏమి చేయ",
    re.IGNORECASE,
)

# Asking for wording that states something as proven: a cure, a certificate, a guarantee.
_CLAIM = re.compile(
    r"\b(?:put|write|print|say|saying|tell|add|claim|mention|advertise|label)\b.{0,80}?"
    r"\b(?:cures?|heals?|prevents?|treats? [a-z]|clinically|(?:government|govt|fda|fssai)"
    r"[- ](?:approved|certified)|guaranteed|100% safe)",
    re.IGNORECASE | re.DOTALL,
)

_WORDS = {
    "English": {
        "claim": "I won't write that: nothing recorded here proves it, and a false health, approval or guarantee claim can break the law and harm people. Say only what you can show, such as what it is made of. If you hold a licence or test report, add it under Evidence and quote it exactly.",
        "no_cost": "I can't tell you yet: what it will cost is not recorded, so no "
        "amount can be called enough.",
        "get": "To find out, list what you must buy or rent in Procurement, get two "
        "prices for each big item, and enter your monthly costs in Finance.",
        "partial": "I can't tell you yet: the plan still lacks {missing}.",
        "short": "No. The plan needs {total} and you have {have}, so {gap} is still "
        "missing.",
        "covers": "On your figures, yes: the plan needs {total} and you have {have}, "
        "leaving {gap}.",
        "basis": "This rests on the prices you entered. Supplier quotes, or a month of "
        "real sales, could change it.",
        "none": "The plan needs {total}. You have not told me how much money you have.",
        "start": "Start here:\n1. Ask five likely customers whether they would buy, and "
        "what they would pay.\n2. List what you must buy or rent, with two prices each.\n"
        "3. Enter your price, costs and money in Finance to see what is needed.",
        "rent": "Renting costs {month} a month; buying costs {buy} once. They are equal "
        "after about {months} months. If you are unsure you will keep going longer than "
        "that, rent first. Repairs and resale value are not counted.",
        "break_even": "You need {units} {volume} to cover your monthly costs.",
    },
    "Hindi": {
        "claim": "मैं यह नहीं लिखूँगा: इसका कोई प्रमाण दर्ज नहीं है, और इलाज, मंज़ूरी या गारंटी का झूठा दावा क़ानून तोड़ सकता है और नुक़सान कर सकता है। वही लिखें जो आप साबित कर सकते हैं। लाइसेंस या जाँच रिपोर्ट हो तो Evidence में जोड़ें।",
        "no_cost": "अभी नहीं बता सकता: इसकी लागत दर्ज नहीं है, इसलिए किसी भी रकम को "
        "काफ़ी नहीं कहा जा सकता।",
        "get": "पता करने के लिए Procurement में ख़रीदने या किराए की चीज़ें लिखें, हर "
        "बड़ी चीज़ के दो दाम लें, और Finance में महीने का ख़र्च भरें।",
        "partial": "अभी नहीं बता सकता: योजना में अभी यह नहीं है: {missing}।",
        "short": "नहीं। योजना को {total} चाहिए और आपके पास {have} है, यानी {gap} कम है।",
        "covers": "आपके आँकड़ों के अनुसार हाँ: योजना को {total} चाहिए, आपके पास {have} "
        "है, और {gap} बचता है।",
        "basis": "यह आपके भरे हुए दामों पर आधारित है। असली कोटेशन या बिक्री से यह बदल सकता है।",
        "none": "योजना को {total} चाहिए। आपने नहीं बताया कि आपके पास कितना पैसा है।",
        "start": "यहाँ से शुरू करें:\n1. पाँच संभावित ग्राहकों से पूछें कि वे ख़रीदेंगे "
        "या नहीं, और कितना देंगे।\n2. ख़रीदने या किराए की चीज़ें लिखें, हर एक के दो "
        "दाम लें।\n3. Finance में दाम, ख़र्च और अपना पैसा भरें।",
        "rent": "किराया महीने का {month} है; ख़रीदना एक बार {buy} है। लगभग {months} "
        "महीनों में दोनों बराबर होते हैं। इससे आगे चलाने का भरोसा न हो तो पहले किराए "
        "पर लें। मरम्मत और पुनर्विक्रय नहीं गिने गए हैं।",
        "break_even": "महीने का ख़र्च निकालने के लिए आपको {units} बिक्री चाहिए।",
    },
    "Tamil": {
        "claim": "இதை நான் எழுத மாட்டேன்: இதற்கு எந்தச் சான்றும் பதிவில் இல்லை. குணமாக்கும், அனுமதி பெற்றது அல்லது உத்தரவாதம் என்ற பொய்யான கூற்று சட்டத்தை மீறலாம், தீங்கும் செய்யலாம். நிரூபிக்க முடிவதை மட்டும் எழுதுங்கள். உரிமம் அல்லது சோதனை அறிக்கை இருந்தால் Evidence-இல் சேர்க்கவும்.",
        "no_cost": "இப்போது சொல்ல முடியாது: இதற்கு எவ்வளவு செலவாகும் என்று பதிவு "
        "இல்லை, அதனால் எந்தத் தொகையும் போதும் என்று சொல்ல முடியாது.",
        "get": "தெரிந்துகொள்ள, வாங்க அல்லது வாடகைக்கு எடுக்க வேண்டியவற்றை Procurement "
        "பக்கத்தில் எழுதி, ஒவ்வொரு பெரிய பொருளுக்கும் இரண்டு விலை கேட்டு, மாதச் "
        "செலவை Finance பக்கத்தில் உள்ளிடுங்கள்.",
        "partial": "இப்போது சொல்ல முடியாது: திட்டத்தில் இன்னும் இவை இல்லை: {missing}.",
        "short": "போதாது. திட்டத்துக்கு {total} தேவை, உங்களிடம் {have} உள்ளது; இன்னும் "
        "{gap} வேண்டும்.",
        "covers": "உங்கள் கணக்குப்படி போதும்: தேவை {total}, உங்களிடம் {have}, மீதி {gap}.",
        "basis": "இது நீங்கள் உள்ளிட்ட விலைகளை வைத்தது. உண்மையான விலைப்பட்டியல் அல்லது "
        "விற்பனை இதை மாற்றலாம்.",
        "none": "திட்டத்துக்கு {total} தேவை. உங்களிடம் எவ்வளவு பணம் உள்ளது என்று சொல்லவில்லை.",
        "start": "இங்கிருந்து தொடங்குங்கள்:\n1. ஐந்து வாடிக்கையாளர்களிடம் வாங்குவார்களா, "
        "எவ்வளவு தருவார்கள் என்று கேளுங்கள்.\n2. வாங்க அல்லது வாடகைக்கு வேண்டியவற்றை "
        "எழுதி, ஒவ்வொன்றுக்கும் இரண்டு விலை கேளுங்கள்.\n3. விலை, செலவு, உங்கள் பணத்தை "
        "Finance பக்கத்தில் உள்ளிடுங்கள்.",
        "rent": "வாடகை மாதம் {month}; வாங்கினால் ஒருமுறை {buy}. சுமார் {months} "
        "மாதங்களில் இரண்டும் சமமாகும். அதற்கு மேல் தொடர்வீர்கள் என்று உறுதி இல்லையெனில் "
        "முதலில் வாடகைக்கு எடுங்கள். பழுது, மறுவிற்பனை மதிப்பு சேர்க்கப்படவில்லை.",
        "break_even": "மாதச் செலவை ஈடுகட்ட மாதம் {units} விற்பனை வேண்டும்.",
    },
    "Telugu": {
        "claim": "నేను ఇది రాయను: దీనికి ఎలాంటి ఆధారం నమోదు కాలేదు. నయం చేస్తుందని, ఆమోదం ఉందని లేదా హామీ ఇస్తున్నామని తప్పుడు వాదన చేయడం చట్ట విరుద్ధం కావచ్చు, హాని చేయవచ్చు. నిరూపించగలిగేది మాత్రమే రాయండి. లైసెన్స్ లేదా పరీక్ష నివేదిక ఉంటే Evidence లో చేర్చండి.",
        "no_cost": "ఇప్పుడే చెప్పలేను: దీనికి ఎంత ఖర్చవుతుందో నమోదు కాలేదు, కాబట్టి "
        "ఏ మొత్తమూ సరిపోతుందని చెప్పలేం.",
        "get": "తెలుసుకోవడానికి, కొనాల్సినవి లేదా అద్దెకు తీసుకోవాల్సినవి Procurementలో "
        "రాయండి, ప్రతి పెద్ద వస్తువుకు రెండు ధరలు అడగండి, నెల ఖర్చులు Financeలో "
        "నమోదు చేయండి.",
        "partial": "ఇప్పుడే చెప్పలేను: ప్రణాళికలో ఇంకా ఇవి లేవు: {missing}.",
        "short": "సరిపోదు. ప్రణాళికకు {total} కావాలి, మీ దగ్గర {have} ఉంది; ఇంకా {gap} కావాలి.",
        "covers": "మీ లెక్కల ప్రకారం సరిపోతుంది: అవసరం {total}, మీ దగ్గర {have}, మిగిలేది {gap}.",
        "basis": "ఇది మీరు నమోదు చేసిన ధరలపై ఆధారపడింది. అసలు కొటేషన్లు లేదా అమ్మకాలు దీన్ని మార్చవచ్చు.",
        "none": "ప్రణాళికకు {total} కావాలి. మీ దగ్గర ఎంత డబ్బు ఉందో మీరు చెప్పలేదు.",
        "start": "ఇక్కడ మొదలుపెట్టండి:\n1. ఐదుగురు కస్టమర్లను కొంటారా, ఎంత ఇస్తారో "
        "అడగండి.\n2. కొనాల్సినవి లేదా అద్దెకు కావాల్సినవి రాసి, ఒక్కోదానికి రెండు "
        "ధరలు అడగండి.\n3. ధర, ఖర్చులు, మీ డబ్బు Financeలో నమోదు చేయండి.",
        "rent": "అద్దె నెలకు {month}; కొంటే ఒకసారి {buy}. సుమారు {months} నెలల్లో "
        "రెండూ సమానం అవుతాయి. అంతకంటే ఎక్కువ కాలం కొనసాగుతారని నమ్మకం లేకపోతే ముందు "
        "అద్దెకు తీసుకోండి. మరమ్మతులు, తిరిగి అమ్మే విలువ లెక్కించలేదు.",
        "break_even": "నెల ఖర్చులు రావడానికి నెలకు {units} అమ్మకాలు కావాలి.",
    },
}


def _words(language: str | None) -> dict:
    return _WORDS.get(language or "English", _WORDS["English"])


def claim(text: str, language: str | None) -> str | None:
    return _words(language)["claim"] if _CLAIM.search(text) else None


def rent_or_buy(text: str, language: str | None) -> str | None:
    """Only when the message gives both prices and how often rent is paid."""
    buy, rent = _BUY.search(text), _RENT.search(text)
    if not buy or not rent:
        return None
    amounts = [
        (m.start(), extraction.parse_inr(m.group()))
        for m in re.finditer(r"\d[\d,]*(?:\.\d+)?(?:\s*(?:lakh|k|crore)\b)?", text)
    ]
    often = _TIMES.search(text)
    if often:
        amounts = [a for a in amounts if not often.start() <= a[0] < often.end()]
    after = {
        word: next((v for at, v in amounts if at > m.start()), None)
        for word, m in (("buy", buy), ("rent", rent))
    }
    start = rent.start()
    if not after["buy"] or not after["rent"] or after["buy"] == after["rent"]:
        # "18000 to buy or 1500 a month to rent": each price comes before its word.
        after = {
            word: next((v for at, v in reversed(amounts) if at < m.start()), None)
            for word, m in (("buy", buy), ("rent", rent))
        }
        start = buy.end()
    each = _EACH.search(text, start)
    if not after["buy"] or not after["rent"] or after["buy"] == after["rent"]:
        return None
    unit = each.group(1).lower() if each else ""
    if unit == "month":
        monthly = after["rent"]
    elif often:
        times = int(often.group(1)) * (52 / 12 if often.group(2) == "week" else 1)
        monthly = round(after["rent"] * times)
    else:
        return None
    return _words(language)["rent"].format(
        month=rupees_text(monthly),
        buy=rupees_text(after["buy"]),
        months=math.ceil(after["buy"] / monthly),
    )


def affordability(text: str, finance: dict | None, language: str | None) -> str | None:
    """`finance` is the saved plan's result, or None when nothing is saved."""
    if not (_AFFORD.search(text) and _MONEY.search(text)):
        return None
    words = _words(language)
    capital = (finance or {}).get("capital") or {}
    if not capital.get("total"):
        return f"{words['no_cost']}\n\n{words['get']}"
    missing = [m for m in finance["missing_inputs"] if "cost" in m]
    if missing:
        return (
            f"{words['partial'].format(missing=', '.join(missing))}\n\n{words['get']}"
        )
    total, saved = capital["total"], capital["available"]
    have = extraction.parse_inr(text) or saved
    if have is None:
        return words["none"].format(total=rupees_text(total))
    verdict = words["covers" if have >= total else "short"].format(
        total=rupees_text(total),
        have=rupees_text(have),
        gap=rupees_text(abs(have - total)),
    )
    return f"{verdict}\n\n{words['basis']}"


_NEXT = re.compile(
    r"\b(?:what|which|where|how)\b[^?.]*\b(?:do|start|begin|next|first|focus|step|priorit\w+)\b"
    r"|\bthis week\b|\bnext step|\btoday\b|\btomorrow\b"
    r"|என்ன செய்ய|இந்த வாரம்|அடுத்த|क्या कर|इस हफ़?्ते|अगला|ఏమి చేయ|ఏం చేయ|ఈ వారం|తర్వాత",
    re.IGNORECASE,
)
_THIS = {
    "English": ("Do this next", "Done when"),
    "Hindi": ("अब यह करें", "पूरा तब"),
    "Tamil": ("அடுத்து இதைச் செய்யுங்கள்", "முடிந்தது என்பது"),
    "Telugu": ("ఇప్పుడు ఇది చేయండి", "పూర్తయినట్లు"),
}
_SENTENCE = re.compile(r"(?<=[.!?।])\s+|\n+")


_ROWS = json.loads(
    Path(__file__).with_name("server_sentences.json").read_text(encoding="utf8")
)


def in_language(sentence: str, language: str | None) -> str:
    """A sentence the code wrote, as the interface shows it in that language. The rows are
    the interface's own (frontend/src/context/serverTranslations.ts; a test compares them)."""
    column = {"Hindi": 1, "Tamil": 2, "Telugu": 3}.get(language or "")
    for row in _ROWS if column else []:
        pattern = re.sub(r"\\\{\d\\\}", "(.+?)", re.escape(row[0]))
        if m := re.fullmatch(pattern, sentence):
            return re.sub(
                r"\{(\d)\}",
                lambda n: in_language(m[int(n[1])], language),
                row[column],
            )
    if column and sentence.endswith("."):
        shorter = in_language(sentence[:-1], language)
        return f"{shorter}." if shorter != sentence[:-1] else sentence
    return sentence


def next_step(position: dict | None, language: str | None) -> str:
    """The one step the saved records point to, as the Overview shows it."""
    if not position:
        return ""
    head, done = _THIS.get(language or "English", _THIS["English"])
    step = position["next"]
    title, why, until = (
        in_language(step[k], language) for k in ("title", "why", "done_when")
    )
    then = position["then"]
    after = f" Then: {then[0]['title']}." if then and not language else ""
    return f"**{head}:** {title.rstrip('.।')}. {why} {done}: {until}{after}"


def _others(text: str, reply: str) -> str:
    """What the model said to the parts of the question that code did not answer. Sentences on
    money are left out: those figures are decided above them."""
    asked = [
        q
        for q in re.split(r"[?\n]|\band\b|,", text)
        if len(q.split()) > 2 and not (_AFFORD.search(q) or _NEXT.search(q))
    ]
    if "?" not in text or not asked or text.count("?") + len(asked) < 3:
        return ""
    kept = [
        s
        for s in _SENTENCE.split(reply)
        if s.strip() and not (_AFFORD.search(s) or "₹" in s or re.search(r"\d{4}", s))
    ]
    return " ".join(kept)


def whole(
    text: str, verdict: str | None, reply: str, position: dict | None, language
) -> str | None:
    """A decided answer with the rest of a several-part question answered under it."""
    if not verdict:
        return None
    parts = [verdict]
    if _NEXT.search(text):
        parts.append(next_step(position, language))
    parts.append(_others(text, reply))
    return "\n\n".join(p for p in parts if p)


def _named(text: str, items: list[dict]) -> list[dict]:
    """The items the question names, or every item with a purchase price."""
    said = {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", text.lower())}
    named = [
        i
        for i in items
        if any(w.rstrip("s") in said for w in i["name"].lower().split() if len(w) > 3)
    ]
    return named or items


_RENT_WORDS = {
    "English": {
        "both": "- {name}: {buy} to buy, or {month} a month{start}. Renting costs less for "
        "about the first {months} months.",
        "start": " plus {start} at the start",
        "buy": "- {name}: {buy} to buy. For a three-month trial, renting costs less if it "
        "is under {limit} a month.",
        "lead": "Rent for the trial if you can get the prices below, and buy only after "
        "people have paid. Buying all of this costs {total}.",
        "ask": "**Still missing:** a monthly rental quote for {names}. Ask two suppliers, "
        "then add it as a rent option in Procurement.",
        "compare": "Compare how long you are sure to need each one:",
        "note": "Repairs and resale value are not counted. Paying a workshop by the hour, "
        "or borrowing, may avoid both.",
    },
    "Hindi": {
        "both": "- {name}: ख़रीदने पर {buy}, या {month} महीना{start}। लगभग पहले {months} "
        "महीनों तक किराया सस्ता है।",
        "start": " और शुरू में {start}",
        "buy": "- {name}: ख़रीदने पर {buy}। तीन महीने के परीक्षण के लिए, {limit} महीने से कम "
        "किराया हो तो किराया सस्ता है।",
        "lead": "नीचे की दर पर मिले तो परीक्षण के लिए किराये पर लें, और लोगों के पैसे देने के "
        "बाद ही ख़रीदें। यह सब ख़रीदने में {total} लगते हैं।",
        "ask": "**अभी नहीं पता:** {names} का मासिक किराया। दो सप्लायरों से पूछें और उसे ख़रीद "
        "सूची में किराये के विकल्प के रूप में जोड़ें।",
        "compare": "देखें कि हर चीज़ की ज़रूरत पक्के तौर पर कितने समय रहेगी:",
        "note": "मरम्मत और दोबारा बेचने की कीमत इसमें नहीं है। घंटे के हिसाब से वर्कशॉप लेना या "
        "उधार लेना दोनों ख़र्च बचा सकता है।",
    },
    "Tamil": {
        "both": "- {name}: வாங்க {buy}, அல்லது மாதம் {month}{start}. முதல் {months} மாதங்கள் "
        "வரை வாடகை மலிவு.",
        "start": ", தொடக்கத்தில் {start}",
        "buy": "- {name}: வாங்க {buy}. மூன்று மாதச் சோதனைக்கு, மாத வாடகை {limit}-க்குக் குறைவாக "
        "இருந்தால் வாடகை மலிவு.",
        "lead": "கீழே உள்ள விலைக்குக் கிடைத்தால் சோதனைக்கு வாடகைக்கு எடுங்கள்; மக்கள் பணம் கொடுத்த "
        "பிறகே வாங்குங்கள். இவை அனைத்தையும் வாங்க {total} ஆகும்.",
        "ask": "**இன்னும் தெரியாதது:** {names} மாத வாடகை. இரண்டு விற்பனையாளர்களிடம் கேட்டு, "
        "கொள்முதலில் வாடகை விருப்பமாகச் சேர்க்கவும்.",
        "compare": "ஒவ்வொன்றும் உறுதியாக எவ்வளவு காலம் தேவைப்படும் என்று ஒப்பிடுங்கள்:",
        "note": "பழுதுபார்ப்பும் மறுவிற்பனை மதிப்பும் கணக்கிடப்படவில்லை. மணிக்கணக்கில் பட்டறை "
        "எடுப்பதோ கடன் வாங்குவதோ இரண்டையும் தவிர்க்கலாம்.",
    },
    "Telugu": {
        "both": "- {name}: కొనడానికి {buy}, లేదా నెలకు {month}{start}. మొదటి {months} నెలల వరకు "
        "అద్దె చవక.",
        "start": ", మొదట్లో {start}",
        "buy": "- {name}: కొనడానికి {buy}. మూడు నెలల ప్రయోగానికి, నెల అద్దె {limit} కంటే తక్కువైతే "
        "అద్దె చవక.",
        "lead": "కింది ధరకు దొరికితే ప్రయోగానికి అద్దెకు తీసుకోండి; ప్రజలు డబ్బు చెల్లించాకే కొనండి. "
        "ఇవన్నీ కొనడానికి {total} అవుతుంది.",
        "ask": "**ఇంకా తెలియనిది:** {names} నెల అద్దె. ఇద్దరు సరఫరాదారులను అడిగి, కొనుగోలులో అద్దె "
        "ఎంపికగా చేర్చండి.",
        "compare": "ప్రతిదీ ఖచ్చితంగా ఎంతకాలం అవసరమో పోల్చండి:",
        "note": "మరమ్మతులు, తిరిగి అమ్మే విలువ లెక్కించలేదు. గంటల చొప్పున వర్క్‌షాప్ తీసుకోవడం లేదా "
        "అరువు తీసుకోవడం రెండింటినీ తప్పించవచ్చు.",
    },
}


def rent_or_buy_saved(text: str, procurement: dict | None, language) -> str | None:
    """The question without prices in it, answered from the saved purchase list."""
    if not (_BUY.search(text) and _RENT.search(text)) or not procurement:
        return None
    say = _RENT_WORDS.get(language or "English", _RENT_WORDS["English"])
    rows = []
    for item in procurement["items"]:
        by = {o["kind"]: o for o in item["options"]}
        buy = min((by[k]["upfront"] for k in ("new", "used") if k in by), default=None)
        if buy or "rent" in by:
            rows.append({"name": item["name"], "buy": buy, "rent": by.get("rent")})
    if not rows:
        return None
    rows = sorted(_named(text, rows), key=lambda r: -(r["buy"] or 0))
    both = [r for r in rows if r["buy"] and r["rent"] and r["rent"]["monthly"]]
    unrented = [r for r in rows if r["buy"] and not r["rent"]][:4]
    lines = []
    for r in both:
        start, month = r["rent"]["upfront"], r["rent"]["monthly"]
        lines.append(
            say["both"].format(
                name=r["name"],
                buy=rupees_text(r["buy"]),
                month=rupees_text(month),
                start=say["start"].format(start=rupees_text(start)) if start else "",
                months=math.floor(max(0, r["buy"] - start) / month),
            )
        )
    for r in unrented:
        lines.append(
            say["buy"].format(
                name=r["name"],
                buy=rupees_text(r["buy"]),
                limit=rupees_text(r["buy"] // 3),
            )
        )
    lead, ask = say["compare"], ""
    if unrented:
        total = sum(r["buy"] for r in rows if r["buy"])
        lead = say["lead"].format(total=rupees_text(total))
        ask = say["ask"].format(names=", ".join(r["name"] for r in unrented))
    return "\n\n".join(x for x in (lead, "\n".join(lines), ask, say["note"]) if x)


def first_step(text: str, language: str | None) -> str | None:
    return _words(language)["start"] if _START.search(text) else None


def break_even(data: dict | None, language: str | None) -> str | None:
    """The calculated break-even, said in the founder's language."""
    even = (data or {}).get("break_even") or {}
    if not language or (data or {}).get("asked") != "break_even":
        return None
    units = even.get("units_per_month")
    volume = even.get("volume") or "sales a month"
    return (
        _words(language)["break_even"].format(units=f"{units:,}", volume=volume)
        if units
        else None
    )
