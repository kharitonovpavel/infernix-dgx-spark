#!/usr/bin/env python3
"""Smoke-Test für Infernix: Reasoning-Stufen, Vision (Rechnung als Bild), Tool-Call.
Aufruf: python3 kigilde/bench/smoke.py <base_url> <model_id> <out.json>
Nur Standardbibliothek + Pillow. Läuft gegen Qwen4 und Flash-Next."""
import base64, io, json, sys, time, urllib.request

BASE, MODEL, OUT = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
TIMEOUT = 180
results = {}


def post(body):
    body = {"model": MODEL, **body}
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.load(r)
        return data, time.time() - t, None
    except urllib.error.HTTPError as e:
        return None, time.time() - t, f"HTTP {e.code}: {e.read().decode()[:400]}"
    except Exception as e:  # Timeout = Stall
        return None, time.time() - t, f"{type(e).__name__}: {e}"


# 1) Reasoning-Stufen. "off" geht seit dem KI-Gilde-Fix auch als reasoning_effort ("off" oder "none").
PROMPT = "Ein Zug fährt um 9:47 ab und braucht 2 h 38 min. Wann kommt er an? Antworte am Ende mit 'Antwort: HH:MM'."
OFF = {"reasoning_effort": "off"}  # vor dem Fix: nur {"chat_template_kwargs": {"enable_thinking": False}}
for level in ["off", "low", "high", "xhigh"]:
    lv = OFF if level == "off" else {"reasoning_effort": level}
    data, dt, err = post({"messages": [{"role": "user", "content": PROMPT}],
                          **lv, "max_tokens": 8192, "temperature": 0.6})
    if err:
        results[f"reasoning_{level}"] = {"ok": False, "error": err, "sec": round(dt, 1)}
        continue
    m = data["choices"][0]["message"]
    rc = m.get("reasoning_content") or m.get("reasoning") or ""
    u = data.get("usage", {})
    results[f"reasoning_{level}"] = {
        "ok": "12:25" in (m.get("content") or ""), "sec": round(dt, 1),
        "reasoning_chars": len(rc), "completion_tokens": u.get("completion_tokens"),
        "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
        "content": (m.get("content") or "")[-200:], "reasoning_head": rc[:200]}

# 2) Vision: Rechnung als PNG
from PIL import Image, ImageDraw, ImageFont
img = Image.new("RGB", (900, 1100), "white")
d = ImageDraw.Draw(img)
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"  # Debian/Ubuntu: fonts-dejavu-core
fb, fn, fs = ImageFont.truetype(F.replace(".ttf", "-Bold.ttf"), 40), ImageFont.truetype(F, 26), ImageFont.truetype(F, 20)
d.text((60, 50), "Muster Elektro GmbH", font=fb, fill="black")
d.text((60, 110), "Hauptstraße 12 · 04318 Leipzig", font=fs, fill="gray")
d.text((60, 200), "RECHNUNG", font=fb, fill="black")
d.text((60, 270), "Rechnungsnummer: RE-2026-04817", font=fn, fill="black")
d.text((60, 310), "Rechnungsdatum: 28.11.2026", font=fn, fill="black")
d.text((60, 350), "Kundennummer: K-1093", font=fn, fill="black")
y = 440
for pos, (txt, eur) in enumerate([("Installation Wallbox 11 kW", "1.240,00"), ("Kabel NYM-J 5x6 mm², 18 m", "212,40"),
                                  ("Anfahrt", "45,00")], 1):
    d.text((60, y), f"{pos}  {txt}", font=fn, fill="black"); d.text((700, y), f"{eur} €", font=fn, fill="black"); y += 50
d.line((60, y + 10, 840, y + 10), fill="black", width=2)
d.text((60, y + 30), "Netto", font=fn, fill="black"); d.text((700, y + 30), "1.497,40 €", font=fn, fill="black")
d.text((60, y + 75), "USt. 19 %", font=fn, fill="black"); d.text((700, y + 75), "284,51 €", font=fn, fill="black")
d.text((60, y + 130), "Gesamtbetrag", font=fb, fill="black"); d.text((640, y + 130), "1.781,91 €", font=fb, fill="black")
buf = io.BytesIO(); img.save(buf, "PNG")
uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
data, dt, err = post({"messages": [{"role": "user", "content": [
    {"type": "image_url", "image_url": {"url": uri}},
    {"type": "text", "text": "Lies aus der Rechnung die Rechnungsnummer und den Gesamtbetrag. Antworte nur als JSON {\"rechnungsnummer\": ..., \"gesamtbetrag\": ...}."}]}],
    **OFF, "max_tokens": 512, "temperature": 0.2})
if err:
    results["vision"] = {"ok": False, "error": err, "sec": round(dt, 1)}
else:
    c = data["choices"][0]["message"].get("content") or ""
    results["vision"] = {"ok": "RE-2026-04817" in c and ("1.781,91" in c or "1781.91" in c or "1781,91" in c),
                         "sec": round(dt, 1), "content": c, "prompt_tokens": data.get("usage", {}).get("prompt_tokens")}

# 3) Tool-Call im OpenAI-Format
tools = [{"type": "function", "function": {"name": "get_weather", "description": "Aktuelles Wetter für eine Stadt",
          "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]}},
                         "required": ["city"]}}}]
data, dt, err = post({"messages": [{"role": "user", "content": "Wie warm ist es gerade in Leipzig? Nutze das Werkzeug, in Celsius."}],
                      "tools": tools, "tool_choice": "auto", "reasoning_effort": "low", "max_tokens": 2048})
if err:
    results["tool_call"] = {"ok": False, "error": err, "sec": round(dt, 1)}
else:
    m = data["choices"][0]["message"]; tc = m.get("tool_calls") or []
    args = {}
    try:
        args = json.loads(tc[0]["function"]["arguments"]) if tc else {}
    except Exception:
        pass
    results["tool_call"] = {"ok": bool(tc) and tc[0]["function"]["name"] == "get_weather" and "leipzig" in str(args.get("city", "")).lower(),
                            "sec": round(dt, 1), "finish_reason": data["choices"][0].get("finish_reason"), "tool_calls": tc}

json.dump(results, open(OUT, "w"), ensure_ascii=False, indent=1)
for k, v in results.items():
    print(f"{k:18} {'OK ' if v.get('ok') else 'NEIN'} {v.get('sec')} s  " +
          ", ".join(f"{x}={v[x]}" for x in ("reasoning_chars", "completion_tokens", "reasoning_tokens", "error") if x in v))
