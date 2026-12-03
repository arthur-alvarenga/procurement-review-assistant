import json
import os
from uuid import uuid4

import httpx
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv('API_URL', 'http://127.0.0.1:8000').rstrip('/')
st.set_page_config(page_title='Procurement Review', page_icon='📋', layout='wide')


def api_call(method, path, **kwargs):
    try:
        with httpx.Client(timeout=330, trust_env=False) as client:
            response = client.request(method, API_URL + path, **kwargs)
        if response.is_error:
            st.error(f"Request failed ({response.status_code}): {response.json().get('detail', 'Unexpected error')}")
            return None
        return response.json()
    except (httpx.RequestError, ValueError):
        st.error('Unable to reach the API or read its response.')
        return None


@st.dialog('Review supplier reply', width='large')
def review_dialog(batch_id, item):
    pn = item['requested_pn']
    st.write(f"**Requested:** {pn} — {item['historical']['nomenclature']}")
    st.write(f"**Supplier:** {item.get('supplier', 'Legacy reply')}")
    st.markdown('**Supplier reply**')
    st.text(item['email'])
    st.markdown('**Extracted facts and evidence**')
    st.json(item['extracted'] or {})
    for alert in item['alerts']:
        st.warning(alert)
    st.write('Historical unit price: USD ' + item['historical']['unit_price'])
    market = item.get('market', {})
    st.write('Simulated market reference: ' + market.get('status', 'unavailable'))
    if market.get('reference'):
        st.json(market['reference'])
    if market.get('trace'):
        with st.expander('Reference lookup trace'):
            st.json(market['trace'])
    with st.expander('Previous decisions'):
        st.json(item.get('review_history', []))
    token_key = 'decision-token-' + item.get('response_id', pn)
    if token_key not in st.session_state:
        st.session_state[token_key] = str(uuid4())
    with st.form('decision-form'):
        reviewer = st.text_input('Reviewer name')
        decision = st.selectbox('Decision', ['needs_clarification', 'rejected', 'approved'])
        notes = st.text_area('Review notes / justification')
        submit = st.form_submit_button('Confirm decision', type='primary')
    if submit:
        identifier = item.get('response_id')
        path = f'/review-batches/{batch_id}/responses/{identifier}/decision' if identifier else f'/parts/reviews/{batch_id}/items/{pn}/decision'
        updated = api_call('POST', path, json={'reviewer':reviewer,'decision':decision,'notes':notes,'request_id':st.session_state[token_key]})
        if updated:
            st.session_state['batch'] = updated
            st.session_state['example_batches'][pn] = updated
            del st.session_state[token_key]
            st.rerun()


st.title('Procurement Review Assistant')
st.caption('Select a part to review its example supplier reply. All prices are in USD.')
health = api_call('GET','/health')
if health:
    st.info('Recorded examples only; no AI extraction is performed.' if health['llm_mode']=='fixture' else 'Live extraction: the selected fictional supplier text is sent to OpenAI.')
    st.caption(f"Market reference: {health['market_mode']} · Simulated JSON data, not live market prices.")
catalog = api_call('GET','/parts/catalog') or []
catalog_by_pn = {p['pn']:p for p in catalog}
examples = api_call('GET','/parts/examples') or []
example_by_pn = {e['requested_pn']:e for e in examples}
selected = st.selectbox('Parts to review', [pn for pn in catalog_by_pn if pn in example_by_pn], index=None,
                        placeholder='Select a part', format_func=lambda pn:f"{pn} — {catalog_by_pn[pn]['nomenclature']}")
if 'example_batches' not in st.session_state:
    st.session_state['example_batches'] = {}
if selected:
    if selected not in st.session_state['example_batches']:
        example = example_by_pn[selected]
        with st.spinner('Analyzing the example supplier reply…'):
            result = api_call('POST','/review-batches',json={'parts':[selected], 'replies':[{**example,'supplier':'Fictional supplier'}]})
        if result:
            st.session_state['example_batches'][selected] = result
    result = st.session_state['example_batches'].get(selected)
    if result:
        st.session_state['batch'] = result
    else:
        st.session_state.pop('batch', None)
else:
    st.session_state.pop('batch', None)

if 'batch' in st.session_state:
    result=st.session_state['batch']
    st.divider()
    st.header('Review results')
    st.caption(f"Created: {result['created_at']} · All replies reviewed: {result.get('review_complete',False)}")
    for pn in result.get('awaiting_parts',[]):
        st.warning(f'{pn}: awaiting supplier reply. This part is incomplete.')
    for item in result['items']:
        q=item.get('extracted') or {}
        market=item.get('market') or {}
        reference=market.get('reference') or {}
        with st.container(border=True):
            st.subheader(f"{item['requested_pn']} — {item['historical']['nomenclature']}")
            st.write(f"Supplier: {item.get('supplier', 'Legacy reply')} · Status: {item['status'].replace('_',' ')}")
            cols=st.columns(3)
            cols[0].metric('Offered unit price (USD)', q.get('unit_price') or 'Unknown')
            cols[1].metric('Last purchase (USD)', item['historical']['unit_price'])
            cols[2].metric('Simulated market (USD)', reference.get('unit_price','Unknown'))
            for alert in item.get('alerts',[]):
                st.warning(alert)
            st.caption('Human decision: '+((item.get('human_review') or {}).get('decision','not reviewed')))
            if st.button('Review item',key='open-'+item.get('response_id',item['requested_pn'])):
                review_dialog(result['id'],item)
    st.download_button('Download review',json.dumps(result,indent=2),file_name='procurement-review.json',mime='application/json')
