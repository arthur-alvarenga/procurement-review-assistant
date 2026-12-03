from fastapi.testclient import TestClient
from procurement.api import create_app


def test_variable_replies_and_decisions_are_independent(tmp_path,monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    path=str(tmp_path/'db')
    with TestClient(create_app(path)) as client:
        catalog=client.get('/parts/catalog').json()
        assert len(catalog)==5 and all('unit_price_cents' not in i for i in catalog)
        example=client.get('/parts/examples').json()[3]
        reply={**example,'supplier':'Supplier A'}
        result=client.post('/review-batches',json={'parts':[example['requested_pn'],'X61-0030'],'replies':[reply,reply]}).json()
        assert result['awaiting_parts']==['X61-0030']
        first,second=result['items']
        assert first['response_id']!=second['response_id']
        decision={'reviewer':'Buyer','decision':'approved','notes':'Reviewed evidence'}
        path_decision=f"/review-batches/{result['id']}/responses/{first['response_id']}/decision"
        changed=client.post(path_decision,json=decision)
        assert changed.status_code==200
        assert changed.json()['items'][0]['human_review'] is not None
        assert changed.json()['items'][1]['human_review'] is None
        assert not changed.json()['review_complete']
        assert client.get('/review-batches').json()[0]['id']==result['id']
    with TestClient(create_app(path)) as client:
        assert client.get('/review-batches/'+result['id']).json()==changed.json()


def test_zero_one_and_many_replies(tmp_path,monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    with TestClient(create_app(str(tmp_path/'db'))) as client:
        example=client.get('/parts/examples').json()[0]
        reply={**example,'supplier':'A'}
        for count in [0,1,2,4]:
            response=client.post('/review-batches',json={'parts':[example['requested_pn']],'replies':[reply]*count})
            assert response.status_code==201
            assert len(response.json()['items'])==count
            assert bool(response.json()['awaiting_parts'])==(count==0)


def test_decision_retries_are_idempotent(tmp_path,monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    with TestClient(create_app(str(tmp_path/'db'))) as client:
        example=client.get('/parts/examples').json()[3]
        result=client.post('/review-batches',json={'parts':[example['requested_pn']],'replies':[{**example,'supplier':'A'}]}).json()
        url=f"/review-batches/{result['id']}/responses/{result['items'][0]['response_id']}/decision"
        decision={'reviewer':'Buyer','decision':'approved','notes':'Checked','request_id':'retry-token'}
        first=client.post(url,json=decision).json()
        second=client.post(url,json=decision).json()
        assert first==second
        assert len(second['items'][0]['review_history'])==1
