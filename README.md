<p align="center">
  <a href="https://faceonlive.com/?utm_source=github&utm_medium=readme&utm_campaign=liveness-eval-toolkit"><img src="https://raw.githubusercontent.com/FaceOnLive/.github/main/profile/assets/faceonlive-banner.svg" alt="FaceOnLive" width="288" height="100"></a>
</p>

<p align="center">
  <a href="https://solutions.faceonlive.si/docs?utm_source=github&utm_medium=readme&utm_campaign=liveness-eval-toolkit#clients"><b>Read the docs</b></a> ·
  <a href="https://huggingface.co/FaceOnLive"><b>Try live demos</b></a> ·
  <a href="https://solutions.faceonlive.si/?utm_source=github&utm_medium=readme&utm_campaign=liveness-eval-toolkit"><b>Get a trial</b></a> ·
  <a href="https://faceonlive.com/contacts/?utm_source=github&utm_medium=readme&utm_campaign=liveness-eval-toolkit"><b>Talk to us</b></a>
</p>

# Face liveness detection evaluation (APCER / BPCER calculator)

Turn a CSV of labelled liveness scores into the metrics used to report presentation attack detection: APCER (per attack type and worst case), BPCER, ACER, EER, ROC AUC and a threshold sweep. The core is pure Python standard library. An optional adapter scores your own labelled image folders against a FaceOnLive Identity Hub.

This is a measurement tool, not a certification. The metric definitions follow the ISO/IEC 30107-3 vocabulary, but nothing here is an accredited test, and a result from your own small test set does not demonstrate compliance with any standard.

## Install and quick start

```bash
git clone https://github.com/FaceOnLive/liveness-eval-toolkit && cd liveness-eval-toolkit
pip install .            # core, no dependencies
pip install '.[hub]'     # adds httpx, only needed for score-folder

liveness-eval gen-synthetic --out demo.csv      # synthetic demo data, NOT real measurements
liveness-eval report demo.csv --threshold 0.7
liveness-eval sweep demo.csv --step 0.25
```

Output of `report` on the synthetic demo data (seed 7):

```
| BPCER (bona fide rejected) | 22.50% |
| APCER, worst attack type (screen_replay) | 12.00% |
| APCER, all attacks pooled | 4.67% |
| ACER = (worst APCER + BPCER) / 2 | 17.25% |
| EER (pooled attacks) | 10.00% at threshold 0.594881 |
| ROC AUC | 0.9661 |
```

(The synthetic scores are random draws; the numbers say nothing about any real system.)

## Input format

```csv
label,score,attack_type
bona_fide,0.97,
bona_fide,0.64,
attack,0.12,print
attack,0.81,screen_replay
```

- `label`: `bona_fide` (a real live capture) or `attack` (a presentation attack).
- `score`: higher means more likely live.
- `attack_type`: optional, for attacks only (`print`, `screen_replay`, `mask`, ...). Attacks without a type are grouped as `unspecified`.
- A sample is accepted as live when `score >= threshold`; a score exactly equal to the threshold counts as live.

## Commands

```bash
liveness-eval report scores.csv --threshold 0.7 [--format md|json]
liveness-eval sweep scores.csv [--start 0 --stop 1 --step 0.1] [--format md|json]
liveness-eval gen-synthetic [--bona-fide 200 --attack 300 --seed 7] [--out demo.csv]
liveness-eval score-folder <bona_fide_dir> <attack_dir> --hub http://127.0.0.1:8090 --key-env HUB_KEY --out scores.csv
```

Python API: `from liveness_eval import load_csv, evaluate, sweep, roc_auc, equal_error_rate`.

## How to read the numbers

Two things can go wrong, and they pull in opposite directions as you move the threshold:

- **APCER** (attack presentation classification error rate): the share of attacks that were **accepted as live**. Lower is more secure. It is computed **per attack type**, because a system can be strong against prints and weak against screen replays.
- **BPCER** (bona fide presentation classification error rate): the share of real users that were **rejected**. Lower is better for usability.
- **Worst-case APCER:** the highest APCER over the attack types. We report it next to the pooled value because pooling averages a weak spot away: if 99 of 100 attacks are easy prints and the single mask always gets through, the pooled APCER is 1% while the mask APCER is 100% (this exact case is a unit test). A security claim is only as good as its weakest attack type, so the headline APCER here is the worst-case one.
- **ACER** is the average of APCER and BPCER, as commonly reported. Here `ACER = (worst-case APCER + BPCER) / 2`; the variant using pooled APCER is printed as `acer_pooled`. ACER hides the trade-off, so always look at APCER and BPCER separately and at the threshold they were measured at.
- **EER** is the error rate at the threshold where pooled APCER and BPCER are closest (the mean of the two at that point). **ROC AUC** is the probability that a random bona fide sample scores higher than a random attack (ties count half). Both are threshold-free and use pooled attacks.

Sample size matters. With 50 attacks, an APCER of 2% means one sample. Treat small test sets as indicative only, and report counts alongside rates (the report prints them).

## Scoring your own image folders with a FaceOnLive Identity Hub

```bash
export HUB_KEY=...   # your hub API key; the tool reads it from the environment variable you name
liveness-eval score-folder ./bona_fide ./attacks --hub http://127.0.0.1:8090 --key-env HUB_KEY --out scores.csv
liveness-eval report scores.csv --threshold 0.7
```

It sends one `POST /api/v1/face/liveness` (multipart field `image`) per image and writes the returned `score`. Images directly inside the attack folder are typed `unspecified`; each sub-folder name becomes the attack type (`attacks/print/`, `attacks/screen_replay/`, ...). A delay between requests (`--delay`, default 0.5 s) keeps the hub from being hammered. Images the hub cannot score (HTTP error, no face found) are skipped and listed on stderr, not counted either way, so check the skipped count.

This is meant for **your own labelled test sets**, collected with the consent of the people in them. Do not run it against data you are not allowed to process. The hub's own `decision` and threshold are ignored: the toolkit applies the threshold you pass to `report`/`sweep` to the raw score.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

The suite checks a hand-worked example (APCER, BPCER, ACER, EER and AUC verified by hand in the test comments), perfect separation, all-tied scores, an empty class, a single attack type, the worst-case-versus-pooled case, CSV validation, the CLI, and the hub adapter with a fake client (22 tests). One extra live smoke test is skipped unless `HUB_KEY` and `LIVENESS_SMOKE_IMAGE` are set; it scores one real selfie against a local hub.

## FAQ

**What are APCER and BPCER?** APCER is the share of presentation attacks accepted as live; BPCER is the share of genuine users rejected as attacks. They are the two error rates of a liveness (presentation attack detection) system, defined in ISO/IEC 30107-3.

**How do I choose a threshold?** Run `liveness-eval sweep` and pick the point that matches your risk: fraud-sensitive flows accept a higher BPCER for a lower APCER. The EER threshold is a neutral reference point, not a recommendation.

**Why is ACER not enough?** Because it averages a security error and a convenience error into one number and, if APCER is pooled, hides weak attack types. Report APCER per attack type, BPCER, and the threshold.

**Is a good score here proof that my system passes certification?** No. Accredited evaluations use defined protocols, attack instruments and sample sizes. This toolkit helps you measure and compare your own systems during development.

**Can I use it with a system other than FaceOnLive?** Yes. The core only needs the CSV. Produce `label,score,attack_type` from any liveness system.

## Related repositories

| Repository | What it is |
|---|---|
| [Face-Liveness-Detection-SDK-Linux](https://github.com/FaceOnLive/Face-Liveness-Detection-SDK-Linux) | Selfie liveness (presentation attack detection) SDK |
| [ID-Document-Liveness-Detection-SDK-Linux](https://github.com/FaceOnLive/ID-Document-Liveness-Detection-SDK-Linux) | Liveness checks for ID documents |
| [Face-Recognition-SDK-Linux](https://github.com/FaceOnLive/Face-Recognition-SDK-Linux) | Face comparison and recognition |
| [ID-Card-Passport-Recognition-SDK-Linux](https://github.com/FaceOnLive/ID-Card-Passport-Recognition-SDK-Linux) | ID card and passport recognition |
| [IDV-Agent](https://github.com/FaceOnLive/IDV-Agent) | Identity verification agent |
| `mrz-parser` | ICAO 9303 MRZ parser (Python and JavaScript) |

## Get the FaceOnLive Identity Hub

The adapter talks to the FaceOnLive Identity Hub REST API (`/api/v1`), which ships with every solution. Request a trial at <https://solutions.faceonlive.si/?utm_source=github&utm_medium=readme&utm_campaign=liveness-eval-toolkit>. Hosted alternative: <https://solutions.faceonlive.si/hosted-api?utm_source=github&utm_medium=readme&utm_campaign=liveness-eval-toolkit>.

## License

MIT, Copyright (c) 2026 FaceOnLive.
