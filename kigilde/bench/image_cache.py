#!/usr/bin/env python3
"""Prüft, ob Bild-Präfixe ohne eigenen Marker aus dem Prefix-Cache kommen.

Aufruf: python3 kigilde/bench/image_cache.py <base_url> <model_id> [anzahl_bilder]

Schickt N Bilder plus Frage A, danach dieselben Bilder plus eine andere Frage B, beide Male
ohne prompt_cache_breakpoint. Vor dem KI-Gilde-Fix kam bei der zweiten Anfrage nur der
System-Prompt aus dem Cache (~80 Tokens), mit dem Fix fast der ganze Bild-Präfix.
Nur Standardbibliothek + Pillow.
"""
import base64, io, json, random, sys, time, urllib.request

from PIL import Image, ImageDraw

BASE, MODEL = sys.argv[1].rstrip("/"), sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 6
seed = int(time.time())  # neue Bilder pro Lauf, damit nichts aus früheren Läufen trifft


def picture(i):
    rnd = random.Random(seed * 100 + i)
    img = Image.new("RGB", (640, 480), tuple(rnd.randrange(256) for _ in range(3)))
    d = ImageDraw.Draw(img)
    for _ in range(12):
        x, y = rnd.randrange(600), rnd.randrange(440)
        d.rectangle((x, y, x + 40, y + 40), fill=tuple(rnd.randrange(256) for _ in range(3)))
    d.text((20, 20), f"Bild {i + 1} / Lauf {seed}", fill="white")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


images = [{"type": "image_url", "image_url": {"url": picture(i)}} for i in range(N)]


def ask(question):
    body = {"model": MODEL, "max_tokens": 64, "reasoning_effort": "none",
            "messages": [{"role": "system", "content": "Antworte kurz."},
                         {"role": "user", "content": images + [{"type": "text", "text": question}]}]}
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    u = data.get("usage", {})
    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
    return u.get("prompt_tokens"), cached, time.time() - t


p1, c1, t1 = ask("Wie viele Bilder siehst du?")
p2, c2, t2 = ask("Welche Farbe hat der Hintergrund von Bild 1?")
print(f"Anfrage 1: prompt {p1}, aus dem Cache {c1}, {t1:.1f} s")
print(f"Anfrage 2: prompt {p2}, aus dem Cache {c2}, {t2:.1f} s")
ok = c2 is not None and p2 and c2 >= 0.8 * p2
print("Bild-Präfix aus dem Cache:", "JA" if ok else "NEIN")
sys.exit(0 if ok else 1)
