from contextlib import nullcontext
from pathlib import Path
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from procurement.api import create_app


def test_selecting_each_part_immediately_displays_its_example(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    monkeypatch.setenv('API_URL','http://testserver')
    with TestClient(create_app(str(tmp_path/'ui.db'))) as client:
        monkeypatch.setattr('httpx.Client',lambda **kwargs:nullcontext(client))
        ui=AppTest.from_file(Path('src/procurement/ui.py').resolve(),default_timeout=20).run()
        assert not ui.exception
        assert len(ui.selectbox[0].options)==5
        for example in client.get('/parts/examples').json():
            ui.selectbox[0].select(example['requested_pn']).run()
            assert not ui.exception
            assert ui.session_state['batch']['items'][0]['requested_pn']==example['requested_pn']
            assert any(h.value=='Review results' for h in ui.header)
            assert any(b.label=='Review item' for b in ui.button)
            assert not any('awaiting' in w.value.lower() for w in ui.warning)
        assert not any(b.label in ['Add supplier reply','Add example reply'] for b in ui.button)
        assert len(ui.sidebar)==0


def test_modal_saves_decision_and_revisiting_reuses_batch(tmp_path,monkeypatch):
    monkeypatch.setenv('LLM_MODE','fixture')
    monkeypatch.setenv('POLICY_MODE','local')
    monkeypatch.setenv('API_URL','http://testserver')
    with TestClient(create_app(str(tmp_path/'dialog.db'))) as client:
        monkeypatch.setattr('httpx.Client',lambda **kwargs:nullcontext(client))
        ui=AppTest.from_file(Path('src/procurement/ui.py').resolve(),default_timeout=20).run()
        ui.selectbox[0].select('11-11645').run()
        batch_id=ui.session_state['batch']['id']
        next(b for b in ui.button if b.label=='Review item').click().run()
        assert not ui.exception
        next(w for w in ui.text_input if w.label=='Reviewer name').set_value('Demo buyer')
        next(w for w in ui.selectbox if w.label=='Decision').select('approved')
        next(w for w in ui.text_area if w.label=='Review notes / justification').set_value('Checked PN, NE and evidence.')
        next(b for b in ui.button if b.label=='Confirm decision').click().run()
        assert not ui.exception
        assert ui.session_state['batch']['items'][0]['human_review']['decision']=='approved'
        ui.selectbox[0].select('X61-0030').run()
        ui.selectbox[0].select('11-11645').run()
        assert ui.session_state['batch']['id']==batch_id
        assert ui.session_state['batch']['items'][0]['human_review']['decision']=='approved'
        assert len(client.get('/review-batches').json())==2
