// Pure ES6 Simulation Engine for Palo Alto Networks PA-3410 (No DOM / No Three.js imports)
// Models: 8 Status LEDs, Port Speed LEDs (1G yellow / 10G green / 25G teal),
// 1+1 450W PSU load sharing & failover, 3-fan PWM RPM & thermal shutdown, SP3 MP/DP core load.

export const PORT_SPEED_COLORS = Object.freeze({
  "1G": { label: "1G (Žlutá)", hex: 0xfacc15, css: "#facc15" },
  "10G": { label: "10G (Zelená)", hex: 0x22c55e, css: "#22c55e" },
  "25G": { label: "25G (Tyrkysová)", hex: 0x14b8a6, css: "#14b8a6" },
});

export const SCENARIO_META = Object.freeze({
  normal: {
    id: "normal",
    label: "Normal HA Active",
    shortLabel: "Normal HA",
    summary: "Aktivní HA uzel • 1+1 450W load-sharing • 3/3 ventilátory OK",
  },
  ztp: {
    id: "ztp",
    label: "ZTP Provisioning",
    shortLabel: "ZTP",
    summary: "Zero Touch Provisioning přes Port 1 (žlutá krytka) • Service LED bliká modře",
  },
  psu2_fail: {
    id: "psu2_fail",
    label: "PSU2 Failover Test",
    shortLabel: "PSU2 Fail",
    summary: "Výpadek PS2 • PS1 přebírá 100 % zátěže bez přerušení provozu • Alarm aktivní",
  },
  fan_fault: {
    id: "fan_fault",
    label: "Fan Fault",
    shortLabel: "Fan Fault",
    summary: "Porucha ventilátoru • 1 vadný = vysoké otáčky; 2 vadné = tepelný alarm/shutdown",
  },
});

export const SCENARIO_IDS = Object.freeze(Object.keys(SCENARIO_META));

/**
 * Pure deterministic telemetry & LED evaluator for PA-3410.
 * @param {object} state - { scenario: string, failedFanCount?: number }
 * @param {number} timeSec - Elapsed simulation time in seconds
 */
export function computeTelemetry(state = {}, timeSec = 0) {
  const scenario = SCENARIO_META[state.scenario] ? state.scenario : "normal";
  const meta = SCENARIO_META[scenario];

  // Determine failed fan count: 0 in non-fan-fault scenarios, 1 or 2 in fan_fault
  let failedFans = 0;
  if (scenario === "fan_fault") {
    const requested = Number.isInteger(state.failedFanCount) ? state.failedFanCount : 1;
    failedFans = Math.max(1, Math.min(2, requested));
  }
  const activeFans = 3 - failedFans;
  const thermalShutdown = failedFans >= 2;

  // Power & 1+1 450W PSU model (Official: 133 W avg, 170 W max, 2x 450 W)
  const psu1Ok = true;
  const psu2Ok = scenario !== "psu2_fail";
  const redundancyActive = psu1Ok && psu2Ok;

  let basePowerW = 133;
  if (scenario === "ztp") basePowerW = 114;
  else if (scenario === "psu2_fail") basePowerW = 136;
  else if (scenario === "fan_fault") basePowerW = failedFans === 1 ? 154 : 168;

  // Subtle deterministic ripple (+/- 1.5 W)
  const rippleW = Math.sin(timeSec * 1.4) * 1.5;
  const totalW = Number(Math.min(170, Math.max(85, basePowerW + rippleW)).toFixed(1));

  const psu1W = redundancyActive ? Number((totalW * 0.5).toFixed(1)) : totalW;
  const psu2W = redundancyActive ? Number((totalW * 0.5).toFixed(1)) : 0.0;
  const loadSharePct = redundancyActive ? [50, 50] : [100, 0];

  // 3-Fan PWM RPM & Thermal model (0-40°C ambient, 51 dBA avg / 65 dBA max)
  let baseRpm = 5400;
  let baseTempC = 34.0;
  let acousticDba = 51;

  if (scenario === "ztp") {
    baseRpm = 4800;
    baseTempC = 31.5;
    acousticDba = 49;
  } else if (scenario === "psu2_fail") {
    baseRpm = 6800;
    baseTempC = 37.5;
    acousticDba = 55;
  } else if (scenario === "fan_fault") {
    if (failedFans === 1) {
      // 1 fan fail -> remaining 2 fans ramp up to high RPM warning
      baseRpm = 13200;
      baseTempC = 49.0;
      acousticDba = 65;
    } else {
      // 2 fans fail -> critical thermal shutdown alarm
      baseRpm = 14800;
      baseTempC = 79.5;
      acousticDba = 65;
    }
  }

  const rpm = Math.round(baseRpm + Math.sin(timeSec * 2.1) * 90);
  const tempC = Number((baseTempC + Math.sin(timeSec * 0.7) * 0.4).toFixed(1));

  // SP3 12-core architecture (3 Management Plane / 9 Data Plane)
  let mpUtilPct = 24;
  let dpUtilPct = 46;
  let throughputGbps = 6.4;
  let activeSessions = 485000;

  if (scenario === "ztp") {
    mpUtilPct = 58;
    dpUtilPct = 8;
    throughputGbps = 0.25;
    activeSessions = 1420;
  } else if (scenario === "psu2_fail") {
    mpUtilPct = 31;
    dpUtilPct = 44;
    throughputGbps = 6.1;
    activeSessions = 472000;
  } else if (scenario === "fan_fault") {
    mpUtilPct = thermalShutdown ? 76 : 38;
    dpUtilPct = thermalShutdown ? 12 : 42;
    throughputGbps = thermalShutdown ? 0.8 : 5.8;
    activeSessions = thermalShutdown ? 28000 : 440000;
  }

  // Overall severity
  let severity = "ok";
  if (thermalShutdown) severity = "critical";
  else if (scenario === "psu2_fail" || (scenario === "fan_fault" && failedFans === 1)) severity = "warn";
  else if (scenario === "ztp") severity = "info";

  // Blink waveforms
  const slowBlink = Math.sin(timeSec * 4.5) > 0;
  const fastBlink = Math.sin(timeSec * 10.5) > 0;
  const trafficPulse = 0.65 + 0.35 * Math.sin(timeSec * 12.0);

  // Port Speed LEDs (1G yellow, 10G green, 25G teal)
  const portLeds = {
    rj45_1g: {
      speed: "1G",
      colorHex: PORT_SPEED_COLORS["1G"].hex,
      css: PORT_SPEED_COLORS["1G"].css,
      active: !thermalShutdown,
      intensity: scenario === "ztp" ? (fastBlink ? 2.8 : 0.45) : thermalShutdown ? 0.2 : 1.45 * trafficPulse,
    },
    sfp_10g: {
      speed: "10G",
      colorHex: PORT_SPEED_COLORS["10G"].hex,
      css: PORT_SPEED_COLORS["10G"].css,
      active: scenario !== "ztp" && !thermalShutdown,
      intensity: scenario === "ztp" || thermalShutdown ? 0.15 : 1.85 * trafficPulse,
    },
    sfp28_25g: {
      speed: "25G",
      colorHex: PORT_SPEED_COLORS["25G"].hex,
      css: PORT_SPEED_COLORS["25G"].css,
      active: scenario !== "ztp" && !thermalShutdown,
      intensity: scenario === "ztp" || thermalShutdown ? 0.15 : 2.1 * (0.7 + 0.3 * Math.cos(timeSec * 14.0)),
    },
    port1Ztp: {
      active: scenario === "ztp",
      colorHex: PORT_SPEED_COLORS["1G"].hex,
    },
  };

  // 8 Logical Status LEDs (Service, Power, Status, HA, Temp, Alarm, Fans, PWR1/PWR2)
  const statusLeds = {
    service: scenario === "ztp" ? { state: "blink-blue", hex: 0x38bdf8 } : { state: "off", hex: 0x0f172a },
    power: { state: "green", hex: 0x22c55e },
    status: thermalShutdown
      ? { state: "blink-red", hex: 0xef4444 }
      : scenario === "ztp"
      ? { state: "blink-green", hex: 0x22c55e }
      : { state: "green", hex: 0x22c55e },
    ha: scenario === "ztp" ? { state: "off", hex: 0x334155 } : { state: "active-green", hex: 0x22c55e },
    temp: thermalShutdown
      ? { state: "red", hex: 0xef4444 }
      : failedFans === 1
      ? { state: "amber", hex: 0xf59e0b }
      : { state: "green", hex: 0x22c55e },
    alarm: thermalShutdown
      ? { state: "blink-red", hex: 0xef4444 }
      : scenario === "psu2_fail" || failedFans === 1
      ? { state: "red", hex: 0xef4444 }
      : { state: "off", hex: 0x1e293b },
    fans:
      failedFans >= 2
        ? { state: "blink-red", hex: 0xef4444 }
        : failedFans === 1
        ? { state: "amber", hex: 0xf59e0b }
        : { state: "green", hex: 0x22c55e },
    pwr1: { state: "green", hex: 0x22c55e },
    pwr2: psu2Ok ? { state: "green", hex: 0x22c55e } : { state: "amber-fault", hex: 0xf59e0b },
  };

  // Exact mapping to the 8 GLB LED materials from docs/spec.json
  const ledMaterials = {
    PA_LED_Status_Green: {
      hex: thermalShutdown ? 0xef4444 : 0x22c55e,
      intensity: thermalShutdown
        ? fastBlink
          ? 2.8
          : 0.25
        : scenario === "ztp"
        ? slowBlink
          ? 2.3
          : 0.45
        : 2.0,
    },
    PA_LED_Alarm_Red: {
      hex: thermalShutdown || scenario === "psu2_fail" || failedFans >= 1 ? 0xef4444 : 0x181c24,
      intensity: thermalShutdown
        ? fastBlink
          ? 3.4
          : 0.3
        : scenario === "psu2_fail" || failedFans === 1
        ? slowBlink
          ? 2.6
          : 1.1
        : 0.08,
    },
    PA_LED_Service_Blue: {
      hex: scenario === "ztp" ? 0x38bdf8 : 0x0f172a,
      intensity: scenario === "ztp" ? (slowBlink ? 2.9 : 0.35) : 0.1,
    },
    PA_LED_RJ45_Link: {
      hex: portLeds.rj45_1g.colorHex, // 1G yellow
      intensity: portLeds.rj45_1g.intensity,
    },
    PA_LED_SFP_10G_Green: {
      hex: portLeds.sfp_10g.colorHex, // 10G green
      intensity: portLeds.sfp_10g.intensity,
    },
    PA_LED_SFP28_25G_Teal: {
      hex: portLeds.sfp28_25g.colorHex, // 25G teal
      intensity: portLeds.sfp28_25g.intensity,
    },
    PA_LED_PSU1_Green: {
      hex: 0x22c55e,
      intensity: 2.1,
    },
    PA_LED_PSU2_Green: {
      hex: psu2Ok ? 0x22c55e : 0xf59e0b,
      intensity: psu2Ok ? 2.1 : fastBlink ? 2.5 : 0.3,
    },
  };

  return {
    scenario,
    scenarioLabel: meta.label,
    summary: thermalShutdown
      ? "KRITICKÝ ALARM: Výpadek 2/3 ventilátorů — aktivován Thermal Shutdown!"
      : meta.summary,
    severity,
    power: {
      totalW,
      psu1W,
      psu2W,
      psu1Ok,
      psu2Ok,
      redundancyActive,
      loadSharePct,
      psuRatingW: 450,
    },
    cooling: {
      fanCount: 3,
      activeFans,
      failedFans,
      rpm,
      tempC,
      acousticDba,
      thermalShutdown,
    },
    compute: {
      totalCores: 12,
      mpCores: 3,
      dpCores: 9,
      mpUtilPct,
      dpUtilPct,
      throughputGbps,
      activeSessions,
    },
    portLeds,
    statusLeds,
    ledMaterials,
  };
}

/**
 * Stateful simulation wrapper used by app.js.
 */
export function createPA3410Simulation(initialScenario = "normal") {
  let scenario = SCENARIO_META[initialScenario] ? initialScenario : "normal";
  let failedFanCount = 1;

  return {
    getScenario: () => scenario,
    getFailedFanCount: () => (scenario === "fan_fault" ? failedFanCount : 0),
    setScenario(nextScenario, opts = {}) {
      if (SCENARIO_META[nextScenario]) {
        scenario = nextScenario;
      }
      if (typeof opts.failedFanCount === "number") {
        failedFanCount = Math.max(1, Math.min(2, Math.round(opts.failedFanCount)));
      }
      return scenario;
    },
    setFailedFanCount(count) {
      failedFanCount = Math.max(1, Math.min(2, Math.round(count)));
      if (scenario !== "fan_fault") {
        scenario = "fan_fault";
      }
      return failedFanCount;
    },
    evaluate(timeSec = 0) {
      return computeTelemetry({ scenario, failedFanCount }, timeSec);
    },
  };
}
