# Cifre pentru pitch (12 dec. 2026)

Doar cifre măsurate. Sursa e `docs/results.md` sau, unde scrie așa, mesajul commit-ului / `ml/demo/README.md`. Ce nu e măsurat e marcat **nemăsurat**.

## Detectorul de oameni
| Ce | Cifra | Sursa | Ce spunem |
|---|---|---|---|
| VisDrone (dronă, real), 640: AP50 înainte → după | 0,168 → **0,502** | results.md G0, S1 | „Antrenat pe imagini reale de dronă, detectorul e de 3 ori mai bun.” |
| VisDrone, 640: câți oameni găsește (recall) | 1 din 15 → **1 din 2** (0,068 → 0,458) | results.md G0, S1 | „Înainte vedea un om din 15, acum vede unul din doi.” |
| VisDrone, 1280: AP50 înainte → după | 0,385 → **0,658** | results.md G0, S1 | „La rezoluție mare, câștigul rămâne: de la 0,39 la 0,66.” |
| Precizie, 640 | 0,815 → 0,683 | results.md G0, S1 | „Prinde mult mai mulți oameni, cu ceva mai multe alarme de verificat.” |
| Noapte, VisDrone | **neconcludent** (doar 12 imagini) | results.md G0, S1 | „Noaptea încă n-am măsurat-o serios.” |
| Unity, camera fixă (36 px), 640: recall | **0,97** (COCO: 0,13) | results.md G1 | „Pe oamenii din simulator, cameră fixă: 97 din 100.” |
| Unity, dronă la 65 m (9 px), 1280: recall | **0,98** (COCO: 0) | results.md G1 | „De la 65 m, unde modelul standard nu vede pe nimeni, noi vedem 98 din 100.” |
| Limita G1 | o scenă ușoară, de zi, 30 de oameni | results.md G1 | „E o scenă ușoară: arată că simulatorul merge, nu e un benchmark.” |

## Viteză
| Ce | Cifra | Sursa | Ce spunem |
|---|---|---|---|
| Laptop CPU (Ryzen 5 5500U), 640 / 1280 | **33 ms** / 95 ms pe cadru (~30 / ~10 cadre/s) | results.md G1 | „Merge pe un laptop obișnuit, fără placă video.” |
| GPU T4, 640 / 1280 | 7,8 / 8,3 ms pe cadru | results.md S1 | „Pe un GPU de cloud, sub 10 ms.” |
| Regulile, 300 de oameni (cădere, bătaie, pit) | 12 / 12 / 36 ms | commit `74071d4` | „Analiza unei ferestre de 300 de oameni durează zeci de milisecunde.” |
| Întârzierea live (2 camere, 5 cadre/s) | **~1 s** | commit `aff2d0c` | „De la cadru la ecran, cam o secundă.” |
| Jetson | **nemăsurat** | – | – |

## Poziția pe teren
| Ce | Cifra | Sursa | Ce spunem |
|---|---|---|---|
| Om → punct pe hartă (Unity, mediană) | **0,19 m** (cutiile din etichete: 0,3 m) | commit `498c938` | „Fiecare om e pus pe hartă la 20 cm de locul real.” |

## Timpi de detecție (scenariu sintetic, id-uri perfecte)
| Ce | Cifra | Sursa | Ce spunem |
|---|---|---|---|
| Cădere în mulțime | ~**6 s** (cade la 25 s, alertă la ~31 s) | `ml/demo/README.md` | „Cam 6 secunde: așteptăm intenționat, să nu alarmăm la orice cădere scurtă.” |
| Bătaie | ~**3 s** (începe la 38 s, alertă la ~41 s) | `ml/demo/README.md` | „O bătaie e semnalată în 3 secunde.” |
| Cădere în pit | pit-ul devine incident în ~**3 s**, persoana căzută în ~6 s | `ml/demo/README.md` | „Pit-ul normal nu sună; un om căzut în pit, da.” |
| Cădere, runner | 6,5 s (cade la 4 s, alertă la 10,5 s) | commit `90889c4` | – |
| Pe date Unity live / reale | **nemăsurat** | – | – |

## Muzica (drop-uri)
| Ce | Cifra | Sursa | Ce spunem |
|---|---|---|---|
| Drop-uri găsite | **3 din 4**, plus 1 fals | results.md S6 | „Din muzică, sistemul găsește 3 din 4 drop-uri, ca să știe când crește riscul.” |
| Limita | o singură melodie; drop-ul ratat nu are bas | results.md S6 | – |

## Alarme false
| Ce | Cifra | Sursa | Ce spunem |
|---|---|---|---|
| Mulțime de 750 care dansează, 2 px tremur, înainte → după fixul de zgomot: alarme de pit | **56 din 60 → 0** ferestre | commit `b022e3f` | „Dansul nu mai e confundat cu un moshpit.” |
| Același test: bătăi false | 0 → 0 | commit `b022e3f` | „Și nicio bătaie falsă.” |
| Alarme false pe oră pe moshpit-uri normale (metrica principală, G3) | **nemăsurat** (lipsesc episoadele din simulator, #17) | – | „Asta e următorul test.” |
| Model vs. regulă (G3), numărare mulțime, G2 | **nemăsurat** | – | – |
