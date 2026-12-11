"""Shared text normalisation for Arabic / Chinese (and Persian / Korean for the cross-group test)."""
import re
import unicodedata

AR_DIACRITICS = re.compile(r"[ً-ْٰـ]")  # harakat, dagger alef, tatweel


def norm_ar(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = AR_DIACRITICS.sub("", s)
    s = re.sub("[أإآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    s = s.replace("ک", "ك").replace("ی", "ي")  # Persian forms
    return re.sub(r"\s+", " ", s).strip()


def norm_zh(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    # unify the many middle-dot variants used in transliterated names
    s = re.sub("[·•‧∙・·‧・･-]", "·", s)
    return s.strip()


def norm_any(s: str, lang: str) -> str:
    if lang in ("ar", "fa"):
        return norm_ar(s)
    if lang in ("zh",):
        return norm_zh(s)
    return unicodedata.normalize("NFKC", s or "").strip()


def zh_strip_dots(s: str) -> str:
    return re.sub("[·\\s]", "", norm_zh(s))


# ---------------------------------------------------------------- numbers
DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹０１２３４５６７８９", "0123456789" * 3)

ZH_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9}
ZH_UNITS = {"十": 10, "百": 100, "千": 1000}
ZH_BIG = {"万": 10_000, "亿": 100_000_000}

KO_DIGITS = {"영": 0, "공": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
KO_UNITS = {"십": 10, "백": 100, "천": 1000}
KO_BIG = {"만": 10_000, "억": 100_000_000}


def _parse_cjk(tok, digits, units, big):
    """Parse a CJK numeral string (may mix in ASCII digits, e.g. '3万' or '1,200만')."""
    total, section, cur = 0, 0, 0
    i = 0
    while i < len(tok):
        ch = tok[i]
        if ch.isdigit():
            j = i
            while j < len(tok) and (tok[j].isdigit() or tok[j] == "."):
                j += 1
            cur = float(tok[i:j]) if "." in tok[i:j] else int(tok[i:j])
            i = j
            continue
        if ch in digits:
            cur = digits[ch]
        elif ch in units:
            section += (cur or 1) * units[ch]
            cur = 0
        elif ch in big:
            total += (section + cur) * big[ch]
            section, cur = 0, 0
        i += 1
    val = total + section + cur
    return int(val) if float(val).is_integer() else val


ZH_NUM_RE = re.compile(r"[0-9.]*[零〇一二两三四五六七八九十百千万亿]+(?:点[零〇一二三四五六七八九]+)?|[0-9]+(?:\.[0-9]+)?[万亿]")
KO_NUM_RE = re.compile(r"[0-9.]*[일이삼사오육칠팔구십백천만억]+|[0-9]+(?:\.[0-9]+)?[만억]")


def extract_numbers(text: str, lang: str) -> list:
    """Return every number found in text as a canonical string ('1200', '3.5')."""
    t = (text or "").translate(DIGIT_MAP)
    t = t.replace("٫", ".")  # Arabic decimal sep
    t = re.sub(r"(?<=\d)[,،٬'’ ](?=\d{3}\b)", "", t)  # thousands separators
    out = []
    if lang == "zh":
        for m in ZH_NUM_RE.finditer(t):
            tok = m.group(0)
            if "点" in tok:
                a, b = tok.split("点")
                frac = "".join(str(ZH_DIGITS[c]) for c in b)
                out.append(f"{_parse_cjk(a, ZH_DIGITS, ZH_UNITS, ZH_BIG)}.{frac}")
            else:
                out.append(str(_parse_cjk(tok, ZH_DIGITS, ZH_UNITS, ZH_BIG)))
        t = ZH_NUM_RE.sub(" ", t)
    if lang == "ko":
        # Korean syllables like 이/사 are also ordinary words; only accept tokens that contain a unit
        for m in KO_NUM_RE.finditer(t):
            tok = m.group(0)
            if any(c in tok for c in "십백천만억") or tok[0].isdigit():
                out.append(str(_parse_cjk(tok, KO_DIGITS, KO_UNITS, KO_BIG)))
        t = KO_NUM_RE.sub(" ", t)
    for m in re.finditer(r"\d+(?:\.\d+)?", t):
        v = m.group(0)
        out.append(v.lstrip("0") or "0" if "." not in v else v)
    return out


# Number words that suggest a number was spelled out (-> manual review instead of auto "missing")
SPELLED_NUMBER_HINTS = {
    "ar": ["واحد", "اثن", "ثلاث", "اربع", "خمس", "ست", "سبع", "ثمان", "تسع", "عشر", "مئ", "مائ", "الف", "الاف", "مليون", "مليار"],
    "fa": ["یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه", "ده", "صد", "هزار", "میلیون", "میلیارد"],
    "zh": [], "ko": ["하나", "둘", "셋", "넷", "다섯"],
}
