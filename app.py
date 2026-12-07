import html
import json
import re
from pathlib import Path

import fitz  # PyMuPDF
import requests
import streamlit as st

# ============================================================
# 1. APPLICATION SETTINGS
# ============================================================

st.set_page_config(
    page_title="Endee Product SEO Studio",
    page_icon="🧰",
    layout="wide",
)

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

OLLAMA_URL_DEFAULT = "http://localhost:11434"
MODEL_DEFAULT = "qwen2.5:3b"

CTA_HTML = (
    "For product details or to request a quote, "
    '<a href="https://www.endee-engineers.com/contact-us/" '
    'rel="noopener">contact us</a>.'
)

SHORT_WRAPPER_OPEN = (
    '<p style="font-size: 20px; font-weight: 500; '
    'line-height: 1.6; margin-bottom: 16px;">'
)

TEXT_FIELDS = [
    "product_name",
    "model",
    "focus_keyphrase",
    "seo_title",
    "slug",
    "meta_description",
    "h1",
    "intro",
    "product_description_html",
    "short_description_html",
    "sku",
    "product_identifier",
]

LIST_FIELDS = [
    "synonyms",
    "image_alt_texts",
    "sku_variants",
    "please_check",
    "source_notes",
]

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "he", "in", "is", "it", "its", "of", "on", "or", "that",
    "the", "to", "was", "were", "will", "with", "into", "over", "under",
}

TRANSITION_PHRASES = {
    "additionally", "also", "although", "as a result", "at the same time",
    "consequently", "even so", "finally", "first", "for example",
    "for instance", "furthermore", "however", "in addition", "in contrast",
    "in fact", "in summary", "likewise", "meanwhile", "moreover",
    "nevertheless", "next", "nonetheless", "otherwise", "similarly",
    "specifically", "subsequently", "therefore", "thus", "ultimately",
}


# ============================================================
# 2. ENDEE SEO MASTER RULES
# ============================================================

SEO_RULES = r"""
You are an expert technical product SEO writer for Endee Engineers.

SOURCE ACCURACY:
1. Read the supplied catalogue for product identity, model, and overview only.
2. Do NOT use specification table values, numbers, ranges, units, gases,
   ratings, or technical specification data anywhere in the generated content.
3. Never invent technical specifications, gases, ranges, certifications,
   numbers, materials, accessories or performance claims.
4. Do NOT generate a specification table.
5. If catalogue information conflicts, list the conflict under Please check.
6. Never silently resolve conflicting specifications.

OUTPUT REQUIREMENTS:

1. FOCUS KEYPHRASE
- 4–5 words total AND at least 4 content words (excluding stop words like "the", "of", "for", "and", "in").
  Example of 4 content words: "portable multi gas detector" or "industrial fixed gas monitor".
  Example of 3 content words (BAD): "portable gas detector" (only 3 content words).
- Never include the model number.
- Make it unique for each product.
- Use product type and non-specification catalogue qualifiers.
- Provide 2–3 synonyms.
- Include the word count.

2. SEO TITLE
- Must begin with the exact focus keyphrase.
- Must contain 50–60 characters.
- Never shorten the keyphrase.

3. SLUG
- Lowercase and hyphenated.
- Must contain the complete focus keyphrase.

4. META DESCRIPTION
- 120–156 characters.
- Include the exact keyphrase.
- End with a soft call to action.

5. H1
- Exactly one H1.
- Normally use the product name and model number.
- Do not add another H1 inside description HTML.

6. INTRODUCTION
- Approximately 100 words.
- Plain text in Endee's company voice.
- Open with "Endee offers" or "Endee markets".
- Describe general product role, operation, and supported applications
  without citing specification values or specification data.
- Include the focus keyphrase once.
- Split into paragraphs of maximum 70 words, separated by a blank line.

7. LONG PRODUCT DESCRIPTION
- Minimum 300 words.
- Opening paragraph's first sentence must contain the keyphrase.
- Use exactly these two H3 headings:

<h3>Key Features of the {Keyphrase}:</h3>

Follow with a <ul> of 6–8 feature bullets.

<h3>Applications of the {Model number}:</h3>

Follow with a <ul> of 4–6 application bullets.

- Every bullet must use:
  <li><strong>Feature:</strong> Short explanation.</li>

- Add two closing paragraphs.
- The final line must be exactly this, on ONE line, with no <p> around it:
For product details or to request a quote, <a href="https://www.endee-engineers.com/contact-us/" rel="noopener">contact us</a>.

- Exactly one of the two H3 headings (the Key Features heading) contains the keyphrase.
- Applications heading must use the model number only.
- Keyphrase density: 0.5–3%.
- Target approximately 3–6 keyphrase uses per 300 words.
- Do not use the keyphrase as link anchor text.
- Use natural transition words.

8. SHORT DESCRIPTION
- Exactly 80 visible words.
- Count words by splitting on spaces.
- HTML tags do not count.
- Model numbers and values such as MX-51 count as one word.
- &amp; counts as one word.
- Use exactly this wrapper:

<p style="font-size: 20px; font-weight: 500; line-height: 1.6; margin-bottom: 16px;">CONTENT</p>

- Include the exact keyphrase.
- Use 4–5 short sentences.
- Cover general product role, 2–3 features and applications without specification data.
- Every sentence should be under 20 words.

9. SPECIFICATION TABLE
- Not required. Do not generate a specification table.

10. IMAGE ALT TEXTS
- At least four suggestions.
- Include front view, display close-up, in-use view,
  accessories or probe where supported.
- Include keyphrase or a synonym in each alt text.
- Never invent image URLs.

11. SKU
- Use the exact catalogue model number.
- For variants, suggest a separate SKU per variant.

12. PRODUCT IDENTIFIER
- Use catalogue GTIN or MPN if available.
- Otherwise write MPN: {model number}.
- Explain that GTIN must come from GS1 registration.

YOAST READABILITY:

- No paragraph over 70 words.
- Aim for 40–60 words per paragraph.
- No more than 20% of sentences may exceed 20 words.
- Aim for 15% or less.
- At least 30% of sentences in the introduction and long description must contain transition words or phrases (such as "Additionally,", "Furthermore,", "Moreover,", "Consequently,", "Therefore,", "In addition,", "However,").
- Bullet explanations count as sentences.
- Exactly one of the two H3 headings contains keyphrase/synonym.
- Short description is intentionally 80 words, despite the usual
  Yoast warning above 50 words.

FINAL QUALITY:
- Count every required length before returning.
- Do not include specification data in any text or HTML field.
- List conflicts and missing details under Please check.
"""


# ============================================================
# 3. PDF READER
# ============================================================


def extract_pdf(uploaded_file):
    document = fitz.open(stream=uploaded_file.getvalue(), filetype="pdf")
    pages = []

    for page_number, page in enumerate(document, start=1):
        page_text = page.get_text("text").strip()
        if page_text:
            pages.append(f"\n--- CATALOGUE PAGE {page_number} ---\n{page_text}")
        else:
            pages.append(
                f"\n--- CATALOGUE PAGE {page_number} ---\n"
                "[No selectable text found. This page may require OCR.]"
            )

    page_count = len(document)
    document.close()
    return "\n".join(pages), page_count


# ============================================================
# 4. OLLAMA CONNECTION
# ============================================================


def get_installed_models(url):
    response = requests.get(f"{url.rstrip('/')}/api/tags", timeout=15)
    response.raise_for_status()
    return [item.get("name", "") for item in response.json().get("models", [])]


def estimate_tokens(text):
    return len(text) // 3 + 1


def context_size_for(prompt, max_output, context_limit):
    needed = estimate_tokens(prompt) + max_output
    rounded = ((needed + 1023) // 1024) * 1024
    return min(rounded, context_limit), needed


def generate_with_ollama(url, model, prompt, num_ctx, num_predict):
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.15,
            "num_ctx": int(num_ctx),
            "num_predict": int(num_predict),
        },
    }

    response = requests.post(
        f"{url.rstrip('/')}/api/generate",
        json=payload,
        timeout=1800,
    )
    response.raise_for_status()

    data = response.json()
    if data.get("error"):
        raise RuntimeError(f"Ollama error: {data['error']}")

    if data.get("done_reason") == "length":
        st.warning(
            "The AI hit the output token limit, so the response may be cut off. "
            "Increase 'Max output tokens' in the sidebar."
        )

    return data.get("response", "")


# ============================================================
# 5. JSON PROCESSING
# ============================================================


def parse_json_response(raw):
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            pass

    raise ValueError(
        "AI did not return valid JSON. The output was probably cut off. "
        "Increase 'Max output tokens', or generate fewer products at a time."
    )


def normalise_products(result):
    if isinstance(result, list):
        items = result
    elif isinstance(result, dict):
        if "products" in result:
            items = result["products"]
        elif "product" in result and isinstance(result["product"], dict):
            items = [result["product"]]
        else:
            items = [result]
    else:
        items = []

    if isinstance(items, dict):
        items = [items]

    return [item for item in items if isinstance(item, dict) and item]


def as_text(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n\n".join(str(x) for x in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def as_list(value, separator=r"\n"):
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        return [s.strip() for s in re.split(separator, value) if s.strip()]
    return [str(value)]


# ============================================================
# 6. TEXT AND WORD COUNT UTILITIES
# ============================================================

BLOCK_END = r"</(?:p|h[1-6]|li|ul|ol|div|tr|td|th|table|tbody)\s*>"
ABBREV_RE = re.compile(r"\b(?:e\.g|i\.e|vs|approx|no|fig|vol|rev)\.", re.IGNORECASE)
DECIMAL_RE = re.compile(r"(?<=\d)\.(?=\d)")


def remove_html(text):
    text = re.sub(r"<[^>]+>", " ", str(text))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def count_words(text):
    return len(remove_html(text).split())


def count_short_words(text):
    visible = re.sub(r"<[^>]+>", " ", str(text))
    visible = visible.replace("&nbsp;", " ")
    return len(visible.split())


def count_content_words(phrase):
    tokens = re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", str(phrase).lower())
    return sum(1 for tok in tokens if tok not in STOP_WORDS)


def has_transition_word(sentence):
    lower_s = " " + re.sub(r"[^a-z0-9\s]", " ", str(sentence).lower()) + " "
    lower_s = re.sub(r"\s+", " ", lower_s)
    for phrase in TRANSITION_PHRASES:
        if f" {phrase} " in lower_s:
            return True
    return False


def transition_word_percentage(text):
    sents = get_sentences(text)
    if not sents:
        return 0.0
    hits = sum(1 for s in sents if has_transition_word(s))
    return round((hits / len(sents)) * 100, 1)


def get_paragraphs(text):
    return re.findall(r"<p\b[^>]*>(.*?)</p>", str(text), re.IGNORECASE | re.DOTALL)


def get_sentences(text):
    marked = re.sub(BLOCK_END, "\u2029", str(text), flags=re.IGNORECASE)
    marked = re.sub(r"<[^>]+>", " ", marked)
    marked = html.unescape(marked)

    sentences = []
    for block in re.split(r"\u2029|\n\s*\n", marked):
        block = re.sub(r"\s+", " ", block).strip()
        if not block:
            continue
        protected = DECIMAL_RE.sub("\u2024", block)
        protected = ABBREV_RE.sub(lambda m: m.group(0).replace(".", "\u2024"), protected)
        for s in re.split(r"(?<=[.!?])\s+", protected):
            cleaned = s.replace("\u2024", ".").strip()
            if cleaned:
                sentences.append(cleaned)
    return sentences


def phrase_pattern(phrase):
    words = phrase.split()
    return r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)"


def phrase_occurrences(text, phrase):
    if not phrase.strip():
        return 0
    return len(re.findall(phrase_pattern(phrase), remove_html(text), re.IGNORECASE))


def contains_phrase(text, phrase):
    return phrase_occurrences(text, phrase) > 0


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def expand_keyphrase_to_four_content_words(keyphrase, product_name, model, synonyms):
    current = re.sub(r"\s+", " ", str(keyphrase or "")).strip()
    if model:
        current = re.sub(phrase_pattern(model), " ", current, flags=re.IGNORECASE)
        current = re.sub(r"\s+", " ", current).strip()

    if count_content_words(current) >= 4 and len(current.split()) <= 5:
        return current

    candidate_pool = []
    for source in [current, product_name] + list(synonyms or []):
        if not source:
            continue
        cleaned = re.sub(r"\b[A-Za-z]{1,6}-\d+[A-Za-z0-9-]*\b", " ", str(source))
        for tok in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", cleaned.lower()):
            if tok not in STOP_WORDS and tok not in candidate_pool:
                candidate_pool.append(tok)

    generic_qualifiers = ["industrial", "monitoring", "safety", "system", "unit", "device"]
    for q in generic_qualifiers:
        if len(candidate_pool) >= 4:
            break
        if q not in candidate_pool:
            candidate_pool.append(q)

    selected = candidate_pool[:4]
    if len(selected) > 5:
        selected = selected[:5]
    return " ".join(selected)


def sync_keyphrase_across_product(p, old_kp, new_kp):
    if not new_kp or old_kp.lower() == new_kp.lower():
        return p

    if old_kp:
        pat = re.compile(phrase_pattern(old_kp), re.IGNORECASE)
        p["intro"] = pat.sub(new_kp, p.get("intro", ""))
        p["product_description_html"] = pat.sub(
            new_kp, p.get("product_description_html", "")
        )
        p["short_description_html"] = pat.sub(
            new_kp, p.get("short_description_html", "")
        )
        p["meta_description"] = pat.sub(new_kp, p.get("meta_description", ""))
        p["image_alt_texts"] = [
            pat.sub(new_kp, alt) for alt in p.get("image_alt_texts", [])
        ]

    long_html = p.get("product_description_html", "")
    h3s = list(re.finditer(r"<h3\b[^>]*>(.*?)</h3>", long_html, re.IGNORECASE | re.DOTALL))
    if h3s:
        first_h3 = h3s[0]
        replacement_h3 = f"<h3>Key Features of the {new_kp}:</h3>"
        long_html = (
            long_html[: first_h3.start()] + replacement_h3 + long_html[first_h3.end() :]
        )
        p["product_description_html"] = long_html

    seo_title = p.get("seo_title", "").strip()
    if not seo_title.lower().startswith(new_kp.lower()):
        suffix_candidates = [
            f" | {p.get('model')} | Endee" if p.get("model") else " | Endee Engineers",
            " | Endee Engineers",
            " - Endee",
        ]
        chosen = new_kp
        for suf in suffix_candidates:
            candidate_title = f"{new_kp}{suf}"
            if 50 <= len(candidate_title) <= 60:
                chosen = candidate_title
                break
        if chosen == new_kp:
            pad = " Industrial Safety Solution"
            chosen = (new_kp + pad)[:60].rstrip()
        p["seo_title"] = chosen

    meta = p.get("meta_description", "").strip()
    if not contains_phrase(meta, new_kp):
        meta = (
            f"Explore the {new_kp} with reliable performance for industrial operations. "
            "Contact Endee Engineers for details and quotes."
        )
    if len(meta) > 156:
        meta = meta[:153].rsplit(" ", 1)[0] + "..."
    p["meta_description"] = meta

    alts = list(p.get("image_alt_texts", []))
    syns = [s for s in p.get("synonyms", []) if s.strip()]
    accepted = [new_kp] + syns
    fixed_alts = []
    for idx, alt in enumerate(alts):
        if any(contains_phrase(alt, acc) for acc in accepted):
            fixed_alts.append(alt)
        else:
            fixed_alts.append(f"{new_kp} view {idx + 1}")
    while len(fixed_alts) < 4:
        fixed_alts.append(f"{new_kp} view {len(fixed_alts) + 1}")
    p["image_alt_texts"] = fixed_alts

    p["slug"] = slugify(new_kp)
    return p


# ============================================================
# 7. AUTOMATIC MECHANICAL FIXES
# ============================================================


def auto_fix(product, enforce_four_content_words=False):
    p = dict(product)
    p.pop("specifications_html", None)

    for field in TEXT_FIELDS:
        p[field] = as_text(p.get(field)).strip()

    for field in LIST_FIELDS:
        separator = r"[,;\n]" if field == "synonyms" else r"\n"
        p[field] = as_list(p.get(field), separator)

    old_keyphrase = re.sub(r"\s+", " ", p["focus_keyphrase"]).strip()
    keyphrase = old_keyphrase

    if enforce_four_content_words and count_content_words(keyphrase) < 4:
        keyphrase = expand_keyphrase_to_four_content_words(
            keyphrase, p.get("product_name", ""), p.get("model", ""), p.get("synonyms", [])
        )
        p["focus_keyphrase"] = keyphrase
        p = sync_keyphrase_across_product(p, old_keyphrase, keyphrase)
    else:
        p["focus_keyphrase"] = keyphrase

    expected_slug = slugify(p["focus_keyphrase"])
    slug = slugify(p["slug"])
    if expected_slug and expected_slug not in slug:
        slug = expected_slug
    p["slug"] = slug

    long_html = p["product_description_html"]
    long_html = re.sub(r"<h1\b[^>]*>.*?</h1>", "", long_html, flags=re.I | re.S)
    long_html = re.sub(
        r"(<p\b[^>]*>\s*)?For product details or to request a quote,.*?"
        r"contact us\s*</a>\s*\.?(\s*</p>)?\s*$",
        "",
        long_html.strip(),
        flags=re.I | re.S,
    ).rstrip()
    p["product_description_html"] = (long_html + "\n" + CTA_HTML).strip()

    short = p["short_description_html"]
    inner = re.sub(r"^\s*<p\b[^>]*>", "", short, flags=re.I)
    inner = re.sub(r"</p>\s*$", "", inner, flags=re.I)
    inner = re.sub(r"\s+", " ", inner).strip()
    p["short_description_html"] = SHORT_WRAPPER_OPEN + inner + "</p>" if inner else ""

    model = p["model"]
    if not p["sku"] and model:
        p["sku"] = model
    if not p["product_identifier"] and model:
        p["product_identifier"] = (
            f"MPN: {model}. A GTIN must be obtained through GS1 registration."
        )

    p["focus_keyphrase_word_count"] = len(p["focus_keyphrase"].split())
    p["seo_title_character_count"] = len(p["seo_title"])
    p["meta_description_character_count"] = len(p["meta_description"])
    p["short_description_word_count"] = count_short_words(p["short_description_html"])

    return p


# ============================================================
# 8. FINAL SEO VALIDATION ENGINE
# ============================================================


def validate_seo(data):
    issues = []
    warnings = []

    keyphrase = data.get("focus_keyphrase", "")
    synonyms = data.get("synonyms", [])
    model = data.get("model", "")
    seo_title = data.get("seo_title", "")
    meta = data.get("meta_description", "")
    slug = data.get("slug", "")
    intro = data.get("intro", "")
    long_html = data.get("product_description_html", "")
    short_html = data.get("short_description_html", "")

    if not keyphrase:
        issues.append("Focus keyphrase is missing.")

    kp_words = len(keyphrase.split())
    if kp_words not in (4, 5):
        issues.append(f"Focus keyphrase has {kp_words} words. Required: 4–5.")

    content_kp_words = count_content_words(keyphrase)
    if content_kp_words < 4:
        issues.append(
            f"Focus keyphrase has {content_kp_words} content words. "
            "Use at least 4 content words (excluding stop words like 'the', 'of', 'for', 'and', 'in')."
        )

    if model and re.search(phrase_pattern(model), keyphrase, re.IGNORECASE):
        issues.append("Focus keyphrase must not contain the model number.")
    elif re.search(r"\b[A-Z]{2,5}-\d+\b|\b[A-Z]{2,5}\d{2,}\b", keyphrase):
        issues.append("Focus keyphrase appears to contain a model number.")

    if len(synonyms) not in (2, 3):
        issues.append(f"Provide 2–3 keyphrase synonyms. Found {len(synonyms)}.")

    if not seo_title.lower().startswith(keyphrase.lower()):
        issues.append("SEO title must begin with the exact focus keyphrase.")

    if not 50 <= len(seo_title) <= 60:
        issues.append(f"SEO title length: {len(seo_title)} characters. Required: 50–60.")

    if slugify(keyphrase) not in slug:
        issues.append("Slug must contain the complete focus keyphrase.")

    if slug != slug.lower() or " " in slug:
        issues.append("Slug must be lowercase and hyphenated.")

    if not 120 <= len(meta) <= 156:
        issues.append(
            f"Meta description length: {len(meta)} characters. Required: 120–156."
        )

    if not contains_phrase(meta, keyphrase):
        issues.append("Meta description is missing the exact keyphrase.")

    if not data.get("h1"):
        issues.append("H1 is missing.")

    intro_count = count_words(intro)
    if not 80 <= intro_count <= 120:
        warnings.append(
            f"Introduction has {intro_count} words. Target: approximately 100."
        )

    if not re.match(r"^\s*Endee\s+(offers|markets)\b", intro, re.IGNORECASE):
        issues.append(
            "Introduction must begin with 'Endee offers' or 'Endee markets'."
        )

    intro_uses = phrase_occurrences(intro, keyphrase)
    if intro_uses != 1:
        issues.append(
            f"Introduction must contain the exact keyphrase once. Found {intro_uses}."
        )

    for index, paragraph in enumerate(re.split(r"\n\s*\n", intro), start=1):
        if count_words(paragraph) > 70:
            issues.append(f"Introduction paragraph {index} exceeds 70 words.")

    long_count = count_words(long_html)
    if long_count < 300:
        issues.append(f"Long description has {long_count} words. Minimum: 300.")

    for index, paragraph in enumerate(get_paragraphs(long_html), start=1):
        word_count = count_words(paragraph)
        if word_count > 70:
            issues.append(
                f"Long description paragraph {index} has {word_count} words. Maximum: 70."
            )

    long_sentences_all = get_sentences(long_html)
    if long_sentences_all and not contains_phrase(long_sentences_all[0], keyphrase):
        issues.append(
            "The first sentence of long description must contain the keyphrase."
        )

    headings = re.findall(
        r"<h3\b[^>]*>(.*?)</h3>", long_html, re.IGNORECASE | re.DOTALL
    )
    heading_text = [remove_html(h) for h in headings]

    if len(headings) != 2:
        issues.append(f"Expected exactly two H3 headings. Found {len(headings)}.")
    else:
        first, second = heading_text

        if "key features of" not in first.lower():
            issues.append(
                "First H3 must follow 'Key Features of the {Keyphrase}:' format."
            )

        if not contains_phrase(first, keyphrase):
            issues.append("Key Features H3 must contain the exact keyphrase.")

        if "applications of the" not in second.lower():
            issues.append(
                "Second H3 must follow 'Applications of the {Model number}:' format."
            )

        if model and model.lower() not in second.lower():
            issues.append("Applications H3 must contain the model number.")

        if any(
            contains_phrase(second, phrase)
            for phrase in [keyphrase] + synonyms
            if phrase
        ):
            issues.append(
                "Applications H3 must use the model number, not the keyphrase or a synonym."
            )

    sections = re.findall(
        r"<h3\b[^>]*>.*?</h3>\s*<ul\b[^>]*>(.*?)</ul>",
        long_html,
        re.IGNORECASE | re.DOTALL,
    )

    feature_count = (
        len(re.findall(r"<li\b", sections[0], re.I)) if len(sections) > 0 else 0
    )
    application_count = (
        len(re.findall(r"<li\b", sections[1], re.I)) if len(sections) > 1 else 0
    )

    if not 6 <= feature_count <= 8:
        issues.append(f"Feature bullets: {feature_count}. Required: 6–8.")

    if not 4 <= application_count <= 6:
        issues.append(f"Application bullets: {application_count}. Required: 4–6.")

    if not long_html.strip().endswith(CTA_HTML):
        issues.append(
            "Required final Endee contact CTA is missing or incorrectly formatted."
        )

    if re.search(r"<h1\b", long_html, re.IGNORECASE):
        issues.append("Long description must not contain another H1.")

    if not short_html.startswith(SHORT_WRAPPER_OPEN):
        issues.append(
            "Short description does not use the exact required HTML wrapper."
        )

    if not short_html.endswith("</p>"):
        issues.append("Short description must close with </p>.")

    short_count = count_short_words(short_html)
    if short_count != 80:
        issues.append(
            f"Short description has {short_count} words. Required: exactly 80."
        )

    if not contains_phrase(short_html, keyphrase):
        issues.append("Short description is missing the focus keyphrase.")

    short_sentences = get_sentences(short_html)
    if not 4 <= len(short_sentences) <= 5:
        issues.append(
            f"Short description has {len(short_sentences)} sentences. Required: 4–5."
        )

    if any(count_words(s) >= 20 for s in short_sentences):
        issues.append(
            "Short description contains a sentence with 20 or more words."
        )

    alt_texts = data.get("image_alt_texts", [])
    if len(alt_texts) < 4:
        issues.append("At least four image alt text suggestions are required.")
    else:
        accepted = [phrase for phrase in [keyphrase] + synonyms if phrase.strip()]
        for index, alt in enumerate(alt_texts, start=1):
            if not any(contains_phrase(alt, phrase) for phrase in accepted):
                issues.append(
                    f"Image alt text {index} is missing the keyphrase or a synonym."
                )

    if not data.get("sku"):
        issues.append("SKU is missing.")

    if not data.get("product_identifier"):
        issues.append("Product identifier guidance is missing.")

    occurrences = phrase_occurrences(long_html, keyphrase)
    density = (occurrences / max(long_count, 1)) * 100

    if not 0.5 <= density <= 3:
        issues.append(
            f"Long description keyphrase density is {density:.2f}% "
            f"({occurrences} uses). Required: 0.5–3%."
        )

    body_sentences = get_sentences(intro) + get_sentences(long_html)
    trans_pct = 0.0
    if body_sentences:
        trans_hits = sum(1 for s in body_sentences if has_transition_word(s))
        trans_pct = (trans_hits / len(body_sentences)) * 100
        if trans_pct < 30.0:
            issues.append(
                f"Only {trans_pct:.1f}% of sentences contain transition words. "
                "Target at least 30% using words/phrases like 'Additionally', "
                "'Furthermore', 'Moreover', 'Consequently', 'Therefore', or 'For example'."
            )

    sentence_list = body_sentences + get_sentences(short_html)
    long_sentences = [s for s in sentence_list if count_words(s) > 20]
    percentage = (len(long_sentences) / max(len(sentence_list), 1)) * 100

    if percentage > 20:
        issues.append(
            f"{percentage:.1f}% of sentences exceed 20 words. Maximum allowed: 20%."
        )

    return {
        "issues": issues,
        "warnings": warnings,
        "keyphrase_density": round(density, 2),
        "long_sentence_percentage": round(percentage, 2),
        "transition_word_percentage": round(trans_pct, 1),
        "long_description_words": long_count,
        "short_description_words": short_count,
        "feature_count": feature_count,
        "application_count": application_count,
    }


# ============================================================
# 9. AI PROMPTS
# ============================================================


def build_prompt(catalogue_text, product_models, product_name, extra_notes):
    schema = {
        "products": [
            {
                "product_name": "",
                "model": "",
                "focus_keyphrase": "",
                "focus_keyphrase_word_count": 0,
                "synonyms": [],
                "seo_title": "",
                "seo_title_character_count": 0,
                "slug": "",
                "meta_description": "",
                "meta_description_character_count": 0,
                "h1": "",
                "intro": "",
                "product_description_html": "",
                "short_description_html": "",
                "short_description_word_count": 80,
                "image_alt_texts": [],
                "sku": "",
                "sku_variants": [],
                "product_identifier": "",
                "please_check": [],
                "source_notes": [],
            }
        ]
    }

    return f"""
You are generating FINAL Endee product SEO content.

FOLLOW THE MASTER RULES EXACTLY.

MASTER SEO RULES:
{SEO_RULES}

PRODUCT MODEL(S):
{product_models or "Identify every product in the supplied catalogue and create one complete SEO set per product."}

PRODUCT NAME HINT:
{product_name or "Identify from catalogue."}

ADDITIONAL USER NOTES:
{extra_notes or "None."}

OUTPUT SCHEMA:
{json.dumps(schema, ensure_ascii=False, indent=2)}

IMPORTANT:
- Return one object inside "products" for every requested product.
- Every product must have its own unique keyphrase.
- focus_keyphrase MUST have AT LEAST 4 content words (excluding stop words) and 4-5 total words.
- Do NOT generate a specification table and do NOT use specification table values or specification data anywhere in the content.
- Do not omit any schema field.
- "synonyms", "image_alt_texts", "sku_variants", "please_check" and
  "source_notes" must be JSON arrays of strings.
- Count SEO characters and words before returning.
- Keep all HTML fields as HTML strings.
- The short description must contain exactly 80 visible words.
- List conflicts and missing details under please_check.
- Return valid JSON only, without Markdown fences.

CATALOGUE REFERENCE (DO NOT USE SPECIFICATION DATA):
<catalogue>
{catalogue_text}
</catalogue>
"""


def build_repair_prompt(product, issues):
    issue_list = "\n".join(f"- {issue}" for issue in issues)

    return f"""
You are correcting ONE Endee product SEO record so it passes validation.

MASTER SEO RULES:
{SEO_RULES}

VALIDATION ISSUES TO FIX:
{issue_list}

CURRENT RECORD (JSON):
{json.dumps(product, ensure_ascii=False, indent=2)}

INSTRUCTIONS:
- Fix every listed issue. Change only what is needed.
- focus_keyphrase MUST contain AT LEAST 4 content words (not counting stop words like the, of, for, and, in).
- If you change focus_keyphrase, update seo_title, slug, meta_description, intro,
  product_description_html, short_description_html, and image_alt_texts to use the new focus_keyphrase.
- When adding transition words, keep sentences under 20 words.
- Do NOT use specification data, numbers, ranges, or technical specifications.
- Do NOT create a specification table.
- Return the complete corrected record as ONE JSON object with the same keys.
- Return valid JSON only, without Markdown fences.
"""


def repair_product(url, model, product, issues, max_output, context_limit):
    prompt = build_repair_prompt(product, issues)
    num_ctx, _ = context_size_for(prompt, max_output, context_limit)

    raw = generate_with_ollama(url, model, prompt, num_ctx, max_output)
    candidates = normalise_products(parse_json_response(raw))

    if not candidates:
        return product

    return {**product, **candidates[0]}


# ============================================================
# 10. STREAMLIT USER INTERFACE
# ============================================================

st.title("Endee Product SEO Studio")
st.caption("PDF Catalogue → Ollama Local AI → Endee SEO (No Spec Table / No Spec Data)")

with st.sidebar:
    st.header("Ollama Settings")

    ollama_url = st.text_input("Ollama API URL", OLLAMA_URL_DEFAULT)
    ollama_model = st.text_input("Local AI model", MODEL_DEFAULT)

    context_limit = st.number_input(
        "Model context window (tokens)",
        min_value=4096,
        max_value=262144,
        value=32768,
        step=1024,
        help="Maximum context your model supports. qwen2.5:3b supports 32,768.",
    )

    max_output = st.number_input(
        "Max output tokens",
        min_value=1024,
        max_value=32768,
        value=8192,
        step=512,
        help="Raise this if the JSON is cut off or multiple products are requested.",
    )

    repair_rounds = st.number_input(
        "AI repair rounds",
        min_value=0,
        max_value=5,
        value=2,
        help="How many times the AI may correct records that fail validation.",
    )

    enforce_kp_code = st.checkbox(
        "Auto-enforce 4+ content words in keyphrase",
        value=True,
        help="If the model still outputs fewer than 4 content words after repair, expand and sync the keyphrase automatically.",
    )

    if st.button("Test Ollama Connection"):
        try:
            models = get_installed_models(ollama_url)
            st.success("Ollama connected successfully.")
            st.write("Installed models:")
            st.code("\n".join(models) if models else "No models found.")

            if ollama_model not in models:
                st.warning("Selected model was not found in the installed model list.")

            if ollama_model.endswith(":cloud"):
                st.error("Cloud model selected. Use a local model to avoid cloud charges.")

        except Exception as error:
            st.error(f"Ollama connection failed: {error}")

    st.divider()
    st.subheader("Master SEO Rules")
    st.text_area(
        "Rules loaded from Endee SEO skill", SEO_RULES, height=450, disabled=True
    )


# ============================================================
# 11. CATALOGUE INPUT
# ============================================================

st.header("1. Product Catalogue")

pdf_file = st.file_uploader("Upload complete product catalogue PDF", type=["pdf"])

product_models = st.text_input(
    "Product model number(s)", placeholder="Example: MX-51 or MX-51, GA-200"
)

product_name = st.text_input(
    "Product name (optional)", placeholder="Example: Multi Gas Monitor"
)

extra_notes = st.text_area(
    "Additional instructions", placeholder="Add product-specific instructions here."
)

catalogue_text = ""

if pdf_file:
    try:
        catalogue_text, page_count = extract_pdf(pdf_file)

        st.success(
            f"PDF loaded: {page_count} pages | "
            f"{len(catalogue_text):,} extracted characters | "
            f"~{estimate_tokens(catalogue_text):,} tokens"
        )

        with st.expander("Preview complete extracted catalogue"):
            st.text(catalogue_text[:20000])

        if len(catalogue_text.strip()) < 100:
            st.error(
                "Very little selectable text was found. "
                "This PDF may be scanned and require OCR."
            )

    except Exception as error:
        st.error(f"PDF reading error: {error}")


# ============================================================
# 12. GENERATE SEO
# ============================================================

st.header("2. Generate Final SEO")

if st.button(
    "Generate Final SEO Data",
    type="primary",
    disabled=not (pdf_file and catalogue_text.strip()),
):
    prompt = build_prompt(catalogue_text, product_models, product_name, extra_notes)
    num_ctx, needed = context_size_for(prompt, int(max_output), int(context_limit))

    if needed > context_limit:
        st.error(
            f"The prompt needs about {needed:,} tokens, but the model context "
            f"window is {int(context_limit):,}. Ollama would silently cut the "
            "catalogue. Split the PDF into product-specific pages, request fewer "
            "products, or use a model with a larger context window."
        )

    else:
        try:
            with st.status("Generating SEO content...", expanded=True) as status:
                status.write(
                    f"Sending catalogue to {ollama_model} (context {num_ctx:,} tokens)..."
                )

                raw_result = generate_with_ollama(
                    ollama_url, ollama_model, prompt, num_ctx, int(max_output)
                )

                products = normalise_products(parse_json_response(raw_result))

                if not products:
                    raise ValueError(
                        "No product SEO records were returned. Check the model "
                        "number(s) and try again."
                    )

                final_products = []
                audits = []

                for index, product in enumerate(products, start=1):
                    product = auto_fix(product, enforce_four_content_words=False)
                    audit = validate_seo(product)

                    for round_number in range(1, int(repair_rounds) + 1):
                        if not audit["issues"]:
                            break

                        status.write(
                            f"Product {index}: repair round {round_number} "
                            f"({len(audit['issues'])} issue(s))..."
                        )

                        try:
                            candidate = auto_fix(
                                repair_product(
                                    ollama_url,
                                    ollama_model,
                                    product,
                                    audit["issues"],
                                    int(max_output),
                                    int(context_limit),
                                ),
                                enforce_four_content_words=False,
                            )
                        except Exception as repair_error:
                            status.write(f"Repair round failed: {repair_error}")
                            break

                        candidate_audit = validate_seo(candidate)

                        if len(candidate_audit["issues"]) <= len(audit["issues"]):
                            product, audit = candidate, candidate_audit

                    if enforce_kp_code and count_content_words(product.get("focus_keyphrase", "")) < 4:
                        product = auto_fix(product, enforce_four_content_words=True)
                        audit = validate_seo(product)

                    final_products.append(product)
                    audits.append(audit)

                status.update(label="Generation complete.", state="complete")

            st.session_state["seo_products"] = final_products
            st.session_state["seo_audits"] = audits
            st.session_state["run_id"] = st.session_state.get("run_id", 0) + 1

            (OUTPUT_DIR / "endee_final_product_seo.json").write_text(
                json.dumps(
                    {"products": final_products}, ensure_ascii=False, indent=2
                ),
                encoding="utf-8",
            )

            st.success(f"Generated SEO for {len(final_products)} product(s).")

        except requests.exceptions.ConnectionError:
            st.error("Cannot connect to Ollama. Make sure Ollama is running.")

        except requests.exceptions.Timeout:
            st.error(
                "AI generation timed out. Try a smaller PDF or a faster local model."
            )

        except requests.exceptions.HTTPError as error:
            st.error(f"Ollama API error: {error}")

        except Exception as error:
            st.error(f"Generation failed: {error}")


# ============================================================
# 13. FINAL SEO REVIEW DASHBOARD
# ============================================================

if "seo_products" in st.session_state:
    st.divider()
    st.header("3. Final SEO Review")

    products = st.session_state["seo_products"]
    audits = st.session_state["seo_audits"]
    run_id = st.session_state.get("run_id", 0)

    for index, product in enumerate(products):
        audit = audits[index]

        st.subheader(
            f"{index + 1}. {product.get('product_name') or 'Product'} "
            f"({product.get('model', '')})"
        )

        if audit["issues"]:
            st.error(f"{len(audit['issues'])} validation issue(s) found.")
            for issue in audit["issues"]:
                st.write(f"❌ {issue}")
        else:
            st.success("All automated structural checks passed.")

        for warning in audit["warnings"]:
            st.warning(warning)

        metrics = st.columns(5)
        metrics[0].metric(
            "Long description (words)", audit["long_description_words"]
        )
        metrics[1].metric(
            "Short description (words)", f"{audit['short_description_words']} / 80"
        )
        metrics[2].metric("Keyphrase density", f"{audit['keyphrase_density']}%")
        metrics[3].metric(
            "Long sentences", f"{audit['long_sentence_percentage']}%"
        )
        metrics[4].metric(
            "Transition sentences", f"{audit.get('transition_word_percentage', 0)}%"
        )

        tabs = st.tabs([
            "SEO Fields",
            "Introduction",
            "Long Description",
            "Short Description",
            "Images",
            "Please Check",
        ])

        with tabs[0]:
            for field in [
                "product_name",
                "model",
                "focus_keyphrase",
                "focus_keyphrase_word_count",
                "synonyms",
                "seo_title",
                "seo_title_character_count",
                "slug",
                "meta_description",
                "meta_description_character_count",
                "h1",
                "sku",
                "sku_variants",
                "product_identifier",
            ]:
                st.markdown(f"**{field.replace('_', ' ').title()}**")
                st.write(product.get(field, ""))

        with tabs[1]:
            st.text_area(
                "Product introduction",
                product.get("intro", ""),
                height=200,
                key=f"intro_{run_id}_{index}",
            )

        with tabs[2]:
            st.code(product.get("product_description_html", ""), language="html")
            st.download_button(
                "Download Long Description HTML",
                product.get("product_description_html", ""),
                file_name=f"{product.get('model') or 'product'}_long_description.html",
                mime="text/html",
                key=f"long_{run_id}_{index}",
            )

        with tabs[3]:
            st.code(product.get("short_description_html", ""), language="html")
            st.caption(f"Actual word count: {audit['short_description_words']} / 80")

        with tabs[4]:
            st.json(product.get("image_alt_texts", []))

        with tabs[5]:
            st.json(product.get("please_check", []))
            st.markdown("**Source Notes**")
            st.json(product.get("source_notes", []))

        st.divider()

    # ========================================================
    # 14. DOWNLOAD FINAL OUTPUT
    # ========================================================

    st.header("4. Download Final SEO")

    st.download_button(
        "Download All SEO Data (JSON)",
        json.dumps({"products": products}, ensure_ascii=False, indent=2),
        file_name="endee_final_product_seo.json",
        mime="application/json",
        key=f"json_download_{run_id}",
    )

    for index, product in enumerate(products):
        model_code = re.sub(
            r"[^A-Za-z0-9_-]", "_", str(product.get("model") or "product")
        )

        intro_html = "".join(
            f"<p>{html.escape(html.unescape(p.strip()))}</p>"
            for p in re.split(r"\n\s*\n", product.get("intro", ""))
            if p.strip()
        )

        complete_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>{html.escape(html.unescape(product.get('seo_title', '')))}</title>
<meta name="description" content="{html.escape(html.unescape(product.get('meta_description', '')))}">
</head>
<body>
<h1>{html.escape(html.unescape(product.get('h1', '')))}</h1>
{intro_html}
{product.get('product_description_html', '')}
{product.get('short_description_html', '')}
</body>
</html>
"""

        st.download_button(
            f"Download {model_code} WordPress HTML",
            complete_html,
            file_name=f"{model_code}_product_seo.html",
            mime="text/html",
            key=f"html_download_{run_id}_{index}",
        )

    st.info(
        "Important: Automated validation checks formatting, counts and "
        "required structure. Compare all outputs against your editorial "
        "requirements before publishing."
    )