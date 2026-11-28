"""AI-assisted image validation & incident classification.

Two engines, always clearly labelled in every result (`method` field):

1. ``clip`` – real zero-shot classification with OpenAI CLIP (ViT-B/32 via HuggingFace
   transformers, runs locally on CPU). The image embedding is compared with text-prompt
   embeddings for every incident category plus "irrelevant image" prompts and hazard prompts.
   No custom training data is needed.

2. ``heuristic-fallback`` – used when torch/transformers or the model weights are not
   available. It is NOT CLIP and does not recognise objects. It combines
   (a) keyword analysis of the title/description, (b) weak colour/texture cues computed from
   the pixels, and (c) image-quality and duplicate checks. Confidence is capped at 0.65.

Both engines feed the same result format; final verification always stays with the RWA admin.
"""
import importlib.util
import logging
import math
import re
import threading
import time

from PIL import Image, ImageFilter, ImageStat

from ..config import Config
from ..constants import CATEGORIES, SEVERITIES, category_label

log = logging.getLogger("samriddhi.ai")

# ---------------------------------------------------------------- prompts --
CLIP_PROMPTS = {
    "water_leakage": ["a photo of water leaking from a pipe", "a photo of a wet ceiling with water seepage",
                      "a photo of a burst water pipe spraying water", "a photo of a dripping tap and water on the floor"],
    "waterlogging": ["a photo of a flooded street with stagnant water", "a photo of waterlogging in a parking area",
                     "a photo of a blocked storm drain with rainwater"],
    "sewage": ["a photo of sewage overflowing from a manhole", "a photo of dirty brown sewage water leaking",
               "a photo of an open drain with sewage"],
    "lift": ["a photo of an elevator with an out of order sign", "a photo of a broken lift door",
             "a photo of an elevator control panel"],
    "electrical": ["a photo of exposed electrical wires", "a photo of a burnt electrical switchboard",
                   "a photo of a damaged electricity meter panel", "a photo of a dark building during a power outage"],
    "fire_safety": ["a photo of fire or smoke in a building", "a photo of a fire extinguisher",
                    "a photo of a blocked fire exit", "a photo of a fire hose reel cabinet"],
    "waste": ["a photo of overflowing garbage bins", "a photo of a pile of waste and trash on the ground",
              "a photo of uncollected garbage bags"],
    "stray_animals": ["a photo of stray dogs", "a photo of a stray cow on a road", "a photo of monkeys on a building"],
    "illegal_construction": ["a photo of unauthorised construction work with bricks", "a photo of building scaffolding",
                             "a photo of construction debris and cement bags"],
    "parking": ["a photo of a car parked blocking a gate", "a photo of cars parked in a no parking area",
                "a photo of a crowded parking lot"],
    "noise": ["a photo of loudspeakers at a party", "a photo of loud construction machinery"],
    "road_damage": ["a photo of a pothole on a road", "a photo of a cracked damaged road",
                    "a photo of a broken footpath or wall"],
    "other": ["a photo of a damaged building facility", "a photo of a maintenance problem in an apartment complex"],
}
IRRELEVANT_PROMPTS = ["a selfie of a person's face", "a screenshot of a phone screen", "a photo of food on a plate",
                      "a cartoon or meme", "a completely black or blank image", "a photo of a document with text",
                      "a photo of a beautiful landscape or sky"]
HAZARD_PROMPTS = {"critical": ["a photo of a fire with flames and smoke", "a photo of sparks from electrical wires",
                               "a photo of a severe flood", "a photo of a collapsed structure"],
                  "minor": ["a photo of a small puddle", "a photo of a minor stain", "a photo of a tidy clean area"]}
NON_VISUAL = {"noise", "parking", "other"}

# ------------------------------------------------------------- text rules --
KEYWORDS = {
    "water_leakage": ["leak", "seep", "dripping", "drip", "pipe", "plumb", "tap", "burst", "overhead tank",
                      "water tank", "damp", "wet ceiling", "water supply", "no water", "valve"],
    "waterlogging": ["waterlog", "water logging", "flood", "stagnant", "rainwater", "storm drain", "puddle", "drainage",
                     "drain blocked", "clogged drain"],
    "sewage": ["sewage", "sewer", "manhole", "septic", "stink", "foul smell", "toilet overflow", "sanitation", "stp"],
    "lift": ["lift", "elevator", "stuck", "trapped", "lift door", "escalator"],
    "electrical": ["electric", "power", "outage", "short circuit", "wire", "wiring", "spark", "switchboard", "mcb",
                   "transformer", "voltage", "meter", "dg set", "generator", "street light", "shock", "tripping"],
    "fire_safety": ["fire", "smoke", "extinguisher", "fire exit", "hydrant", "sprinkler", "fire alarm", "hose reel",
                    "burning", "flame", "smoke detector"],
    "waste": ["garbage", "waste", "trash", "dustbin", "bin", "litter", "dump", "segregation", "rubbish", "debris pile"],
    "stray_animals": ["stray", "dog", "dogs", "cattle", "cow", "monkey", "snake", "animal", "bite", "cats"],
    "illegal_construction": ["illegal construction", "unauthorised", "unauthorized", "encroach", "extension",
                             "construction", "permission", "balcony enclosure", "structural change"],
    "parking": ["parking", "parked", "car", "vehicle", "bike", "blocking", "slot", "visitor parking", "towing"],
    "noise": ["noise", "loud", "music", "party", "speaker", "honking", "late night", "disturbance", "drilling"],
    "road_damage": ["pothole", "road", "crack", "footpath", "pavement", "speed breaker", "boundary wall", "gate",
                    "compound wall", "tiles broken", "paver"],
}
CRITICAL_WORDS = ["fire", "smoke", "spark", "electrocut", "shock", "trapped", "stuck inside", "collapse", "gas leak",
                  "injur", "emergency", "flame", "burning", "live wire"]
HIGH_WORDS = ["flood", "overflow", "no water", "no power", "outage", "entire", "whole block", "all flats", "urgent",
              "elderly", "bite", "since 2 days", "since two days", "hazard", "danger", "sewage"]
MINOR_WORDS = ["minor", "small", "slight", "cosmetic", "occasional", "little"]


def _tokens(text):
    return text.lower()


# Phrases that name a *place* rather than the problem (e.g. "near the lift lobby" is not a lift fault)
LOCATION_PHRASES = ["lift lobby", "lift area", "near the lift", "near lift", "parking area", "car park", "road side",
                    "main road", "near the gate", "near gate", "meter room", "garbage room", "fire exit staircase"]


def _strip_locations(t: str) -> str:
    for p in LOCATION_PHRASES:
        t = t.replace(p, " ")
    return t


def text_scores(title: str, description: str) -> dict:
    t = _strip_locations(_tokens(f"{title} {title} {description}"))  # title weighted x2
    raw = {}
    for cat, words in KEYWORDS.items():
        s = 0.0
        for w in words:
            n = len(re.findall(r"\b" + re.escape(w), t))
            if n:
                s += (1.5 if " " in w else 1.0) * min(n, 3)
        raw[cat] = s
    total = sum(raw.values())
    if total == 0:
        return {c: 0.0 for c in CATEGORIES}
    return {c: raw.get(c, 0.0) / total for c in CATEGORIES}


def severity_from_text(category, title, description):
    t = _tokens(f"{title} {description}")
    sev = CATEGORIES.get(category, CATEGORIES["other"])[1]
    reasons = [f"Default severity for '{category_label(category)}' is {sev}"]
    crit = [w for w in CRITICAL_WORDS if w in t]
    high = [w for w in HIGH_WORDS if w in t]
    minor = [w for w in MINOR_WORDS if w in t]
    if crit:
        sev = "critical"
        reasons.append("Safety-critical keywords found: " + ", ".join(crit[:4]))
    elif high and SEVERITIES.index(sev) > SEVERITIES.index("high"):
        sev = "high"
        reasons.append("Impact/urgency keywords found: " + ", ".join(high[:4]))
    if minor and not crit:
        i = min(SEVERITIES.index(sev) + 1, len(SEVERITIES) - 1)
        if SEVERITIES[i] != sev:
            reasons.append("Described as minor (" + ", ".join(minor[:3]) + ") – lowered one level")
        sev = SEVERITIES[i]
    return sev, reasons


# --------------------------------------------------------- image features --
def image_quality(img: Image.Image) -> dict:
    w, h = img.size
    small = img.convert("RGB").resize((128, 128))
    stat = ImageStat.Stat(small.convert("L"))
    edges = ImageStat.Stat(small.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0]
    return {"width": w, "height": h, "brightness": round(stat.mean[0], 1), "contrast": round(stat.stddev[0], 1),
            "edge_density": round(edges, 1)}


def colour_cues(img: Image.Image) -> dict:
    """Weak pixel-statistics cues (fallback only). Returns category->score in [0,1]."""
    b = img.convert("RGB").resize((96, 96)).tobytes()
    px = list(zip(b[0::3], b[1::3], b[2::3]))
    n = len(px)
    blue = brown = red = gray = green = dark = 0
    for r, g, b in px:
        mx, mn = max(r, g, b), min(r, g, b)
        if mx < 45:
            dark += 1
        if mx - mn < 18 and mx >= 45:
            gray += 1
        if b > r + 20 and b >= g:
            blue += 1
        if r > g > b and r - b > 35 and 50 < r < 200:
            brown += 1
        if r > 180 and r > g + 50 and g > b:
            red += 1
        if g > r + 15 and g > b + 15:
            green += 1
    f = {k: v / n for k, v in dict(blue=blue, brown=brown, red=red, gray=gray, green=green, dark=dark).items()}
    q = image_quality(img)
    edge = min(q["edge_density"] / 40.0, 1.0)
    cues = {c: 0.0 for c in CATEGORIES}
    cues["water_leakage"] = 0.6 * f["blue"] + 0.4 * f["gray"]
    cues["waterlogging"] = 0.7 * f["blue"] + 0.3 * f["brown"]
    cues["sewage"] = 0.7 * f["brown"] + 0.3 * f["dark"]
    cues["fire_safety"] = 0.8 * f["red"] + 0.2 * f["dark"]
    cues["electrical"] = 0.5 * f["dark"] + 0.3 * f["gray"] * edge
    cues["waste"] = 0.5 * edge * (1 - f["gray"]) + 0.2 * f["brown"]
    cues["road_damage"] = 0.6 * f["gray"] * edge + 0.2 * f["dark"]
    cues["stray_animals"] = 0.3 * f["brown"] + 0.2 * f["green"]
    tot = sum(cues.values())
    return ({c: v / tot for c, v in cues.items()} if tot > 0 else cues), {k: round(v, 3) for k, v in f.items()}


def quality_flags(q: dict) -> list:
    flags = []
    if q["width"] < 200 or q["height"] < 200:
        flags.append({"code": "LOW_RESOLUTION", "level": "warning",
                      "message": f"Image is very small ({q['width']}x{q['height']}); details may not be verifiable."})
    if q["contrast"] < 6:
        flags.append({"code": "BLANK_IMAGE", "level": "warning",
                      "message": "Image is almost uniform (blank / covered lens?)."})
    elif q["brightness"] < 25:
        flags.append({"code": "TOO_DARK", "level": "warning", "message": "Image is extremely dark."})
    elif q["brightness"] > 245:
        flags.append({"code": "OVEREXPOSED", "level": "warning", "message": "Image is overexposed."})
    return flags


# ------------------------------------------------------------------ CLIP --
class ClipEngine:
    def __init__(self):
        self.model = None
        self.processor = None
        self.torch = None
        self.status = "not loaded"
        self.error = None
        self._lock = threading.Lock()
        self._labels = []
        self._text_emb = None

    def available(self) -> bool:
        if Config.AI_MODE == "heuristic":
            self.status = "disabled (AI_MODE=heuristic)"
            return False
        if self.model is not None:
            return True
        with self._lock:
            if self.model is not None:
                return True
            if self.error:  # don't retry a failed load on every request
                return False
            if not clip_dependencies_installed():
                self.error = "torch / transformers not installed (optional – run install_ai.bat, see README §5.1)"
                self.status = "unavailable"
                return False
            try:
                t0 = time.time()
                import torch  # noqa
                from transformers import CLIPModel, CLIPProcessor
                self.torch = torch
                self.model = CLIPModel.from_pretrained(Config.CLIP_MODEL)
                self.processor = CLIPProcessor.from_pretrained(Config.CLIP_MODEL)
                self.model.eval()
                self._prepare_text()
                self.status = f"loaded {Config.CLIP_MODEL} in {time.time() - t0:.1f}s"
                log.info("CLIP %s", self.status)
                return True
            except Exception as e:
                self.model = None
                self.error = f"{e.__class__.__name__}: {str(e)[:300]}"
                self.status = "unavailable"
                log.warning("CLIP unavailable, using heuristic fallback: %s", self.error)
                return False

    @staticmethod
    def _as_tensor(out):
        if hasattr(out, "norm"):
            return out
        for attr in ("image_embeds", "text_embeds", "pooler_output"):
            v = getattr(out, attr, None)
            if v is not None:
                return v
        raise TypeError("unexpected CLIP output type")

    def _prepare_text(self):
        labels, prompts = [], []
        for cat, ps in CLIP_PROMPTS.items():
            for p in ps:
                labels.append(("cat", cat)); prompts.append(p)
        for p in IRRELEVANT_PROMPTS:
            labels.append(("irrelevant", p)); prompts.append(p)
        for lvl, ps in HAZARD_PROMPTS.items():
            for p in ps:
                labels.append(("hazard", lvl)); prompts.append(p)
        with self.torch.no_grad():
            inp = self.processor(text=prompts, return_tensors="pt", padding=True)
            emb = self._as_tensor(self.model.get_text_features(**inp))
            self._text_emb = emb / emb.norm(dim=-1, keepdim=True)
        self._labels = labels
        self._prompts = prompts

    def classify(self, img: Image.Image) -> dict:
        torch = self.torch
        with torch.no_grad():
            inp = self.processor(images=img.convert("RGB"), return_tensors="pt")
            emb = self._as_tensor(self.model.get_image_features(**inp))
            emb = emb / emb.norm(dim=-1, keepdim=True)
            scale = float(self.model.logit_scale.exp()) if hasattr(self.model, "logit_scale") else 100.0
            logits = (scale * emb @ self._text_emb.T)[0].tolist()
        # Aggregate prompts per class with log-sum-exp, softmax over categories + "irrelevant"
        groups = {}
        hazard = {}
        for (kind, key), lg, p in zip(self._labels, logits, self._prompts):
            if kind == "cat":
                groups.setdefault(key, []).append(lg)
            elif kind == "irrelevant":
                groups.setdefault("__irrelevant__", []).append(lg)
            else:
                hazard.setdefault(key, []).append(lg)

        def lse(xs):
            m = max(xs)
            return m + math.log(sum(math.exp(x - m) for x in xs))
        agg = {k: lse(v) for k, v in groups.items()}
        m = max(agg.values())
        exps = {k: math.exp(v - m) for k, v in agg.items()}
        z = sum(exps.values())
        probs = {k: v / z for k, v in exps.items()}
        hz = {k: lse(v) for k, v in hazard.items()}
        hm = max(hz.values())
        he = {k: math.exp(v - hm) for k, v in hz.items()}
        hzp = {k: v / sum(he.values()) for k, v in he.items()}
        best_prompt = self._prompts[max(range(len(logits)), key=lambda i: logits[i])]
        return {"probs": probs, "hazard": hzp, "best_prompt": best_prompt}


def clip_dependencies_installed() -> bool:
    return importlib.util.find_spec("torch") is not None and importlib.util.find_spec("transformers") is not None


clip_engine = ClipEngine()


def ai_status() -> dict:
    avail = clip_engine.model is not None
    deps = clip_dependencies_installed()
    if avail:
        active = "clip"
    elif Config.AI_MODE == "heuristic" or not deps or clip_engine.error:
        active = "heuristic-fallback"
    else:
        active = "clip (model loading…)"
    return {"configured_mode": Config.AI_MODE, "clip_loaded": avail, "clip_model": Config.CLIP_MODEL,
            "clip_dependencies_installed": deps, "clip_status": clip_engine.status,
            "clip_error": clip_engine.error or (None if deps else "torch / transformers not installed (optional)"),
            "active_engine": active}


# --------------------------------------------------------------- analyse --
def analyze(*, title: str, description: str, selected_category: str, images: list,
            duplicate_lookup=None) -> dict:
    """Analyse an incident submission.

    images: list of (name, PIL.Image, phash, sha256)
    duplicate_lookup: callable(phash, sha256) -> list of incident refs already using a (near-)identical image
    """
    t0 = time.time()
    if selected_category not in CATEGORIES:
        selected_category = "other"
    tscores = text_scores(title or "", description or "")
    text_signal = max(tscores.values()) if tscores else 0
    flags = []
    per_image = []
    use_clip = bool(images) and clip_engine.available()
    method = "clip" if use_clip else "heuristic-fallback"

    img_cat_probs = None
    irrelevant_p = None
    hazard = None
    for name, img, phash, sha in images:
        q = image_quality(img)
        info = {"name": name, "quality": q, "flags": quality_flags(q)}
        if duplicate_lookup:
            dups = duplicate_lookup(phash, sha)
            if dups:
                info["flags"].append({"code": "DUPLICATE_IMAGE", "level": "warning",
                                      "message": "Identical or near-identical image already used in "
                                                 + ", ".join(dups[:3])})
        res = None
        if use_clip:
            try:
                res = clip_engine.classify(img)
            except Exception as e:  # runtime inference failure -> honest fallback, never a crash
                log.exception("CLIP inference failed")
                clip_engine.error = f"inference error: {e.__class__.__name__}: {str(e)[:200]}"
                clip_engine.model = None
                use_clip, method = False, "heuristic-fallback"
        if res is not None:
            p = res["probs"]
            irr = p.pop("__irrelevant__", 0.0)
            tot = sum(p.values()) or 1
            catp = {k: v / tot for k, v in p.items()}
            info["clip"] = {"irrelevant_probability": round(irr, 4), "best_matching_prompt": res["best_prompt"],
                            "top": sorted(({"category": k, "label": category_label(k), "score": round(v, 4)}
                                           for k, v in catp.items()), key=lambda x: -x["score"])[:3]}
            if irr > 0.5:
                info["flags"].append({"code": "IRRELEVANT_IMAGE", "level": "warning",
                                      "message": f"Image looks unrelated to a maintenance issue "
                                                 f"(closest: '{res['best_prompt']}', p={irr:.2f})."})
            img_cat_probs = catp if img_cat_probs is None else {k: (img_cat_probs[k] + catp[k]) / 2 for k in catp}
            irrelevant_p = irr if irrelevant_p is None else max(irrelevant_p, irr)
            hazard = res["hazard"] if hazard is None else {k: max(hazard[k], res["hazard"][k]) for k in hazard}
        else:
            cues, fractions = colour_cues(img)
            info["colour_cues"] = {"pixel_fractions": fractions,
                                   "note": "Weak colour/texture statistics – not object recognition."}
            img_cat_probs = cues if img_cat_probs is None else {k: (img_cat_probs[k] + cues[k]) / 2 for k in cues}
        flags.extend(info["flags"])
        per_image.append(info)

    # ---- combine
    if use_clip:
        w_img, w_txt = (0.75, 0.25) if text_signal > 0 else (1.0, 0.0)
        combined = {c: w_img * img_cat_probs.get(c, 0) + w_txt * tscores.get(c, 0) for c in CATEGORIES}
    elif text_signal > 0:
        if img_cat_probs and sum(img_cat_probs.values()) > 0:
            combined = {c: 0.85 * tscores[c] + 0.15 * img_cat_probs.get(c, 0) for c in CATEGORIES}
        else:
            combined = dict(tscores)
    else:
        combined = {c: (1.0 if c == selected_category else 0.0) for c in CATEGORIES}

    suggested = max(combined, key=combined.get)
    confidence = combined[suggested]
    if not use_clip:
        confidence = min(confidence, 0.65)
        if text_signal == 0:
            confidence = 0.15
            flags.append({"code": "INSUFFICIENT_SIGNAL", "level": "info",
                          "message": "Description has no recognisable keywords and CLIP is not available; "
                                     "kept the resident's category."})

    mismatch = {"image_vs_selected": False, "text_vs_selected": False}
    if use_clip and img_cat_probs and selected_category not in NON_VISUAL:
        ranked = sorted(img_cat_probs, key=img_cat_probs.get, reverse=True)
        if selected_category not in ranked[:3] and img_cat_probs.get(selected_category, 0) < 0.12:
            mismatch["image_vs_selected"] = True
            flags.append({"code": "IMAGE_CATEGORY_MISMATCH", "level": "warning",
                          "message": f"Image looks most like '{category_label(ranked[0])}', not the selected "
                                     f"'{category_label(selected_category)}'."})
    if text_signal > 0:
        ttop = max(tscores, key=tscores.get)
        if ttop != selected_category and tscores[ttop] >= 0.5 and tscores.get(selected_category, 0) < 0.15:
            mismatch["text_vs_selected"] = True
            flags.append({"code": "TEXT_CATEGORY_MISMATCH", "level": "info",
                          "message": f"Description reads like '{category_label(ttop)}' rather than "
                                     f"'{category_label(selected_category)}'."})
    if not images:
        flags.append({"code": "NO_IMAGE", "level": "info", "message": "No photo attached – image validation skipped."})

    sev, reasons = severity_from_text(suggested if confidence >= 0.4 else selected_category, title, description)
    if hazard:
        if hazard.get("critical", 0) > 0.6 and sev != "critical":
            sev = "high" if sev in ("medium", "low") else "critical"
            reasons.append(f"CLIP: image resembles a hazardous situation (p={hazard['critical']:.2f})")
        elif hazard.get("minor", 0) > 0.7 and sev in ("high", "medium"):
            reasons.append(f"CLIP: image resembles a minor situation (p={hazard['minor']:.2f}); not lowered automatically")

    relevant = None
    if use_clip:
        relevant = (irrelevant_p is not None and irrelevant_p <= 0.5)
    warn = [f for f in flags if f["level"] == "warning"]
    return {
        "method": method,
        "method_label": ("CLIP zero-shot image classification (local model)" if use_clip
                         else "Heuristic fallback – keyword + colour statistics (NOT CLIP)"),
        "model": Config.CLIP_MODEL if use_clip else None,
        "selected_category": selected_category,
        "suggested_category": suggested,
        "suggested_label": category_label(suggested),
        "confidence": round(confidence, 4),
        "image_relevant": relevant,
        "category_scores": sorted(({"category": c, "label": category_label(c), "score": round(v, 4)}
                                   for c, v in combined.items() if v > 0), key=lambda x: -x["score"])[:5],
        "text_scores": sorted(({"category": c, "label": category_label(c), "score": round(v, 4)}
                               for c, v in tscores.items() if v > 0), key=lambda x: -x["score"])[:5],
        "images": per_image,
        "mismatch": mismatch,
        "severity_suggestion": sev,
        "severity_reasons": reasons,
        "flags": flags,
        "needs_admin_attention": bool(warn) or any(mismatch.values()),
        "inference_ms": int((time.time() - t0) * 1000),
        "fallback_reason": None if use_clip else (clip_engine.error or clip_engine.status if images else "no image"),
        "disclaimer": "AI output is advisory. The RWA administrator makes the final verification decision.",
    }
