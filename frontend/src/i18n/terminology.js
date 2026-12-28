/**
 * Reusable bilingual agricultural terminology dictionary (EN / MR / HI).
 * Displays regional terms alongside English technical terms with simple farmer-friendly explanations.
 * Extensible: add new regional language keys (e.g. "gu", "kn", "ta") without modifying UI components.
 */

export const TERMINOLOGY = {
  soil_ph: {
    en: "Soil pH",
    mr: "मातीचा सामू (pH)",
    hi: "मिट्टी का pH (Soil pH)",
    desc: {
      en: "Measures whether soil is acidic (<6.5), neutral (6.5–7.5), or alkaline (>7.5). Affects nutrient uptake.",
      mr: "माती आम्लधर्मी (<६.५), उदासीन (६.५–७.५) की अल्कधर्मी (>७.५) आहे हे दर्शवतो; अन्नद्रव्ये शोषणावर परिणाम करतो.",
      hi: "बताता है कि मिट्टी अम्लीय (<6.5), उदासीन (6.5–7.5) या क्षारीय (>7.5) है; पोषक तत्व अवशोषण को प्रभावित करता है।",
    },
  },
  nitrogen: {
    en: "Nitrogen (N)",
    mr: "नत्र (Nitrogen - N)",
    hi: "नाइट्रोजन (Nitrogen - N)",
    desc: {
      en: "Primary nutrient for leafy growth, green color, and early crop vigor.",
      mr: "पिकाची पानांची वाढ, हिरवेपणा व सुरुवातीचा जोम यासाठी प्रमुख अन्नद्रव्य.",
      hi: "पौधों की पत्तियों की वृद्धि, हरियाली और शुरुआती ताकत के लिए मुख्य पोषक तत्व।",
    },
  },
  phosphorus: {
    en: "Phosphorus (P)",
    mr: "स्फुरद (Phosphorus - P)",
    hi: "फॉस्फोरस (Phosphorus - P)",
    desc: {
      en: "Supports strong root development, flowering, and seed formation.",
      mr: "मुळांची मजबुती, फुलोरा व दाणे भरण्यासाठी अत्यंत आवश्यक अन्नद्रव्य.",
      hi: "मजबूत जड़ विकास, फूल आने और दाना बनने में सहायक मुख्य पोषक तत्व।",
    },
  },
  potassium: {
    en: "Potassium (K)",
    mr: "पालाश (Potassium - K)",
    hi: "पोटैशियम (Potassium - K)",
    desc: {
      en: "Builds disease resistance, drought tolerance, and fruit/grain quality.",
      mr: "रोगप्रतिकारशक्ती, दुष्काळ सहनशीलता व फळ/धान्याच्या गुणवत्तेसाठी आवश्यक.",
      hi: "रोग प्रतिरोधक क्षमता, सूखा सहनशीलता और उपज की गुणवत्ता बढ़ाता है।",
    },
  },
  irrigation: {
    en: "Irrigation",
    mr: "सिंचन (Irrigation)",
    hi: "सिंचाई (Irrigation)",
    desc: {
      en: "Controlled water delivery to crops via drip, sprinkler, or furrow methods.",
      mr: "ठिबक, तुषार किंवा पाट पद्धतीने पिकांना आवश्यकतेनुसार पाणी देण्याची पद्धत.",
      hi: "ड्रिप, स्प्रिंकलर या बहाव विधि से फसलों को नियंत्रित रूप से पानी देना।",
    },
  },
  humidity: {
    en: "Humidity",
    mr: "आर्द्रता (Humidity)",
    hi: "आर्द्रता (Humidity)",
    desc: {
      en: "Amount of moisture in the air; high humidity can raise fungal disease risk.",
      mr: "हवेतील ओलाव्याचे प्रमाण; जास्त आर्द्रतेमुळे बुरशीजन्य रोगांचा धोका वाढू शकतो.",
      hi: "हवा में नमी की मात्रा; अधिक आर्द्रता से फफूंद रोगों का जोखिम बढ़ सकता है।",
    },
  },
  rainfall: {
    en: "Rainfall",
    mr: "पर्जन्यमान (Rainfall)",
    hi: "वर्षा (Rainfall)",
    desc: {
      en: "Total precipitation received or forecast in millimeters (mm).",
      mr: "पडलेला किंवा अपेक्षित पाऊस मिलीमीटर (mm) मध्ये मोजला जातो.",
      hi: "प्राप्त या अनुमानित कुल बारिश मिलीमीटर (mm) में मापी जाती है।",
    },
  },
  crop_suitability: {
    en: "Crop Suitability",
    mr: "पीक अनुकूलता (Suitability)",
    hi: "फसल उपयुक्तता (Suitability)",
    desc: {
      en: "Indicative match between crop requirements and supplied soil, weather, and water conditions.",
      mr: "तुमची माती, हवामान व पाणी परिस्थिती पिकासाठी किती सुसंगत आहे याचा निर्देशांक.",
      hi: "आपकी मिट्टी, मौसम और पानी की स्थिति फसल की जरूरतों से कितनी मेल खाती है।",
    },
  },
  fertilizer: {
    en: "Fertilizer",
    mr: "खत (Fertilizer)",
    hi: "उर्वरक (Fertilizer)",
    desc: {
      en: "Inputs (like Urea, DAP, MOP, or organic compost) used to correct soil nutrient gaps.",
      mr: "मातीतील अन्नद्रव्यांची तूट भरून काढण्यासाठी वापरली जाणारी रासायनिक किंवा सेंद्रिय खते.",
      hi: "मिट्टी में पोषक तत्वों की कमी पूरी करने के लिए उपयोग किए जाने वाले रासायनिक या जैविक उर्वरक।",
    },
  },
  eto: {
    en: "Evapotranspiration (ETo)",
    mr: "बाष्पीभवन (ETo)",
    hi: "वाष्पोत्सर्जन (ETo)",
    desc: {
      en: "Combined water loss from soil and plant leaves used in FAO-56 irrigation estimates.",
      mr: "माती व पानांमधून उडून जाणारे पाणी; FAO-56 सिंचन गणनेसाठी वापरले जाते.",
      hi: "मिट्टी और पत्तियों से होने वाली कुल पानी की हानि, जो FAO-56 सिंचाई अनुमान में काम आती है।",
    },
  },
  modal_price: {
    en: "Modal Price",
    mr: "सरासरी बाजार दर (Modal Price)",
    hi: "मॉडल मूल्य (Modal Price)",
    desc: {
      en: "Most common trading rate per quintal (100 kg) reported at an APMC mandi.",
      mr: "बाजार समितीत सर्वाधिक व्यवहार झालेला प्रतिक्विंटल (१०० किलो) दर.",
      hi: "APMC मंडी में सबसे अधिक सौदों वाला प्रति क्विंटल (100 किग्रा) भाव।",
    },
  },
  kcc: {
    en: "Kisan Credit Card (KCC)",
    mr: "किसान क्रेडिट कार्ड (KCC)",
    hi: "किसान क्रेडिट कार्ड (KCC)",
    desc: {
      en: "Short-term institutional crop credit facility offered through banks and PACS.",
      mr: "बँक व सेवा सहकारी सोसायट्यांमार्फत मिळणारी अल्पमुदतीची पीक कर्ज सुविधा.",
      hi: "बैंकों और PACS के माध्यम से मिलने वाली अल्पकालिक फसल ऋण सुविधा।",
    },
  },
};

export function getTermLabel(termKey, lang = "en") {
  const entry = TERMINOLOGY[termKey];
  if (!entry) return termKey;
  if (lang === "en") return entry.en;
  return entry[lang] || entry.en;
}

export function getTermDesc(termKey, lang = "en") {
  const entry = TERMINOLOGY[termKey];
  if (!entry) return "";
  return entry.desc?.[lang] || entry.desc?.en || "";
}
