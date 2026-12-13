# FestPulse: cheatsheet demo 10:00 (3 min + 2 min întrebări)

**Rularea finală (13 dec., bate restul fișei):** mulțime densă în fața scenei, rară în spate, patru drone cu cameră (`t2`–`t4` fixe, `t1` pilotabilă). La comanda serverului live se adaugă `--motion-kinds drone` (pit-ul e căutat doar pe `t4`; fără opțiune ecranul rămâne în urmă):
```powershell
& $py ml\demo\server.py --live "$repo\sim\Recordings\live\episodes\ep-live" --site sim\demo\site_festival.yaml --weights "$repo\ml\models\fp-person-det\0.2.0-g2f\weights.pt" --max-det 8000 --analyzers "lying-persistence@1,density-threshold@1,hole-events@1" --motion-kinds drone --host 0.0.0.0 --audit "$env:TEMP\fp-audit.jsonl"
```
**M** deschide pit-ul sub `t4`, pe stânga; apare pe hartă după câteva secunde. **F**: alertă în ~8 s (în **0** stă `t1`).

**Verificat la 08:50:** pe `ml/final` **nu există mulțimea densă în Unity** (BakedCrowd nu e legat la Play). Scena live e cea de noapte cu ~35 de oameni în cadru; nu spuneți „mulțime densă”. `hole-events@1` (pit din goluri) e în cod, dar e făcut pentru mulțime densă și e **netestat pe scena actuală**.

## 1. Pregătire
Unity deschis pe `sim/fall-across`, scena `FestivalSite` (nu schimba ramura). Codul serverului se ia din worktree-ul `ml-final`. PowerShell:
```powershell
$repo="C:\Users\Admin\Desktop\UPB_CTI\Hackathons\Hackstage 2026\FestPulse\festpulse"; $wt="$repo\.claude\worktrees\ml-final"; $py="$repo\ml\.venv\Scripts\python.exe"; $env:PYTHONPATH="$wt\ml;$wt\contracts\python;$wt\services\central"; cd $wt
Get-FileHash "$repo\ml\models\fp-person-det\0.2.0-g2f\weights.pt" -Algorithm SHA256   # CC7C52C3...
& $py -c "import torch; print(torch.cuda.is_available())"                             # True
```
1. Unity **Play**, aștepți ~10 s (să existe cadre în `ep-live`).
2. Server, **scena actuală** (08:54: M apare cu această comandă; F, alertă în ~7 s, probat fără `cyclic-motion@1`):
```powershell
& $py ml\demo\server.py --live "$repo\sim\Recordings\live\episodes\ep-live" --site sim\demo\site_festival.yaml --weights "$repo\ml\models\fp-person-det\0.2.0-g2f\weights.pt" --max-det 8000 --analyzers "lying-persistence@1,density-threshold@1,hole-events@1,cyclic-motion@1" --host 0.0.0.0 --audit "$env:TEMP\fp-audit.jsonl"
```
*Fără `cyclic-motion@1`, pe scena actuală M nu apare (probat: 30 s, nimic).*

3. Browser `http://localhost:8765/` → **Turn sound on** → F11.
4. Telefon: `http://192.168.100.119:8765/field` → **Medic** → **Ambulance (main gate)** (IP-ul: `ipconfig`).
5. Rezervă și bătaie, alt terminal (întâi prima linie de sus): `& $py ml\demo\server.py --demo --loop --port 8766`
6. Firewall: **Allow** pe *Private networks*; Wi-Fi setat **Private**, sau hotspot. Repornești serverul la fiecare Play.

## 2. Unity (întâi click în Game)
| Tastă | Efect |
|---|---|
| **2** / **3** | drona de patrulare din spate / ce vede drona T1 |
| **F** | om căzut (loc fix, de-a curmezișul lui T1); ambulanța din Unity pleacă singură |
| **M** | pornește / oprește pit-ul (oprește-l înainte de F) |
| **săgeți**, **R/V**, **Z/X**, **0** | zbori T1: mutare, sus/jos, rotire, înapoi la loc |
| **B** | **nu apăsa**: bătaia din Unity nu e detectată |

Zbori T1 din vederea **3** (10–25 m). **Înainte de F sau M apeși 0** și stai 10 s: căderea e testată doar din poziția de start. M deschide un gol de ~7 m, iar oamenii aleargă pe margine (cod local pe laptopul lui Andrei, detecție netestată).

## 3. Scenariul
| Timp, cine | Fac / se vede | Spunem |
|---|---|---|
| 0:00–0:25 Andrei | slide / Unity **1** | „Noaptea, în mulțime, un om căzut se vede greu și ajutorul ajunge târziu.” |
| 0:25–0:45 Andrei | ecranul de control | „Drone și camere văd mulțimea, iar sistemul analizează muzica: știe când vine drop-ul.” |
| 0:45 S explică | **3**, apoi ecranul: oameni, densitate, drone | „Fiecare om e un punct pe hartă. Totul e simulat.” |
| 1:00 | **M**, cerc „pit”; după ~20 s **M** | „Un moshpit normal nu e un incident.” (dacă nu apare, mergi la F) |
| 1:25 | **F**; alertă în ~8 s, medic propus | „Nimeni nu apasă nimic: sistemul îl vede căzut.” |
| 1:40 | **Confirm**; telefon: Accept → On my way | „Omul decide, echipa primește locul.” |
| 2:00 | tab `:8766`, bătaia (~0:41 din buclă) | „Acum un **scenariu simulat**: o bătaie.” |
| 2:15–2:40 S | slide cifre | vezi mai jos |
| 2:40–3:00 Andrei | slide final | „Drone legate și camerele existente, un operator, echipe pe telefon. Mulțumim!” |

## 4. Cifre (doar măsurate)
- **Imagini reale de dronă** (VisDrone, model 0.1.0, 640): AP50 **0,17 → 0,50**; „vedea 1 om din 15, acum 1 din 2”.
- **Simulat:** de la 65 m găsește **98 din 100** (o scenă ușoară, de zi, 30 de oameni).
- **Simulat, G2f în Unity:** căderea detectată în **4 din 5** probe, ~**8 s**.
- Muzică: **3 din 4** drop-uri, 1 fals (o singură piesă).
- Om → hartă: eroare mediană **0,19 m** (simulat). Ecranul: ~**1 s** întârziere (2 camere).
- Alarme false pe oră: **nemăsurat**. Nu dați cifre pentru G2f pe imagini reale.

## 5. Dacă ceva nu merge
Alarmă falsă → **Dismiss** („omul decide”). Ecran gol → tab `:8766`. Telefon mort → arătăm alerta pe ecran. Ecran stricat → `/classic`. Totul pică → video (`C:\festpulse\*.mp4`; **la 08:45 nu exista**, filmează: `& $py C:\festpulse\record_screen.py C:\festpulse\backup.mp4 90`).

## 6. Întrebări
- **Merge pe imagini reale?** Detectorul e antrenat și măsurat pe VisDrone real; căderea și bătaia doar în simulare.
- **50.000 de oameni?** Nu am testat. Planul: hartă de densitate pe zone, apoi o dronă coboară să verifice.
- **Intimitate?** Fără recunoaștere facială, fără identificare. Harta are puncte; operatorul vede imaginea incidentului.
- **Legal?** Zboruri sub regulile AACR, cu aprobare; drone legate. Precedent: Tomorrowland 2023, 2 drone, 3 zile, 80.000 de oameni.
- **Alarme false?** Încă nu le-am măsurat pe oră; e următorul test. Omul confirmă fiecare alertă.
- **De ce nu un om la camere?** Nu poate urmări zeci de imagini noaptea; sistemul îi arată unde să se uite, el decide.
