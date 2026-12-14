/* Record-first application surfaces, using shared Crowther primitives. */
window.AtomProductWorkspaces=({api,e,btn,card,status,field,formIn,submit,empty,fail,loading,row,lines,dateText,pct,readJSON,jsonDownload,download,draw,select})=>{
  const id=encodeURIComponent,admin=()=>window.AtomState?.roles?.includes('app_admin');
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
    build(body,d);d.showModal();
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
        d.close();await onSaved?.(saved);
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
    const add=action('Add contact',()=>create(),'btn btn-primary');add.classList.add('record-add');add.hidden=!admin();
    header.append(title,add);
    const stats=e('div',null,'record-stat-grid'),filters=e('div',null,'record-toolbar'),segments=e('div',null,'record-segments'),controls=e('div',null,'record-filter-controls');
    const search=e('input',null,'input record-search');search.type='search';search.placeholder='Search name or email';search.setAttribute('aria-label','Search contacts');search.maxLength=160;
    const permission=e('select',null,'input');permission.setAttribute('aria-label','Filter marketing permission');
    for(const [v,t] of [['','All permissions'],['confirmed','Subscribed'],['none','Not subscribed'],['pending','Pending confirmation'],['withdrawn','Withdrawn']]){const o=e('option',t);o.value=v;permission.append(o);}
    const result=e('div',null,'record-results'),notice=e('p',null,'field-help'),pager=e('div',null,'record-pagination'),info=e('span','','t-meta');
    const previous=action('Previous',()=>{offset=Math.max(0,offset-limit);load();}),next=action('Next',()=>{offset+=limit;load();});
    pager.append(info,previous,next);controls.append(search,permission);filters.append(segments,controls);
    const surface=e('div',null,'card record-surface');surface.append(filters,notice,result,pager);shell.append(header,stats,surface);host.replaceChildren(shell);
    let stage='',offset=0,generation=0,timer,latest,limit=25;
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
        latest=data;showStats(data);
        const rows=data.items.map(item=>{
          const tags=e('div',null,'record-tags');for(const tag of item.tags)tags.append(e('span',tag,'record-tag'));if(!item.tags.length)tags.textContent='—';
          const controls=e('div',null,'record-row-actions');controls.append(action('View',()=>open(item.id),'btn btn-ghost btn-sm'));
          if(admin())controls.append(action('Edit',()=>edit(item),'btn btn-secondary btn-sm'));
          return [contactIdentity(item,()=>open(item.id)),pill(stageName(item.stage),item.stage==='customer'?'positive':''),pill(permissionName(item.consent),item.consent==='confirmed'?'positive':item.consent==='withdrawn'?'negative':''),tags,dateText(item.created_at),controls];
        });
        if(rows.length)result.replaceChildren(table(['Name / email','Stage','Marketing permission','Tags','Added',''],rows));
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
        Promise.all([api('/api/lifecycle/contacts/'+id(contactId)),api('/api/lifecycle/contacts/'+id(contactId)+'/consent')]).then(([item,history])=>{
          if(!d.isConnected)return;
          const top=e('div',null,'record-detail-header'),identity=e('div');identity.append(e('h3',item.name||'Unnamed contact'),e('p',item.email,'t-meta'));top.append(identity,pill(stageName(item.stage)));
          const profile=e('div',null,'record-detail-profile');profile.append(e('div','Marketing permission','t-meta'),pill(permissionName(item.consent),item.consent==='confirmed'?'positive':''),e('div','Tags','t-meta'),e('div',item.tags.join(', ')||'No tags'),e('div','Created','t-meta'),e('div',dateText(item.created_at)));
          body.replaceChildren(top,profile,e('h3','Permission history','record-section-title'));
          if(history.items.length)body.append(table(['Decision','Evidence','Date'],history.items.map(h=>[permissionName(h.status),h.evidence,dateText(h.created_at)])));
          else body.append(e('p','No marketing permission has been recorded.','t-meta'));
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
  return {crm};
};
