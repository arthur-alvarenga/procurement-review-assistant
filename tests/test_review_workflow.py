from uuid import uuid4

from fastapi.testclient import TestClient

from procurement.api import create_app


def test_persisted_review_decisions_and_approval_guards(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    path=str(tmp_path/'reviews.db')
    app=create_app(path)
    with TestClient(app) as client:
        emails=client.get('/parts/examples').json()
        result=client.post('/parts/review',json={'examples':emails}).json()
        review_id=result['id']
        assert not result['review_complete']
        assert client.get('/parts/reviews/'+review_id).json()==result
        base=f'/parts/reviews/{review_id}/items/'
        decision={'reviewer':'Demo buyer','decision':'approved','notes':'Checked source text, PN and supporting evidence.'}
        assert client.post(base+'11-2200-A-12/decision',json=decision).status_code==422
        assert client.post(base+'ES-10024B-7/decision',json=decision).status_code==422
        assert client.post(base+'11-11645/decision',json={**decision,'reviewer':' '}).status_code==422
        for item in result['items']:
            chosen='rejected' if item['alerts'] else 'approved'
            response=client.post(base+item['requested_pn']+'/decision',json={**decision,'decision':chosen})
            assert response.status_code==200
        completed=response.json()
        assert completed['review_complete'] and not completed['all_approved']
        assert all(i['human_review']['reviewed_at'] for i in completed['items'])
        assert completed['items'][0]['alerts']==result['items'][0]['alerts']
        changed=client.post(base+'11-11645/decision',json={**decision,'decision':'needs_clarification'}).json()
        item=next(i for i in changed['items'] if i['requested_pn']=='11-11645')
        assert len(item['review_history'])==2
        assert client.get('/parts/reviews/'+str(uuid4())).status_code==404
    with TestClient(create_app(path)) as client:
        assert client.get('/parts/reviews/'+review_id).json()==changed


def test_duplicate_items_rejected(tmp_path,monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    with TestClient(create_app(str(tmp_path/'r.db'))) as client:
        email=client.get('/parts/examples').json()[0]
        assert client.post('/parts/review',json={'examples':[email,email]}).status_code==422
