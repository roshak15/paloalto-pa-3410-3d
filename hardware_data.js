// Palo Alto Networks PA-3410 — Hardware Data, 12 GLB Nodes & 1-14 Port Map
// Single Source of Truth aligned with docs/spec.json (v1.2.0)

export const SYSTEM_SPECS = {
  vendor: "Palo Alto Networks",
  model: "PA-3410",
  series: "PA-3400 Series ML-Powered NGFW",
  rackUnits: "1RU",
  dimensionsMm: {
    width: 434.9,
    widthWithRackEars: 482.6,
    depth: 361.4,
    height: 43.2,
  },
  weightKg: 7.03,
  performance: {
    firewallGbps: 14.0,
    threatPreventionGbps: 7.5,
    ipsecVpnGbps: 6.6,
    maxSessions: 1400000,
    newSessionsPerSec: 145000,
    virtualSystems: "1 / 11",
    cpuCoresTotal: 12,
    cpuCoresMp: 3,
    cpuCoresDp: 9,
    storage: "480 GB Enterprise SSD (front-serviceable)",
  },
  powerAndCooling: {
    psuCount: 2,
    psuRatingW: 450,
    psuRedundancy: "1+1 load-sharing hot-swap AC/DC",
    avgPowerW: 133,
    maxPowerW: 170,
    fansCount: 3,
    fansServiceable: false,
    airflow: "Front-to-back",
    acousticAvgDba: 51,
    acousticMaxDba: 65,
    operatingTempC: [0, 40],
  },
};

export const LED_MATERIALS = [
  "PA_LED_Status_Green",
  "PA_LED_Alarm_Red",
  "PA_LED_Service_Blue",
  "PA_LED_RJ45_Link",
  "PA_LED_SFP_10G_Green",
  "PA_LED_SFP28_25G_Teal",
  "PA_LED_PSU1_Green",
  "PA_LED_PSU2_Green",
];

// Camera presets in Three.js Y-up coordinates (meters; front = +Z, rear = -Z, up = +Y)
export const CAMERA_PRESETS = {
  iso: {
    id: "iso",
    label: "Izometrie",
    pos: [0.44, 0.34, 0.56],
    target: [0.0, 0.04, 0.0],
    recommendedExplode: null,
  },
  front: {
    id: "front",
    label: "Přední I/O",
    pos: [0.0, 0.08, 0.58],
    target: [0.0, 0.025, 0.14],
    recommendedExplode: 0,
  },
  chips: {
    id: "chips",
    label: "Oba čipy",
    pos: [-0.14, 0.34, 0.24],
    target: [-0.05, 0.04, 0.02],
    recommendedExplode: 100,
  },
  rear: {
    id: "rear",
    label: "Zadní PSU",
    pos: [-0.18, 0.14, -0.58],
    target: [0.04, 0.025, -0.12],
    recommendedExplode: 0,
  },
  ssd: {
    id: "ssd",
    label: "480 GB SSD",
    pos: [0.34, 0.11, 0.42],
    target: [0.19, 0.028, 0.17],
    recommendedExplode: 35,
  },
  top: {
    id: "top",
    label: "Shora",
    pos: [0.0, 0.68, 0.06],
    target: [0.0, 0.03, 0.0],
    recommendedExplode: 100,
  },
};

// All 12 canonical GLB nodes matching docs/spec.json 1:1
export const PARTS_DATA = [
  {
    num: 1,
    id: "PA_Front_Bezel_Faceplate",
    name: "Přední panel & stavové LED",
    shortName: "Přední panel",
    category: "Exteriér",
    description:
      "Kovový čelní panel 1RU s popisem všech portů (1–26, HSCI, HA1, MGT, Console), osmi stavovými LED diodami a přístupovým krytem pro servisovatelný systémový SSD.",
    specs: [
      "Šířka šasi 434,9 mm (482,6 mm s rack úchyty), výška 43,2 mm (1RU)",
      "8× stavová LED: Service, Power, Status, HA, Temp, Alarm, Fans, PWR1/2",
      "Nasávací perforace pro proudění vzduchu zepředu dozadu (Front-to-back)",
    ],
    camera: { pos: [0.04, 0.09, 0.56], target: [0.0, 0.025, 0.18], recommendedExplode: 0 },
  },
  {
    num: 2,
    id: "PA_Front_IO_PortCages",
    name: "Přední I/O porty (RJ-45, SFP+, SFP28)",
    shortName: "I/O porty 1–26",
    category: "Konektivita",
    description:
      "Vysokohustotní síťové klece pro 26 datových portů, dedikovaný 10G HSCI port pro HA2/HA3, dva HA1 kontrolní porty, out-of-band MGT, USB-A a sériové konzole RJ-45 + Micro-USB.",
    specs: [
      "Porty 1–12: 12× RJ-45 10M/100M/1G/2.5G/5G/10G (Port 1 = ZTP WAN se žlutou krytkou)",
      "Porty 13–22: 10× 1G/10G SFP/SFP+ (přemapovatelné jako HA1)",
      "Porty 23–26: 4× 1G/10G/25G SFP28 s podporou RS-FEC + 1× 10G HSCI",
      "Barevná signalizace rychlosti: 1G žlutá • 10G zelená • 25G tyrkysová",
    ],
    camera: { pos: [-0.08, 0.09, 0.48], target: [-0.03, 0.025, 0.15], recommendedExplode: 0 },
  },
  {
    num: 3,
    id: "PA_System_SSD_Carrier",
    name: "480 GB Enterprise SSD (Front-Serviceable)",
    shortName: "480 GB SSD",
    category: "Úložiště",
    description:
      "Zepředu přístupná šachta pro podnikový 480 GB systémový SSD disk zajištěná upínacím šroubem. Slouží pro obrazy PAN-OS, konfiguraci a lokální logy.",
    specs: [
      "Kapacita: 480 GB Enterprise SSD (1× servisovatelná šachta vpravo vpředu)",
      "Přístup přes čelní dvířka s jistícím šroubem bez nutnosti vytažení z racku",
      "Podpora lokálního logování, konfigurací a USB-A bootstrap obnovy",
    ],
    camera: { pos: [0.34, 0.11, 0.42], target: [0.19, 0.028, 0.17], recommendedExplode: 35 },
  },
  {
    num: 4,
    id: "PA_Top_Cover_Lid",
    name: "Horní ocelový kryt šasi",
    shortName: "Horní kryt",
    category: "Exteriér",
    description:
      "Odnímatelný horní kryt z galvanizované oceli s přesným tvarováním pro směrování chladicího vzduchu přes chladiče CPU a switch ASIC směrem k zadním ventilátorům.",
    specs: [
      "Rozměry krytu: 434,9 × 355,0 mm (tloušťka plechu a výztuh 3,2 mm)",
      "Vnitřní izolační fólie a vedení statického tlaku pro 1RU profil",
      "Při rozložení (Exploded View) se zvedá o +158 mm pro plný výhled na desku",
    ],
    camera: { pos: [0.36, 0.36, 0.44], target: [0.0, 0.12, 0.0], recommendedExplode: 100 },
  },
  {
    num: 5,
    id: "PA_Heatsinks_Thermal",
    name: "Hliníkové chladiče & teplovodivé bloky",
    shortName: "Chladiče CPU/ASIC",
    category: "Chlazení",
    description:
      "Nízkoprofilové lamelové chladiče optimalizované pro vysokorychlostní lineární proudění vzduchu v 1RU šasi, odvádějící teplo ze Security SoC i paketového ASIC.",
    specs: [
      "Rozměr sestavy chladičů: 250 × 175 × 19 mm s hustým žebrováním",
      "Přímý tepelný kontakt s 12jádrovým SP3 SoC i L2/L3 Switch ASIC",
      "Navrženo pro provozní teploty okolí 0 až 40 °C",
    ],
    camera: { pos: [-0.16, 0.28, 0.34], target: [-0.04, 0.08, 0.03], recommendedExplode: 100 },
  },
  {
    num: 6,
    id: "PA_Switch_Packet_ASIC",
    name: "Switch & Packet Processing ASIC",
    shortName: "Switch / Packet ASIC",
    category: "Jádro & Síť",
    description:
      "Hardwarový síťový přepínač a paketový procesor pro přepínání linkové rychlosti napříč 12× 10G RJ-45, 10× 10G SFP+, 4× 25G SFP28 a 10G HSCI rozhraním.",
    specs: [
      "Hardwarové směrování, L2/L3 forwarding a offload síťových front",
      "Přímé L1 propojení HSCI (10G SFP+) pro synchronizaci stavů HA2/HA3",
      "Nízká latence paketové cesty do 9 jader Data Plane (SP3)",
    ],
    camera: { pos: [-0.14, 0.26, 0.28], target: [-0.055, 0.04, 0.08], recommendedExplode: 100 },
  },
  {
    num: 7,
    id: "PA_Security_SoC_CPU",
    name: "SP3 Security SoC (12 jader: 3 MP / 9 DP)",
    shortName: "SP3 Security SoC",
    category: "Jádro & Síť",
    description:
      "Hlavní bezpečnostní procesor s architekturou Single-Pass Parallel Processing (SP3), který hardwarově odděluje Management Plane (3 jádra) a Data Plane (9 jader) pro ML-Powered NGFW inspekci.",
    specs: [
      "12 CPU jader celkem: 3 jádra Management Plane + 9 jader Data Plane",
      "Firewall propustnost (AppMix): 14,0 Gbps • Threat Prevention: 7,5 Gbps",
      "IPsec VPN: 6,6 Gbps • 1 400 000 souběžných relací • 145 000 nových relací/s",
      "Podpora 1 základního / až 11 virtuálních systémů (VSYS)",
    ],
    camera: { pos: [-0.15, 0.27, 0.16], target: [-0.045, 0.045, -0.02], recommendedExplode: 100 },
  },
  {
    num: 8,
    id: "PA_Mainboard_PCB",
    name: "Vícevrstvá základní deska (Mainboard PCB)",
    shortName: "Základní deska PCB",
    category: "Elektronika",
    description:
      "Průmyslová vícevrstvá základní deska propojující přední I/O rozhraní, Switch ASIC, 12jádrový SP3 SoC, paměťové sběrnice, konektory 3 ventilátorů a distribuční sběrnici pro 2× 450 W PSU.",
    specs: [
      "Rozměry PCB: 404 × 290 mm s vysoko-rychlostními diferenciálními páry 25G",
      "Napájecí VRM kaskády s distribucí z 1+1 redundantních zdrojů (max 170 W)",
      "Integrovaný konektor pro přední 480 GB SSD šachtu a servisní rozhraní",
    ],
    camera: { pos: [0.02, 0.44, 0.36], target: [-0.01, 0.02, 0.0], recommendedExplode: 100 },
  },
  {
    num: 9,
    id: "PA_Cooling_Fans_3x",
    name: "Sestava 3× interních PWM ventilátorů",
    shortName: "Ventilátory (3×)",
    category: "Chlazení",
    description:
      "Tři výkonné interní (neservisovatelné za chodu) PWM ventilátory vytvářející souvislý průtok vzduchu zepředu dozadu přes celé šasi. Při výpadku 1 ventilátoru zbylé zvýší otáčky; výpadek 2 vyvolá tepelný alarm.",
    specs: [
      "3× interní PWM ventilátor (non-field-serviceable), proudění Front-to-back",
      "Akustika: 51 dBA typicky při běžném provozu / 65 dBA při maximálních otáčkách",
      "Redundance: 1 vadný ventilátor = varování + boost RPM; 2 vadné = thermal shutdown",
    ],
    camera: { pos: [-0.24, 0.24, -0.38], target: [-0.09, 0.05, -0.13], recommendedExplode: 100 },
  },
  {
    num: 10,
    id: "PA_PSU1_450W_Right",
    name: "Zdroj PS1 — 450 W Hot-Swap (vpravo vzadu)",
    shortName: "Zdroj PS1 (450 W)",
    category: "Napájení",
    description:
      "Primární za chodu vyměnitelný (hot-swap) 450 W napájecí zdroj v pravé zadní šachtě s IEC C14 zásuvkou, pojistkou kabelu a vlastní stavovou LED diodou.",
    specs: [
      "Jmenovitý výkon: 450 W AC/DC (1+1 load-sharing s PS2)",
      "Typický příkon systému: 133 W (~66,5 W na zdroj v normálním režimu)",
      "Maximální příkon systému: 170 W (100 % pokryto jediným zdrojem při failoveru)",
    ],
    camera: { pos: [0.24, 0.14, -0.48], target: [0.17, 0.025, -0.14], recommendedExplode: 35 },
  },
  {
    num: 11,
    id: "PA_PSU2_450W_Left",
    name: "Zdroj PS2 — 450 W Hot-Swap (vlevo vzadu)",
    shortName: "Zdroj PS2 (450 W)",
    category: "Napájení",
    description:
      "Redundantní 450 W hot-swap napájecí zdroj v levé zadní šachtě. V režimu 1+1 sdílí zátěž rovným dílem s PS1 a umožňuje bezvýpadkovou výměnu zdroje za provozu.",
    specs: [
      "Jmenovitý výkon: 450 W AC/DC hot-swap s držákem napájecího kabelu",
      "Bezokamžikové převzetí 100 % zátěže při výpadku PS1 nebo údržbě",
      "Samostatná diagnostická LED PWR2 na čelním i zadním panelu",
    ],
    camera: { pos: [0.06, 0.14, -0.48], target: [0.09, 0.025, -0.14], recommendedExplode: 35 },
  },
  {
    num: 12,
    id: "PA_Chassis_Base_RackEars",
    name: "Spodní 1RU šasi & rackové úchyty",
    shortName: "1RU Šasi & Úchyty",
    category: "Šasi & Rack",
    description:
      "Robustní spodní vana 1RU šasi s montážními uchy do 19\" rozvaděče, zadní mřížkou výfuku s voštinovou perforací, zemnícím šroubem (Ground Stud) a servisními štítky.",
    specs: [
      "Rozměry: 482,6 mm (s uchy) × 361,4 mm hloubka × 43,2 mm výška (1RU)",
      "Celková hmotnost zařízení: 7,03 kg",
      "Zadní zemnící bod (Ground Stud) + štítky Assembly, Serial & Claim Key",
    ],
    camera: { pos: [0.44, 0.24, 0.56], target: [0.0, 0.0, 0.0], recommendedExplode: 100 },
  },
];

// Official Front (1-11) & Rear (12-14) Panel Map from docs/spec.json
export const PANEL_ITEMS = [
  { item: 1, side: "Přední", name: "Ethernet Ports 1–12", spec: "12× RJ-45 10M/100M/1G/2.5G/5G/10G (Port 1 = ZTP WAN se žlutou krytkou)" },
  { item: 2, side: "Přední", name: "SFP/SFP+ Ports 13–22", spec: "10× 1G/10G SFP/SFP+ (přemapovatelné jako HA1)" },
  { item: 3, side: "Přední", name: "SFP28 Ports 23–26", spec: "4× 1G/10G/25G SFP28 s RS-FEC" },
  { item: 4, side: "Přední", name: "HSCI Port", spec: "1× 10G SFP+ přímé L1 propojení pro HA2/HA3" },
  { item: 5, side: "Přední", name: "HA1-A & HA1-B", spec: "2× RJ-45 10/100/1000M kontrolní rozhraní High Availability" },
  { item: 6, side: "Přední", name: "MGT Port", spec: "1× RJ-45 10/100/1000M out-of-band správa firewallu" },
  { item: 7, side: "Přední", name: "CONSOLE (RJ-45)", spec: "RS-232 sériová konzole (9600 8N1)" },
  { item: 8, side: "Přední", name: "USB Port", spec: "USB-A port pro bootstrap a obnovu PAN-OS" },
  { item: 9, side: "Přední", name: "CONSOLE (Micro-USB)", spec: "Micro-USB sériová konzole" },
  { item: 10, side: "Přední", name: "Status LEDs (8×)", spec: "Service, Power, Status, HA, Temp, Alarm, Fans, PWR1/PWR2" },
  { item: 11, side: "Přední", name: "System Drive Cover", spec: "Zepředu servisovatelná šachta 480 GB SSD s upínacím šroubem" },
  { item: 12, side: "Zadní", name: "Exhaust Fan Vent Array", spec: "Voštinová výfuková mřížka pro 3× PWM ventilátory + štítky Serial/Claim Key" },
  { item: 13, side: "Zadní", name: "Ground Stud", spec: "Jednobodový zemnící šroub šasi" },
  { item: 14, side: "Zadní", name: "PS2 (vlevo) & PS1 (vpravo)", spec: "2× 450 W hot-swap AC zdroje s IEC C14 a držáky kabelu" },
];
