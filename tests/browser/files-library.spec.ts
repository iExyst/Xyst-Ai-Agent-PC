import {expect,test} from '@playwright/test';
import {navigateMainSection,selectLocalModel} from './navigation';

test('local file library uploads, downloads exact content, and confirms deletion',async({page},testInfo)=>{
  const token='x'.repeat(32);
  const file={id:'file-0123456789abcdef0123456789abcdef',object:'file',bytes:5,created_at:1790000000,expires_at:null,filename:'notes.txt',purpose:'user_data',status:'processed'};
  const uploaded={...file,id:'file-fedcba9876543210fedcba9876543210',bytes:13,filename:'reference.txt'};
  let records=[file];
  let uploadBody='';
  let uploadContentType='';
  let submittedRun:Record<string,unknown>|undefined;
  const run={id:'attached-run',objective:'Read the attached reference document.',state:'running',acceptance_criteria:[],revision:1,model:'fixture/model',created_at:new Date().toISOString(),updated_at:new Date().toISOString(),limits:{max_iterations:8,max_seconds:900,max_total_tokens:null,max_output_tokens:null,pre_inference_token_reservations:false}};
  await page.addInitScript(()=>{
    (window as unknown as {__TAURI_INTERNALS__:{invoke:(command:string)=>Promise<unknown>}}).__TAURI_INTERNALS__={invoke:async(command:string)=>{
      if(command==='engine_connection')return{base_url:'http://127.0.0.1:8765',token:'x'.repeat(32)};
      if(command==='get_close_behavior')return'keep_running';
      if(command==='get_start_on_login')return false;
      if(command==='get_active_data_root')return null;
      throw new Error(`Unexpected Tauri command: ${command}`);
    }};
  });
  await page.route('http://127.0.0.1:8765/**',async route=>{
    const request=route.request(),url=new URL(request.url());
    const headers={'access-control-allow-origin':'http://127.0.0.1:5173','access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,POST,DELETE,OPTIONS'};
    if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
    expect(request.headers()['authorization']).toBe(`Bearer ${token}`);
    if(url.pathname==='/runs'&&request.method()==='GET')return route.fulfill({json:{items:[],next_cursor:null},headers});
    if(url.pathname==='/runs'&&request.method()==='POST'){
      submittedRun=request.postDataJSON() as Record<string,unknown>;
      return route.fulfill({json:run,headers});
    }
    if(url.pathname==='/runs/latest-unfinished')return route.fulfill({json:null,headers});
    if(url.pathname==='/models')return route.fulfill({json:[{id:'fixture/model'}],headers});
    if(url.pathname==='/v1/files'&&request.method()==='GET')return route.fulfill({json:{object:'list',data:records,first_id:records[0]?.id??null,last_id:records.at(-1)?.id??null,has_more:false},headers});
    if(url.pathname==='/v1/files'&&request.method()==='POST'){
      uploadContentType=request.headers()['content-type']??'';
      uploadBody=request.postDataBuffer()?.toString('latin1')??'';
      records=[uploaded,...records];
      return route.fulfill({json:uploaded,headers});
    }
    if(url.pathname===`/v1/files/${file.id}/content`)return route.fulfill({status:200,body:'hello',headers:{...headers,'content-type':'text/plain','content-disposition':'attachment; filename=notes.txt'}});
    if(url.pathname===`/v1/files/${uploaded.id}/content`)return route.fulfill({status:200,body:'reference doc',headers:{...headers,'content-type':'text/plain','content-disposition':'attachment; filename=reference.txt'}});
    if(url.pathname===`/v1/files/${file.id}`&&request.method()==='DELETE'){
      records=records.filter(record=>record.id!==file.id);
      return route.fulfill({json:{id:file.id,object:'file.deleted',deleted:true},headers});
    }
    return route.fulfill({status:404,json:{detail:`Unexpected fixture request: ${request.method()} ${url.pathname}`},headers});
  });
  await page.goto('/');
  await expect(page.getByText('Engine ready',{exact:true})).toBeVisible();
  await navigateMainSection(page,'Files');
  const library=page.getByRole('region',{name:'Local file library'});
  await expect(library.getByRole('heading',{name:'File library'})).toBeVisible();
  await expect(library.getByRole('heading',{name:'notes.txt'})).toBeVisible();

  const downloadPromise=page.waitForEvent('download');
  await library.getByRole('button',{name:'Download'}).click();
  const download=await downloadPromise;
  expect(download.suggestedFilename()).toBe('notes.txt');
  const downloadedPath=testInfo.outputPath('notes.txt');
  await download.saveAs(downloadedPath);
  expect(await (await import('node:fs/promises')).readFile(downloadedPath,'utf8')).toBe('hello');

  const fileChooser=page.waitForEvent('filechooser');
  await library.getByRole('button',{name:'Add a file'}).click();
  await (await fileChooser).setFiles({name:'reference.txt',mimeType:'text/plain',buffer:Buffer.from('reference doc')});
  await expect(library.getByRole('status')).toContainText('reference.txt was added');
  expect(uploadContentType).toMatch(/^multipart\/form-data;\s*boundary=/i);
  expect(uploadBody).toContain('name="purpose"');
  expect(uploadBody).toContain('user_data');
  expect(uploadBody).toContain('filename="reference.txt"');
  await expect(library.getByRole('heading',{name:'reference.txt'})).toBeVisible();

  await navigateMainSection(page,'New objective');
  await page.getByText('Permissions, attachments and run limits',{exact:true}).click();
  await page.getByRole('button',{name:'Choose from file library'}).click();
  await page.getByLabel('Stored document').selectOption(uploaded.id);
  await page.getByRole('button',{name:'Attach selected file'}).click();
  await expect(page.getByText(/Attached: reference\.txt\./)).toBeVisible();

  await page.getByLabel('Workspace path').fill('C:\\fixture');
  await page.getByLabel('Objective',{exact:true}).fill('Read the attached reference document.');
  await selectLocalModel(page,'fixture/model');
  await page.getByRole('button',{name:'Start objective',exact:true}).click();
  await expect.poll(()=>submittedRun).toMatchObject({
    objective:'Read the attached reference document.',
    document:`data:text/plain;base64,${Buffer.from('reference doc').toString('base64')}`,
    document_filename:'reference.txt',
    workspace:'C:\\fixture',
    model:'fixture/model',
  });

  await navigateMainSection(page,'Files');
  await library.getByRole('button',{name:'Delete',exact:true}).nth(1).click();
  const confirmation=library.locator(`#delete-local-file-${file.id}`);
  await expect(confirmation).toBeVisible();
  await confirmation.getByRole('button',{name:'Delete file'}).click();
  await expect(library.getByRole('status')).toContainText('notes.txt was deleted');
  await expect(library.getByRole('heading',{name:'notes.txt'})).toHaveCount(0);
  await expect(library.getByRole('heading',{name:'reference.txt'})).toBeVisible();
});
