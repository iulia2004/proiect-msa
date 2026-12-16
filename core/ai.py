"""Local AI (lightweight mode for PCs with little RAM):
BioCLIP zero-shot over the short lists in labels.py + Ollama LLM with vision."""
import base64
import io
import json
import logging
import threading

import requests
from django.conf import settings
from PIL import Image, ImageOps

from .labels import ANIMALS, PLANTS

log = logging.getLogger(__name__)
_lock = threading.Lock()
_model = _preprocess = _tok = None
_text_cache = {}


def _load():
    global _model, _preprocess, _tok
    if _model is None:
        import open_clip

        _model, _, _preprocess = open_clip.create_model_and_transforms("hf-hub:imageomics/bioclip")
        _model.eval()
        _tok = open_clip.get_tokenizer("hf-hub:imageomics/bioclip")


def _text_features(kind, labels):
    import torch

    if kind not in _text_cache:
        tokens = _tok([f"a photo of {latin}." for latin, _ in labels])
        with torch.no_grad():
            f = _model.encode_text(tokens)
            f = f / f.norm(dim=-1, keepdim=True)
        _text_cache[kind] = f
    return _text_cache[kind]


def identify(path, kind="plant"):
    """Return the top 3 matches as [{'species','common_name','score'(percent)}]."""
    labels = PLANTS if kind == "plant" else ANIMALS
    try:
        import torch

        with _lock:
            _load()
            txt = _text_features(kind, labels)
            img = _preprocess(ImageOps.exif_transpose(Image.open(path)).convert("RGB")).unsqueeze(0)
            with torch.no_grad():
                f = _model.encode_image(img)
                f = f / f.norm(dim=-1, keepdim=True)
                probs = (100.0 * f @ txt.T).softmax(dim=-1)[0]
            top = probs.topk(min(3, len(labels)))
        return [
            {"species": labels[i][0], "common_name": labels[i][1], "score": round(float(p) * 100, 1)}
            for p, i in zip(top.values.tolist(), top.indices.tolist())
        ]
    except Exception:
        log.exception("BioCLIP failed")
        return []


def _img_b64(path, max_side=768):
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def _chat(prompt, image_b64=None, timeout=600):
    msg = {"role": "user", "content": prompt}
    if image_b64:
        msg["images"] = [image_b64]
    r = requests.post(
        f"{settings.OLLAMA_URL}/api/chat",
        json={
            "model": settings.OLLAMA_MODEL,
            "messages": [msg],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.3},
        },
        timeout=timeout,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


def _text(v):
    if isinstance(v, list):
        return "\n".join(f"• {x}" for x in v)
    return str(v or "")


def _vision_report(prompt, path):
    try:
        raw = _chat(prompt, _img_b64(path))
    except Exception:
        log.exception("Ollama failed")
        return {
            "health": "", "advice": "", "confidence": "", "variety": "",
            "diagnosis": "AI analysis is not available right now. Check that the Ollama service is running "
                         "and that the model has been downloaded (see README).",
        }
    try:
        d = json.loads(raw)
    except ValueError:
        return {"health": "", "diagnosis": raw, "advice": "", "confidence": "", "variety": ""}
    return {
        "health": _text(d.get("health")),
        "diagnosis": _text(d.get("diagnosis")),
        "advice": _text(d.get("advice")),
        "confidence": _text(d.get("confidence")),
        "variety": _variety(d.get("variety")),
    }


_NO_VARIETY = {"", "none", "unknown", "n/a", "na", "null", "not sure", "no", "-", "species", "the species"}


def _variety(v):
    """Clean the cultivar name the model suggests; empty when it did not recognise one."""
    v = str(v or "").strip().strip("'\"").strip()
    return "" if v.casefold() in _NO_VARIETY or len(v) > 80 else v


_FORMAT = (
    'Reply ONLY with valid JSON, in English, with the keys: '
    '"health" (a single word or short phrase), '
    '"diagnosis" (what you see in the photo, 2-4 sentences), '
    '"advice" (a list of 3-5 short, concrete tips), '
    '"confidence" ("low", "medium" or "high"). '
    'If you are not sure about something, say so clearly.'
)


def diagnose_plant(path, species, common):
    guess = f"{species} ({common})" if species else "unknown"
    prompt = (
        f"You are a plant care expert. The plant in the photo was probably identified as: {guess}. "
        "Examine the leaves, stem and soil: spots, yellowing, drying, pests, too much or too little water. "
        'For "health" use: healthy / minor problems / serious problems. '
        'Also add the key "variety": the cultivar name (for example \'Thai Constellation\' or \'Albo\' for a '
        "variegated Monstera, 'Marble Queen' for a Pothos) only if the photo clearly shows a well-known cultivar, "
        "otherwise an empty string. Do not guess a cultivar for a plain green plant. " + _FORMAT
    )
    return _vision_report(prompt, path)


def pet_advice(path, species, common):
    guess = f"{species} ({common})" if species else "unknown"
    prompt = (
        f"You are a pet care expert. The animal in the photo was probably identified as: {guess}. "
        'For "health" describe the general visible appearance. For "advice" give care tips for this species '
        "(food, exercise, hygiene, health). Do not make medical diagnoses; recommend a vet for any concern. "
        + _FORMAT
    )
    return _vision_report(prompt, path)


def moderate(text):
    """Return (ok, reason). Fails open: if the AI is unavailable, the post is allowed."""
    if not settings.MODERATE_FORUM:
        return True, ""
    prompt = (
        "You are a moderator on a forum about plants and pets. Decide whether the message below is acceptable "
        "(no insults, hate, spam, ads or illegal/dangerous content, for example advice to harm animals). "
        'Reply ONLY with JSON: {"ok": true or false, "reason": "short, in English, empty if ok"}.\n\nMessage:\n' + text[:3000]
    )
    try:
        d = json.loads(_chat(prompt, timeout=40))
        return bool(d.get("ok", True)), str(d.get("reason", ""))
    except Exception:
        log.warning("Moderation unavailable - allowing post")
        return True, ""
