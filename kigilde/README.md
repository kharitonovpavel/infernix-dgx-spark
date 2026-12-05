# Infernix auf dem DGX Spark: der KI-Gilde-Fork

**Kurz:** Ein Fork von [eugene-kamenev/Infernix-dgx-spark-gb10](https://github.com/eugene-kamenev/Infernix-dgx-spark-gb10)
mit den Fixes und Einstellungen, mit denen wir **Qwen4-35B-A3B** und **Qwen3.8-Flash-Next** auf einem
NVIDIA DGX Spark (GB10, 128 GB Unified Memory) im Agenten-Betrieb fahren. Die Engine selbst stammt
vollständig vom Autor (Apache 2.0). Hier liegen nur unsere Änderungen dazu.

📖 Ausführlich mit allen Messwerten:
**[building-agents.com/de/concepts/inferenz-engines/infernix](https://building-agents.com/de/concepts/inferenz-engines/infernix)**
([English](https://building-agents.com/en/concepts/inferenz-engines/infernix))

---

## Messwerte (DGX Spark, 04.12.2026)

`llama-benchy` 0.4.0, `pp2048 / tg128`, 3 Läufe je Stufe, ohne Prefix-Cache. Prefill-Werte aus dem
Engine-Log (die pp-Spalte von llama-benchy stimmt bei Infernix nicht).

| | Qwen3.8-Flash-Next | **Qwen4-35B-A3B** | Faktor |
|---|---:|---:|---:|
| Decode, 1 Anfrage | 100,7 tok/s | **123,5 tok/s** | ×1,23 |
| Decode, 2 gleichzeitig (gesamt) | 88,5 tok/s | **184,3 tok/s** | ×2,08 |
| Decode, 4 gleichzeitig (gesamt) | 102,6 tok/s | **215,6 tok/s** | ×2,10 |
| Prefill, 8K Kontext | 3,58k tok/s | **5,87k tok/s** | ×1,64 |
| Prefill, 32K Kontext | 3,53k tok/s | **5,78k tok/s** | ×1,64 |
| Erstes Token bei 32K | 9,3 s | **5,7 s** | −39 % |
| MTP-Akzeptanz | 70,5 % | 51,2 % | |
| Speicher (Standard-Einstellungen) | ~85 GiB | **~63 GiB** | −22 GiB |

Flash-Next lief mit unseren Produktiv-Einstellungen (n-gram-Tabelle von der NVMe, Prefill-Stücke
4096). Qwen4 lief mit den Standardwerten des Autors. Qwen4 nimmt weniger MTP-Entwürfe an und ist
trotzdem schneller, weil es nur ~3 Mrd. aktive Parameter rechnet.

## Was dieser Fork ändert

| # | Problem im Original | Fix |
|---|---|---|
| 1 | **Ein einzelner Tool-Call reißt die ganze Engine mit.** Bei zwei gleichzeitigen Agenten-Anfragen mit Tools kam `committed tool grammar and parameter decoder disagree` (ein `std::logic_error` in `ToolCallOutputDecoder::finish`). Der landete im Catch-all des Workers: `FATAL inference engine failed; server stopped, exit status 2`. Bei uns standen dadurch nachts 7 Stunden lang alle Agenten. | Der Fehler wird als `runtime::RequestOutputError` weitergegeben, den Infernix für genau diesen Fall vorsieht: Die betroffenen Anfragen bekommen einen Fehler, die Engine läuft weiter (`… failed N running request(s); the Engine keeps serving`). `src/models/qwen3_5/frontend/output_session.cpp` |
| 2 | **Denken abschalten geht bei Qwen4 nur über Umwege.** `reasoning_effort: "off"` lehnt die API mit 400 ab, `"none"` lehnt das Qwen4-Template mit 400 ab (es kennt nur `off/low/high/xhigh`). Nur `chat_template_kwargs: {"enable_thinking": false}` funktionierte. | `"off"` ist in der Chat-API ein Synonym für `"none"`, und an das Template geht für „aus“ nur noch `enable_thinking=false`. Damit funktionieren `none`, `off` und `enable_thinking=false` bei Qwen4 und Qwen3.x gleich. `src/serve/openai_chat_request.cpp`, `src/models/qwen3_5/frontend/chat_template.cpp` |
| 3 | **Bilder werden nicht gecacht.** Die typische Anfrage „N Bilder, dann die Frage“: Die automatische Cache-Grenze sitzt hinter der Frage, die sich jedes Mal ändert. Der Ersatz-Snapshot an der Prefill-Stückgrenze fällt mitten in ein Bild und wird verworfen. Ergebnis bei uns mit 23 Bildern: 79 von ~4.600 Tokens aus dem Cache, nur der System-Prompt. | Bei der automatischen Cache-Grenze (`/v1/chat/completions`) setzt Infernix zusätzlich eine Grenze direkt hinter das letzte Bild bzw. Video, solange ein Marker-Platz frei ist (max. 4). Eine Folgefrage zu denselben Bildern liest dann den ganzen Bild-Präfix aus dem Cache, ohne dass der Client etwas tun muss. Vorher half nur ein eigener `"prompt_cache_breakpoint": {"mode": "explicit"}` am letzten Bild. `src/serve/openai_common.cpp` |
| 4 | `tools/run_qwen4_35b.sh` ist nicht ausführbar. | `chmod +x` |

**Getestet am 05.12.2026** auf dem DGX Spark mit Qwen4-35B-A3B:
- Fix 2: `reasoning_effort` `off` und `none` ergeben 0 Denk-Tokens, `low/high/xhigh` wie vorher.
- Fix 3: 23 Bilder ohne Marker, zweite Frage 6.972 von 6.990 Tokens aus dem Cache, 0,2 s statt 1,9 s.
  Mit 6 Bildern 1.838 von 1.856.
- Smoke-Test (`bench/smoke.py`): Reasoning-Stufen, Vision, Tool-Call alle grün.
- Fix 1 ließ sich nicht gezielt auslösen: Der Fehler trat bei uns einmal nach ~700 Agenten-Anfragen
  auf. Der Pfad ist derselbe, den Infernix schon für abgelehnte Grammatik-Tokens nutzt.

Flash-Next lief bei uns auf dem älteren Stand `117a1442`. Mit dem Stand dieses Forks ist es noch
nicht erneut gemessen.

Dazu kommt der Ordner `kigilde/`:

| Datei | Wofür |
|---|---|
| `Dockerfile.deps` | Build- und Laufzeit-Image (CUDA 13.0.3, ffmpeg-, curl-, jpeg-Header) |
| `build.sh` | Bauen im Container, auch inkrementell neben einer laufenden Engine |
| `compose.qwen4.yaml` | Qwen4 so, wie es bei uns läuft (1M KV-Tokens, 24 GiB Host-Tier, Cache-Datei) |
| `compose.flashnext.yaml` | Flash-Next mit unseren Einstellungen (Rückweg) |
| `bench/bench.sh` | Durchsatz- und Prefill-Messung wie oben |
| `bench/smoke.py` | Reasoning-Stufen, Vision (Rechnung), Tool-Call |
| `bench/image_cache.py` | Prüft Fix 3: Bild-Präfix aus dem Cache, ohne Marker |

## Einrichtung auf dem DGX Spark

**1. Repo und Image**

```bash
git clone https://github.com/KI-Gilde/infernix-dgx-spark.git
cd infernix-dgx-spark
docker build -t infernix-deps:local -f kigilde/Dockerfile.deps kigilde
```

**2. Bauen** (~840 Schritte, mit `-j 8` gut eine Stunde)

```bash
kigilde/build.sh
```

Nicht neben einer laufenden großen Engine bauen. `nvcc` braucht pro Job mehrere GiB. Ein Container
mit 6 GiB wurde bei uns bei Schritt 574 gekillt, und der Host-Swap stieg von 7 auf 12 GiB. Für
spätere, kleine Änderungen reicht `JOBS=2 MEM=12g kigilde/build.sh`: ninja baut dann nur die
geänderten Dateien neu.

**3. Modell laden** (Hugging Face, ~41 GiB für Qwen4)

```bash
export HF_HUB_DISABLE_XET=1        # xet blieb bei uns zweimal hängen
export HF_TOKEN=…                  # ohne Token drosselt HF auf ~1,3 MB/s, mit ~28 MB/s
hf download eugene-kamenev/Qwen4-35B-A3B-NVFP4-FastQ-RHT16-Infernix --local-dir /data/models/qwen4
```

Den genauen Repo-Namen des Artefakts nennt das README des Autors.

**4. Starten**

```bash
INFERNIX_REPO=$PWD MODELS=/data/models/qwen4 CACHE=/data/cache/qwen4 \
  docker compose -f kigilde/compose.qwen4.yaml up -d
curl -s localhost:8000/health
python3 kigilde/bench/smoke.py http://127.0.0.1:8000 qwen4-35b-a3b /tmp/smoke.json
```

Startzeit ~35 s. Die API ist OpenAI-kompatibel (`/v1/chat/completions`, `/v1/responses`) und
versteht auch das Anthropic-Format (`/v1/messages`).

## Betriebswissen

- **Speicher ist die eine Grenze.** CPU und GPU teilen sich 121 GiB. Unsere Qwen4-Konfiguration belegt
  ~102 GiB: Gewichte 21 GiB, n-gram-Tabelle 19 GiB, KV-Cache 1M Tokens (12 GiB), Host-Tier 24 GiB.
  Das reicht für ~4 volle 256K-Kontexte gleichzeitig auf der GPU und ~2M Tokens Prefix-Cache
  dahinter, also etwa 20 Agenten mit je ~100K Kontext.
- **Nie zwei große Engines gleichzeitig.** Flash-Next (~85 GiB) und Qwen4 schließen sich aus.
- **Kein automatischer Neustart** (`restart: "no"`). Ein Neustart in einen vollen Unified Memory
  treibt das System in den Swap. Seit Fix 1 beendet sich die Engine bei Tool-Call-Fehlern nicht mehr.
- **`--prefill-chunk 4096` + `INFERNIX_TMP_DECODE_SHARE=0.5`**: Ohne diese Einstellungen stocken
  laufende Streams sekundenlang, sobald ein anderer Agent einen langen Prompt schickt.
- **Reasoning-Stufen bei Qwen4:** Das Template kennt `off, low, high, xhigh`. Infernix rundet auf
  die nächste Stufe: `minimal` → low, **`medium` → high**. Gemessen bei derselben Aufgabe:
  low ~1,6–2,1k, high ~3,5–3,7k, xhigh 2,8–4,4k Denk-Tokens.
- **Prefix-Cache-Datei:** `--prefix-cache-file … --prefix-cache-save-mins 30` übersteht Neustarts
  (10 GiB in 1,4 s geladen). Ein 55K-Prompt kam beim zweiten Mal nach 0,5 s statt 10 s.

## Bekannte offene Punkte

- **Beim Stoppen wird der Prefix-Cache nicht gespeichert.** Unter Docker endet `infernix-serve` auf
  `docker stop` (SIGTERM) sofort mit Exit 143, ohne eine Logzeile, obwohl `install_stop_handlers`
  ein geordnetes Speichern vorsieht. Es zählt also nur das periodische Speichern, maximal
  30 Minuten gehen verloren. Ursache noch nicht gefunden.
- **Ohne Denken lag Qwen4 bei einer Nachschlagefrage in einem 55K-Dokument einmal falsch.** Wer
  `off` nutzt, sollte das mit echten Aufgaben prüfen.

## Upstream nachziehen

```bash
git remote add upstream https://github.com/eugene-kamenev/Infernix-dgx-spark-gb10.git
git fetch upstream && git merge upstream/main
```

Unsere Änderungen sind bewusst klein gehalten und kommentiert (`KI-Gilde fork`). Fixes, die
allgemein taugen, geben wir als Pull Request an den Autor zurück.

---

Betreut von der [KI-Gilde](https://ki-gilde.de). Lizenz wie das Original: Apache 2.0.
