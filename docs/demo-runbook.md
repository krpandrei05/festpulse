# Demo 20:00 – ghid pas cu pas

**Laptop:** al lui Andrei (Unity + server + browser pe proiector). **Planul B** e gata pe laptopul lui Solomon.
**Înghețat la 19:45:** după ora asta nu mai facem `git pull` și nu mai schimbăm nimic.

## Pregătire (19:30–19:45, laptopul lui Andrei)
1. `git pull` în repo. Setup-ul o singură dată: `ml/demo/README.md`, secțiunea „Run it on Andrei's laptop”.
2. Unity: deschide scena `FestivalSite`. Dacă lipsește: **FestPulse > Build Site**.
3. Proiectorul pe ecran duplicat; volumul laptopului pornit.

## Pornire (în ordinea asta)
1. Unity: apasă **Play**. Unity scrie episodul live în `sim/Recordings/live/episodes/ep-live` (camerele `cam-foh-1` și `drone-t1-rgb`).
2. După ce există `ep-live\episode.json`, într-un terminal PowerShell, din rădăcina repo-ului:
   ```powershell
   ml\.venv\Scripts\python ml/demo/server.py --live sim\Recordings\live\episodes\ep-live --audit $env:TEMP\fp-audit.jsonl
   ```
3. Browser: **http://localhost:8765/** (tema verde e implicită), apoi **F11** pentru ecran complet.
4. Click pe **Enable sound** (fără click, browserul nu dă sunet).

## Scenariul și ce spunem
| Moment | Ce facem | Ce spunem |
|---|---|---|
| Start | arătăm harta și camera | „Asta e ecranul operatorului: oamenii văzuți de camere, pe harta festivalului, în timp real.” |
| Căderea | în Unity apăsăm **F**: o persoană cade și rămâne jos | „Cineva cade în mulțime. Nimeni nu apasă nimic: sistemul îl vede căzut și așteaptă câteva secunde, ca să nu alarmeze degeaba.” |
| Alerta | apar bannerul roșu și sunetul; incidentul e un cerc chihlimbar | „Alertă critică: persoană căzută, cu locul ei pe hartă.” (Echipa propusă apare doar în scenariul sintetic.) |
| Confirmare | **Confirm** pe card | „Decizia e a omului. Abia după confirmare echipa primește alerta.” Cercul devine inel roșu. |
| Închidere | **Resolve** | „Echipa a ajuns, incidentul se închide; totul rămâne în jurnalul de audit.” |
| Pit și bătaie | trecem pe scenariul sintetic (Planul B, de mai jos) | „Mai departe, un moshpit normal, care NU dă alarmă, și apoi o bătaie.” |

## PLANUL B (și pentru pit și bătaie)
Pe oricare laptop, cu Unity oprit:
```powershell
ml\.venv\Scripts\python ml/demo/server.py --demo --loop
```
Deschidem tot **http://localhost:8765/** și dăm click pe **Enable sound**. Apare badge-ul **SIMULATION**, așa că spunem deschis: „scenariu simulat”. Bucla durează 90 s:
- **~0:11:** primul drop, cu „Moshpit risk” crescut. „Sistemul știe din muzică când vine drop-ul.”
- **Tot timpul:** pit-ul normal e un cerc verde, fără alarmă. „Un moshpit normal nu e un incident.”
- **0:25:** o cădere în mulțime, alerta vine la ~0:31. Confirm.
- **0:38:** o bătaie, alerta vine la ~0:41. Confirm, apoi Resolve.
- **0:55:** cineva cade în pit; „pit · incident” la ~0:58, persoana căzută la ~1:01.

## Ce știm (nu ne prindem în ele)
- În modul live harta arată oamenii și incidentele, fără scenă și echipe; acestea apar doar în `--demo`.
- Detectorul vede căderea de sus, din drona `drone-t1-rgb`, nu din camera fixă.
- Moshpit-ul și bătaia din Unity intră în demo doar dacă sunt stabile la 19:45 (#17); altfel le arătăm în scenariul sintetic.
- Cifrele pentru slide-uri: `docs/pitch-numbers.md`.
