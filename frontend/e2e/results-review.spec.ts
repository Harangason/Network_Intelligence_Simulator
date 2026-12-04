import { test, expect } from 'playwright/test';
import { randomUUID } from 'node:crypto';

test('Results review saves explicit answer as evidence without changing technical gates', async ({page}) => {
  const project=`nis-e2e-review-${randomUUID()}`, snapshot='00000000-0000-4000-8000-000000000001';
  const writes:Array<{path:string;body:any;project:string}>=[];
  const review:any={revision:1,binding:{project_id:project,snapshot_id:snapshot},questions:[
    {id:'object:q',label:'Temperaturfühler',object_type:'HardwareNode',object_id:'device-a',revision:1,risk:'CRITICAL',freshness:'CURRENT',source_refs:[{source_sha256:'a'.repeat(64),source_quote:'Temperaturfühler',source_context:[]}],evidence_refs:[]},
    {id:'object:old',label:'Veraltetes Gerät',object_type:'HardwareNode',object_id:'device-b',revision:1,risk:'NORMAL',freshness:'STALE',source_refs:[],evidence_refs:[]}], answers:{},changes:[]};
  await page.route('**/api/engineering/workflow/snapshots', route=>route.fulfill({json:{capacity:null,preflight:null,results_analysis:null,simulations:[{id:snapshot,job_id:'job-1',status:'COMPLETED',is_outdated:false,created_at:'2026-01-01T00:00:00Z',source_versions:{},result:null}]}}));
  await page.route('**/api/simulations', route=>route.fulfill({json:{jobs:[]}}));
  await page.route('**/api/engineering/workflow/context*', route=>route.fulfill({json:{}}));
  await page.route('**/api/engineering/workflow/results-review', async route=>{
    const request=route.request();
    if(request.method()==='GET') return route.fulfill({json:{review}});
    const body=request.postDataJSON();writes.push({path:new URL(request.url()).pathname,body,project:request.headers()['x-project-id']});
    if(body.operation==='answer') {review.answers[body.payload.question_id]={answer:body.payload.answer,reason:body.payload.reason};review.revision+=1;}
    return route.fulfill({json:{project_id:project,revision:review.revision,operation:body.operation}});
  });
  await page.goto(`/studio/results?project=${project}`);
  const panel=page.getByRole('region',{name:'Fachliche Abschlussprüfung'});
  await panel.getByLabel('Prüfende Person').fill('Martin');
  const question=panel.getByRole('group',{name:'Temperaturfühler'});
  await expect(question).toContainText('Temperaturfühler');
  await question.getByLabel('Antwort').selectOption('CONFIRMED');
  await question.getByLabel('Begründung').fill('Fachlich geprüft');
  await question.getByRole('button',{name:'Antwort speichern'}).click();
  await expect(question.getByRole('button',{name:'Als Erfahrung zur Prüfung vorschlagen'})).toBeEnabled();
  expect(writes[0].project).toBe(project);
  expect(writes[0].body).toMatchObject({operation:'answer',expected_revision:1,actor:'Martin',payload:{question_id:'object:q',answer:'CONFIRMED'}});
  await expect(panel.getByRole('group',{name:'Veraltetes Gerät'}).getByRole('button',{name:'Als Erfahrung zur Prüfung vorschlagen'})).toBeDisabled();
  await question.getByRole('button',{name:'Als Erfahrung zur Prüfung vorschlagen'}).click();
  expect(writes.map(item=>item.body.operation)).toEqual(['answer','experience']);
  expect(writes.every(item=>item.path.endsWith('/results-review'))).toBe(true);
});
