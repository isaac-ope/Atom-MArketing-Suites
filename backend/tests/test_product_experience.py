"""Product-level API regression tests. External providers are mocked; never spend or publish in CI."""
import io,json,time
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from test_marketing_os import OSFixture
from app.core.config import settings
from app.models.product import Conversation,ConversationTurn
from app.models.media import MediaJob
from app.models.delivery import SocialConnection,DeliveryPlan,DeliveryJob
from app.services import delivery as svc,provider_data as pd

class ConversationTests(OSFixture):
    def test_stream_persistence_idempotency_and_private_ownership(self):
        c=self.client
        t=c.post('/api/conversations',json={}).json()
        path='/api/conversations/'+t['id']
        payload={'prompt':'Show workspace records','mode':'workspace','request_key':'workspace-request-1'}
        with patch('app.api.conversations.SessionLocal',self.Session),patch('app.api.conversations.workspace',wraps=__import__('app.api.conversations',fromlist=['workspace']).workspace) as work:
            r=c.post(path+'/turns',json=payload)
            self.assertEqual(r.status_code,200,r.text);self.assertIn('event: progress',r.text);self.assertIn('event: result',r.text)
            self.assertIn('Contact stages',r.text)
            again=c.post(path+'/turns',json=payload)
            self.assertEqual(again.status_code,200);self.assertIn('event: result',again.text);self.assertEqual(work.call_count,1)
            self.assertEqual(c.post(path+'/turns',json={**payload,'prompt':'Changed prompt'}).status_code,409)
        thread=c.get(path).json()
        self.assertEqual(len(thread['turns']),1);self.assertEqual(thread['turns'][0]['status'],'succeeded')
        self.assertEqual(thread['thread']['active_turn'],None)
        self.login('reviewer','a');self.assertEqual(c.get(path).status_code,404)
        self.assertEqual(c.get('/api/conversations').json()['items'],[])
        self.login('other','b');self.assertEqual(c.request('DELETE',path,json={}).status_code,404)
        self.login();self.assertEqual(c.put(path,json={'title':'Renamed'}).json()['title'],'Renamed')
        self.assertEqual(c.request('DELETE',path,json={}).status_code,200);self.assertEqual(c.get(path).status_code,404)

    def test_actual_stream_chunks_are_persisted_only_after_success(self):
        c=self.client;t=c.post('/api/conversations',json={}).json();path='/api/conversations/'+t['id']
        with patch('app.api.conversations.SessionLocal',self.Session),patch('app.services.assistant.endpoint',return_value=('https://model.example','test','','configured_model')),patch('app.services.assistant.stream_commentary',return_value=iter(['Observed ','evidence.'])) as model:
            body={'prompt':'Analyze workspace','mode':'workspace','request_key':'stream-request-1','use_model':True}
            r=c.post(path+'/turns',json=body);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.text.count('event: delta'),2)
            data=c.get(path).json()['turns'][0]['result'];self.assertEqual(data['model_commentary'],'Observed evidence.')
            self.assertEqual(data['execution'],'not_performed')
            model.assert_called_once()
        with patch('app.api.conversations.SessionLocal',self.Session),patch('app.services.assistant.stream_commentary') as model:
            c.post(path+'/turns',json={**body,'request_key':'stream-request-2','use_model':False});model.assert_not_called()

    def test_stale_turn_is_recovered_not_replayed(self):
        c=self.client;t=c.post('/api/conversations',json={}).json();path='/api/conversations/'+t['id']
        with self.Session() as db:
            row=db.get(Conversation,t['id']);row.revision=1;row.active_turn='stale-turn'
            db.add(ConversationTurn(id='stale-turn',thread_id=t['id'],org_id='a',sequence=1,request_key='stale-request-1',digest='a'*64,input={'prompt':'Old','mode':'workspace'},status='running',created_at=int(time.time())-1000));db.commit()
        result=c.get(path).json()
        self.assertIsNone(result['thread']['active_turn']);self.assertEqual(result['turns'][0]['status'],'interrupted')

class CampaignAndCRMTests(OSFixture):
    def test_campaign_plan_budget_revision_permission_and_copy(self):
        c=self.client;draft=self.draft('ad_copy')
        body={'name':'Launch','provider':'google_ads','objective':'leads','audience':'Small teams','destination':'https://example.com','currency':'USD','daily_budget':25,'start_date':'2027-01-01','end_date':'2027-01-05','ad_copy_id':draft['id'],'ad_copy_revision':draft['revision']}
        r=c.post('/api/product/campaign-plans',json=body);self.assertEqual(r.status_code,201,r.text);plan=r.json()
        self.assertEqual(plan['plan']['planned_total_budget'],125);self.assertEqual(plan['execution'],'not_performed');self.assertIn('copy_snapshot',plan['plan'])
        path='/api/product/campaign-plans/'+plan['id'];edit={'plan':{**body,'name':'Launch revised'},'status':'ready_for_manual_setup','expected_revision':1}
        self.assertEqual(c.put(path,json=edit).status_code,200);self.assertEqual(c.put(path,json=edit).status_code,409)
        self.login('viewer','a');self.assertEqual(c.post('/api/product/campaign-plans',json=body).status_code,403)
        self.login('other','b');self.assertEqual(c.get('/api/product/campaign-plans').json()['total'],0);self.assertEqual(c.put(path,json=edit).status_code,404)

    def test_report_comparison_and_filtered_totals(self):
        c=self.client
        def dataset(day,spend,account='1234567890'):
            body={'provider':'google_ads','account_id':account,'currency':'USD','attribution':'Test click','start_date':day,'end_date':day,'rows':[{'day':day,'campaign_id':'1','campaign_name':'Search campaign','impressions':100,'clicks':5,'spend':spend,'conversions':1,'conversion_value':100,'status':'active'}]}
            r=c.post('/api/data/datasets',json=body);self.assertIn(r.status_code,(200,201),r.text);return r.json()['id']
        old=dataset('2025-01-01',20);new=dataset('2025-02-01',25);other=dataset('2025-01-01',30,'7777777777')
        path='/api/product/datasets/'+new+'/report'
        r=c.get(path,params={'compare_id':old,'search':'unmatched'});self.assertEqual(r.status_code,200,r.text);x=r.json()
        self.assertEqual(x['total'],0);self.assertEqual(x['totals']['spend'],25);self.assertEqual(x['comparison']['change_pct']['spend'],25)
        self.assertEqual(c.get(path,params={'compare_id':other}).status_code,422)
        self.login('other','b');self.assertEqual(c.get(path).status_code,404)

    def test_csv_preview_dedupe_consent_and_atomic_bulk(self):
        c=self.client;existing=self.confirm(self.contact())
        rows=[{'email':'new@example.com','name':'New'},{'email':'NEW@example.com','name':'Duplicate'},{'email':'lead@example.com','name':'Existing'}]
        path='/api/product/contacts/import';preview=c.post(path,json={'contacts':rows,'preview':True}).json()
        self.assertEqual(preview['new_contacts'],1);self.assertEqual(preview['inserted'],0)
        self.assertEqual(c.post(path,json={'contacts':rows,'preview':False}).json()['inserted'],1)
        self.assertEqual(c.post(path,json={'contacts':rows,'preview':False}).json()['inserted'],0)
        items=c.get('/api/lifecycle/contacts').json()['items'];new=next(x for x in items if x['email']=='new@example.com')
        self.assertEqual(new['consent'],'none')
        refs=[{'id':new['id'],'revision':new['revision']},{'id':existing['id'],'revision':999}]
        self.assertEqual(c.post('/api/product/contacts/stage',json={'contacts':refs,'stage':'qualified'}).status_code,409)
        self.assertEqual(next(x for x in c.get('/api/lifecycle/contacts').json()['items'] if x['id']==new['id'])['stage'],'lead')
        self.assertEqual(c.post('/api/product/contacts/stage',json={'contacts':refs[:1],'stage':'qualified'}).status_code,200)
        timeline=c.get('/api/product/contacts/'+existing['id']+'/timeline').json()
        self.assertTrue(any(x['kind']=='permission' for x in timeline['items']))
        self.login('other','b');self.assertEqual(c.get('/api/product/contacts/'+existing['id']+'/timeline').status_code,404)

class ReportsAndAssetsTests(OSFixture):
    def test_persisted_report_tenant_boundary(self):
        c=self.client
        x=c.post('/api/measurement/reports/attribution',json={'days':30,'lookback':30})
        self.assertEqual(x.status_code,201,x.text);r=x.json()
        self.assertEqual(r['kind'],'attribution_report')
        self.assertEqual(c.get('/api/measurement/reports').json()['total'],1)
        self.assertEqual(c.get('/api/measurement/reports/'+r['id']).json(),r)
        exp={'reference':'Test experiment','randomized':True,'fixed_horizon_complete':True,'single_prespecified_outcome':True,'control':{'visitors':100,'conversions':10},'treatment':{'visitors':100,'conversions':20}}
        self.assertEqual(c.post('/api/measurement/reports/experiment',json=exp).status_code,201)
        self.assertEqual(c.get('/api/measurement/reports',params={'kind':'experiment_report'}).json()['total'],1)
        self.login('other','b');self.assertEqual(c.get('/api/measurement/reports/'+r['id']).status_code,404)

    def test_private_image_thumbnail(self):
        data=io.BytesIO();Image.new('RGB',(900,600),'white').save(data,format='PNG')
        with self.Session() as db:
            db.add(MediaJob(id='test-image',org_id='a',kind='image',prompt='Test',request_key='image-1',fingerprint='a'*64,configuration_digest='b'*64,status='ready',created_by='owner',created_at=1,mime='image/png',content=data.getvalue(),size=len(data.getvalue())));db.commit()
        path='/api/media/jobs/test-image/thumbnail';r=self.client.get(path)
        self.assertEqual(r.status_code,200);self.assertEqual(r.headers['content-type'],'image/jpeg');self.assertIn('no-store',r.headers['cache-control'])
        self.assertLessEqual(Image.open(io.BytesIO(r.content)).width,480)
        self.login('other','b');self.assertEqual(self.client.get(path).status_code,404)

    def test_social_metrics_ownership_and_saved_snapshot(self):
        with self.Session() as db:
            db.add(SocialConnection(id='social',org_id='a',provider='x',account_id='123',name='Account',secret='encrypted',endpoint='https://api.x.com/2/tweets',enabled=True,created_at=1))
            db.add(DeliveryPlan(id='post-plan',org_id='a',kind='social_post',title='Post',payload={'connection_id':'social'},fingerprint='a'*64,status='approved',requested_by='owner',created_at=1))
            db.add(DeliveryJob(id='social-job',org_id='a',plan_id='post-plan',recipient_key='social',step=0,due_at=1,status='accepted',receipt={'state':'published_verified','provider_post_id':'42'}));db.commit()
        path='/api/delivery/jobs/social-job/performance'
        with patch.object(settings,'marketing_x_publishing_enabled',True),patch.object(pd,'decrypt',return_value={'access_token':'test'}),patch.object(pd,'call',side_effect=[{'data':{'id':'123','username':'account'}},{'data':{'id':'42','author_id':'123','public_metrics':{'like_count':8,'impression_count':100}}}]):
            r=self.client.post(path,json={});self.assertEqual(r.status_code,201,r.text)
            self.assertEqual(r.json()['report']['metrics']['like_count'],8);self.assertIsNone(r.json()['report']['metrics']['reply_count'])
        self.assertEqual(len(self.client.get('/api/delivery/performance').json()['items']),1)
        self.login('other','b');self.assertEqual(self.client.post(path,json={}).status_code,404);self.assertEqual(self.client.get('/api/delivery/performance').json()['items'],[])

    def test_connector_metadata_allowlist_and_handoff(self):
        c=self.client
        with patch.object(settings,'auth_mode','crowther_sso'),patch.object(settings,'marketing_atom_connect_url','https://connect.example'),patch.object(settings,'marketing_atom_connect_introspection_url','https://sso.example/introspect'),patch.object(settings,'marketing_atom_connect_tenancies','{"a":"tenant-a"}'):
            caps=c.get('/api/ecosystem/capabilities').json()
            self.assertEqual(caps['connect_urls']['google_ads'],'https://connect.example/connect/google_ads')
            identity={'user_id':'owner','organization_id':'a','tenancy_id':'tenant-a','lease_id':'verified'}
            with patch.object(pd,'call',side_effect=[identity,{'connectors':{'google_ads':{'status':'ready','account_label':'Example','secret':'never return'},'other':{'status':'ready'}}}]):
                r=c.post('/api/ecosystem/states',json={'lease':'test-lease-12345'})
                self.assertEqual(r.status_code,200,r.text);self.assertEqual(set(r.json()['connectors']),{'google_ads'});self.assertNotIn('secret',r.text)
            with patch.object(pd,'call',side_effect=[identity,{'provider_id':'google_ads','ok':True,'status':'disconnected','remote_revocation':'not_required_or_unconfirmed'}]):
                r=c.post('/api/ecosystem/connection-command',json={'lease':'test-lease-12345','provider_id':'google_ads','command':'disconnect'})
                self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['remote_revocation'],'not_required_or_unconfirmed')
            with patch.object(pd,'call') as call:
                self.assertEqual(c.post('/api/ecosystem/connection-command',json={'lease':'test-lease-12345','provider_id':'other','command':'disconnect'}).status_code,403);call.assert_not_called()
