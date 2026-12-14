/* Record-first application surfaces, using shared Crowther primitives. */
window.AtomProductWorkspaces=({api,e,btn,card,status,field,formIn,submit,empty,fail,loading,row,lines,dateText,pct,readJSON,jsonDownload,download,draw,select})=>{
  const id=encodeURIComponent,admin=()=>window.AtomState?.roles?.includes('app_admin');
  const options=(items,label)=>[['','Select…'],...items.map(item=>[item.id,label(item)])];
  const human=x=>String(x||'').replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
  const stages=['lead','qualified','opportunity','customer','lost'];
  const stageName=x=>human(x);
  const permissionName=x=>({none:'Not subscribed',pending:'Pending confirmation',confirmed:'Subscribed',withdrawn:'Withdrawn'}[x]||human(x));
  function pill(text,state=''){return e('span',text,'record-pill '+state);}
  function action(label,callback,cls='btn btn-secondary btn-sm'){
    const b=e('button',label,cls);b.type='button';b.onclick=callback;return b;
  }
  function modal(host,title,description,build){
    const d=e('dialog',null,'record-dialog'),head=e('div',null,'record-dialog-head'),label=e('h2',title);
    const key='record-dialog-'+crypto.randomUUID();label.id=key;d.setAttribute('aria-labelledby',key);
    const close=action('×',()=>d.close(),'icon-btn record-dialog-close');close.setAttribute('aria-label','Close dialog');
    head.append(label,close);const body=e('div',null,'record-dialog-body');
    if(description)body.append(e('p',description,'t-meta'));d.append(head,body);
    const previous=document.activeElement;host.append(d);d.addEventListener('close',()=>{d.remove();if(previous?.isConnected)previous.focus();});
    d.addEventListener('cancel',event=>{if(d.querySelector('[aria-busy="true"]'))event.preventDefault();});
    d.addEventListener('click',event=>{if(event.target===d&&!d.querySelector('[aria-busy="true"]'))d.close();});
    try{build(body,d);d.showModal();}catch(err){d.remove();if(previous?.isConnected)previous.focus();window.AtomUI?.toast('Could not open dialog: '+err.message);throw err;}
    return d;
  }
  function modalForm(host,title,desc,build,save,label,onSaved){
    return modal(host,title,desc,(body,d)=>{
      const form=formIn(body);form.classList.add('record-form');
      const values=build(form);const footer=e('div',null,'record-dialog-actions');
      const cancel=action('Cancel',()=>d.close(),'btn btn-secondary'),primary=e('button',label,'btn btn-primary');primary.type='submit';
      const msg=e('p',null,'field-help');msg.setAttribute('role','status');footer.append(cancel,primary);form.append(msg,footer);
      form.onsubmit=async event=>{
        event.preventDefault();if(primary.disabled)return;
        form.setAttribute('aria-busy','true');primary.disabled=true;cancel.disabled=true;d.querySelector('.record-dialog-close').disabled=true;
        status(msg,'Saving…');let saved;
        try{saved=await save(values);}
        catch(err){status(msg,(err.message||'Could not save.')+(err.requestId?' · Ref '+err.requestId:''),true);return;}
        finally{form.removeAttribute('aria-busy');primary.disabled=false;cancel.disabled=false;d.querySelector('.record-dialog-close').disabled=false;}
        d.close();try{await onSaved?.(saved);}catch(err){window.AtomUI?.toast('Saved, but the view could not refresh. Reload this workspace.');}
      };
    });
  }
  function table(headers,rows,cls='record-table'){
    const wrap=e('div',null,'record-table-wrap'),t=e('table',null,cls),head=e('thead'),tr=e('tr');
    for(const h of headers){const th=e('th',h);th.scope='col';tr.append(th);}
    head.append(tr);const body=e('tbody');
    for(const cells of rows){const r=e('tr');for(const cell of cells){const td=e('td');if(cell instanceof Node)td.append(cell);else td.textContent=String(cell??'—');r.append(td);}body.append(r);}
    t.append(head,body);wrap.append(t);return wrap;
  }
  function contactIdentity(item,open){
    const root=e('div',null,'record-identity'),initial=e('span',(item.name||item.email).trim().slice(0,2).toUpperCase(),'record-avatar'),text=e('div',null,'record-identity-text');
    const name=action(item.name||'Unnamed contact',open,'record-name');name.setAttribute('aria-label','Open contact '+(item.name||item.email));
    text.append(name,e('span',item.email,'record-email'));root.append(initial,text);return root;
  }
  async function crm(host){
    const shell=e('section',null,'record-workspace'),header=e('div',null,'record-workspace-head'),title=e('div');
    title.append(e('h2','All contacts'),e('p','Manage your pipeline and marketing permission.','t-meta'));
    const add=action('Add contact',()=>create(),'btn btn-primary');add.classList.add('record-add');add.setAttribute('aria-label','Add contact');add.hidden=!admin();
    const headActions=e('div',null,'record-row-actions'),importBtn=action('Import CSV',()=>importContacts(),'btn btn-secondary');importBtn.hidden=!admin();headActions.append(importBtn,add);header.append(title,headActions);
    const stats=e('div',null,'record-stat-grid'),filters=e('div',null,'record-toolbar'),segments=e('div',null,'record-segments'),controls=e('div',null,'record-filter-controls');
    const search=e('input',null,'input record-search');search.type='search';search.placeholder='Search name or email';search.setAttribute('aria-label','Search contacts');search.maxLength=160;
    const permission=e('select',null,'input');permission.setAttribute('aria-label','Filter marketing permission');
    for(const [v,t] of [['','All permissions'],['confirmed','Subscribed'],['none','Not subscribed'],['pending','Pending confirmation'],['withdrawn','Withdrawn']]){const o=e('option',t);o.value=v;permission.append(o);}
    const result=e('div',null,'record-results'),notice=e('p',null,'field-help'),pager=e('div',null,'record-pagination'),info=e('span','','t-meta');
    const previous=action('Previous',()=>{offset=Math.max(0,offset-limit);load();}),next=action('Next',()=>{offset+=limit;load();});
    const viewToggle=e('div',null,'record-row-actions'),tableBtn=action('Table',()=>{view='table';load();}),boardBtn=action('Pipeline',()=>{view='board';load();});viewToggle.append(tableBtn,boardBtn);
    const bulk=e('div',null,'record-bulk-bar'),selectedInfo=e('span','0 selected','t-meta'),move=action('Move selected',()=>bulkMove(),'btn btn-secondary btn-sm');bulk.append(selectedInfo,move);bulk.hidden=true;
    pager.append(info,previous,next);controls.append(search,permission,viewToggle);filters.append(segments,controls,bulk);
    const surface=e('div',null,'card record-surface');surface.append(filters,notice,result,pager);shell.append(header,stats,surface);host.replaceChildren(shell);
    let stage='',offset=0,generation=0,timer,latest,limit=25,view='table';const selected=new Map();
    function updateSelection(){selectedInfo.textContent=selected.size+' selected on this page';bulk.hidden=!selected.size;move.disabled=!selected.size;}
    const segmentButtons=[];
    for(const [v,t] of [['','All contacts'],...stages.map(x=>[x,stageName(x)])]){
      const b=action(t,()=>{stage=v;offset=0;load();},'record-segment');b.setAttribute('aria-pressed',String(!v));segments.append(b);segmentButtons.push([b,v,t]);
    }
    function showStats(data){
      stats.replaceChildren();
      for(const [label,value] of [['Total contacts',data.workspace_total],['Qualified',data.counts.qualified||0],['Customers',data.counts.customer||0],['Subscribed',data.permissions.confirmed||0]]){
        const c=e('div',null,'card record-stat');c.append(e('span',label,'t-meta'),e('strong',String(value),'record-stat-value'));stats.append(c);
      }
      for(const [b,v,t] of segmentButtons){b.setAttribute('aria-pressed',String(v===stage));b.textContent=t+' · '+(v?data.counts[v]||0:data.workspace_total);}
    }
    async function load(){
      if(!host.isConnected)return;const token=++generation;
      result.setAttribute('aria-busy','true');notice.textContent='';previous.disabled=next.disabled=true;
      const q=new URLSearchParams({limit:String(limit),offset:String(offset)});
      if(search.value.trim())q.set('search',search.value.trim());if(stage)q.set('stage',stage);if(permission.value)q.set('permission',permission.value);
      try{
        const data=await api('/api/lifecycle/contacts?'+q);
        if(token!==generation||!host.isConnected)return;
        if(offset&&data.total<=offset){offset=Math.max(0,Math.floor(Math.max(0,data.total-1)/limit)*limit);return load();}
        latest=data;showStats(data);selected.clear();updateSelection();tableBtn.setAttribute('aria-pressed',String(view==='table'));boardBtn.setAttribute('aria-pressed',String(view==='board'));
        const rows=data.items.map(item=>{
          const tags=e('div',null,'record-tags');for(const tag of item.tags)tags.append(e('span',tag,'record-tag'));if(!item.tags.length)tags.textContent='—';
          const controls=e('div',null,'record-row-actions');controls.append(action('View',()=>open(item.id),'btn btn-ghost btn-sm'));
          if(admin())controls.append(action('Edit',()=>edit(item),'btn btn-secondary btn-sm'));
          const cells=[contactIdentity(item,()=>open(item.id)),pill(stageName(item.stage),item.stage==='customer'?'positive':''),pill(permissionName(item.consent),item.consent==='confirmed'?'positive':item.consent==='withdrawn'?'negative':''),tags,dateText(item.created_at),controls];
          if(admin()){const checkbox=e('input');checkbox.type='checkbox';checkbox.setAttribute('aria-label','Select '+item.email);checkbox.onchange=()=>{if(checkbox.checked)selected.set(item.id,{id:item.id,revision:item.revision});else selected.delete(item.id);updateSelection();};cells.unshift(checkbox);}
          return cells;
        });
        if(rows.length&&view==='table')result.replaceChildren(table([...(admin()?['Select']:[]),'Name / email','Stage','Marketing permission','Tags','Added',''],rows));
        else if(rows.length){
          const board=e('div',null,'crm-board');for(const key of stages){const lane=e('section',null,'crm-lane'),items=data.items.filter(x=>x.stage===key);lane.append(e('h3',stageName(key)+' · '+items.length,'record-section-title'));
            for(const item of items){const tile=e('article',null,'card crm-tile');tile.append(contactIdentity(item,()=>open(item.id)),pill(permissionName(item.consent)));if(admin())tile.append(action('Move stage',()=>edit(item)));lane.append(tile);}if(!items.length)lane.append(e('p','No contacts on this page','t-meta'));board.append(lane);}
          result.replaceChildren(e('p','Pipeline shows the current filtered page. Use pagination to view more contacts.','t-meta'),board);
        }
        else{
          const blank=e('div',null,'record-empty');blank.append(e('h3',data.workspace_total?'No matching contacts':'Your contacts will appear here'),e('p',data.workspace_total?'Try another search or filter.':'Add a contact or collect leads through published landing pages.','t-meta'));
          if(!data.workspace_total&&admin())blank.append(action('Add your first contact',create,'btn btn-primary'));result.replaceChildren(blank);
        }
        info.textContent=data.total?(offset+1)+'–'+Math.min(offset+limit,data.total)+' of '+data.total+' contacts':'0 contacts';
        previous.disabled=offset===0;next.disabled=offset+limit>=data.total;
      }catch(err){if(token===generation&&host.isConnected){status(notice,(err.message||'Contacts unavailable')+(err.requestId?' · Ref '+err.requestId:''),true);result.replaceChildren(action('Try again',load));}}
      finally{if(token===generation)result.removeAttribute('aria-busy');}
    }
    const saved=async()=>{stage='';permission.value='';search.value='';offset=0;await load();window.AtomUI?.toast('Contact saved');};
    function bulkMove(){
      const refs=[...selected.values()];if(!refs.length)return;
      modalForm(host,'Move selected contacts',refs.length+' contacts will change stage. Marketing permission is unchanged.',f=>({stage:field(f,'New stage','bulk-stage',{options:stages.map(x=>[x,stageName(x)])})}),v=>api('/api/product/contacts/stage','POST',{contacts:refs,stage:v.stage.value}),'Move contacts',async()=>{await load();window.AtomUI?.toast('Contact stages updated');});
    }
    function parseCSV(raw){
      const rows=[];let row=[],value='',quoted=false,closed=false;raw=raw.replace(/^\uFEFF/,'');
      function cell(){row.push(value);value='';closed=false;}
      function finish(){cell();if(row.some(x=>x.trim()))rows.push(row);row=[];if(rows.length>501)throw Error('Import up to 500 contacts at a time.');}
      for(let i=0;i<raw.length;i++){const ch=raw[i];
        if(quoted){if(ch==='"'){if(raw[i+1]==='"'){value+='"';i++;}else{quoted=false;closed=true;}}else value+=ch;continue;}
        if(ch===',' ){cell();continue;}if(ch==='\r'||ch==='\n'){if(ch==='\r'&&raw[i+1]==='\n')i++;finish();continue;}
        if(closed)throw Error('Unexpected text after quoted CSV field.');if(ch==='"'){if(value.length)throw Error('Invalid quote in CSV field.');quoted=true;}else value+=ch;
      }
      if(quoted)throw Error('Unclosed quoted CSV field.');if(row.length||value.length||closed)finish();
      if(rows.length<2)throw Error('Include a header and at least one contact.');
      const header=rows.shift().map(x=>x.trim().toLowerCase());if(new Set(header).size!==header.length||!header.includes('email'))throw Error('CSV requires a unique email header; optional name and tags headers.');
      if(header.some(x=>!['email','name','tags'].includes(x)))throw Error('Only email, name and tags columns are accepted. Consent cannot be imported.');
      return rows.map((r,i)=>{if(r.length!==header.length)throw Error('Column count differs on row '+(i+2));const data=Object.fromEntries(header.map((h,j)=>[h,r[j].trim()]));return {email:data.email,name:data.name||'',tags:(data.tags||'').split(';').map(x=>x.trim()).filter(Boolean)};});
    }
    function importContacts(){modal(host,'Import contacts','Upload a CSV containing email, name and tags (semicolon-separated). Existing contacts are skipped; new contacts are not subscribed.',(body,d)=>{
      const form=formIn(body),file=field(form,'CSV file','contacts-csv',{type:'file'});file.accept='.csv,text/csv';const msg=e('p',null,'field-help'),preview=e('div'),go=action('Import contacts',()=>commit(),'btn btn-primary');go.disabled=true;let records=null;
      const inspect=e('button','Preview import','btn btn-secondary');inspect.type='submit';form.append(inspect,msg,preview,go);body.append(action('Download CSV template',()=>download('email,name,tags\nperson@example.com,Example Person,newsletter;customer\n','text/csv','contacts-template.csv')));
      file.onchange=()=>{records=null;go.disabled=true;preview.replaceChildren();};
      form.onsubmit=async event=>{event.preventDefault();go.disabled=true;records=null;inspect.disabled=true;try{const selectedFile=file.files[0];if(!selectedFile||selectedFile.size>1024*1024)throw Error('Select a CSV smaller than 1 MB.');const contacts=parseCSV(await selectedFile.text());const r=await api('/api/product/contacts/import','POST',{contacts,preview:true});records=contacts;preview.replaceChildren(e('p',r.new_contacts+' new · '+r.existing+' existing · '+r.duplicates_in_file+' duplicate rows'),e('p','No consent will be changed.','t-meta'));go.disabled=false;status(msg,'Preview ready.');}catch(err){status(msg,err.message,true);}finally{inspect.disabled=false;}};
      async function commit(){if(!records)return;go.disabled=inspect.disabled=true;file.disabled=true;form.setAttribute('aria-busy','true');try{const r=await api('/api/product/contacts/import','POST',{contacts:records,preview:false});d.close();await load();window.AtomUI?.toast(r.inserted+' contacts imported');}catch(err){status(msg,err.message,true);records=null;}finally{inspect.disabled=false;file.disabled=false;form.removeAttribute('aria-busy');}}
    });}
    function create(){
      if(!admin())return;
      modalForm(host,'Add contact','A new contact is not automatically subscribed to marketing.',form=>({
        email:field(form,'Email address','crm-email',{type:'email',maxLength:254}),
        name:field(form,'Full name','crm-name',{required:false,maxLength:160}),
        tags:field(form,'Tags (one per line)','crm-tags',{multiline:true,required:false,rows:3})
      }),v=>api('/api/lifecycle/contacts','POST',{email:v.email.value,name:v.name.value,tags:lines(v.tags.value)}),'Add contact',saved);
    }
    function edit(item){
      modalForm(host,'Edit contact',item.email,form=>({
        name:field(form,'Full name','contact-name',{value:item.name,required:false,maxLength:160}),
        stage:field(form,'Stage','contact-stage',{options:stages.map(x=>[x,stageName(x)]),value:item.stage}),
        tags:field(form,'Tags (one per line)','contact-tags',{multiline:true,value:item.tags.join('\n'),required:false,rows:3})
      }),v=>api('/api/lifecycle/contacts/'+id(item.id),'PUT',{expected_revision:item.revision,name:v.name.value,stage:v.stage.value,tags:lines(v.tags.value)}),'Save changes',async()=>{await load();window.AtomUI?.toast('Contact updated');});
    }
    async function open(contactId){
      modal(host,'Contact details','Profile and recorded marketing permission.',(body,d)=>{
        body.append(e('p','Loading contact…','t-meta'));
        Promise.all([api('/api/lifecycle/contacts/'+id(contactId)),api('/api/lifecycle/contacts/'+id(contactId)+'/consent'),api('/api/product/contacts/'+id(contactId)+'/timeline')]).then(([item,history,timeline])=>{
          if(!d.isConnected)return;
          const top=e('div',null,'record-detail-header'),identity=e('div');identity.append(e('h3',item.name||'Unnamed contact'),e('p',item.email,'t-meta'));top.append(identity,pill(stageName(item.stage)));
          const profile=e('div',null,'record-detail-profile');profile.append(e('div','Marketing permission','t-meta'),pill(permissionName(item.consent),item.consent==='confirmed'?'positive':''),e('div','Tags','t-meta'),e('div',item.tags.join(', ')||'No tags'),e('div','Created','t-meta'),e('div',dateText(item.created_at)));
          body.replaceChildren(top,profile,e('h3','Permission history','record-section-title'));
          if(history.items.length)body.append(table(['Decision','Evidence','Date'],history.items.map(h=>[permissionName(h.status),h.evidence,dateText(h.created_at)])));
          else body.append(e('p','No marketing permission has been recorded.','t-meta'));
          body.append(e('h3','Contact activity','record-section-title'));
          if(timeline.items.length)body.append(table(['Event','Details','Date'],timeline.items.map(v=>[human(v.kind),v.kind==='permission'?permissionName(v.status):v.kind==='touch'?[v.source,v.medium,v.campaign].join(' · '):v.currency+' '+v.value_minor+' minor units',dateText(v.at)])));else body.append(e('p','No recorded campaign touches or conversions.','t-meta'));
          if(admin()){
            const buttons=e('div',null,'record-dialog-actions');
            buttons.append(action('Edit contact',()=>{d.close();edit(item);},'btn btn-secondary'),action('Record permission',()=>{d.close();consent(item);},'btn btn-primary'));body.append(buttons);
          }
        }).catch(err=>{if(d.isConnected)body.replaceChildren(e('p',err.message||'Contact unavailable','field-error'));});
      });
    }
    function consent(item){
      modalForm(host,'Record marketing permission','Record a documented decision for '+item.email+'.',form=>({
        choice:field(form,'Decision','consent-decision',{options:[['confirmed','Confirm documented permission'],['withdrawn','Withdraw permission']]}),
        evidence:field(form,'Permission evidence','consent-evidence',{multiline:true,maxLength:1000,rows:4})
      }),v=>api('/api/lifecycle/contacts/'+id(item.id)+'/consent','POST',{expected_revision:item.revision,decision:v.choice.value,evidence:v.evidence.value}),'Save permission',async()=>{await load();window.AtomUI?.toast('Permission recorded');open(item.id);});
    }
    search.addEventListener('input',()=>{clearTimeout(timer);offset=0;timer=setTimeout(load,200);});permission.onchange=()=>{offset=0;load();};
    await load();
  }

  function externalLink(url,label){
    try{const u=new URL(url);if(!['http:','https:'].includes(u.protocol)||u.username||u.password)throw Error('Unsafe URL');
      const a=e('a',label||u.hostname,'record-source-link');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';return a;
    }catch(_){return e('span','Invalid source URL','t-meta');}
  }
  function showReport(host,record){
    const report=record.report||{},title=e('h3',record.title,'record-section-title');host.replaceChildren(title);
    if(record.kind==='crowther_research'||record.kind==='crowther_answer'){
      const results=Array.isArray(report.results)?report.results:[];
      const meta=e('div',null,'record-row-actions');meta.append(pill('Crowther Search'),pill(human(report.status||report.answer_status),report.status==='complete'||report.answer_status==='generated'?'positive':''),e('span',results.length+' sources','t-meta'));if(report.partial)meta.append(pill('Partial results'));
      host.append(meta,e('p',report.query||'','record-query'));if(report.answer)host.append(e('p',report.answer,'social-preview-text'));
      for(const result of results){
        const source=e('article',null,'research-source'),url=result.url||'';
        source.append(externalLink(url,result.title||url),e('p',url,'record-source-domain'),e('p',result.snippet||'No excerpt available.'));
        if(Array.isArray(result.engines)&&result.engines.length)source.append(e('p',result.engines.join(' · '),'t-meta'));host.append(source);
      }
      if(!results.length)host.append(e('p','No confirmed matching sources. Refine the question.','t-meta'));
      for(const text of report.limitations||[])host.append(e('p',text,'t-meta'));
    }else if(record.kind==='search_console'){
      const totals=report.property_totals?.[0]||{},grid=e('div',null,'record-stat-grid');
      for(const [label,value] of [['Clicks',totals.clicks],['Impressions',totals.impressions],['CTR',typeof totals.ctr==='number'?pct(totals.ctr):null],['Avg. position',totals.position?.toFixed(1)]]){
        const c=e('div',null,'card record-stat');c.append(e('span',label,'t-meta'),e('strong',value===null||value===undefined?'Not measured':String(value),'record-stat-value'));grid.append(c);
      }
      host.append(e('p',(report.property||'')+' · '+(report.period||[]).join(' – '),'t-meta'),grid);
      const raw=report.keyword_page_rows||[],rows=raw.filter(r=>Array.isArray(r.keys)&&r.keys.length===2&&r.keys.every(k=>typeof k==='string')&&[r.clicks,r.impressions,r.position].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0));
      const controls=e('div',null,'record-filter-controls'),search=e('input',null,'input record-search'),group=e('select',null,'input'),sort=e('select',null,'input'),view=e('div'),pager=e('div',null,'record-pagination'),info=e('span',null,'t-meta');search.type='search';search.placeholder='Search keywords or pages';search.setAttribute('aria-label','Search keywords or pages');group.setAttribute('aria-label','Group report by');sort.setAttribute('aria-label','Sort report');
      for(const [k,v] of [['query','Keywords'],['page','Pages'],['both','Keyword and page']])group.append(new Option(v,k));
      for(const [k,v] of [['clicks','Clicks'],['impressions','Impressions'],['ctr','CTR'],['position','Average position']])sort.append(new Option(v,k));
      let offset=0;const prev=action('Previous',()=>{offset=Math.max(0,offset-25);render();}),next=action('Next',()=>{offset+=25;render();});controls.append(search,group,sort);pager.append(info,prev,next);
      function render(){const groups=new Map(),mode=group.value;for(const r of rows){const keys=mode==='both'?r.keys:mode==='query'?[r.keys[0]]:[r.keys[1]],key=JSON.stringify(keys),x=groups.get(key)||{keys,clicks:0,impressions:0,weighted:0};x.clicks+=r.clicks;x.impressions+=r.impressions;x.weighted+=r.position*r.impressions;groups.set(key,x);}
        const query=search.value.trim().toLowerCase(),items=[...groups.values()].filter(x=>x.keys.join(' ').toLowerCase().includes(query)).map(x=>({...x,ctr:x.impressions?x.clicks/x.impressions:null,position:x.impressions?x.weighted/x.impressions:null}));
        const k=sort.value;items.sort((a,b)=>(a[k]===null)-(b[k]===null)||(k==='position'?(a[k]??0)-(b[k]??0):(b[k]??0)-(a[k]??0)));const shown=items.slice(offset,offset+25);
        view.replaceChildren(items.length?table([...(mode==='both'?['Query','Page']:[mode==='query'?'Query':'Page']),'Clicks','Impressions','CTR','Avg. position'],shown.map(r=>[...r.keys,r.clicks,r.impressions,r.ctr===null?'—':pct(r.ctr),r.position===null?'—':r.position.toFixed(1)])):e('p','No matching observed keyword or page rows.','t-meta'));
        info.textContent=items.length?(offset+1)+'–'+Math.min(offset+25,items.length)+' of '+items.length:'0 rows';prev.disabled=offset===0;next.disabled=offset+25>=items.length;}
      search.oninput=group.onchange=sort.onchange=()=>{offset=0;render();};
      host.append(e('h4','Keyword intelligence','report-title'),e('p','Grouped from '+rows.length+' valid returned query/page rows'+(rows.length!==raw.length?' ('+(raw.length-rows.length)+' malformed rows excluded)':'')+'. These are observed top rows, not a full property total or a live SERP rank.','t-meta'),controls,view,pager);render();
      for(const text of report.limits||[])host.append(e('p',text,'t-meta'));
    }else if(record.kind==='ga4'){
      const dims=(report.dimension_headers||[]).map(x=>human(x.name)),metrics=(report.metric_headers||[]).map(x=>human(x.name));
      host.append(e('p',(report.property||'')+' · '+(report.period||[]).join(' – '),'t-meta'));
      host.append(table([...dims,...metrics],(report.rows||[]).slice(0,50).map(r=>[...(r.dimensionValues||[]).map(x=>x.value),...(r.metricValues||[]).map(x=>x.value)])));
      host.append(e('p','Showing a preview of '+(report.rows||[]).length+' returned rows; provider row count '+report.row_count+'.','t-meta'));
      for(const text of report.limits||[])host.append(e('p',text,'t-meta'));
    }else{
      window.AtomMarketingReport(host,record);
    }
    host.append(action('Export report',()=>jsonDownload(record,'research-report.json')));
  }
  async function research(host){
    const results=await Promise.allSettled([api('/api/research/records'),api('/api/research/competitors'),api('/api/research/crowther/capabilities'),api('/api/ecosystem/capabilities')]);if(!host.isConnected)return;
    const records=results[0].status==='fulfilled'?results[0].value:null,watches=results[1].status==='fulfilled'?results[1].value:null,crowther=results[2].status==='fulfilled'?results[2].value:null,connect=results[3].status==='fulfilled'?results[3].value:null;
    const shell=e('div',null,'record-workspace');
    const hero=card('Market & competitor research','Ask a focused question. Crowther Search collects public web evidence and source excerpts.');
    const sourcebar=e('div',null,'provider-status-row'),source=e('div',null,'record-identity');
    source.append(e('span','C','record-avatar'),e('div','Crowther Search','record-section-title'));
    sourcebar.append(source,pill(crowther?crowther.configured?'Configured':'Not configured':'Status unavailable',crowther?.configured?'positive':''));
    const form=formIn(hero),question=field(form,'Research question','market-query',{multiline:true,maxLength:500,rows:3,placeholder:'Which competitors offer AI advertising automation, and how do their pricing models differ?'}),category=field(form,'Research category','market-category',{options:(crowther?.categories||['companies','competitors','markets','news','pricing']).map(x=>[x,human(x)])});
    const searchResult=e('div',null,'research-results');searchResult.hidden=true;
    submit(form,'Research with Crowther',async msg=>{
      const record=await api('/api/research/crowther','POST',{title:question.value.trim().slice(0,160),category:category.value,query:question.value,confirm_search:true});status(msg,'Research saved.');searchResult.hidden=false;showReport(searchResult,record);await refreshRecords();
    });
    if(!crowther?.configured||!admin()){for(const control of form.elements)control.disabled=true;}
    hero.insertBefore(sourcebar,form);
    if(!crowther?.configured)hero.append(e('p','An administrator must configure the organisation-specific Crowther Search key and HTTPS endpoint. No sample results are substituted.','field-help'));
    hero.append(searchResult);
    const providerGrid=e('div',null,'provider-grid');
    function providerTile(title,caption,state,callback,label){
      const c=e('article',null,'card provider-tile'),top=e('div',null,'provider-tile-head');top.append(e('strong',title),pill(state));c.append(top,e('p',caption,'t-meta'),action(label,callback,'btn btn-secondary btn-sm'));return c;
    }
    function google(){
      modalForm(host,'Import a Google report','Read from an authorised property. Tokens are used for this request only.',f=>({
        source:field(f,'Source','google-source',{options:[['search_console','Search Console'],['ga4','Google Analytics 4']]}),
        property:field(f,'Property','google-property',{placeholder:'sc-domain:example.com or numeric GA4 ID'}),
        token:field(f,'Scoped access token','google-token',{type:'password'}),
        start:field(f,'Start date','google-start',{type:'date'}),end:field(f,'End date','google-end',{type:'date'})
      }),async v=>{try{return await api('/api/research/google','POST',{source:v.source.value,property_id:v.property.value,access_token:v.token.value,start_date:v.start.value,end_date:v.end.value});}finally{v.token.value='';}},'Fetch report',async r=>{searchResult.hidden=false;showReport(searchResult,r);await refreshRecords();});
    }
    providerGrid.append(providerTile('Google Search Console & Analytics','Fetch actual organic search or GA4 data for completed reporting dates.','Scoped token required',google,'Fetch report'),
      providerTile('Atom Connect','Approved read actions for Google Ads, GA4, Search Console, TikTok Business and LinkedIn Pages.',''+(connect?connect.configured?'Lease required':'Not configured':'Status unavailable'),()=>window.AtomGrowthSelect('ecosystem'),'Manage connectors'));
    if(!admin())providerGrid.querySelector('button').disabled=true;
    const watch=card('Competitor observations','Watch public HTML changes; this is not an estimate of competitor traffic or advertising spend.');
    const watchTop=e('div',null,'record-row-actions'),create=action('Add watch',()=>modalForm(host,'Add competitor watch','Monitor observable changes on a public website.',f=>({
      name:field(f,'Competitor name','watch-name'),url:field(f,'Public website URL','watch-url',{type:'url'}),cadence:field(f,'Hours between checks','watch-hours',{type:'number',min:12,max:168,value:24})
    }),v=>api('/api/research/competitors','POST',{name:v.name.value,url:v.url.value,interval_hours:Number(v.cadence.value)}),'Create watch',()=>draw()),'btn btn-primary');create.hidden=!admin();watchTop.append(create);watch.append(watchTop);
    if(!watches)watch.append(e('p','Competitor watch list unavailable.','field-error'));
    else if(watches.items.length)watch.append(table(['Competitor','Website','Cadence','State','Next run',''],watches.items.map(w=>[w.name,externalLink(w.url,w.url),w.interval_hours+' hours',pill(w.enabled?'Enabled':'Stopped',w.enabled?'positive':''),w.next_run?dateText(w.next_run):'—',admin()&&w.enabled?action('Stop',async()=>{try{await api('/api/research/competitors/'+id(w.id)+'/stop','POST',{});await draw();}catch(err){window.AtomUI?.toast(err.message);}}):'—'])));
    else watch.append(e('p','No competitor watches yet.','t-meta'));
    if(watches?.runs?.length)watch.append(e('h3','Recent observations','record-section-title'),table(['Watch','Status','Observed',''],watches.runs.slice(0,20).map(r=>[watches.items.find(w=>w.id===r.watch_id)?.name||'Saved watch',pill(human(r.status)),dateText(r.started_at),r.record_id?action('View report',()=>openReport(r.record_id)):'—'])));
    const library=card('Saved research','Open an evidence report or export it for analysis.'),libraryRows=e('div'),libraryFilter=e('input',null,'input record-search');
    libraryFilter.type='search';libraryFilter.placeholder='Search saved research';libraryFilter.setAttribute('aria-label','Search saved research');library.append(libraryFilter,libraryRows);
    let current=records?.items||[];
    async function openReport(recordId){modal(host,'Research report','Saved evidence and source details.',(body,d)=>{
      body.append(e('p','Loading report…','t-meta'));api('/api/research/records/'+id(recordId)).then(r=>{if(d.isConnected)showReport(body,r);}).catch(err=>{if(d.isConnected)body.replaceChildren(e('p',err.message,'field-error'));});
    });}
    function renderLibrary(){
      const term=libraryFilter.value.toLowerCase().trim(),items=current.filter(r=>(r.title+' '+r.kind).toLowerCase().includes(term));
      libraryRows.replaceChildren(items.length?table(['Report','Source','Created',''],items.map(r=>[r.title,human(r.kind),dateText(r.created_at),action('View report',()=>openReport(r.id))])):e('p',records?'No matching research records.':'Research library unavailable.','t-meta'));
    }
    async function refreshRecords(){try{current=(await api('/api/research/records')).items;renderLibrary();}catch(err){window.AtomUI?.toast('Report saved; refresh library to reload.');}}
    libraryFilter.oninput=renderLibrary;renderLibrary();
    shell.append(hero,providerGrid,watch,library);host.replaceChildren(shell);
  }

  async function delivery(host){
    const [caps,drafts,contacts,connections,plans,jobs,media,performance]=await Promise.all([api('/api/delivery/capabilities'),api('/api/growth/drafts?limit=100'),api('/api/lifecycle/contacts?limit=200&permission=confirmed'),api('/api/delivery/connections'),api('/api/delivery/plans'),api('/api/delivery/jobs?limit=200'),api('/api/media/jobs'),api('/api/delivery/performance')]);if(!host.isConnected)return;
    const shell=e('div',null,'record-workspace'),head=e('div',null,'record-workspace-head'),title=e('div'),actions=e('div',null,'record-row-actions');
    title.append(e('h2','Publishing workspace'),e('p','Prepare content, review delivery and track actual dispatch outcomes.','t-meta'));
    const createPost=action('New social post',()=>social(),'btn btn-primary'),createJourney=action('New email journey',()=>journey(),'btn btn-secondary');
    createPost.hidden=createJourney.hidden=!admin();actions.append(createJourney,createPost);head.append(title,actions);
    const statusBar=e('div',null,'provider-status-row');statusBar.append(pill(caps.dispatch_enabled?'Dispatch enabled':'Dispatch disabled',caps.dispatch_enabled?'positive':''),pill(caps.smtp_configured?'SMTP configured':'SMTP not configured'),e('span','Native social: '+caps.providers.map(human).join(', ')+' · Facebook Page images supported','t-meta'));
    const statGrid=e('div',null,'record-stat-grid');
    for(const [label,value] of [['Plans awaiting review',plans.items.filter(x=>x.status==='pending_review').length],['Queued jobs',jobs.items.filter(x=>x.status==='queued').length],['Accepted jobs',jobs.items.filter(x=>x.status==='accepted').length],['Uncertain jobs',jobs.items.filter(x=>x.status==='uncertain').length]]){
      const c=e('div',null,'card record-stat');c.append(e('span',label+' (recent)','t-meta'),e('strong',String(value),'record-stat-value'));statGrid.append(c);
    }
    const approved=kind=>drafts.items.filter(x=>x.kind===kind&&x.status==='approved'),enabled=connections.items.filter(x=>x.enabled);
    const byPlan=new Map();for(const job of jobs.items){if(!byPlan.has(job.plan_id))byPlan.set(job.plan_id,[]);byPlan.get(job.plan_id).push(job);}
    const byAccount=new Map(connections.items.map(x=>[x.id,x]));
    function planState(p){
      const children=byPlan.get(p.id)||[];
      if(children.some(x=>x.status==='uncertain'))return 'Needs reconciliation';
      if(children.some(x=>x.status==='dispatching'))return 'Dispatching';
      if(children.some(x=>x.status==='queued'))return 'Scheduled';
      if(p.kind==='social_post'&&children.some(x=>x.receipt?.state==='published_verified'))return 'Published · verified';
      if(p.kind==='email_journey'&&children.some(x=>x.status==='accepted'))return 'Acceptance recorded';
      return human(p.status);
    }
    function missing(title,description,route,label){
      modal(host,title,description,(body,d)=>body.append(action(label,()=>{d.close();window.AtomGrowthSelect(route);},'btn btn-primary')));
    }
    function social(){
      const posts=approved('social_post');
      if(!posts.length)return missing('Create social content first','A current approved social draft is required before making a publishing plan.','drafts','Open content studio');
      if(!enabled.length){modal(host,'Connect a publishing account','Verify a configured publishing account before preparing a social post.',(body,d)=>body.append(action('Connect account',()=>{d.close();account();},'btn btn-primary')));return;}
      modalForm(host,'New social post','This creates a review plan, not an immediate external post.',form=>{
        const draft=field(form,'Approved content','social-draft',{options:options(posts,x=>x.title)}),connection=field(form,'Publishing account','social-connection',{options:options(enabled,x=>x.name+' · '+human(x.provider))}),text=field(form,'Post text','social-text',{multiline:true,maxLength:3000,rows:6}),delay=field(form,'Hours after approval','social-delay',{type:'number',min:0,max:168,value:0});
        const images=media.items.filter(x=>x.kind==='image'&&x.status==='ready'&&['image/jpeg','image/png','image/gif'].includes(x.mime)&&x.size<=10*1024*1024);
        const asset=field(form,'Attach approved image (Facebook Pages)','social-media',{options:[['','No image'],...images.map(x=>[x.id,x.prompt.slice(0,80)])],required:false}),alt=field(form,'Image description','social-media-alt',{required:false,maxLength:1000});
        const preview=e('div',null,'social-preview'),identity=e('div',null,'record-identity'),avatar=e('span','A','record-avatar'),who=e('strong','Choose account'),copy=e('p','Your post preview','social-preview-text'),count=e('span','0 characters','t-meta');identity.append(avatar,who);const photo=e('img',null,'social-preview-image');photo.hidden=true;photo.alt='Selected private image';preview.append(e('div','Post preview','eyebrow'),identity,copy,photo,count);form.append(preview);
        let imageURL=null,previewSerial=0;
        const dialog=form.closest('dialog');dialog?.addEventListener('close',()=>{if(imageURL)URL.revokeObjectURL(imageURL);});
        asset.onchange=async()=>{const serial=++previewSerial;if(imageURL){URL.revokeObjectURL(imageURL);imageURL=null;}photo.hidden=true;alt.required=Boolean(asset.value);if(!asset.value)return;try{const blob=await api('/api/media/jobs/'+id(asset.value)+'/content','GET',undefined,{responseType:'blob'});if(serial!==previewSerial||!form.isConnected)return;imageURL=URL.createObjectURL(blob);photo.src=imageURL;photo.hidden=false;}catch(err){window.AtomUI?.toast(err.message);}};
        function update(){const acct=byAccount.get(connection.value);who.textContent=acct?.name||'Choose account';avatar.textContent=(acct?.name||'A').slice(0,2).toUpperCase();copy.textContent=text.value||'Your post preview';const max=caps.text_limit_by_provider?.[acct?.provider]||3000;text.maxLength=max;count.textContent=text.value.length+' / '+max+' characters';const canAttach=(caps.media_providers||[]).includes(acct?.provider);asset.disabled=!canAttach;alt.disabled=!canAttach;if(!canAttach&&asset.value){asset.value='';asset.onchange();}alt.required=canAttach&&Boolean(asset.value);}
        text.oninput=update;connection.onchange=update;update();let request=0;
        draft.onchange=async()=>{const key=++request;if(!draft.value)return;try{const d=await api('/api/growth/drafts/'+id(draft.value));if(key!==request||!form.isConnected)return;text.value=[d.content.headline,...d.content.sections.filter(s=>s.label==='Post body').map(s=>s.text),d.content.cta,d.content.destination].filter(Boolean).join('\n\n').slice(0,3000);update();}catch(err){window.AtomUI?.toast(err.message);}};
        return {draft,connection,text,delay,asset,alt};
      },v=>{const d=posts.find(x=>x.id===v.draft.value);if(!d)throw Error('Select approved content');return api('/api/delivery/social','POST',{draft_id:d.id,draft_revision:d.revision,connection_id:v.connection.value,text:v.text.value,delay_hours:Number(v.delay.value),media_id:v.asset.disabled?null:v.asset.value||null,media_alt:v.asset.disabled||!v.asset.value?null:v.alt.value});},'Create review plan',()=>draw());
    }
    function journey(){
      const emails=approved('email_sequence');
      if(!emails.length)return missing('Create email content first','Approve an email sequence in Content & pages before building the journey.','drafts','Open content studio');
      if(!contacts.items.length)return missing('Confirm recipient permission','Email journeys require contacts with recorded confirmed permission.','crm','Open contacts');
      modalForm(host,'New email journey','Select eligible recipients and exact messages. Delivery is separately reviewed.',form=>{
        const title=field(form,'Journey name','journey-title'),draft=field(form,'Approved email sequence','journey-draft',{options:options(emails,x=>x.title)}),recipients=field(form,'Recipients with confirmed permission','journey-contacts',{options:contacts.items.map(x=>[x.id,(x.name||x.email)+' · '+x.email])});recipients.multiple=true;
        const list=e('div',null,'journey-steps'),steps=[];form.append(list);
        function addStep(subject='',body='',delay=steps.length*24){
          if(steps.length>=5)return;const box=e('div',null,'journey-step'),header=e('div',null,'record-workspace-head'),label=e('h3','Step '+(steps.length+1),'record-section-title');
          const entry={box,label};header.append(label,action('Remove',()=>{if(steps.length===1)return;steps.splice(steps.indexOf(entry),1);box.remove();steps.forEach((x,i)=>x.label.textContent='Step '+(i+1));},'btn btn-ghost btn-sm'));box.append(header);
          entry.subject=field(box,'Subject','journey-subject-'+crypto.randomUUID(),{value:subject,maxLength:160});entry.body=field(box,'Message','journey-body-'+crypto.randomUUID(),{value:body,multiline:true,rows:4,maxLength:10000});entry.delay=field(box,'Hours after approval','journey-delay-'+crypto.randomUUID(),{type:'number',min:0,max:720,value:delay});steps.push(entry);list.append(box);
        }
        addStep();form.append(action('Add email step',()=>addStep()));
        let serial=0;draft.onchange=async()=>{const key=++serial;if(!draft.value)return;try{const d=await api('/api/growth/drafts/'+id(draft.value));if(key!==serial||!form.isConnected)return;const parts=d.content.sections.filter(s=>/^Email \d/i.test(s.label)).slice(0,5);if(!parts.length)return;if(steps.some(s=>s.subject.value||s.body.value)&&!confirm('Replace the current message steps with this draft?'))return;list.replaceChildren();steps.length=0;parts.forEach((s,i)=>{const first=s.text.split('\n')[0];addStep(first.replace(/^Subject:\s*/i,'').slice(0,160),s.text.split('\n').slice(1).join('\n')||s.text,i*24);});}catch(err){window.AtomUI?.toast(err.message);}};
        return {title,draft,recipients,steps};
      },v=>{const d=emails.find(x=>x.id===v.draft.value);if(!d)throw Error('Select approved content');return api('/api/delivery/journeys','POST',{title:v.title.value,draft_id:d.id,draft_revision:d.revision,contact_ids:[...v.recipients.selectedOptions].map(x=>x.value),steps:v.steps.map(s=>({subject:s.subject.value,body:s.body.value,delay_hours:Number(s.delay.value)}))});},'Create review plan',()=>draw());
    }
    function account(){modalForm(host,'Connect publishing account','Use an authorised scoped token. Credentials are stored encrypted after verification.',f=>({
      provider:field(f,'Provider','social-provider',{options:caps.providers.map(x=>[x,x==='facebook_page'?'Facebook Page':human(x)])}),
      account:field(f,'Account ID','social-account'),token:field(f,'Scoped access token','social-token',{type:'password'})
    }),async v=>{try{return await api('/api/delivery/connections','POST',{provider:v.provider.value,account_id:v.account.value,access_token:v.token.value});}finally{v.token.value='';}},'Verify connection',()=>draw());}
    function openPlan(p){
      modal(host,p.title,p.kind==='social_post'?'Exact social content and publishing receipt.':'Exact message steps and approval state.',(body,d)=>{
        const payload=p.payload||{};body.append(pill(planState(p)));
        if(p.kind==='social_post'){
          body.append(e('p',byAccount.get(payload.connection_id)?.name||'Publishing account','t-meta'),e('p',payload.text||'','social-preview-text'),e('p','Delay after approval: '+payload.delay_hours+' hours','t-meta'));if(payload.media_id){const pic=e('img',null,'social-preview-image');pic.alt=payload.media_alt||'Approved image';body.append(e('p','Approved image · '+(payload.media_alt||''),'t-meta'),pic);let url;d.addEventListener('close',()=>{if(url)URL.revokeObjectURL(url);});api('/api/media/jobs/'+id(payload.media_id)+'/content','GET',undefined,{responseType:'blob'}).then(blob=>{if(d.isConnected){url=URL.createObjectURL(blob);pic.src=url;}}).catch(()=>pic.replaceWith(e('p','Approved image unavailable','field-error')));}
        }else{
          body.append(e('p',(payload.contact_ids?.length||0)+' selected recipients','t-meta'));
          for(const [i,s] of (payload.steps||[]).entries()){const box=e('section',null,'journey-step');box.append(e('p','Step '+(i+1)+' · '+s.delay_hours+' hours after approval','t-meta'),e('h3',s.subject),e('p',s.body,'social-preview-text'));body.append(box);}
        }
        const children=byPlan.get(p.id)||[];
        if(children.length)body.append(table(['Step','Due','State','Receipt'],children.map(j=>[j.step+1,dateText(j.due_at),pill(human(j.status)),j.receipt?action('Export',()=>jsonDownload(j,'delivery-receipt.json')):'—'])));
        const footer=e('div',null,'record-dialog-actions'),msg=e('p',null,'field-help');
        const review=async decision=>{for(const b of footer.querySelectorAll('button'))b.disabled=true;try{await api('/api/delivery/plans/'+id(p.id)+'/review','POST',{decision,fingerprint:p.fingerprint});d.close();await draw();}catch(err){status(msg,err.message,true);for(const b of footer.querySelectorAll('button'))b.disabled=false;}};
        if(admin()&&p.status==='pending_review'&&caps.dispatch_enabled)footer.append(action('Approve exact plan',()=>review('approve'),'btn btn-primary'));
        if(admin()&&['pending_review','approved'].includes(p.status))footer.append(action('Cancel plan',()=>{if(confirm('Cancel pending delivery? Requests already accepted cannot be recalled.'))review('cancel');},'btn btn-secondary'));
        body.append(msg,footer);
        if(p.status==='pending_review')body.append(e('p','A separate administrator must approve. The worker rechecks current policy, content and permission before dispatch.','t-meta'));
      });
    }
    const list=card('Delivery plans','Social posts and email journeys. Filter recent saved plans by channel and state.'),tools=e('div',null,'record-filter-controls'),filter=e('input',null,'input record-search'),kind=e('select',null,'input');
    filter.type='search';filter.placeholder='Search plans';filter.setAttribute('aria-label','Search delivery plans');kind.setAttribute('aria-label','Filter delivery type');
    for(const [v,t] of [['','All types'],['social_post','Social posts'],['email_journey','Email journeys']]){const opt=e('option',t);opt.value=v;kind.append(opt);}
    const rows=e('div');tools.append(filter,kind);list.append(tools,rows);
    function renderPlans(){const items=plans.items.filter(p=>(!kind.value||kind.value===p.kind)&&p.title.toLowerCase().includes(filter.value.toLowerCase()));rows.replaceChildren(items.length?table(['Plan','Channel','Status','Created',''],items.map(p=>[p.title,human(p.kind),pill(planState(p)),dateText(p.created_at),action('View plan',()=>openPlan(p))])):e('p','No matching delivery plans. Create a social post or email journey to begin.','t-meta'));}
    filter.oninput=kind.onchange=renderPlans;renderPlans();
    const calendar=card('Publishing calendar','Actual queued and recorded job due times in your browser time zone. Pending review plans have no scheduled job yet.');
    let week=new Date();week.setHours(0,0,0,0);week.setDate(week.getDate()-(week.getDay()+6)%7);
    const weekHeader=e('div',null,'record-workspace-head'),weekLabel=e('strong'),weekControls=e('div',null,'record-row-actions'),weekGrid=e('div',null,'publishing-week');
    function shift(n){week.setDate(week.getDate()+n*7);renderWeek();}
    weekControls.append(action('Previous week',()=>shift(-1)),action('Next week',()=>shift(1)));weekHeader.append(weekLabel,weekControls);calendar.append(weekHeader,weekGrid);
    function renderWeek(){
      const end=new Date(week);end.setDate(end.getDate()+6);weekLabel.textContent=week.toLocaleDateString(undefined,{month:'short',day:'numeric'})+' – '+end.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'});weekGrid.replaceChildren();
      for(let i=0;i<7;i++){const day=new Date(week);day.setDate(day.getDate()+i);const next=new Date(day);next.setDate(next.getDate()+1);const cell=e('section',null,'publishing-day');cell.append(e('span',day.toLocaleDateString(undefined,{weekday:'short'}),'t-meta'),e('strong',String(day.getDate())));
        const match=jobs.items.filter(j=>j.due_at*1000>=day.getTime()&&j.due_at*1000<next.getTime());for(const j of match){const p=plans.items.find(x=>x.id===j.plan_id);if(p)cell.append(action(p.title+' · '+human(j.status),()=>openPlan(p),'calendar-job'));else cell.append(e('p',human(j.status),'t-meta'));}
        if(!match.length)cell.append(e('span','—','t-meta'));weekGrid.append(cell);
      }
    }renderWeek();
    const accounts=card('Publishing accounts','Verified account identities, not generic integration switches.'),connectButton=action('Connect account',account,'btn btn-secondary');connectButton.hidden=!admin();accounts.append(connectButton);
    accounts.append(connections.items.length?table(['Account','Provider','State',''],connections.items.map(c=>[c.name,human(c.provider),pill(c.enabled?'Verified':'Disconnected',c.enabled?'positive':''),admin()&&c.enabled?action('Disconnect',async()=>{if(!confirm('Disconnect this publishing account? Pending jobs will fail eligibility checks.'))return;try{await api('/api/delivery/connections/'+id(c.id)+'/disconnect','POST',{});draw();}catch(err){window.AtomUI?.toast(err.message);}}):'—'])):e('p','No verified social publishing accounts.','t-meta'));
    const email=card('Email journeys','Consent-aware plans with separate approval and SMTP dispatch.');email.append(action('Create email journey',journey,'btn btn-secondary'));if(!admin())email.querySelector('button').disabled=true;
    const receipts=card('Delivery receipts','Actual provider acceptance or verified post IDs. Email acceptance does not establish inbox delivery.');
    receipts.append(jobs.items.length?table(['Plan','Step','Due','Outcome',''],jobs.items.map(j=>[plans.items.find(p=>p.id===j.plan_id)?.title||'Saved plan',j.step+1,dateText(j.due_at),pill(human(j.status)),j.receipt?action('Export receipt',()=>jsonDownload(j,'delivery-receipt.json')):'—'])):e('p','No delivery jobs yet.','t-meta'));
    const analytics=card('Social performance','Capture current cumulative engagement counts from a verified Facebook Page, Mastodon or X post. A missing counter is not zero.');
    const eligible=jobs.items.filter(j=>j.status==='accepted'&&j.receipt?.state==='published_verified'&&byAccount.get(j.recipient_key)?.enabled&&caps.performance_providers?.includes(byAccount.get(j.recipient_key)?.provider));
    const target=e('select',null,'input'),msg=e('p',null,'field-help');target.setAttribute('aria-label','Published post to measure');for(const j of eligible)target.append(new Option((plans.items.find(p=>p.id===j.plan_id)?.title||j.plan_id)+' · '+human(byAccount.get(j.recipient_key).provider),j.id));
    const capture=action('Capture metrics',async()=>{capture.disabled=true;try{await api('/api/delivery/jobs/'+id(target.value)+'/performance','POST',{});draw();}catch(err){status(msg,err.message,true);capture.disabled=false;}},'btn btn-primary');capture.disabled=!eligible.length||!admin();if(eligible.length)analytics.append(target,capture,msg);else analytics.append(e('p','No eligible verified posts with an active supported account.','t-meta'));
    analytics.append(performance.items.length?table(['Post','Provider','Observed','Provider counters',''],performance.items.map(r=>[r.title,human(r.report.provider),dateText(r.report.observed_at),Object.entries(r.report.metrics).map(([k,v])=>human(k)+': '+(v===null?'Unknown':v)).join(' · '),action('Export snapshot',()=>jsonDownload(r,'social-performance.json'))])):e('p','No observed social performance snapshots yet.','t-meta'));
    shell.append(head,statusBar,statGrid,list,calendar,accounts,email,receipts,analytics);host.replaceChildren(shell);
  }

  window.AtomWorkspacePrimitives=Object.freeze({modal,modalForm,table,pill,action,externalLink,options,human,admin});
  return {crm,research,delivery};
};
