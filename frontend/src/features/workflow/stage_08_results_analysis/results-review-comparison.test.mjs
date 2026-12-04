import test from "node:test";
import assert from "node:assert/strict";
import { comparisonRows } from "./results-review-comparison.ts";
test("domain values and legitimate zero are compared without losing units", () => {
  assert.deepEqual(comparisonRows("Message", {cycle_ms:0}, {cycle_ms:20}), [{label:"Zyklus",before:"0 ms",after:"20 ms"}]);
  assert.deepEqual(comparisonRows("Signal", {unit:"°C"}, {unit:"K"}), [{label:"Einheit",before:"°C",after:"K"}]);
});
test("location and ownership show real saved values and resolved names", () => {
  assert.deepEqual(comparisonRows("HardwareNode", {identity:{installation_zone:"links"}}, {identity:{installation_zone:"rechts"}}), [{label:"Einbauort",before:"links",after:"rechts"}]);
  assert.deepEqual(comparisonRows("Function", {hardware_node_id:"a"}, {hardware_node_id:"b"}, {a:"Steuergerät A",b:"Steuergerät B"}), [{label:"Zugeordnetes Gerät",before:"Steuergerät A",after:"Steuergerät B"}]);
});
test("unknown references are not invented and unlisted data is not rendered", () => {
  assert.match(comparisonRows("Function", {hardware_node_id:"a"}, {hardware_node_id:"b"})[0].after, /Nicht aufgelöst/);
  assert.deepEqual(comparisonRows("Signal", {secret:{x:1}}, {secret:{x:2}}), []);
  assert.deepEqual(comparisonRows("Signal", null, {unit:"V"}), []);
  assert.deepEqual(comparisonRows("Signal", {unit:null}, {}), []);
});
