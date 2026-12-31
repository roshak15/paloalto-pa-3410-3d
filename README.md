# Palo Alto Networks PA-3410 — Interaktivní 3D Hardware & Teardown

Interaktivní WebGL (Three.js `0.170.0`, KTX2 + Meshopt, AgX, RoomEnvironment) 3D vizualizace a hardwarový simulátor 1RU firewallu **Palo Alto Networks PA-3410** (PA-3400 Series ML-Powered NGFW).

## Klíčové funkce
- **12 interaktivních 3D uzlů** podle `docs/spec.json` s plynulou animací rozložení (`0–100 %`, `Složený` / `Servisní 35 %` / `Rozložený`, Frame 1..60 @ 24 fps).
- **Živá simulace provozu (`src/pa3410-sim.js`)**:
  - `Normal HA Active`, `ZTP Provisioning`, `PSU2 Failover Test`, `Fan Fault` (1 vadný ventilátor = varování vysokých otáček; 2 vadné = kritický Thermal Shutdown).
  - 8 dynamických stavových LED materiálů a barevné kódování rychlostí portů (`1G` žlutá, `10G` zelená, `25G` tyrkysová).
  - 1+1 450 W load-sharing a bezvýpadkový failover napájení.
- **Vektorová SP3 Architektura & Mapa portů (1–14)**: čisté SVG blokové schéma oddělené Management Plane (3 jádra) a Data Plane (9 jader) + tabulka předního a zadního panelu.
- **Kvalita WebGL**: přepínač `Crisp 2x` / `Balanced` / `Low`, maximální anizotropní filtrování textur, nedestruktivní výběr dílů s podsvíceným prstencem a kompenzace bočního panelu (`camera.setViewOffset`).
- **Procedurální WebAudio API (`src/audio-fx.js`)**: simulace 1U ventilátorů a mechanických kliknutí (výchozí stav: ztlumeno).

## Lokální spuštění a testy
```bash
# Kontrola syntaxe ES modulů
node --check app.js
node --check hardware_data.js
for f in src/*.js; do node --check "$f"; done

# Unit testy simulace a shody s docs/spec.json
node --test tests/test_pa3410_sim.mjs

# Lokální statický server
python3 -m http.server 8080
```

## Technická dokumentace
- [PA-3400 Series Hardware Reference](https://docs.paloaltonetworks.com/hardware/pa-3400-hardware-reference)
- [Single Source of Truth (`docs/spec.json`)](./docs/spec.json)
