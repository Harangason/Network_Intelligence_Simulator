import assert from 'node:assert/strict';
import test from 'node:test';
import { fuzzyTechnologySearch, searchTechnologies, parameterTechnologySelection, registeredTechnologies } from './technology-catalog-selection.ts';

const catalog = { domains: [
  { id: 'automotive', technologies: [{ id: 'can_fd' }, { id: 'ethernet' }] },
  { id: 'embedded_systems', technologies: [{ id: 'i2c' }, { id: 'ethernet' }] },
] };

test('registered technologies remain selectable across industries without duplicate IDs', () => {
  assert.deepEqual(registeredTechnologies(catalog).map(item => item.id), ['can_fd', 'ethernet', 'i2c']);
});

test('fuzzy technology search handles compact names and small typing errors without hiding the empty catalog', () => {
  const technologies = [{ id: 'can_fd' }, { id: 'profinet' }, { id: 'i2c' }];
  assert.equal(fuzzyTechnologySearch(technologies, 'CANFD')[0].id, 'can_fd');
  assert.equal(fuzzyTechnologySearch(technologies, 'profnet')[0].id, 'profinet');
  assert.deepEqual(fuzzyTechnologySearch(technologies, ''), technologies);
  assert.deepEqual(fuzzyTechnologySearch(technologies, 'zzzzzz'), []);
});

test('confirmed custom wizard retains its industry and proposes its single I2C bus', () => {
  const context = { agent_wizard_status: { confirmed_at: '2026-09-30T11:32:50Z', model_type: 'custom',
    communication_system_counts: [{ id: 'i2c', count: 1 }] } };
  assert.deepEqual(parameterTechnologySelection({}, context), { domainId: 'custom', technologyId: 'i2c' });
  assert.deepEqual(parameterTechnologySelection({ industry: 'robotics_ros', technology: 'ethercat' }, context),
    { domainId: 'robotics_ros', technologyId: 'ethercat' });
});

test('unconfirmed or mixed requests do not silently choose Automotive or a bus', () => {
  assert.deepEqual(parameterTechnologySelection({}, {}), { domainId: '', technologyId: '' });
  const context = { agent_wizard_status: { confirmed_at: '2026-09-30T11:32:50Z', model_type: 'custom',
    communication_system_counts: [{ id: 'i2c', count: 1 }, { id: 'spi', count: 1 }] } };
  assert.deepEqual(parameterTechnologySelection({}, context), { domainId: 'custom', technologyId: '' });
});

const searchCatalog = [
  { id: 'ethernet', label: 'Ethernet', family: 'generic_networking', layer: 'DATA_LINK', implementation_status: 'IMPLEMENTED' },
  { id: 'generic_ethernet', label: 'Generic Ethernet', layer: 'DATA_LINK', implementation_status: 'EXPERIMENTAL' },
  { id: 'can_fd', label: 'CAN-FD', family: 'generic_networking', layer: 'DATA_LINK', implementation_status: 'IMPLEMENTED' },
  { id: 'profinet', label: 'PROFINET', aliases: ['IEC 61158'], implementation_status: 'PARTIAL' },
  { id: 'planned_profile', label: 'Future profile', layer: 'APPLICATION', implementation_status: 'PLANNED' },
];
const ids = input => searchTechnologies(searchCatalog, input).technologies.map(item => item.id);

test('technology Boolean search supports precedence, German and English operators, phrases, aliases and fuzzy terms', () => {
  assert.deepEqual(ids('(Ethernet ODER CANFD) UND NICHT Generic'), ['ethernet', 'can_fd']);
  assert.deepEqual(ids('Ethernet OR CANFD AND NOT IMPLEMENTED'), ['ethernet', 'generic_ethernet']);
  assert.deepEqual(ids('Ethernet UND NICHT (Generic ODER CANFD)'), ['ethernet']);
  assert.deepEqual(ids('"Generic Ethernet"'), ['generic_ethernet']);
  assert.deepEqual(ids('profnet OR "IEC 61158"'), ['profinet']);
  assert.deepEqual(ids('APPLICATION AND PLANNED'), ['planned_profile']);
  assert.deepEqual(ids('Ethernet NICHT Generic'), ['ethernet']);
  assert.deepEqual(ids('CAN-FD'), ['can_fd']);
});

test('invalid expressions fail closed with actionable errors and preserve their input catalog', () => {
  const original = JSON.stringify(searchCatalog);
  for (const query of ['Ethernet UND', '(CAN', '"CAN', '()', 'ODER CAN', ')', 'NOT '.repeat(66) + 'CAN', 'x'.repeat(4097)]) {
    const result = searchTechnologies(searchCatalog, query);
    assert.ok(result.error, query);
    assert.deepEqual(result.technologies, [], query);
  }
  assert.deepEqual(ids('***'), []);
  assert.deepEqual(ids('zzzzzzzzzz'), []);
  assert.equal(JSON.stringify(searchCatalog), original);
  assert.deepEqual(searchTechnologies(searchCatalog, '').technologies, searchCatalog);
});

test('catalog enumeration retains every registered layer and availability without duplicate identities', () => {
  const domains = [{ technologies: searchCatalog }, { technologies: [searchCatalog[0], { id: 'unsupported', implementation_status: 'NOT_SUPPORTED' }] }];
  assert.deepEqual(registeredTechnologies({ domains }).map(item => item.id), [...searchCatalog.map(item => item.id), 'unsupported']);
});

test('short bus queries never fuzzy-match unrelated layer metadata', () => {
  const catalog = [{ id: 'lin', label: 'LIN', layer: 'DATA_LINK' }, { id: 'ethernet', label: 'Ethernet', layer: 'DATA_LINK' }, { id: 'foo', layer: 'APPLICATION' }];
  assert.deepEqual(fuzzyTechnologySearch(catalog, 'LIN').map(item => item.id), ['lin']);
  assert.deepEqual(fuzzyTechnologySearch(catalog, 'CAN'), []);
});

test('fuzzy exclusion of Generic does not exclude real buses by their shared registry family', () => {
  assert.deepEqual(ids('(Ethernet ODER CANFD) UND NICHT Generic'), ['ethernet', 'can_fd']);
  assert.deepEqual(ids('generic_networking'), ['ethernet', 'can_fd']);
  assert.deepEqual(fuzzyTechnologySearch([{ id: 'bacnet', family: 'building_automation' }], 'LIN'), []);
});


test('German syntax errors preserve readable Unicode after shared-parser extraction', () => {
  const result = searchTechnologies(searchCatalog, '\"CAN');
  assert.match(result.error, /Schlie\u00dfendes Anf\u00fchrungszeichen/);
  assert.deepEqual(result.technologies, []);
});
