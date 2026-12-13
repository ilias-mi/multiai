import pytest
from conftest import chat, save


def test_delete_removes_references(client):
    save(client, 'skills', name='puns')
    save(client, 'agents', name='joker', skills=['puns'])
    assert client.delete('/api/catalog/skills/puns').status_code == 204
    assert client.get('/api/state').json()['catalog']['agents'][0]['skills'] == []


def test_settings_are_saved(client):
    settings = client.get('/api/state').json()['settings']
    client.put('/api/settings', json={**settings, 'model': 'claude-sonnet-5-5'})
    assert client.get('/api/state').json()['settings']['model'] == 'claude-sonnet-5-5'


@pytest.mark.parametrize('name', ['../evil', 'coordinator', 'A b'])
def test_bad_agent_names_rejected(client, name):
    body = {'name': name, 'description': 'd', 'instructions': 'i'}
    assert client.put('/api/catalog/agents', json=body).status_code == 422


def test_unknown_references_rejected(client):
    body = {'name': 'a-b', 'description': 'd', 'instructions': 'i', 'tools': ['nope']}
    assert client.put('/api/catalog/agents', json=body).status_code == 422


def test_bad_conversation_id_is_an_error_not_a_path(client):
    events = chat(client, 'hi', thread='../../x')
    assert events[-1]['type'] == 'RUN_ERROR'


def test_other_websites_are_refused(client):
    assert client.get('/api/state', headers={'host': 'evil.example'}).status_code == 400
    assert client.post('/api/agui', content='{}', headers={'content-type': 'text/plain'}).status_code == 415
    response = client.put('/api/settings', json={}, headers={'origin': 'https://evil.example'})
    assert response.status_code == 403
