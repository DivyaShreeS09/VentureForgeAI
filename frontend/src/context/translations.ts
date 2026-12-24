import { authTranslations } from "./authTranslations";
import type { Language } from "./LanguageContext";
import { workspaceTranslations } from "./workspaceTranslations";

export const translations: Record<Exclude<Language, "en">, Record<string, string>> = {
  hi: {
    "Question {step} of {total}": "प्रश्न {step} / {total}",

    "What is your business idea?": "आपका व्यवसाय आइडिया क्या है?",
    "Tell me what you want to offer and who might use or buy it — in your own words.":
      "अपने शब्दों में बताएं कि आप क्या पेशकश करना चाहते हैं और इसे कौन इस्तेमाल या खरीद सकता है।",
    'Example: "A subscription app that helps small clinics manage appointments."':
      'उदाहरण: "छोटे क्लिनिकों को अपॉइंटमेंट सँभालने में मदद करने वाला सब्सक्रिप्शन ऐप।"',
    "And what should I call it?": "और मैं इसे क्या नाम दूं?",
    "What should I call it?": "मैं इसे क्या नाम दूं?",

    "What are you mainly planning to build or start?": "आप मुख्य रूप से क्या बनाने या शुरू करने की योजना बना रहे हैं?",
    "A physical or local business": "एक भौतिक या स्थानीय व्यवसाय",
    "A software or online product": "एक सॉफ़्टवेयर या ऑनलाइन प्रोडक्ट",
    "A physical product or device": "एक भौतिक प्रोडक्ट या डिवाइस",
    "An online store": "एक ऑनलाइन स्टोर",
    "A service": "एक सेवा",
    "A mix of these": "इनका मिश्रण",
    "I'm not sure — help me figure it out": "मुझे यकीन नहीं है — मुझे समझने में मदद करें",

    "Who do you think will buy or use it?": "आपको क्या लगता है इसे कौन खरीदेगा या इस्तेमाल करेगा?",
    "Simple examples: students, working professionals, parents, small businesses, local customers.":
      "सरल उदाहरण: छात्र, कामकाजी पेशेवर, माता-पिता, छोटे व्यवसाय, स्थानीय ग्राहक।",
    "e.g. Working professionals near my neighbourhood": "जैसे: मेरे पड़ोस के कामकाजी पेशेवर",
    "I'm not sure yet": "मुझे अभी तक पता नहीं है",

    "Where do you want to start?": "आप कहां से शुरुआत करना चाहते हैं?",
    "My neighbourhood": "मेरा मोहल्ला",
    "My city": "मेरा शहर",
    "Anywhere in India": "भारत में कहीं भी",
    "Online / worldwide": "ऑनलाइन / दुनिया भर में",

    "How much money can you realistically start with?": "आप वास्तव में कितने पैसे से शुरुआत कर सकते हैं?",
    "Enter an amount in Indian Rupees (₹).": "भारतीय रुपये (₹) में राशि दर्ज करें।",
    "₹0 — I want to start with almost no money": "₹0 — मैं लगभग बिना पैसे के शुरुआत करना चाहता हूं",

    "What stage are you at right now?": "अभी आप किस स्टेज पर हैं?",
    "Just an idea": "अभी सिर्फ एक आइडिया है",
    "Planning how to start": "शुरुआत करने की योजना बना रहा हूं",
    "Already building or preparing": "पहले से बना/तैयार कर रहा हूं",
    "Already testing or selling": "पहले से टेस्ट या बिक्री कर रहा हूं",

    "What is the biggest thing you need help with right now?": "अभी आपको सबसे ज्यादा किस चीज़ में मदद चाहिए?",
    "Understanding if the idea can work": "यह समझना कि क्या आइडिया चल सकता है",
    "Knowing how to start": "शुरुआत कैसे करें, यह जानना",
    "Planning my budget": "अपना बजट प्लान करना",
    "Finding customers": "ग्राहक ढूंढना",
    "Growing the business": "व्यवसाय को आगे बढ़ाना",
    "I'm not sure": "मुझे पक्का नहीं पता",

    "Give it a name before we continue.": "आगे बढ़ने से पहले इसे एक नाम दें।",
    "Say a little more — at least {min} characters.": "थोड़ा और बताएं — कम से कम {min} अक्षर।",

    Back: "पीछे",
    Continue: "जारी रखें",
    "Submitting…": "सबमिट हो रहा है…",
    "Analyze my idea": "मेरे आइडिया का विश्लेषण करें",

    "Autosaved locally": "स्थानीय रूप से ऑटोसेव हो गया",
    "Could not submit this venture for analysis.": "इस वेंचर को विश्लेषण के लिए सबमिट नहीं किया जा सका।",
  },
  ta: {
    "Question {step} of {total}": "கேள்வி {step} / {total}",

    "What is your business idea?": "உங்கள் வணிக யோசனை என்ன?",
    "Tell me what you want to offer and who might use or buy it — in your own words.":
      "நீங்கள் என்ன வழங்க விரும்புகிறீர்கள், அதை யார் பயன்படுத்தலாம் அல்லது வாங்கலாம் என்பதை உங்கள் சொந்த வார்த்தைகளில் கூறுங்கள்.",
    'Example: "A subscription app that helps small clinics manage appointments."':
      'உதாரணம்: "சிறிய கிளினிக்குகள் சந்திப்புகளை நிர்வகிக்க உதவும் சந்தா செயலி."',
    "And what should I call it?": "இதை என்ன பெயரிடலாம்?",
    "What should I call it?": "இதற்கு என்ன பெயர்?",

    "What are you mainly planning to build or start?": "நீங்கள் முக்கியமாக எதை உருவாக்க அல்லது தொடங்க திட்டமிடுகிறீர்கள்?",
    "A physical or local business": "ஒரு உடல்ரீதியான அல்லது உள்ளூர் வணிகம்",
    "A software or online product": "ஒரு மென்பொருள் அல்லது ஆன்லைன் தயாரிப்பு",
    "A physical product or device": "ஒரு உடல்ரீதியான தயாரிப்பு அல்லது சாதனம்",
    "An online store": "ஒரு ஆன்லைன் கடை",
    "A service": "ஒரு சேவை",
    "A mix of these": "இவற்றின் கலவை",
    "I'm not sure — help me figure it out": "எனக்கு உறுதியாகத் தெரியவில்லை — கண்டுபிடிக்க உதவுங்கள்",

    "Who do you think will buy or use it?": "இதை யார் வாங்குவார்கள் அல்லது பயன்படுத்துவார்கள் என்று நினைக்கிறீர்கள்?",
    "Simple examples: students, working professionals, parents, small businesses, local customers.":
      "எளிய உதாரணங்கள்: மாணவர்கள், பணிபுரியும் நிபுணர்கள், பெற்றோர்கள், சிறு வணிகங்கள், உள்ளூர் வாடிக்கையாளர்கள்.",
    "e.g. Working professionals near my neighbourhood": "எ.கா. என் அருகில் உள்ள பணிபுரியும் நிபுணர்கள்",
    "I'm not sure yet": "இன்னும் எனக்குத் தெரியவில்லை",

    "Where do you want to start?": "எங்கே தொடங்க விரும்புகிறீர்கள்?",
    "My neighbourhood": "என் அக்கம்பக்கம்",
    "My city": "என் நகரம்",
    "Anywhere in India": "இந்தியாவில் எங்கு வேண்டுமானாலும்",
    "Online / worldwide": "ஆன்லைன் / உலகம் முழுவதும்",

    "How much money can you realistically start with?": "நடைமுறையில் எவ்வளவு பணத்துடன் தொடங்க முடியும்?",
    "Enter an amount in Indian Rupees (₹).": "இந்திய ரூபாயில் (₹) தொகையை உள்ளிடவும்.",
    "₹0 — I want to start with almost no money": "₹0 — நான் கிட்டத்தட்ட பணமில்லாமல் தொடங்க விரும்புகிறேன்",

    "What stage are you at right now?": "இப்போது நீங்கள் எந்த நிலையில் இருக்கிறீர்கள்?",
    "Just an idea": "இது இன்னும் ஒரு யோசனையாக மட்டுமே உள்ளது",
    "Planning how to start": "எப்படி தொடங்குவது என்று திட்டமிடுகிறேன்",
    "Already building or preparing": "ஏற்கனவே உருவாக்கி/தயார் செய்து வருகிறேன்",
    "Already testing or selling": "ஏற்கனவே சோதனை செய்கிறேன் அல்லது விற்கிறேன்",

    "What is the biggest thing you need help with right now?": "இப்போது உங்களுக்கு மிகவும் தேவைப்படும் உதவி என்ன?",
    "Understanding if the idea can work": "இந்த யோசனை வேலை செய்யுமா என்று புரிந்துகொள்வது",
    "Knowing how to start": "எப்படி தொடங்குவது என்று தெரிந்துகொள்வது",
    "Planning my budget": "என் பட்ஜெட்டை திட்டமிடுவது",
    "Finding customers": "வாடிக்கையாளர்களைக் கண்டுபிடிப்பது",
    "Growing the business": "வணிகத்தை வளர்ப்பது",
    "I'm not sure": "எனக்கு உறுதியாகத் தெரியவில்லை",

    "Give it a name before we continue.": "தொடர்வதற்கு முன் இதற்கு ஒரு பெயர் கொடுங்கள்.",
    "Say a little more — at least {min} characters.": "இன்னும் கொஞ்சம் சொல்லுங்கள் — குறைந்தது {min} எழுத்துகள்.",

    Back: "பின்செல்",
    Continue: "தொடரவும்",
    "Submitting…": "சமர்ப்பிக்கப்படுகிறது…",
    "Analyze my idea": "என் யோசனையை பகுப்பாய்வு செய்யவும்",

    "Autosaved locally": "உள்ளூரில் தானாக சேமிக்கப்பட்டது",
    "Could not submit this venture for analysis.": "இந்த வெஞ்சரை பகுப்பாய்வுக்கு சமர்ப்பிக்க முடியவில்லை.",
  },
  te: {
    "Question {step} of {total}": "ప్రశ్న {step} / {total}",

    "What is your business idea?": "మీ వ్యాపార ఆలోచన ఏమిటి?",
    "Tell me what you want to offer and who might use or buy it — in your own words.":
      "మీరు ఏమి అందించాలనుకుంటున్నారో మరియు దీన్ని ఎవరు ఉపయోగించవచ్చు లేదా కొనవచ్చో మీ సొంత మాటల్లో చెప్పండి.",
    'Example: "A subscription app that helps small clinics manage appointments."':
      'ఉదాహరణ: "చిన్న క్లినిక్‌లు అపాయింట్‌మెంట్లు నిర్వహించడానికి సహాయపడే సబ్‌స్క్రిప్షన్ యాప్."',
    "And what should I call it?": "దీనికి ఏ పేరు పెట్టాలి?",
    "What should I call it?": "దీనికి ఏ పేరు?",

    "What are you mainly planning to build or start?": "మీరు ప్రధానంగా దేనిని నిర్మించాలని లేదా ప్రారంభించాలని అనుకుంటున్నారు?",
    "A physical or local business": "ఒక భౌతిక లేదా స్థానిక వ్యాపారం",
    "A software or online product": "ఒక సాఫ్ట్‌వేర్ లేదా ఆన్‌లైన్ ఉత్పత్తి",
    "A physical product or device": "ఒక భౌతిక ఉత్పత్తి లేదా పరికరం",
    "An online store": "ఒక ఆన్‌లైన్ స్టోర్",
    "A service": "ఒక సేవ",
    "A mix of these": "వీటి మిశ్రమం",
    "I'm not sure — help me figure it out": "నాకు ఖచ్చితంగా తెలియదు — తెలుసుకోవడంలో సహాయం చేయండి",

    "Who do you think will buy or use it?": "దీన్ని ఎవరు కొంటారు లేదా వాడతారు అని మీరు అనుకుంటున్నారు?",
    "Simple examples: students, working professionals, parents, small businesses, local customers.":
      "సాధారణ ఉదాహరణలు: విద్యార్థులు, ఉద్యోగులు, తల్లిదండ్రులు, చిన్న వ్యాపారాలు, స్థానిక కస్టమర్లు.",
    "e.g. Working professionals near my neighbourhood": "ఉదా. నా పరిసరాల్లోని ఉద్యోగులు",
    "I'm not sure yet": "నాకు ఇంకా తెలియదు",

    "Where do you want to start?": "మీరు ఎక్కడ మొదలుపెట్టాలనుకుంటున్నారు?",
    "My neighbourhood": "నా పరిసర ప్రాంతం",
    "My city": "నా నగరం",
    "Anywhere in India": "భారతదేశంలో ఎక్కడైనా",
    "Online / worldwide": "ఆన్‌లైన్ / ప్రపంచవ్యాప్తంగా",

    "How much money can you realistically start with?": "వాస్తవంగా మీరు ఎంత డబ్బుతో మొదలుపెట్టగలరు?",
    "Enter an amount in Indian Rupees (₹).": "భారతీయ రూపాయల్లో (₹) మొత్తాన్ని నమోదు చేయండి.",
    "₹0 — I want to start with almost no money": "₹0 — నేను దాదాపు డబ్బు లేకుండా మొదలుపెట్టాలనుకుంటున్నాను",

    "What stage are you at right now?": "ప్రస్తుతం మీరు ఏ దశలో ఉన్నారు?",
    "Just an idea": "ఇది ఇంకా ఒక ఆలోచన మాత్రమే",
    "Planning how to start": "ఎలా మొదలుపెట్టాలో ప్లాన్ చేస్తున్నాను",
    "Already building or preparing": "ఇప్పటికే తయారు చేస్తున్నాను/సిద్ధం చేస్తున్నాను",
    "Already testing or selling": "ఇప్పటికే పరీక్షిస్తున్నాను లేదా అమ్ముతున్నాను",

    "What is the biggest thing you need help with right now?": "ప్రస్తుతం మీకు అత్యంత అవసరమైన సహాయం ఏమిటి?",
    "Understanding if the idea can work": "ఈ ఆలోచన పనిచేస్తుందో లేదో అర్థం చేసుకోవడం",
    "Knowing how to start": "ఎలా మొదలుపెట్టాలో తెలుసుకోవడం",
    "Planning my budget": "నా బడ్జెట్‌ను ప్లాన్ చేయడం",
    "Finding customers": "కస్టమర్లను కనుగొనడం",
    "Growing the business": "వ్యాపారాన్ని పెంచడం",
    "I'm not sure": "నాకు ఖచ్చితంగా తెలియదు",

    "Give it a name before we continue.": "కొనసాగించే ముందు దీనికి ఒక పేరు పెట్టండి.",
    "Say a little more — at least {min} characters.": "కొంచెం ఎక్కువ చెప్పండి — కనీసం {min} అక్షరాలు.",

    Back: "వెనక్కి",
    Continue: "కొనసాగించు",
    "Submitting…": "సమర్పిస్తోంది…",
    "Analyze my idea": "నా ఆలోచనను విశ్లేషించండి",

    "Autosaved locally": "స్థానికంగా ఆటోసేవ్ చేయబడింది",
    "Could not submit this venture for analysis.": "ఈ వెంచర్‌ను విశ్లేషణ కోసం సమర్పించలేకపోయాము.",
  },
};

for (const code of ["hi", "ta", "te"] as const) {
  Object.assign(translations[code], authTranslations[code]);
}
for (const [english, hi, ta, te] of workspaceTranslations) {
  translations.hi[english] = hi;
  translations.ta[english] = ta;
  translations.te[english] = te;
}
