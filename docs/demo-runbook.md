# Demo 20:00 – ghid pas cu pas

**Laptop:** al lui Andrei (Unity + server + browser pe proiector). **Planul B** e gata pe laptopul lui Solomon.
**Înghețat la 19:45:** după ora asta nu mai facem `git pull` și nu mai schimbăm nimic.

## Pregătire (19:30–19:45, laptopul lui Andrei)
1. `git pull origin main` în repo. Nu face `git switch main` cât e Unity deschis. Setup-ul o singură dată: `ml/demo/README.md`, secțiunea „Run it on Andrei's laptop”.
2. Unity: după pull, rulează **FestPulse > Build Site**, apoi deschide scena `FestivalSite` (scena nu e în git).
3. Unity trebuie să ruleze pe placa RTX (Windows: Settings > Display > Graphics > `Unity.exe` > High performance).
4. Proiectorul pe ecran duplicat; volumul laptopului pornit.

## Pornire (în ordinea asta)
1. Unity: apasă **Play**. Unity scrie episodul live în `sim/Recordings/live/episodes/ep-live` (camerele `drone-t1-rgb` și `drone-t2-rgb`).
2. După ce există `ep-live\episode.json`, într-un terminal PowerShell, din rădăcina repo-ului:
   ```powershell
   ml\.venv\Scripts\python ml/demo/server.py --live sim\Recordings\live\episodes\ep-live --site sim/demo/site_festival.yaml --audit $env:TEMP\fp-audit.jsonl
   ```
   `--site` e obligatoriu: fără el nu apare ambulanța pe ecran. La fiecare Play nou, repornește serverul.
3. Browser: **http://localhost:8765/** (tema verde e implicită), apoi **F11** pentru ecran complet.
4. Click pe **Turn sound on** (fără click, browserul nu dă sunet).
5. Telefonul medicului: a doua fereastră pe **http://localhost:8765/field**, îngustă, lângă ecranul de control. Alege **Medic**, apoi **Ambulance (main gate)** (click-ul pornește și sunetul). La **Confirm** pe ecranul de control, echipa propusă e trimisă și telefonul vibrează; medicul apasă **Accept → On my way → Arrived → Resolved**. Detalii: `apps/field-web/README.md`.

## Taste în Unity (întâi click în fereastra Game)
| Tastă | Ce face |
|---|---|
| **M** | pornește / oprește moshpit-ul |
| **F** | omul cade; ambulanța pleacă singură după 6 s și ajunge în ~35 s |
| **G** | trimite ambulanța manual |
| **B** | bătaie: **NU o apăsa în demo**, nu e detectată |

## Vederi în Unity (fereastra Game)
| Tastă | Ce arată |
|---|---|
| **1** | ansamblu |
| **2** | drona care patrulează, văzută din spate |
| **3** | ce vede drona care detectează (infraroșu) |
| **4** | ce vede drona care patrulează |
| **5** | moshpit |
| **6** | omul căzut |
| **7** | bătaia (doar vizual) |
| **8** | ambulanța, urmărită |

Zbor liber: **WASD**, **Q/E** jos/sus, **Shift** mai repede, click dreapta ținut ca să rotești. **H** ascunde textul de pe ecran.

## Scenariul și ce spunem
| Moment | Ce facem | Ce spunem |
|---|---|---|
| Start | arătăm harta, camera și, în Unity, dronele care patrulează | „Asta e ecranul operatorului: oamenii văzuți de drone, pe harta festivalului, în timp real.” |
| Moshpit | **M**; în 10–20 s apare cercul cu „Normal pit”, fără alarmă | „Un moshpit normal nu e un incident.” |
| Stop pit | după cel mult 30 s, **M** din nou | |
| Căderea | **F**: o persoană cade și rămâne jos | „Cineva cade în mulțime. Nimeni nu apasă nimic: sistemul îl vede căzut.” |
| Alerta | în ~5 s: banner roșu, sunet, cerc chihlimbar, „Ambulance (main gate) · 35 s” | „Alertă critică: persoană căzută, cu locul ei pe hartă, echipa propusă și timpul estimat.” |
| Confirmare | **Confirm** pe card | „Decizia e a omului.” Cercul devine inel roșu. |
| Ambulanța | se vede în Unity și în camera dronei | |
| Închidere | **Resolve**, după ce ajunge ambulanța | „Echipa a ajuns, incidentul se închide; totul rămâne în jurnalul de audit.” |
| Bătaie | trecem pe scenariul sintetic (Planul B, de mai jos) | „Mai departe, o bătaie.” |

## Live dens (G2f, mulțime densă)
Varianta pentru mulțimea densă din Unity. Ramura este `ml/final`, nu `main`.
1. Greutățile G2f nu sunt în git. Copiază `g2f-last.pt` (îl trimite Solomon) în `ml\models\fp-person-det\0.2.0-g2f\weights.pt`, apoi verifică fișierul (hash-ul trebuie să înceapă cu `CC7C52C3`):
   ```powershell
   Get-FileHash ml\models\fp-person-det\0.2.0-g2f\weights.pt -Algorithm SHA256
   ```
2. Verifică dacă serverul vede placa RTX 4070 (trebuie să scrie `True`; cu `False` merge pe CPU, mult prea încet la 8000 de chenare):
   ```powershell
   ml\.venv\Scripts\python -c "import torch; print(torch.cuda.is_available())"
   ```
3. Unity: **Play**. După ce există `ep-live\episode.json`, din rădăcina repo-ului:
   ```powershell
   ml\.venv\Scripts\python ml/demo/server.py --live sim\Recordings\live\episodes\ep-live --site sim/demo/site_festival.yaml --weights ml\models\fp-person-det\0.2.0-g2f\weights.pt --max-det 8000 --analyzers "lying-persistence@1,density-threshold@1,hole-events@1" --host 0.0.0.0 --audit $env:TEMP\fp-audit.jsonl
   ```
   - `--host 0.0.0.0`: altfel serverul ascultă doar pe localhost (implicit `127.0.0.1`) și telefonul nu ajunge la el.
   - `--max-det 8000`: un cadru dens are ~10.000 de oameni; cu 1000 (implicit), harta de densitate vede doar o parte din mulțime.
   - `--analyzers` fără `asym-motion@1` și `cyclic-motion@1`: în mulțimea densă ele dau bătăi și pit-uri false. Pit-urile vin de la `hole-events@1`: goluri în harta de densitate care țin ≥ 3 s. Pe verificarea fp-synth-v3 a prins 11/16 pit-uri, cu 0,036 ieșiri false pe imagine (măsurat pe versiunea cu 2 imagini; varianta cu 3 s nu a fost rulată pe verificare). Pit-urile de tip incident nu le prinde (0/5): G2f nu vede oameni căzuți de sus.
   - Fără `--imgsz`: rămâne mărimea normală (1280 pe drone, 640 în rest). Așa a măsurat Andrei G2f pe ml/integrate (căderi 4/5, ~8 s); cu `--imgsz 1280` a ieșit mai rău. Rezoluția o verificăm la repetiție, pe scena densă.
   - Căderile rămân după forma chenarului (`--fall-source shape`, implicit): pe fp-synth-v3, G2f nu dă `person_down` deloc, deci nu punem `--fall-source g2`.
4. Browser: **http://localhost:8765/**, apoi **F11**, apoi click pe **Turn sound on**. La fiecare Play nou, repornește serverul.
5. Telefonul echipei, pe același Wi-Fi: află IP-ul laptopului cu `ipconfig` (Wireless LAN adapter Wi-Fi, IPv4 Address, de ex. `192.168.1.23`) și deschide pe telefon **http://192.168.1.23:8765/field**. Alege **Medic**, apoi **Ambulance (main gate)**.
   - La prima pornire, Windows întreabă de firewall pentru Python: bifează **Private networks** și apasă **Allow**. Dacă fereastra nu apare și telefonul nu se încarcă, rulează o dată, într-un PowerShell ca Administrator:
     ```powershell
     New-NetFirewallRule -DisplayName "FestPulse demo 8765" -Direction Inbound -Protocol TCP -LocalPort 8765 -Action Allow -Profile Private
     ```
   - Rețeaua Wi-Fi trebuie să fie de tip **Private** în Windows (pe **Public**, regula nu se aplică). Rețelele de tip guest / hotel care izolează dispozitivele blochează legătura; atunci folosește hotspotul unui telefon.

## PLANUL B (și pentru bătaie)
Pe oricare laptop, cu Unity oprit:
```powershell
ml\.venv\Scripts\python ml/demo/server.py --demo --loop
```
Deschidem tot **http://localhost:8765/** și dăm click pe **Turn sound on**. Apare badge-ul **SIMULATION**, așa că spunem deschis: „scenariu simulat”. Bucla durează 90 s:
- **~0:11:** primul drop, cu „Moshpit risk” crescut. „Sistemul știe din muzică când vine drop-ul.”
- **Tot timpul:** pit-ul normal e un cerc punctat, cu eticheta „pit”, fără alarmă. „Un moshpit normal nu e un incident.”
- **0:13–0:40:** după drop, mulțimea se împinge spre gard, în stânga scenei. Pe hartă, petele roz se aprind acolo (de la ~3 la ~4,5 oameni/m²). La **~0:24** vine „Critical density”, nivel **Attention** (banner chihlimbar), cu stewardul cel mai apropiat trimis. Nu devine critic: rămâne sub 5/m². „Sistemul vede presiunea la gard înainte să devină periculoasă și trimite stewardul.” Confirm. Densitatea scade singură după ~0:40.
- **0:25:** o cădere în mulțime, alerta vine la ~0:31. Confirm.
- **0:38:** o bătaie, alerta vine la ~0:41. Confirm, apoi Resolve.
- **0:55:** cineva cade în pit; „pit · incident” la ~0:58, persoana căzută la ~1:01.

## Ce știm (nu ne prindem în ele)
- Detecția vine de la drona care stă pe loc (`drone-t1-rgb`). Dronele care patrulează sunt vizuale: camera în mișcare dădea bătăi false, deci nu spunem că ele detectează.
- Ambulanța din Unity e o animație scriptată: pleacă singură, nu la **Confirm**. Nu spunem că sistemul o trimite.
- Pit-ul se vede intermitent; îl arătăm în prima jumătate de minut după **M**.
- Bătaia din Unity nu intră în demo; o arătăm în scenariul sintetic.
- Cifrele pentru slide-uri: `docs/pitch-numbers.md`.
