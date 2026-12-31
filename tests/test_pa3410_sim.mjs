import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  computeTelemetry,
  createPA3410Simulation,
  PORT_SPEED_COLORS,
  SCENARIO_IDS,
} from "../src/pa3410-sim.js";
import { PARTS_DATA, LED_MATERIALS, PANEL_ITEMS } from "../hardware_data.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const specPath = path.resolve(__dirname, "../docs/spec.json");
const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));

test("hardware_data.js matches docs/spec.json 12 GLB node IDs 1:1", () => {
  const specNodes = spec.components.map((c) => c.glb_node);
  const dataNodes = PARTS_DATA.map((p) => p.id);

  assert.equal(dataNodes.length, 12);
  assert.deepEqual(dataNodes, specNodes);
});

test("hardware_data.js matches docs/spec.json 8 LED material names 1:1", () => {
  assert.equal(LED_MATERIALS.length, 8);
  assert.deepEqual(LED_MATERIALS, spec.led_materials);
});

test("PANEL_ITEMS covers official front (1-11) and rear (12-14) items", () => {
  const expectedNums = [
    ...spec.front_panel_items.map((i) => i.item),
    ...spec.rear_panel_items.map((i) => i.item),
  ];
  assert.deepEqual(
    PANEL_ITEMS.map((i) => i.item),
    expectedNums
  );
});

test("Port speed LED color encoding matches PA-3410 spec (1G yellow, 10G green, 25G teal)", () => {
  assert.equal(PORT_SPEED_COLORS["1G"].hex, 0xfacc15);
  assert.equal(PORT_SPEED_COLORS["10G"].hex, 0x22c55e);
  assert.equal(PORT_SPEED_COLORS["25G"].hex, 0x14b8a6);

  const tel = computeTelemetry({ scenario: "normal" }, 0.5);
  assert.equal(tel.ledMaterials.PA_LED_RJ45_Link.hex, 0xfacc15);
  assert.equal(tel.ledMaterials.PA_LED_SFP_10G_Green.hex, 0x22c55e);
  assert.equal(tel.ledMaterials.PA_LED_SFP28_25G_Teal.hex, 0x14b8a6);
});

test("Normal HA Active scenario: 1+1 PSU load sharing, 3 fans OK, 12 SP3 cores (3MP/9DP)", () => {
  const tel = computeTelemetry({ scenario: "normal" }, 0);
  assert.equal(tel.severity, "ok");
  assert.equal(tel.power.psu1Ok, true);
  assert.equal(tel.power.psu2Ok, true);
  assert.equal(tel.power.redundancyActive, true);
  assert.deepEqual(tel.power.loadSharePct, [50, 50]);
  assert.equal(tel.power.psu1W, tel.power.psu2W);
  assert.equal(tel.cooling.activeFans, 3);
  assert.equal(tel.cooling.failedFans, 0);
  assert.equal(tel.cooling.thermalShutdown, false);
  assert.equal(tel.compute.totalCores, 12);
  assert.equal(tel.compute.mpCores, 3);
  assert.equal(tel.compute.dpCores, 9);
  assert.equal(tel.ledMaterials.PA_LED_PSU1_Green.hex, 0x22c55e);
  assert.equal(tel.ledMaterials.PA_LED_PSU2_Green.hex, 0x22c55e);
});

test("ZTP Provisioning scenario activates blue Service LED and Port 1 ZTP activity", () => {
  const tel = computeTelemetry({ scenario: "ztp" }, 0.2);
  assert.equal(tel.severity, "info");
  assert.equal(tel.portLeds.port1Ztp.active, true);
  assert.equal(tel.statusLeds.service.state, "blink-blue");
  assert.equal(tel.ledMaterials.PA_LED_Service_Blue.hex, 0x38bdf8);
  assert.ok(tel.ledMaterials.PA_LED_Service_Blue.intensity > 1.0);
});

test("PSU2 Failover Test shifts 100% load to PS1 and triggers PSU2 fault + Alarm LED", () => {
  const tel = computeTelemetry({ scenario: "psu2_fail" }, 0.1);
  assert.equal(tel.severity, "warn");
  assert.equal(tel.power.psu1Ok, true);
  assert.equal(tel.power.psu2Ok, false);
  assert.equal(tel.power.redundancyActive, false);
  assert.deepEqual(tel.power.loadSharePct, [100, 0]);
  assert.equal(tel.power.psu2W, 0);
  assert.equal(tel.power.psu1W, tel.power.totalW);
  assert.equal(tel.ledMaterials.PA_LED_PSU2_Green.hex, 0xf59e0b);
  assert.equal(tel.ledMaterials.PA_LED_Alarm_Red.hex, 0xef4444);
});

test("Fan Fault: 1 failed fan triggers high RPM warning; 2 failed fans trigger thermal shutdown alarm", () => {
  const sim = createPA3410Simulation("normal");

  sim.setScenario("fan_fault", { failedFanCount: 1 });
  const oneFail = sim.evaluate(0.1);
  assert.equal(oneFail.severity, "warn");
  assert.equal(oneFail.cooling.activeFans, 2);
  assert.equal(oneFail.cooling.failedFans, 1);
  assert.equal(oneFail.cooling.thermalShutdown, false);
  assert.ok(oneFail.cooling.rpm >= 12500, `Expected high RPM, got ${oneFail.cooling.rpm}`);
  assert.equal(oneFail.statusLeds.fans.state, "amber");

  sim.setFailedFanCount(2);
  const twoFail = sim.evaluate(0.1);
  assert.equal(twoFail.severity, "critical");
  assert.equal(twoFail.cooling.activeFans, 1);
  assert.equal(twoFail.cooling.failedFans, 2);
  assert.equal(twoFail.cooling.thermalShutdown, true);
  assert.ok(twoFail.cooling.tempC >= 75, `Expected critical temp, got ${twoFail.cooling.tempC}`);
  assert.equal(twoFail.statusLeds.fans.state, "blink-red");
  assert.equal(twoFail.ledMaterials.PA_LED_Alarm_Red.hex, 0xef4444);
});

test("All scenarios populate every single one of the 8 spec.json LED materials", () => {
  for (const id of SCENARIO_IDS) {
    const tel = computeTelemetry({ scenario: id, failedFanCount: 1 }, 0.25);
    assert.deepEqual(Object.keys(tel.ledMaterials).sort(), [...spec.led_materials].sort());
  }
});
