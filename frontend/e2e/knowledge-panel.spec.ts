import { test, expect } from 'playwright/test';
import { randomUUID } from 'node:crypto';

test('knowledge source requires explicit review and search remains user initiated @knowledge-panel', async ({page}) => {
  const project=`nis-e2e-knowledge-${randomUUID()}`, calls:Array<{path:string; method:string; project:string; body:any}>=[];
  let saved:any = null;
  await page.route('**/api/engineering/intelligence', route => route.fulfill({status:404,json:{error:'Kein Snapshot'}}));
  await page.route('**/api/engineering/knowledge/**', async route => {
    const request=route.request(), url=new URL(request.url()), method=request.method();
    const body=method==='POST'?request.postDataJSON():null;
    calls.push({path:url.pathname,method,project:request.headers()['x-project-id'],body});
    if(url.pathname.endsWith('/concepts')) return route.fulfill({json:{items:[{id:'sensor',canonical_name:'sensor',display_name:'Sensor',description:'Messgerät',aliases:['Fühler'],relations:[{type:'MEASURES',target:'temperature',evidence:{source_uri:'urn:nis:relation',source_quote:'misst Temperatur',source_start:0,source_end:16,source_revision:'r1',scope:'project_private',reviewed_by:'Martin'}}],status:'REVIEWED_PROJECT_CONCEPT'}],count:1,scope:'project_private'}});
    if(url.pathname.endsWith('/sources') && method==='GET') return route.fulfill({json:{items:saved?[saved]:[],count:saved?1:0,scope:'project_private'}});
    if(url.pathname.endsWith('/sources') && method==='POST') {saved={proposal_id:'proposal-1',project_id:project,status:'PROPOSED',updated_at:'2026-01-01T00:00:00Z',provenance:{knowledge_source:{...body,source_sha256:'a'.repeat(64)}}};return route.fulfill({status:201,json:saved});}
    if(url.pathname.endsWith('/search')) return route.fulfill({json:{items:body.query==='Sensor'?[{object_id:'a',object_type:'Document',text:'Ein Sensor misst Temperatur',source:'urn:nis:retrieval',evidence:[{source_uri:'urn:nis:quelle',source_quote:'misst Temperatur',source_start:0,source_end:16,source_revision:'r1',scope:'project_private',review_state:'reviewed'}]}]:[],index:{storage:'postgresql-pgvector',space:'space',generation:1,embedding:{provider:'local-hash',model:'test',revision:'r1'}}}});
    return route.abort();
  });
  await page.route('**/api/engineering/intelligence/proposals/proposal-1', async route => {
    const request=route.request(), body=request.postDataJSON();
    calls.push({path:new URL(request.url()).pathname,method:request.method(),project:request.headers()['x-project-id'],body});
    saved={...saved,status:body.status,updated_at:'2026-01-01T00:00:01Z'};
    return route.fulfill({json:saved});
  });
  await page.goto(`/studio/intelligence?project=${project}`);
  await page.getByText('Engineering-Wissensbasis öffnen').click();
  const panel=page.getByRole('region',{name:'Engineering-Wissen'});
  await panel.locator('summary').filter({hasText:'Quellenprüfung'}).click();
  await expect(panel.getByText('Keine Quellen vorhanden.')).toBeVisible();
  await panel.locator('summary').filter({hasText:'Quellenprüfung'}).click();
  expect(calls.some(call=>call.path.endsWith('/search'))).toBe(false);
  await panel.getByText(/Begriffe und Beziehungen anzeigen/).click();
  await expect(panel.getByText('misst temperature',{exact:true})).toBeVisible();
  await expect(panel.getByText('urn:nis:relation',{exact:true})).toBeVisible();
  await expect(panel.getByText('misst Temperatur',{exact:true})).toBeVisible();
  await panel.getByText('Projektquelle vorschlagen').click();
  await panel.getByLabel('Quellenname').fill('Testquelle');
  await panel.getByLabel('Revision',{exact:true}).fill('r1');
  await panel.getByLabel('Herkunft',{exact:true}).fill('urn:nis:test');
  await panel.getByLabel('Vollständiger Quelltext').fill('Ein Sensor misst Temperatur.');
  await panel.getByRole('button',{name:'Quelle zur Prüfung speichern'}).click();
  await panel.locator('summary').filter({hasText:'Quellenprüfung'}).click();
  await expect(panel.getByText(/Status: PROPOSED/)).toBeVisible();
  const write=calls.find(call=>call.path.endsWith('/sources')&&call.method==='POST');
  expect(write?.project).toBe(project); expect(write?.body.scope).toBe('project_private');
  await panel.getByLabel('Prüfende Person').fill('Martin'); await panel.getByLabel('Begründung').fill('Quelle fachlich geprüft');
  await panel.getByRole('button',{name:'Quelle bestätigen'}).click();
  const decision=calls.find(call=>call.method==='PATCH');
  expect(decision?.body).toMatchObject({status:'ACCEPTED',confirmed_review:true,expected_updated_at:'2026-01-01T00:00:00Z'});
  await panel.getByLabel('Suchbegriff').fill('Sensor'); await panel.getByRole('button',{name:'Suchen',exact:true}).click();
  const result=panel.getByRole('listitem').filter({hasText:'Ein Sensor misst Temperatur'});
  const sourceFields=result.locator('dl > div').filter({has:page.getByRole('term',{name:'Quelle',exact:true})}).getByRole('definition');
  await expect(sourceFields).toHaveText(['urn:nis:retrieval','urn:nis:quelle']);
  const retrievalField=result.locator('dl > div').filter({has:page.getByRole('term',{name:'Trefferherkunft',exact:true})}).getByRole('definition');
  await expect(retrievalField).toHaveText('urn:nis:retrieval');
  await expect(result.getByText('misst Temperatur',{exact:true})).toBeVisible();
  await panel.getByLabel('Suchbegriff').fill('kein Treffer'); await panel.getByRole('button',{name:'Suchen',exact:true}).click();
  await expect(panel.getByText('Kein Treffer für diese Suche.')).toBeVisible();
  expect(calls.filter(call=>call.path.endsWith('/search'))).toHaveLength(2);
});

test('project change discards unsaved source and never writes it to the next project @knowledge-panel', async ({page}) => {
  const first=`nis-e2e-first-${randomUUID()}`, second=`nis-e2e-second-${randomUUID()}`;
  const posts:string[]=[];
  await page.route('**/api/engineering/intelligence', route=>route.fulfill({status:404,json:{error:'Kein Snapshot'}}));
  await page.route('**/api/engineering/knowledge/**', async route => {
    const request=route.request();
    if(request.method()==='POST') posts.push(request.postData()??'');
    return route.fulfill({json:{items:[],count:0,scope:'project_private'}});
  });
  await page.goto(`/studio/intelligence?project=${first}`);
  await page.getByText('Engineering-Wissensbasis öffnen').click();
  await page.getByText('Projektquelle vorschlagen').click();
  await page.getByLabel('Vollständiger Quelltext').fill('Vertraulicher ungespeicherter Entwurf');
  await page.goto(`/studio/intelligence?project=${second}`);
  await page.getByText('Engineering-Wissensbasis öffnen').click();
  await page.getByText('Projektquelle vorschlagen').click();
  await expect(page.getByLabel('Vollständiger Quelltext')).toHaveValue('');
  expect(posts).toEqual([]);
});
