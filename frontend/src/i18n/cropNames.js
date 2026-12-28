/**
 * Separate frontend crop translation resource (EN / MR / HI) for all 22 supported crops.
 * Allows instant localized rendering and search across Dashboard, Top 5, Analysis, Comparison, Market, and legacy Saved Reports
 * without modifying protected backend/app/data/crop_knowledge.json.
 */

export const CROP_NAMES = {
  banana: { en: "Banana", mr: "केळी", hi: "केला" },
  blackgram: { en: "Black Gram (Urad)", mr: "उडीद", hi: "उड़द" },
  chickpea: { en: "Chickpea (Gram / Harbhara)", mr: "हरभरा (चना)", hi: "चना" },
  coconut: { en: "Coconut", mr: "नारळ", hi: "नारियल" },
  coffee: { en: "Coffee (Shade-Grown)", mr: "कॉफी", hi: "कॉफ़ी" },
  cotton: { en: "Cotton", mr: "कापूस", hi: "कपास" },
  grapes: { en: "Grapes", mr: "द्राक्षे", hi: "अंगूर" },
  groundnut: { en: "Groundnut", mr: "भुईमूग", hi: "मूंगफली" },
  lentil: { en: "Lentil (Masoor)", mr: "मसूर", hi: "मसूर" },
  maize: { en: "Maize", mr: "मका", hi: "मक्का" },
  mango: { en: "Mango", mr: "आंबा", hi: "आम" },
  mungbean: { en: "Mung Bean (Green Gram)", mr: "मूग", hi: "मूंग" },
  muskmelon: { en: "Muskmelon", mr: "खरबूज", hi: "खरबूजा" },
  orange: { en: "Nagpur Orange (Mandarin)", mr: "संत्रा (नागपूर संत्रा)", hi: "संतरा (नागपुरी संतरा)" },
  papaya: { en: "Papaya", mr: "पपई", hi: "पपीता" },
  pigeonpeas: { en: "Tur (Pigeon Pea)", mr: "तूर (Tur)", hi: "अरहर (तूर दाल)" },
  pomegranate: { en: "Pomegranate", mr: "डाळिंब", hi: "अनार" },
  rice: { en: "Rice (Paddy)", mr: "भात (तांदूळ)", hi: "धान (चावल)" },
  soybean: { en: "Soybean", mr: "सोयाबीन", hi: "सोयाबीन" },
  sugarcane: { en: "Sugarcane", mr: "ऊस", hi: "गन्ना" },
  watermelon: { en: "Watermelon", mr: "कलिंगड", hi: "तरबूज" },
  wheat: { en: "Wheat", mr: "गहू", hi: "गेहूं" },
};

export function getCropDisplayName(cropKey, fallbackNameObj, lang = "en") {
  const key = (cropKey || "").toLowerCase().trim();
  const local = CROP_NAMES[key];
  if (local && local[lang]) return local[lang];
  if (fallbackNameObj && typeof fallbackNameObj === "object" && fallbackNameObj[lang]) {
    return fallbackNameObj[lang];
  }
  if (local && local.en) return local.en;
  if (typeof fallbackNameObj === "string") return fallbackNameObj;
  return fallbackNameObj?.en || cropKey || "";
}

export function cropMatchesQuery(cropKey, fallbackNameObj, query) {
  const q = (query || "").trim().toLowerCase();
  if (!q) return true;
  const key = (cropKey || "").toLowerCase().trim();
  const local = CROP_NAMES[key] || {};
  const candidates = [
    key,
    local.en,
    local.mr,
    local.hi,
    fallbackNameObj?.en,
    fallbackNameObj?.mr,
    fallbackNameObj?.hi,
  ]
    .filter(Boolean)
    .map((s) => s.toLowerCase());
  if (candidates.some((s) => s.includes(q))) return true;
  // Subsequence fuzzy fallback on English key/name
  const en = (local.en || fallbackNameObj?.en || key).toLowerCase();
  if (q.length >= 3) {
    let qi = 0;
    for (let i = 0; i < en.length && qi < q.length; i++) {
      if (en[i] === q[qi]) qi++;
    }
    return qi === q.length;
  }
  return false;
}
