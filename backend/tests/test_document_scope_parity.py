"""Backend half of the source-scope parity contract; no model required."""
import pytest
from backend.nis.agent.orchestration.project_intake import document_source_scope, document_system_scope
from backend.nis.agent.tools.inventory_quantities import VOCABULARY, WORDS

@pytest.mark.parametrize('caption', ['ECUs:', 'ECU:', 'Controller:', 'Controllers:', 'Gateways:', 'Gateway:', 'Sensoren:', 'Aktoren:', '3 ECUs:', 'drei ECUs:', 'ECUs: 3', '**ECUs:**'])
def test_generic_inventory_caption_is_not_a_named_system(caption):
    assert document_source_scope(['Anlage A', caption]) == ['Anlage A']
    assert document_system_scope(['Anlage A', caption]) == ['Anlage A']

@pytest.mark.parametrize('caption', ['Controller A', 'Gateway Nord', 'Anlage B', 'ECU links'])
def test_named_system_is_preserved(caption):
    assert document_source_scope(['Anlage A', caption]) == ['Anlage A', caption]
    assert document_system_scope(['Anlage A', caption]) == ['Anlage A', caption]

def test_number_words_come_from_shared_vocabulary():
    assert WORDS == VOCABULARY['count_words']
    assert WORDS['drei'] == 3 and WORDS['three'] == 3 and WORDS['fuenf'] == 5

@pytest.mark.parametrize(('text','expected'), [('drei Sensoren',3),('three sensors',3),('fünf Sensoren',5)])
def test_shared_number_words_keep_actual_quantity_meaning(text, expected):
    from backend.nis.agent.tools.inventory_quantities import quantities
    assert quantities(text)['sensors'] == expected
