import en from "./en.json";
import mr from "./mr.json";
import hi from "./hi.json";

export const SUPPORTED_LANGUAGES = [
  { code: "en", label: "English", shortLabel: "EN" },
  { code: "mr", label: "मराठी", shortLabel: "मराठी" },
  { code: "hi", label: "हिंदी", shortLabel: "हिंदी" },
];

export const dictionaries = { en, mr, hi };

export function getTranslator(lang) {
  const dict = dictionaries[lang] || dictionaries.en;
  const fallback = dictionaries.en;
  return (path) => {
    const parts = path.split(".");
    let cur = dict;
    for (const p of parts) {
      if (cur && Object.prototype.hasOwnProperty.call(cur, p)) {
        cur = cur[p];
      } else {
        // Safe fallback to English if a future language omits a key
        let fb = fallback;
        for (const fp of parts) {
          if (fb && Object.prototype.hasOwnProperty.call(fb, fp)) fb = fb[fp];
          else return path;
        }
        return fb;
      }
    }
    return cur;
  };
}

export function pickLang(bilingualObj, lang) {
  if (!bilingualObj) return "";
  if (typeof bilingualObj === "string") return bilingualObj;
  return bilingualObj[lang] || bilingualObj.en || bilingualObj.mr || "";
}
